// SPDX-License-Identifier: MIT
import type { Meta, StoryObj } from "@storybook/vue3-vite";
import { computed, ref } from "vue";
import { expect, fn, userEvent, within } from "storybook/test";
import EuiPropertyInspector from "../src/inspectors/EuiPropertyInspector.vue";
import type { EuiFieldSchema, EuiTableRow } from "../src/inspectors/types";
import { checkRows, tableColumns, tableField, tableRows } from "./fixtures/table";

/** Field of type "table" in the property inspector. */
const meta = {
  title: "Inspectors/Table field",
  component: EuiPropertyInspector,
  args: { fields: [tableField()], values: {}, onRows: fn() },
  parameters: { a11y: { context: "body" }, width: 460 },
  render: (args, { parameters }) => ({
    components: { EuiPropertyInspector },
    setup() {
      const table = ref(args.fields[0]!.table!);
      const errors = ref<Record<string, string>>({ ...args.errors });
      const fields = computed<EuiFieldSchema[]>(() => [{ ...args.fields[0]!, table: table.value }]);
      function take(_code: string, rows: EuiTableRow[]) {
        const answer = checkRows(rows);
        errors.value = "errors" in answer ? answer.errors : {};
        if ("rows" in answer) table.value = { ...table.value, rows: answer.rows };
      }
      const style = {
        width: `${parameters.width}px`,
        border: "1px solid var(--eui-border)",
        "--eui-table-field-height": parameters.tableHeight as string | undefined,
      };
      return { args, fields, errors, take, style };
    },
    template:
      '<div :style="style"><EuiPropertyInspector v-bind="args" :fields="fields" :errors="errors" @rows="take" /></div>',
  }),
} satisfies Meta<typeof EuiPropertyInspector>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const Dark: Story = { globals: { theme: "dark" } };
export const Empty: Story = { args: { fields: [tableField([])] } };
export const ReadOnly: Story = { args: { readonly: true } };
export const Narrow: Story = { parameters: { width: 260 } };
export const Wide: Story = { parameters: { width: 760 } };

export const WithChoices: Story = {
  args: {
    fields: [
      tableField(
        tableRows.map((row, index) => ({ ...row, kind: index % 2 ? "b" : "a" })),
        [
          ...tableColumns.slice(0, 3),
          {
            code: "kind",
            type: "str",
            caption: "Material",
            selection_list: [
              { value: "a", caption: "Copper" },
              { value: "b", caption: "Steel" },
            ],
            default: "a",
          },
        ],
      ),
    ],
  },
};

const manyRows = Array.from({ length: 100 }, (_item, index) => ({
  use: true,
  length: index + 1,
  mass: 2 * index + 2,
  share: 2,
}));
export const ManyRows: Story = { args: { fields: [tableField(manyRows)] } };

/** With a height of the host the rows scroll: the headings and Add row stay in view. */
export const Scrolling: Story = {
  args: { fields: [tableField(manyRows.slice(0, 30))] },
  parameters: { tableHeight: "260px" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const inside = (element: HTMLElement) => {
      const [box, area] = [element, canvasElement.querySelector(".eui-table-field__scroll")!].map((item) =>
        item.getBoundingClientRect(),
      );
      return box!.top >= area!.top && box!.bottom <= area!.bottom + 1;
    };
    await userEvent.click(canvas.getByRole("button", { name: "Add row" }));
    const last = canvas.getByRole("textbox", { name: "Length (m), row 31" });
    await expect(last).toHaveFocus();
    await expect(inside(last)).toBe(true);
    await expect(inside(canvas.getByRole("columnheader", { name: /Length/ }))).toBe(true);
    // Upwards, the row with the focus is not under the headings
    for (let row = 31; row > 12; row -= 1) await userEvent.keyboard("{ArrowUp}");
    const cell = canvas.getByRole("textbox", { name: "Length (m), row 12" });
    await expect(cell).toHaveFocus();
    const heading = canvas.getByRole("columnheader", { name: /Length/ });
    await expect(cell.getBoundingClientRect().top).toBeGreaterThanOrEqual(heading.getBoundingClientRect().bottom);
  },
};

const typeWrong: Story["play"] = async ({ canvasElement }) => {
  const canvas = within(canvasElement);
  const length = await canvas.findByRole("textbox", { name: "Length (m), row 2" });
  await userEvent.clear(length);
  await userEvent.type(length, "-3{Enter}");
  // Row 3 is off, so it is locked
  await expect(canvas.getByRole("textbox", { name: "Mass (kg), row 3" })).toHaveAttribute("readonly");
  const mass = canvas.getByRole("textbox", { name: "Mass (kg), row 4" });
  await userEvent.clear(mass);
  await userEvent.type(mass, "abc{Enter}");
  await expect(await canvas.findByText("Mass: expected a number")).toBeVisible();
  await expect(length).toHaveValue("-3");
  await expect(length).toHaveAccessibleDescription("Length: must be more than 0");
};
export const Errors: Story = { play: typeWrong };
export const ErrorsDark: Story = { play: typeWrong, globals: { theme: "dark" } };

const pasteRows: Story["play"] = async ({ canvasElement }) => {
  const canvas = within(canvasElement);
  await userEvent.click(await canvas.findByRole("textbox", { name: "Length (m), row 4" }));
  await userEvent.paste("8\t19,5\r\n16\t40,25\r\n");
  await expect(await canvas.findByText("Commas were read as decimal signs: 19,5 as 19.5.")).toBeVisible();
  await expect(canvas.getByRole("textbox", { name: "Mass (kg), row 5" })).toHaveValue("40.25");
};
export const Pasted: Story = { play: pasteRows };

export const Keyboard: Story = {
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await canvas.findByRole("textbox", { name: "Mass (kg), row 4" }));
    await userEvent.keyboard("{Enter}");
    await expect(canvas.getByRole("textbox", { name: "Length (m), row 5" })).toHaveFocus();
    await userEvent.keyboard("16{Tab}");
    await expect(args.onRows).not.toHaveBeenCalled(); // the row is not complete yet
    await userEvent.keyboard("40{Enter}");
    await expect(args.onRows).toHaveBeenCalledTimes(1);
    await expect(canvas.getByRole("textbox", { name: "Length (m), row 6" })).toHaveFocus();
    // A row is removed with the keyboard as well
    canvas.getByRole("button", { name: "Remove row 5" }).focus();
    await userEvent.keyboard("{Enter}");
    await expect(args.onRows).toHaveBeenCalledTimes(2);
    await expect(canvas.queryByRole("textbox", { name: "Length (m), row 6" })).toBeNull();
    await userEvent.click(canvas.getByRole("checkbox", { name: "Use, all rows" }));
    await expect(args.onRows).toHaveBeenCalledTimes(3);
    await expect(canvas.getByRole("checkbox", { name: "Use, row 3" })).toBeChecked();
  },
};
