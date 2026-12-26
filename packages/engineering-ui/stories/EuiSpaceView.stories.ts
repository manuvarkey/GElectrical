// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { expect, within } from "storybook/test";
import EuiSpaceView from "../src/drawing/space/EuiSpaceView.vue";
import { projectPoint, type EuiCamera, type EuiPoint3, type EuiSpaceLayer } from "../src/drawing";

/** Draws a closed or open polyline of world points. */
function path(context: CanvasRenderingContext2D, camera: EuiCamera, points: EuiPoint3[], close = false) {
  context.beginPath();
  points.forEach((point, k) => {
    const { x, y } = projectPoint(camera, point);
    if (k) context.lineTo(x, y);
    else context.moveTo(x, y);
  });
  if (close) context.closePath();
}

// A buried ring below the ground and a pyramid above it, in the colours of the theme
const layers: EuiSpaceLayer[] = [
  {
    id: "ring",
    level: "below",
    draw: (context, camera) => {
      context.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--eui-chart-1");
      context.lineWidth = 2.5;
      path(
        context,
        camera,
        Array.from({ length: 41 }, (_, k): EuiPoint3 => [10 + 6 * Math.cos(k / 6.5), 8 + 6 * Math.sin(k / 6.5), -0.8]),
      );
      context.stroke();
    },
  },
  {
    id: "pyramid",
    level: "above",
    draw: (context, camera) => {
      context.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue("--eui-chart-2");
      context.lineWidth = 1.5;
      const top: EuiPoint3 = [10, 8, 4];
      const base: EuiPoint3[] = [
        [7, 5, 0],
        [13, 5, 0],
        [13, 11, 0],
        [7, 11, 0],
      ];
      path(context, camera, base, true);
      context.stroke();
      for (const corner of base) {
        path(context, camera, [corner, top]);
        context.stroke();
      }
    },
  },
];

const meta = {
  title: "Drawing/EuiSpaceView",
  component: EuiSpaceView,
  args: { area: [0, 0, 20, 16], layers, depth: -0.8, height: 4, label: "3D view of a sample" },
  render: (args) => ({
    components: { EuiSpaceView },
    setup: () => ({ args }),
    template: `<div style="display:flex;height:420px;border:1px solid var(--eui-border)"><EuiSpaceView v-bind="args" /></div>`,
  }),
} satisfies Meta<typeof EuiSpaceView>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const view = within(canvasElement).getByRole("img", { name: "3D view of a sample" });
    await expect(view.getAttribute("data-camera")).toMatch(/^-0\.5000,0\.6000,/);
  },
};
export const Dark: Story = { globals: { theme: "dark" } };
export const WithoutGroundFilling: Story = { args: { groundFill: false } };
