// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { computed, ref } from "vue";
import { expect, userEvent, within } from "storybook/test";
import EuiSettingsLayout from "../src/dialogs/EuiSettingsLayout.vue";
import EuiPropertyInspector from "../src/inspectors/EuiPropertyInspector.vue";
import type { EuiFieldSchema, EuiFieldValue } from "../src/inspectors/types";

const pageFields: Record<string, EuiFieldSchema[]> = {
  Simulation: [
    { code: "run_diagnostics", caption: "Run diagnostics", type: "bool" },
    { code: "lv_tol_percent", caption: "Grid voltage tolerance", type: "float", unit: "%" },
    { code: "grid_frequency", caption: "Grid frequency", type: "float", unit: "Hz" },
  ],
  "Rules Check": [
    { code: "line_max_loss", caption: "Maximum line loss", type: "float", unit: "%" },
    { code: "max_voltage_drop", caption: "Maximum voltage drop at loads", type: "float", unit: "%" },
  ],
};
const defaults: Record<string, Record<string, EuiFieldValue>> = {
  Simulation: { run_diagnostics: true, lv_tol_percent: 6, grid_frequency: 50 },
  "Rules Check": { line_max_loss: 3, max_voltage_drop: 5 },
};

const meta = {
  title: "Dialogs/EuiSettingsLayout",
  component: EuiSettingsLayout,
  args: { pages: [], page: "Simulation" },
  render: () => ({
    components: { EuiSettingsLayout, EuiPropertyInspector },
    setup() {
      const page = ref("Simulation");
      const query = ref("");
      const changedOnly = ref(false);
      const values = ref<Record<string, Record<string, EuiFieldValue>>>({
        Simulation: { run_diagnostics: true, lv_tol_percent: 10, grid_frequency: 50 },
        "Rules Check": { line_max_loss: 3, max_voltage_drop: 5 },
      });
      const changed = (name: string) =>
        pageFields[name]!.filter((f) => values.value[name]![f.code] !== defaults[name]![f.code]);
      const pages = computed(() =>
        Object.keys(pageFields).map((name) => ({
          id: name,
          label: name,
          icon: name === "Simulation" ? ("calculate" as const) : ("success" as const),
          changed: changed(name).length,
        })),
      );
      const shown = computed(() =>
        Object.keys(pageFields)
          .filter((name) => query.value || changedOnly.value || name === page.value)
          .map((name) => ({
            name,
            fields: pageFields[name]!.filter(
              (f) =>
                f.caption.toLowerCase().includes(query.value.trim().toLowerCase()) &&
                (!changedOnly.value || changed(name).includes(f)),
            ),
          }))
          .filter((group) => group.fields.length),
      );
      const total = computed(() => pages.value.reduce((sum, p) => sum + (p.changed ?? 0), 0));
      function change(name: string, code: string, value: EuiFieldValue) {
        values.value = { ...values.value, [name]: { ...values.value[name]!, [code]: value } };
      }
      return { page, query, changedOnly, pages, shown, total, values, defaults, change };
    },
    template: `
      <div style="height:360px;border:1px solid var(--eui-border)">
        <EuiSettingsLayout v-model:page="page" v-model:query="query" v-model:changed-only="changedOnly"
          :pages="pages" :changed-count="total" :empty="!shown.length" label="Project settings">
          <section v-for="group in shown" :key="group.name">
            <h3 v-if="query || changedOnly" class="eui-section-title" style="margin:8px 16px 0">{{ group.name }}</h3>
            <EuiPropertyInspector :fields="group.fields" :values="values[group.name]" :defaults="defaults[group.name]"
              :label="group.name" @change="change(group.name, $event.code, $event.number ?? $event.value)" />
          </section>
        </EuiSettingsLayout>
      </div>`,
  }),
} satisfies Meta<typeof EuiSettingsLayout>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const Narrow: Story = { decorators: [() => ({ template: '<div style="max-width:420px"><story /></div>' })] };
export const Keyboard: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const simulation = canvas.getByRole("button", { name: /Simulation/ });
    await expect(simulation).toHaveAttribute("aria-current", "page");
    simulation.focus();
    await userEvent.keyboard("{ArrowDown}");
    await expect(canvas.getByRole("button", { name: /Rules Check/ })).toHaveAttribute("aria-current", "page");
    await userEvent.type(canvas.getByRole("searchbox", { name: "Search settings" }), "frequency");
    await expect(canvas.getByLabelText(/Grid frequency/)).toBeInTheDocument();
    await expect(canvas.queryByLabelText(/Maximum line loss/)).toBeNull();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(canvas.getByRole("button", { name: "Changed (1)" }));
    await expect(canvas.getByText(/Grid voltage tolerance/)).toBeInTheDocument();
    await userEvent.click(canvas.getByRole("button", { name: /Reset to default – Grid voltage tolerance/ }));
    await expect(canvas.getByRole("status")).toHaveTextContent("No changed settings");
  },
};
