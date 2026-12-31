// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { expect, within } from "storybook/test";
import EuiDrawing from "../src/drawing/EuiDrawing.vue";
import { section } from "./fixtures/drawing";

const sized = (width: number) => (args: object) => ({
  components: { EuiDrawing },
  setup: () => ({ args }),
  template: `<div style="width:${width}px"><EuiDrawing v-bind="args" /></div>`,
});

const meta = {
  title: "Drawing/EuiDrawing",
  component: EuiDrawing,
  args: { drawing: section },
  render: sized(320),
} satisfies Meta<typeof EuiDrawing>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("img", { name: /1 of 3 probes/ })).toBeVisible();
  },
};
export const Dark: Story = { globals: { theme: "dark" } };
export const Narrow: Story = { render: sized(200) };
/** Not larger than 1.5 times its own size. */
export const Wide: Story = { render: sized(640) };
