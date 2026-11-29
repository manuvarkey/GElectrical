// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { computed, ref } from "vue";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import EuiCurveEditor from "../src/charts/EuiCurveEditor.vue";
import type { EuiPoint } from "../src/charts/types";
import { profiles } from "./fixtures/charts";

const office = profiles.find((p) => p.label.startsWith("Large Office - Building - Equipment"))!;
const base = {
  points: office.points,
  label: office.label,
  x: office.x,
  y: office.y,
  xStep: office.xStep,
  yStep: office.yStep,
  minPoints: 2,
};

const meta = {
  title: "Charts/EuiCurveEditor",
  component: EuiCurveEditor,
  args: { ...base, onChange: fn(), onPreview: fn() },
  render: (args) => ({
    components: { EuiCurveEditor },
    setup() {
      // The host owns the points: it accepts each committed change (a real host
      // validates through its backend first).
      const points = ref<EuiPoint[]>(args.points);
      const change = (next: EuiPoint[]) => {
        points.value = next;
        args.onChange?.(next);
      };
      return { args, points, change };
    },
    template:
      '<div style="height:320px;width:720px;max-width:100%"><EuiCurveEditor v-bind="args" :points="points" @change="change" /></div>',
  }),
} satisfies Meta<typeof EuiCurveEditor>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const ReadOnly: Story = { args: { readonly: true } };
export const Disabled: Story = { args: { disabled: true } };
export const ValidationError: Story = { args: { error: "Diversity factor must not exceed 1.2 (hour 9)" } };
export const ValidationErrorDark: Story = { ...ValidationError, globals: { theme: "dark" } };
/** Other library profiles drawn behind the edited one. */
export const WithReferences: Story = {
  args: {
    references: profiles
      .filter((p) => p.source.endsWith(".csv"))
      .slice(1, 4)
      .map((p) => ({ id: p.id, label: p.label, points: p.points })),
  },
};
export const FreeCurve: Story = {
  args: {
    mode: "free",
    points: [
      [2, 0.2],
      [8, 1.1],
      [15, 0.6],
    ],
    label: "Free points",
  },
};
export const Narrow: Story = {
  render: (args) => ({
    components: { EuiCurveEditor },
    setup: () => ({ args }),
    template: '<div style="height:260px;width:300px"><EuiCurveEditor v-bind="args" /></div>',
  }),
};

/** Linked number list: the chart and the inputs edit the same points. */
export const LinkedTable: Story = {
  render: (args) => ({
    components: { EuiCurveEditor },
    setup() {
      const points = ref<EuiPoint[]>(args.points);
      const rows = computed(() => points.value.map(([x, y], index) => ({ index, x, y })));
      const setY = (index: number, text: string) => {
        const value = Number(text);
        if (!Number.isFinite(value)) return;
        points.value = points.value.map((p, i) => (i === index ? [p[0], value] : p));
      };
      return { args, points, rows, setY };
    },
    template: `
      <div style="display:flex;gap:12px;height:340px;width:900px;max-width:100%">
        <div style="flex:1"><EuiCurveEditor v-bind="args" :points="points" @change="points = $event" /></div>
        <table style="font-size:12px;overflow:auto;display:block;height:100%">
          <thead><tr><th scope="col">Hour</th><th scope="col">Factor</th></tr></thead>
          <tbody>
            <tr v-for="row in rows" :key="row.index">
              <td>{{ row.x }}</td>
              <td><input :aria-label="'Factor at hour ' + row.x" :value="row.y" size="5" @change="setY(row.index, $event.target.value)" /></td>
            </tr>
          </tbody>
        </table>
      </div>`,
  }),
};

export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const plot = canvas.getByRole("group", { name: office.label });
    plot.focus();
    await userEvent.keyboard("{Home}{ArrowRight}");
    await waitFor(() => expect(canvasElement.textContent).toContain("Point 2 of 24: 1 h, 0.4"));
    await userEvent.keyboard("{ArrowUp}");
    await expect(args.onChange).toHaveBeenLastCalledWith(expect.arrayContaining([[1, 0.45]]));
    await userEvent.keyboard("{Shift>}{ArrowUp}{/Shift}");
    await expect(args.onChange).toHaveBeenLastCalledWith(expect.arrayContaining([[1, 0.95]]));
    await userEvent.keyboard("{Delete}");
    await waitFor(() => expect(canvasElement.textContent).toContain("of 23"));
    await userEvent.keyboard("{Insert}");
    await waitFor(() => expect(canvasElement.textContent).toContain("Point 2 of 24: 1 h"));
  },
};
