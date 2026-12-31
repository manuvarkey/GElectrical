// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import { nextTick } from "vue";
import EuiPropertyInspector from "../src/inspectors/EuiPropertyInspector.vue";
import { parseBlock, readBlock } from "../src/inspectors/tableRows";
import type { EuiTableRow } from "../src/inspectors/types";
import { checkRows, tableColumns, tableField, tableRows } from "../stories/fixtures/table";
import { mountEui } from "./helpers";

function setup(rows = tableRows, props: Record<string, unknown> = {}) {
  const wrapper = mountEui(EuiPropertyInspector, { props: { fields: [tableField(rows)], values: {}, ...props } });
  const cell = (path: string) => wrapper.get<HTMLInputElement>(`[data-cell="${path}"]`);
  const sent = () => (wrapper.emitted("rows") ?? []).map(([, list]) => list as EuiTableRow[]);
  return {
    wrapper,
    cell,
    sent,
    type: async (path: string, text: string, key = "Enter") => {
      cell(path).element.focus();
      await cell(path).setValue(text);
      await cell(path).trigger("keydown", { key });
      await nextTick();
    },
    paste: (path: string, text: string) => cell(path).trigger("paste", { clipboardData: { getData: () => text } }),
    /** The host answers the last edit. */
    answer: async (list = sent().at(-1)!) => {
      const result = checkRows(list);
      if ("errors" in result) await wrapper.setProps({ errors: result.errors });
      else await wrapper.setProps({ fields: [tableField(result.rows)], errors: {} });
    },
  };
}

const focused = () => (document.activeElement as HTMLElement).dataset.cell;

describe("table field", () => {
  it("names the cells and shows calculated values as text", () => {
    const { wrapper, cell } = setup();
    expect(cell("0.length").attributes("aria-label")).toBe("Length (m), row 1");
    expect(cell("0.length").element.value).toBe("1");
    expect(wrapper.find('[data-cell="0.share"]').exists()).toBe(false);
    expect(wrapper.findAll("tbody tr")[1]!.text()).toContain("2.45");
    expect(wrapper.findAll(".eui-table-field__row--off")).toHaveLength(1);
  });

  it("sends all rows once for one edit, and nothing without a change", async () => {
    const { type, sent } = setup();
    await type("1.mass", "4.90");
    expect(sent()).toHaveLength(0);
    await type("1.mass", "5");
    expect(sent()).toHaveLength(1);
    expect(sent()[0]![1]).toEqual({ use: true, length: 2, mass: 5 });
    expect(focused()).toBe("2.mass");
  });

  it("keeps refused text with its error at the cell until Escape", async () => {
    const { wrapper, type, cell, answer } = setup();
    await type("0.length", "1,5");
    await answer();
    expect(cell("0.length").element.value).toBe("1,5");
    expect(cell("0.length").attributes("aria-invalid")).toBe("true");
    expect(wrapper.get('[role="alert"]').text()).toBe("Length: expected a number");
    // Other data of the host changes: the text stays
    await wrapper.setProps({ fields: [tableField()] });
    expect(cell("0.length").element.value).toBe("1,5");
    await cell("0.length").trigger("keydown", { key: "Escape" });
    expect(cell("0.length").element.value).toBe("1");
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
  });

  it("does not send the value again that the host has", async () => {
    const { type, answer, sent, cell } = setup();
    await type("0.length", "-1");
    await answer();
    await type("0.length", "1");
    expect(sent()).toHaveLength(1);
    expect(cell("0.length").attributes("aria-invalid")).toBeUndefined();
  });

  it("does not lose an edit made before the host has answered the one before", async () => {
    const { type, sent, answer, cell } = setup();
    await type("0.mass", "3");
    await type("1.mass", "6");
    await answer(sent()[0]);
    expect(cell("1.mass").element.value).toBe("6");
    await type("3.mass", "20");
    expect(sent()[2]!.map((row) => row.mass)).toEqual([3, 6, 14, 20]);
    await answer(sent()[1]);
    await answer(sent()[2]);
    expect(cell("3.mass").element.value).toBe("20");
  });

  it("adds a row with Enter and sends it when it is complete", async () => {
    const { type, sent, cell, wrapper } = setup();
    await type("3.mass", "19.4");
    await nextTick();
    expect(focused()).toBe("4.length");
    expect(cell("4.use").element.checked).toBe(true);
    await type("4.length", "16");
    expect(sent()).toHaveLength(0);
    expect(focused()).toBe("4.mass");
    await type("4.mass", "40");
    expect(sent()).toHaveLength(1);
    expect(sent()[0]).toHaveLength(5);
    expect(wrapper.findAll("tbody tr")).toHaveLength(6);
  });

  it("always has an empty last row, which is no row of the host", async () => {
    const { wrapper, cell, type, sent, answer } = setup([]);
    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    expect(wrapper.find("[data-remove]").exists()).toBe(false);
    expect(wrapper.get('[data-all="use"]').attributes("disabled")).toBeDefined();
    await type("0.length", "1", "Tab");
    await cell("0.length").trigger("blur");
    // The row being filled in is the last one until it is complete
    expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    await type("0.mass", "2");
    await answer();
    expect(sent()).toHaveLength(1);
    expect(wrapper.findAll("tbody tr")).toHaveLength(2);
    expect(focused()).toBe("1.length");
    // Without anything in it, it is not kept or sent
    await cell("1.use").setValue(true);
    await type("1.length", "");
    expect(sent()).toHaveLength(1);
    // The heading box is for the rows with values only
    const all = wrapper.get<HTMLInputElement>('[data-all="use"]');
    expect([all.element.indeterminate, all.element.checked]).toEqual([false, true]);
    await wrapper.get('[data-remove="0"]').trigger("click");
    expect(sent()[1]).toEqual([]);
    await nextTick();
    expect(focused()).toBe("0.length");
  });

  it("goes to the empty row with Add row, and locks a row that is off", async () => {
    const { wrapper, cell, sent, paste } = setup([
      { use: true, length: 1, mass: 2, share: 2 },
      { use: false, length: 2, mass: 4, share: 2 },
    ]);
    await wrapper.get('[data-action="add-row"]').trigger("click");
    await nextTick();
    expect(focused()).toBe("2.length");
    expect(sent()).toHaveLength(0);
    expect(cell("0.mass").attributes("readonly")).toBeUndefined();
    expect(cell("1.mass").attributes("readonly")).toBeDefined();
    await paste("1.length", "7\t8");
    expect(sent()).toHaveLength(0);
    await cell("1.use").setValue(true);
    expect(cell("1.mass").attributes("readonly")).toBeUndefined();
  });

  it("has no empty row when it is full", () => {
    const rows = Array.from({ length: 100 }, (_item, index) => ({ use: true, length: index + 1, mass: 1, share: 1 }));
    const { wrapper } = setup(rows);
    expect(wrapper.findAll("tbody tr")).toHaveLength(100);
    expect(wrapper.get('[data-action="add-row"]').attributes("disabled")).toBeDefined();
  });

  it("removes a row and keeps the focus in the table", async () => {
    const { wrapper, sent } = setup();
    await wrapper.get('[data-remove="1"]').trigger("click");
    await nextTick();
    expect(sent()[0]!.map((row) => row.length)).toEqual([1, 4, 8]);
    expect((document.activeElement as HTMLElement).dataset.remove).toBe("1");
  });

  it("switches all rows with the box in the heading, which shows a mixed state", async () => {
    const { wrapper, sent, answer } = setup();
    const all = wrapper.get<HTMLInputElement>('[data-all="use"]');
    expect(all.element.indeterminate).toBe(true);
    await all.setValue(true);
    expect(sent()).toHaveLength(1);
    expect(sent()[0]!.every((row) => row.use === true)).toBe(true);
    await answer();
    expect([all.element.indeterminate, all.element.checked]).toEqual([false, true]);
    await all.setValue(false);
    expect(sent()[1]!.some((row) => row.use)).toBe(false);
  });

  it("pastes rows and columns as one edit, over rows and after the last", async () => {
    const { paste, sent } = setup();
    await paste("3.length", "9\t20\r\n10\t21\r\n\r\n");
    expect(sent()).toHaveLength(1);
    expect(sent()[0]!.slice(3)).toEqual([
      { use: true, length: 9, mass: 20 },
      { use: true, length: 10, mass: 21 },
    ]);
  });

  it("waits for the second column when columns are pasted one by one", async () => {
    const { paste, sent } = setup([]);
    await paste("0.length", "1\n2\n3");
    expect(sent()).toHaveLength(0);
    await paste("0.mass", "4\n5\n6");
    expect(sent()).toHaveLength(1);
    expect(sent()[0]!.map((row) => row.mass)).toEqual([4, 5, 6]);
  });

  it("pastes nothing that does not fit, and says why", async () => {
    const { paste, sent, wrapper } = setup();
    await paste("0.mass", "1\t2");
    expect(wrapper.text()).toContain("have 2 columns, but only 1 can be filled");
    await paste("0.length", "1,234.5\t2");
    expect(wrapper.text()).toContain("not clear whether the commas");
    await paste("0.length", Array(101).fill("1\t2").join("\n"));
    expect(wrapper.text()).toContain("at most 100 rows");
    expect(sent()).toHaveLength(0);
  });

  it("is read-only as a whole", () => {
    const { wrapper, cell } = setup(tableRows, { readonly: true });
    expect(cell("0.length").attributes("readonly")).toBeDefined();
    expect(cell("0.use").attributes("disabled")).toBeDefined();
    expect(wrapper.findAll("tbody tr")).toHaveLength(tableRows.length);
    expect(wrapper.find("[data-remove]").exists()).toBe(false);
  });
});

describe("pasted text", () => {
  const columns = tableColumns.slice(1, 3);

  it("is a block with several rows or columns only", () => {
    expect(parseBlock("1,5")).toBeNull();
    expect(parseBlock("1.5\r\n")).toBeNull();
    expect(parseBlock("1\t2\r\n\r\n3\t4\n")).toEqual([
      ["1", "2"],
      ["3", "4"],
    ]);
  });

  it("reads commas alone as decimal signs and says so", () => {
    expect(readBlock([["1", "1,234"]], columns)).toEqual({
      rows: [["1", "1.234"]],
      notice: "Commas were read as decimal signs: 1,234 as 1.234.",
    });
    expect(readBlock([["1", "2.5"]], columns)).toEqual({ rows: [["1", "2.5"]] });
  });

  it("does not guess with both signs or thousands", () => {
    for (const block of [[["1.5", "2,5"]], [["1,234,567", "2"]], [["1.234,5", "2"]]])
      expect(readBlock(block, columns)).toHaveProperty("problem");
  });

  it("keeps words for the host to refuse", () => {
    expect(readBlock([["Length, m", "Mass"]], columns)).toEqual({ rows: [["Length, m", "Mass"]] });
  });
});
