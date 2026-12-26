// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { expect, within } from "storybook/test";
import EuiVerdict from "../src/controls/EuiVerdict.vue";

const meta = {
  title: "Controls/EuiVerdict",
  component: EuiVerdict,
  args: { status: "pass" },
  render: (args) => ({
    components: { EuiVerdict },
    setup: () => ({ args }),
    template: `
      <div style="max-width:320px;display:grid;gap:8px">
        <EuiVerdict status="pass">Highest value <strong>42 V</strong>, within the limit of 76 V</EuiVerdict>
        <EuiVerdict status="fail">
          3 items are above the limit of 76 V
          <template #actions><a href="#">Select</a></template>
        </EuiVerdict>
        <EuiVerdict status="warning">The result still depends on the element size.</EuiVerdict>
        <EuiVerdict status="info">No limit for this fault duration.</EuiVerdict>
        <EuiVerdict v-bind="args">The status of this line comes from the controls.</EuiVerdict>
      </div>`,
  }),
} satisfies Meta<typeof EuiVerdict>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText(/3 items are above/).closest("p")).toHaveAttribute("data-status", "fail");
    await expect(canvas.getAllByRole("status")).toHaveLength(2);
  },
};
export const Dark: Story = { globals: { theme: "dark" } };
