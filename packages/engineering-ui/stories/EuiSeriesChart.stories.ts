// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import EuiSeriesChart from "../src/charts/EuiSeriesChart.vue";
import { results, yearSeries } from "./fixtures/charts";

const phases = results.find((r) => r.series.length > 1)!;
const day = { label: "Time", unit: "h", range: [0, 23] as [number, number] };

const meta = {
  title: "Charts/EuiSeriesChart",
  component: EuiSeriesChart,
  args: {
    series: phases.series,
    title: phases.label,
    x: day,
    y: { label: "Power", unit: phases.unit, range: [0, 0.1] as [number, number] },
    onExport: fn(),
  },
  render: (args) => ({
    components: { EuiSeriesChart },
    setup: () => ({ args }),
    template: '<div style="height:360px;width:760px;max-width:100%"><EuiSeriesChart v-bind="args" /></div>',
  }),
} satisfies Meta<typeof EuiSeriesChart>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Time-series result of the sample project (24 h, three phases). */
export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const Step: Story = { args: { step: true } };
/** 10 series × 8,760 hourly points (one year): LTTB sampling, progressive rendering. */
export const LargeDataset: Story = {
  args: {
    series: yearSeries(10),
    title: "Feeder load, one year",
    x: { label: "Time", unit: "h", range: [0, 8759] },
    y: { label: "Load", unit: "kW", range: [0, 200] },
  },
};
export const Narrow: Story = {
  render: (args) => ({
    components: { EuiSeriesChart },
    setup: () => ({ args }),
    template: '<div style="height:300px;width:320px"><EuiSeriesChart v-bind="args" /></div>',
  }),
};

export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const plot = canvas.getByRole("group", { name: phases.label });
    plot.focus();
    await userEvent.keyboard("++{ArrowRight}0");
    await userEvent.click(canvas.getByRole("button", { name: "Export SVG" }));
    await expect(args.onExport).toHaveBeenCalledWith(expect.stringMatching(/^<svg/));
  },
};
