// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { ref } from "vue";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import EuiLogLogPlot from "../src/charts/EuiLogLogPlot.vue";
import { coordination, manyDevices } from "./fixtures/charts";

const sample = coordination["sample-s1/line"]!;

const meta = {
  title: "Charts/EuiLogLogPlot",
  component: EuiLogLogPlot,
  args: { data: sample, selected: null, onSelect: fn(), onExport: fn() },
  render: (args) => ({
    components: { EuiLogLogPlot },
    setup() {
      const selected = ref(args.selected);
      return { args, selected };
    },
    template:
      '<div style="height:520px;width:860px;max-width:100%"><EuiLogLogPlot v-bind="args" v-model:selected="selected" /></div>',
  }),
} satisfies Meta<typeof EuiLogLogPlot>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Sample project, sheet 1: five devices, damage and starting curves, node fault currents. */
export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const Selected: Story = { args: { selected: sample.bands[1]!.id } };
export const SelectedDark: Story = { ...Selected, globals: { theme: "dark" } };
/** Ground protection: no ground devices on this sheet, curves and markers only. */
export const GroundCurrentRange: Story = { args: { data: coordination["sample-s1/ground"]! } };
export const RadialLv: Story = { args: { data: coordination["radial-lv/line"]! } };
export const Advanced: Story = { args: { data: coordination["advanced/line"]! } };
export const SingleDevice: Story = { args: { data: coordination["sample-s2/line"]! } };
/** 25 device bands (stress test). */
export const ManyDevices: Story = { args: { data: manyDevices(sample, 25) } };
export const WithoutHatching: Story = { args: { hatch: false, minorGrid: false } };
export const SvgRenderer: Story = { args: { renderer: "svg" } };
export const Narrow: Story = {
  args: { legend: false },
  render: (args) => ({
    components: { EuiLogLogPlot },
    setup: () => ({ args }),
    template: '<div style="height:360px;width:320px"><EuiLogLogPlot v-bind="args" /></div>',
  }),
};
export const Wide: Story = {
  render: (args) => ({
    components: { EuiLogLogPlot },
    setup: () => ({ args }),
    template: '<div style="height:560px;width:1400px;max-width:100%"><EuiLogLogPlot v-bind="args" /></div>',
  }),
};

export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const plot = canvas.getByRole("group", { name: "Line protection" });
    await userEvent.click(canvas.getByRole("button", { name: "Zoom in" }));
    plot.focus();
    await userEvent.keyboard("]");
    await expect(args.onSelect).toHaveBeenLastCalledWith(sample.bands[0]!.id);
    await waitFor(() => expect(canvasElement.textContent).toContain(`Selected: ${sample.bands[0]!.label}`));
    await userEvent.keyboard("[[");
    await expect(args.onSelect).toHaveBeenLastCalledWith(sample.series.at(-1)!.id);
    await userEvent.keyboard("{Escape}");
    await expect(args.onSelect).toHaveBeenLastCalledWith(null);
    await userEvent.keyboard("+-0{ArrowLeft}{ArrowUp}");
    await userEvent.click(canvas.getByRole("button", { name: "Export SVG" }));
    await expect(args.onExport).toHaveBeenCalledWith(expect.stringMatching(/^<svg/));
  },
};
