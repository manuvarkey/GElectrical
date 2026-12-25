// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { ref } from "vue";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import EuiRibbon from "../src/navigation/EuiRibbon.vue";
import EuiIcon from "../src/icons/EuiIcon.vue";
import { ribbonTabs } from "./fixtures/ribbon";

const meta = {
  title: "Navigation/EuiRibbon",
  component: EuiRibbon,
  args: { tabs: ribbonTabs, modelValue: "home", busy: false, onCommand: fn() },
  parameters: { layout: "fullscreen" },
  render: (args) => ({
    components: { EuiRibbon, EuiIcon },
    setup() {
      const active = ref(args.modelValue);
      return { args, active };
    },
    template: `
      <EuiRibbon v-bind="args" v-model="active">
        <template #end>
          <button class="eui-plain-button" type="button" aria-label="Help" title="Help" style="display:flex;padding:4px">
            <EuiIcon name="help" />
          </button>
        </template>
      </EuiRibbon>`,
  }),
} satisfies Meta<typeof EuiRibbon>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = {
  globals: { theme: "dark" },
  play: async ({ canvasElement }) => {
    // The a11y check runs against the dark tokens.
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    const panel = canvasElement.querySelector(".eui-ribbon")!;
    await expect(getComputedStyle(panel).backgroundColor).toBe("rgb(51, 51, 60)");
  },
};
export const Busy: Story = { args: { busy: true } };
export const ContextualTab: Story = { args: { modelValue: "selection" } };

export const Narrow: Story = {
  decorators: [() => ({ template: '<div style="width:420px"><story /></div>' })],
  play: async ({ canvasElement }) => {
    // Commands collapse to icon-only buttons, which keep their accessible names.
    await waitFor(() => expect(canvasElement.querySelectorAll("[data-mini]").length).toBeGreaterThan(0));
    await expect(within(canvasElement).getByRole("button", { name: "Paste" })).toBeInTheDocument();
  },
};

export const Wide: Story = {
  decorators: [() => ({ template: '<div style="width:1400px"><story /></div>' })],
  play: async ({ canvasElement }) => {
    await waitFor(() => expect(canvasElement.querySelectorAll("[data-mini]").length).toBe(0));
  },
};

export const Compact: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const ribbon = canvasElement.querySelector(".eui-ribbon")!;
    await userEvent.click(canvas.getByRole("button", { name: "Compact ribbon" }));
    await expect(ribbon).toHaveClass("eui-ribbon--compact");
    // Icon-only commands keep their accessible names.
    await expect(canvas.getByRole("button", { name: "Paste" })).toBeVisible();
    await userEvent.click(canvas.getByRole("button", { name: "Expand ribbon" }));
    await expect(ribbon).not.toHaveClass("eui-ribbon--compact");
  },
};

export const SmallCommands: Story = {
  args: { modelValue: "home" },
  play: async ({ canvasElement }) => {
    // Cut, Copy and Paste stack in one column, captions beside the icons.
    const [cut, copy, paste] = ["cut", "copy", "paste"].map((id) =>
      canvasElement.querySelector<HTMLElement>(`[data-command="${id}"]`)!.getBoundingClientRect(),
    );
    await waitFor(() => expect(Math.round(cut!.left)).toBe(Math.round(paste!.left)));
    await expect(copy!.top).toBeGreaterThan(cut!.top);
    await expect(paste!.top).toBeGreaterThan(copy!.top);
  },
};

export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.tab();
    await expect(canvas.getByRole("tab", { name: "Home" })).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}");
    await expect(canvas.getByRole("tab", { name: "Insert" })).toHaveAttribute("aria-selected", "true");
    await userEvent.keyboard("{End}");
    await expect(canvas.getByRole("tab", { name: "Transformer" })).toHaveFocus();
    await userEvent.keyboard("{Home}");
    // The tab strip's end slot (Help) and the compact switch come before the command toolbar.
    await userEvent.tab();
    await userEvent.tab();
    await userEvent.tab();
    await expect(canvas.getByRole("button", { name: "New sheet" })).toHaveFocus();
    await userEvent.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}");
    await expect(canvas.getByRole("button", { name: "Undo" })).toHaveFocus();
    // Redo is disabled and skipped.
    await userEvent.keyboard("{ArrowRight}");
    await expect(canvas.getByRole("button", { name: "Cut" })).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    await expect(args.onCommand).toHaveBeenCalledWith("cut");
  },
};

export const ChoiceAndStatus: Story = {
  args: {
    modelValue: "assistant",
    onSelect: fn(),
    tabs: [
      {
        id: "assistant",
        label: "Assistant",
        groups: [
          {
            id: "server",
            label: "MCP server",
            commands: [
              {
                id: "state",
                label: "Running",
                icon: "link",
                status: "success",
                details: ["Read only", "3 requests"],
                tooltip: "MCP server running: read only, 3 requests",
              },
              { id: "toggle", label: "Stop server", icon: "stop", pressed: true },
            ],
          },
          {
            id: "skills",
            label: "Skills",
            commands: [
              {
                id: "skill-set",
                label: "Skill set",
                icon: "book",
                tooltip: "Skills offered to assistants",
                options: [
                  { value: "generic", label: "Generic" },
                  { value: "india", label: "India (IS/CEA)" },
                ],
                value: "generic",
              },
              { id: "reload", label: "Reload skills", icon: "refresh", small: true },
              { id: "folder", label: "Skills folder", icon: "folder", small: true },
            ],
          },
        ],
      },
    ],
  },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("status")).toHaveTextContent("Running");
    await userEvent.click(canvas.getByRole("button", { name: "Skill set: Generic" }));
    const menu = within(document.body).getByRole("menu", { name: "Skill set" });
    await userEvent.keyboard("{ArrowDown}{Enter}");
    await expect(args.onSelect).toHaveBeenCalledWith("skill-set", "india");
    await expect(menu).not.toBeInTheDocument();
  },
};
export const ChoiceAndStatusDark: Story = { ...ChoiceAndStatus, globals: { theme: "dark" } };

/** Two kinds of choice: what is open now, and a list of things to add. */
export const SwitchAndAdd: Story = {
  args: {
    modelValue: "design",
    onSelect: fn(),
    tabs: [
      {
        id: "design",
        label: "Design",
        groups: [
          {
            id: "sheet",
            label: "Sheet",
            commands: [
              {
                id: "sheet",
                label: "Sheet",
                icon: "folder",
                choice: "switch",
                options: [
                  { value: "main", label: "Main board", icon: "busbar", detail: "Calculated" },
                  { value: "pumps", label: "Pump house", icon: "load", detail: "Not calculated" },
                ],
                value: "main",
              },
              {
                id: "add",
                label: "Add source",
                icon: "plus",
                choice: "add",
                options: [
                  { value: "grid", label: "Grid supply", icon: "generator" },
                  { value: "transformer", label: "Transformer", icon: "transformer" },
                ],
              },
              { id: "save", label: "Save", icon: "save" },
            ],
          },
        ],
      },
    ],
  },
  play: async ({ canvasElement, args }) => {
    await userEvent.click(within(canvasElement).getByRole("button", { name: "Sheet: Main board" }));
    const menu = within(document.body).getByRole("menu", { name: "Sheet" });
    await expect(menu).toHaveTextContent("Not calculated");
    await userEvent.keyboard("{ArrowDown}{Enter}");
    await expect(args.onSelect).toHaveBeenCalledWith("sheet", "pumps");
  },
};
export const SwitchAndAddDark: Story = { ...SwitchAndAdd, globals: { theme: "dark" } };

export const PrimaryCommand: Story = {
  args: {
    modelValue: "report",
    tabs: [
      {
        id: "report",
        label: "Report",
        groups: [
          {
            id: "report",
            label: "Report",
            commands: [
              { id: "export", label: "Export report", icon: "export", primary: true, keepLabel: true },
              { id: "refresh", label: "Refresh", icon: "refresh" },
            ],
          },
        ],
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const fill = (name: string) => getComputedStyle(canvas.getByRole("button", { name })).backgroundColor;
    await expect(fill("Export report")).not.toBe(fill("Refresh"));
  },
};
export const PrimaryCommandDark: Story = { ...PrimaryCommand, globals: { theme: "dark" } };
