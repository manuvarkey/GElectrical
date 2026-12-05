// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { ref } from "vue";
import { expect, fn, userEvent, within } from "storybook/test";
import EuiChoiceCards from "../src/controls/EuiChoiceCards.vue";

const papers = [
  { value: "A4", label: "A4", description: "210 × 297 mm" },
  { value: "A3", label: "A3", description: "297 × 420 mm" },
  { value: "Letter", label: "Letter", description: "8.5 × 11 in" },
];

const meta = {
  title: "Controls/EuiChoiceCards",
  component: EuiChoiceCards,
  args: { modelValue: "A4", options: papers, label: "Paper size", "onUpdate:modelValue": fn() },
  render: (args) => ({
    components: { EuiChoiceCards },
    setup() {
      const value = ref(args.modelValue);
      return { args, value };
    },
    template: `
      <div style="max-width:420px">
        <EuiChoiceCards v-bind="args" v-model="value" @update:model-value="args['onUpdate:modelValue']">
          <template #visual="{ option }">
            <svg viewBox="0 0 60 40" width="100%" height="100%" style="display:block">
              <rect :x="option.value === 'A3' ? 18 : 22" y="4" :width="option.value === 'A3' ? 24 : 16"
                :height="option.value === 'Letter' ? 30 : 32" rx="1"
                fill="var(--eui-raised)" stroke="var(--eui-border)" />
            </svg>
          </template>
        </EuiChoiceCards>
      </div>`,
  }),
} satisfies Meta<typeof EuiChoiceCards>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const Disabled: Story = { args: { disabled: true } };
export const Compact: Story = {
  args: {
    compact: true,
    label: "Orientation",
    modelValue: "portrait",
    options: [
      { value: "portrait", label: "Portrait" },
      { value: "landscape", label: "Landscape" },
    ],
  },
};
export const TwoColumns: Story = {
  args: {
    columns: 2,
    options: [...papers, { value: "Legal", label: "Legal (not available)", disabled: true }],
  },
};
export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const a4 = canvas.getByRole("radio", { name: "A4" });
    await userEvent.click(a4);
    await expect(a4).toHaveAttribute("aria-checked", "true");
    await userEvent.keyboard("{ArrowRight}");
    await expect(canvas.getByRole("radio", { name: "A3" })).toHaveFocus();
    await expect(args["onUpdate:modelValue"]).toHaveBeenCalledWith("A3");
    await userEvent.keyboard("{End}");
    await expect(args["onUpdate:modelValue"]).toHaveBeenLastCalledWith("Letter");
  },
};
