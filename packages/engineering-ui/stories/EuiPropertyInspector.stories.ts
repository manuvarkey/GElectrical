// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { ref } from "vue";
import { expect, fn, userEvent, within } from "storybook/test";
import EuiPropertyInspector from "../src/inspectors/EuiPropertyInspector.vue";
import type { EuiFieldChange, EuiFieldValue } from "../src/inspectors/types";
import { section } from "./fixtures/drawing";
import { loadFields, loadValues, manyFields, manyValues } from "./fixtures/fields";

const meta = {
  title: "Inspectors/EuiPropertyInspector",
  component: EuiPropertyInspector,
  args: { fields: loadFields, values: loadValues, onChange: fn(), onEdit: fn() },
  parameters: { a11y: { context: "body" } },
  render: (args) => ({
    components: { EuiPropertyInspector },
    setup() {
      // A stand-in host: accepts plain values and echoes them back as the new state.
      const values = ref<Record<string, EuiFieldValue | undefined>>({ ...args.values });
      // args.onChange is bound through v-bind as well.
      function change(event: EuiFieldChange) {
        values.value = { ...values.value, [event.code]: event.number ?? event.value };
      }
      return { args, values, change };
    },
    template:
      '<div style="width:320px;border:1px solid var(--eui-border)"><EuiPropertyInspector v-bind="args" :values="values" @change="change" /></div>',
  }),
} satisfies Meta<typeof EuiPropertyInspector>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const ReadOnly: Story = { args: { readonly: true } };
export const ValidationErrors: Story = {
  args: { errors: { sn_kva: "Rated power must be greater than 0", ref: "Reference L1 is already used" } },
};
export const ValidationErrorsDark: Story = { ...ValidationErrors, globals: { theme: "dark" } };
export const MultipleSelection: Story = { args: { mixed: ["name", "sn_kva", "mode", "type"] } };
const optionFields = [
  { code: "head", type: "heading" as const, caption: "Options" },
  {
    code: "profile",
    type: "graph" as const,
    caption: "Load profile",
    selection_list: [
      { value: "p1", caption: "Office" },
      { value: "p2", caption: "Night shift" },
    ],
  },
  { code: "library", type: "path" as const, caption: "User library", editable: false },
  { code: "font", type: "font" as const, caption: "Drawing font" },
  { code: "rating", type: "float" as const, caption: "Rating", unit: "A", click_to_edit_message: "Click to edit" },
];
export const OptionsPathsAndClickToEdit: Story = {
  args: {
    fields: optionFields,
    values: { profile: "p2", library: "/home/user/library", font: "osifont 7", rating: 63 },
  },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("button", { name: "Open User library" }));
    await expect(args.onEdit).toHaveBeenCalledWith("library");
    await userEvent.click(canvas.getByRole("button", { name: "Click to edit – Rating" }));
    await expect(canvas.getByRole("textbox", { name: "Rating (A)" })).toBeVisible();
  },
};
export const OptionsPathsAndClickToEditDark: Story = { ...OptionsPathsAndClickToEdit, globals: { theme: "dark" } };
const square = (fill: string) =>
  `data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect x="1" y="1" width="8" height="8" fill="${fill}"/></svg>`,
  )}`;
export const FontsAndSelectionImages: Story = {
  args: {
    fields: [
      { code: "drawing_font", type: "font" as const, caption: "Drawing font" },
      { code: "interface_font", type: "font" as const, caption: "Interface font" },
      {
        code: "laying",
        type: "str" as const,
        caption: "Laying method",
        selection_list: ["A1 - In conduit", "C - Clipped direct"],
        selection_images: ["a1.svg", "c.svg"],
      },
    ],
    values: { drawing_font: "osifont 7", interface_font: "", laying: "C - Clipped direct" },
    fontFamilies: ["DejaVu Sans", "Iosevka", "osifont"],
    fontDefaults: { interface_font: "System font" },
    images: { "a1.svg": square("#4a7"), "c.svg": square("#47a") },
  },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const size = canvas.getAllByRole("spinbutton", { name: "Font size (pt)" })[0]!;
    await userEvent.clear(size);
    await userEvent.type(size, "9");
    await userEvent.tab();
    await expect(args.onChange).toHaveBeenCalledWith({ code: "drawing_font", value: "osifont 9" });
  },
};
export const FontsAndSelectionImagesDark: Story = { ...FontsAndSelectionImages, globals: { theme: "dark" } };
export const MessagesAndDrawing: Story = {
  args: {
    fields: [
      {
        code: "source",
        type: "str" as const,
        caption: "Values from",
        selection_list: ["Project", "Own"],
        message: { status: "info" as const, text: "For this tank only." },
      },
      {
        code: "depth",
        type: "float" as const,
        caption: "Depth of the water",
        unit: "m",
        message: { status: "warning" as const, text: "One probe ends less than 0.5 m above the brine." },
      },
      {
        code: "section",
        type: "drawing" as const,
        caption: "Section",
        tooltip: "Depths are to scale.",
        drawing: section,
        message: { status: "info" as const, text: "1 of 3 probes reaches the brine." },
      },
    ],
    values: { source: "Own", depth: 2.5 },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("img", { name: /Section through a tank/ })).toBeVisible();
    await expect(canvas.getByRole("status")).toHaveTextContent("One probe ends");
  },
};
export const MessagesAndDrawingDark: Story = { ...MessagesAndDrawing, globals: { theme: "dark" } };
export const Empty: Story = { args: { fields: [], values: {} } };
export const Narrow: Story = {
  render: (args) => ({
    components: { EuiPropertyInspector },
    setup: () => ({ args }),
    template: '<div style="width:220px"><EuiPropertyInspector v-bind="args" /></div>',
  }),
};
export const Wide: Story = {
  render: (args) => ({
    components: { EuiPropertyInspector },
    setup: () => ({ args }),
    template: '<div style="width:640px"><EuiPropertyInspector v-bind="args" /></div>',
  }),
};
export const LargeSchema: Story = {
  args: { fields: manyFields, values: manyValues, filterable: true },
  render: (args) => ({
    components: { EuiPropertyInspector },
    setup: () => ({ args }),
    template: '<div style="width:320px;height:420px;overflow:auto"><EuiPropertyInspector v-bind="args" /></div>',
  }),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.type(canvas.getByRole("searchbox", { name: "Filter properties" }), "Parameter 57");
    await expect(canvasElement.querySelectorAll("[data-field]")).toHaveLength(1);
  },
};

export const Keyboard: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    const reference = canvas.getByRole("textbox", { name: "Reference" });
    await userEvent.click(reference);
    await userEvent.tab();
    await expect(canvas.getByRole("textbox", { name: "Name" })).toHaveFocus();
    await userEvent.keyboard("{Control>}a{/Control}Office lighting{Enter}");
    await expect(args.onChange).toHaveBeenCalledWith({ code: "name", value: "Office lighting" });

    const power = canvas.getByRole("textbox", { name: "Rated power (kVA)" });
    await userEvent.click(power);
    await userEvent.clear(power);
    await userEvent.type(power, "20{Escape}");
    await expect(power).toHaveValue("12.5");
    await userEvent.clear(power);
    await userEvent.type(power, "20{Enter}");
    await expect(args.onChange).toHaveBeenCalledWith({ code: "sn_kva", value: "20", number: 20 });

    const inductive = canvas.getByRole("checkbox", { name: "Inductive" });
    inductive.focus();
    await userEvent.keyboard(" ");
    await expect(args.onChange).toHaveBeenCalledWith({ code: "mode", value: false });

    await userEvent.click(canvas.getByRole("button", { name: "Edit… Load profile" }));
    await expect(args.onEdit).toHaveBeenCalledWith("load_profile");
  },
};
const logoFields = [
  { code: "name", type: "str" as const, caption: "Organisation" },
  { code: "logo", type: "image" as const, caption: "Logo" },
  { code: "seal", type: "image" as const, caption: "Seal" },
];
export const ImageFields: Story = {
  args: {
    fields: logoFields,
    values: { name: "Electrical wing", logo: square("#2a6fb0"), seal: "" },
    defaults: { name: "Electrical wing", logo: "", seal: "" },
    imageMaxBytes: 384 * 1024,
  },
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("img", { name: "Logo" })).toBeVisible();
    await expect(canvas.getByText("No image")).toBeVisible();
    await userEvent.click(canvas.getByRole("button", { name: "Remove – Logo" }));
    await expect(args.onChange).toHaveBeenCalledWith({ code: "logo", value: "" });
  },
};
export const ImageFieldsDark: Story = { ...ImageFields, globals: { theme: "dark" } };
export const ImageFieldsReadOnly: Story = { args: { ...ImageFields.args, readonly: true } };
