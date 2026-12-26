// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { computed, ref } from "vue";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import EuiStackedLogPlot from "../src/charts/EuiStackedLogPlot.vue";
import { stacked } from "./fixtures/stacked";

const GROUPS: Record<string, string[]> = { s1: ["upper", "lower"], p1: ["lower", "cable"] };

const sized = (style: string) => (args: object) => ({
  components: { EuiStackedLogPlot },
  setup() {
    const selected = ref((args as { selected?: string | null }).selected ?? null);
    // The host decides what a selected row highlights
    const highlight = computed(() => (selected.value ? (GROUPS[selected.value] ?? null) : null));
    return { args, selected, highlight };
  },
  template: `<div style="${style};max-width:100%"><EuiStackedLogPlot v-bind="args" v-model:selected="selected" :highlight="highlight" /></div>`,
});

const meta = {
  title: "Charts/EuiStackedLogPlot",
  component: EuiStackedLogPlot,
  args: { data: stacked, selected: null, "onUpdate:selected": fn(), onExport: fn() },
  render: sized("height:760px;width:860px"),
} satisfies Meta<typeof EuiStackedLogPlot>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
/** A selected row: its elements stay, the others are dimmed. */
export const Selected: Story = { args: { selected: "s1" } };
export const SelectedDark: Story = { ...Selected, globals: { theme: "dark" } };
export const OnePanel: Story = { args: { data: { ...stacked, panels: stacked.panels.slice(0, 1) } } };
export const WithoutRows: Story = { args: { data: { ...stacked, rows: [] } } };
/** Too low for its rows: the plot scrolls. */
export const Low: Story = { render: sized("height:380px;width:860px") };
export const Narrow: Story = { args: { legend: false }, render: sized("height:760px;width:360px") };
export const Wide: Story = { render: sized("height:760px;width:1400px") };
export const SvgRenderer: Story = { args: { renderer: "svg" } };

/** A group switched off in the legend: its entry stays, its curves and read-out go. */
export const Hidden: Story = { args: { hidden: ["lower"] } };

const LONG_DETAIL = "Not selective (Maker selectivity table, document F01591EN/02, 400 V table used at 415 V)";
const longText = {
  ...stacked,
  rows: stacked.rows.map((row) => ({
    ...row,
    intervals: row.intervals.map((part) => ({ ...part, detail: LONG_DETAIL })),
  })),
};
/** Long text in the read-out of a row wraps inside its box, and the name before it stays. */
export const LongReadout: Story = {
  args: { data: longText },
  play: async ({ canvasElement }) => {
    const plot = await waitFor(() => {
      const found = canvasElement.querySelector("canvas");
      expect(found).not.toBeNull();
      return found!;
    });
    const area = plot.getBoundingClientRect();
    // The last row, on the left part of its bar
    const at = { clientX: area.left + area.width * 0.4, clientY: area.bottom - 16 };
    await waitFor(() => {
      plot.dispatchEvent(new MouseEvent("mousemove", { bubbles: true, ...at }));
      expect(canvasElement.querySelector(".eui-chart-readout")).not.toBeNull();
    });
    const box = canvasElement.querySelector(".eui-chart-readout")!;
    await expect(box.scrollWidth).toBeLessThanOrEqual(box.clientWidth);
    const right = box.getBoundingClientRect().right;
    for (const line of box.querySelectorAll(".eui-chart-readout__line")) {
      const name = line.querySelector(".eui-chart-readout__name")!;
      await expect(name.scrollWidth).toBeLessThanOrEqual(name.clientWidth);
      await expect(line.querySelector("strong")!.getBoundingClientRect().right).toBeLessThanOrEqual(right);
    }
  },
};
export const LongReadoutDark: Story = { ...LongReadout, globals: { theme: "dark" } };

export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const plot = canvas.getByRole("group", { name: "Feeder study" });
    plot.focus();
    await userEvent.keyboard("]");
    await waitFor(() => expect(canvasElement.textContent).toContain("Q1 → Q2: Result Partial selectivity"));
    await userEvent.keyboard("]");
    await waitFor(() => expect(canvasElement.textContent).toContain("Q2 → W2: Result Protected"));
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(canvasElement.textContent).not.toContain("Result Protected"));
    await userEvent.keyboard("+-0{ArrowLeft}{ArrowRight}");
    await userEvent.click(canvas.getByRole("button", { name: "Export SVG" }));
    await expect(args.onExport).toHaveBeenCalledWith(expect.stringMatching(/^<svg/));
  },
};
