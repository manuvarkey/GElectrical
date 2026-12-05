// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import EuiHeaderBar from "../src/navigation/EuiHeaderBar.vue";
import type { EuiHeaderAction, EuiMenuEntry } from "../src/navigation/types";

const menu: EuiMenuEntry[] = [
  { id: "new", label: "New project", icon: "file", shortcut: "Ctrl+N" },
  { id: "open", label: "Open project…", icon: "folder", shortcut: "Ctrl+O" },
  { id: "save", label: "Save project", icon: "save", shortcut: "Ctrl+S" },
  { id: "export", label: "Export report…", icon: "export", disabled: true },
  "separator",
  { id: "settings", label: "Program settings…", icon: "settings" },
  { id: "about", label: "About Studio", icon: "info" },
];

const actions: EuiHeaderAction[] = [
  { id: "new", label: "New project", icon: "file", shortcut: "Ctrl+N" },
  { id: "open", label: "Open project", icon: "folder", shortcut: "Ctrl+O" },
  { id: "save", label: "Save project", icon: "save", shortcut: "Ctrl+S" },
  "separator",
  { id: "undo", label: "Undo", icon: "undo", shortcut: "Ctrl+Z" },
  { id: "redo", label: "Redo", icon: "redo", shortcut: "Ctrl+Shift+Z", disabled: true },
];

const endActions: EuiHeaderAction[] = [
  { id: "left", label: "Left panel", icon: "panel-left", pressed: true, group: "View" },
  { id: "bottom", label: "Bottom panel", icon: "panel-bottom", pressed: false, group: "View" },
  { id: "right", label: "Right panel", icon: "panel", pressed: true, group: "View" },
  { id: "theme", label: "Dark theme", icon: "moon", pressed: false, group: "View" },
  { id: "help", label: "Keyboard shortcuts", icon: "help" },
];

const meta = {
  title: "Navigation/EuiHeaderBar",
  component: EuiHeaderBar,
  args: {
    name: "Studio",
    markSuffix: "Ω",
    menu,
    actions,
    endActions,
    title: "substation.gepro",
    dirty: true,
    busy: false,
    onCommand: fn(),
  },
  parameters: { layout: "fullscreen" },
} satisfies Meta<typeof EuiHeaderBar>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = {
  globals: { theme: "dark" },
  play: async () => {
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
  },
};
export const Busy: Story = { args: { busy: true, dirty: false } };

export const Commands: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("button", { name: "Save project" }));
    await expect(args.onCommand).toHaveBeenCalledWith("save");
    await expect(canvas.getByRole("button", { name: "Redo" })).toBeDisabled();
    await expect(canvas.getByRole("img", { name: "Unsaved changes" })).toBeInTheDocument();
  },
};

export const ButtonGroup: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const group = canvas.getByRole("group", { name: "View" });
    await expect(within(group).getAllByRole("button")).toHaveLength(4);
    await expect(within(group).getByRole("button", { name: "Left panel" })).toHaveAttribute("aria-pressed", "true");
    await expect(within(group).getByRole("button", { name: "Bottom panel" })).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(within(group).getByRole("button", { name: "Dark theme" }));
    await expect(args.onCommand).toHaveBeenCalledWith("theme");
  },
};

export const MenuKeyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const page = within(document.body);
    const button = canvas.getByRole("button", { name: /Application menu/ });
    button.focus();
    await userEvent.keyboard("{Enter}");
    const menuElement = await page.findByRole("menu", { name: "Application menu" });
    await expect(button).toHaveAttribute("aria-expanded", "true");
    await expect(within(menuElement).getByRole("menuitem", { name: /New project/ })).toHaveFocus();
    // Disabled items are skipped
    await userEvent.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}");
    await expect(within(menuElement).getByRole("menuitem", { name: /Program settings/ })).toHaveFocus();
    await userEvent.keyboard("{End}");
    await expect(within(menuElement).getByRole("menuitem", { name: /About Studio/ })).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    await expect(args.onCommand).toHaveBeenCalledWith("about");
    await expect(page.queryByRole("menu")).not.toBeInTheDocument();
    await expect(button).toHaveFocus();
    // Escape closes and returns focus
    await userEvent.keyboard("{ArrowDown}");
    await page.findByRole("menu");
    await userEvent.keyboard("{Escape}");
    await expect(page.queryByRole("menu")).not.toBeInTheDocument();
    await expect(button).toHaveFocus();
  },
};
