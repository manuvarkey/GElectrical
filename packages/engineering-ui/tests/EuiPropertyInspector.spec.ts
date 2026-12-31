// SPDX-License-Identifier: MIT
import { describe, expect, it, vi } from "vitest";
import EuiPropertyInspector from "../src/inspectors/EuiPropertyInspector.vue";
import { section } from "../stories/fixtures/drawing";
import { loadFields, loadValues } from "../stories/fixtures/fields";
import { mountEui } from "./helpers";

function setup(props: Record<string, unknown> = {}) {
  return mountEui(EuiPropertyInspector, { props: { fields: loadFields, values: loadValues, ...props } });
}

describe("EuiPropertyInspector", () => {
  it("renders one control per visible field type and hides disabled fields", () => {
    const wrapper = setup();
    expect(wrapper.findAll("h3").map((heading) => heading.text())).toEqual(["General", "Rating"]);
    expect(wrapper.find('[data-field="hidden"]').exists()).toBe(false);
    expect(wrapper.get<HTMLInputElement>('[data-field="sn_kva"] input').element.value).toBe("12.5");
    expect(wrapper.get<HTMLInputElement>('[data-field="phases"] input').element.value).toBe("3");
    expect(wrapper.get<HTMLInputElement>('[data-field="mode"] input[type="checkbox"]').element.checked).toBe(true);
    expect(wrapper.find('[data-field="notes"] textarea').exists()).toBe(true);
    expect(wrapper.get('[data-field="load_profile"]').text()).toContain("load_prof_1");
    expect(wrapper.get('[data-field="uid"] input').attributes("readonly")).toBeDefined();
  });

  it("hides a heading with no visible field before the next heading", () => {
    const heading = (code: string, caption: string) => ({ code, type: "heading", caption, enabled: true });
    const fields = [
      heading("head_a", "Shown"),
      { code: "a", type: "str", caption: "A", enabled: true },
      heading("head_b", "Empty"),
      { code: "b", type: "str", caption: "B", enabled: false },
      heading("head_c", "Last"),
    ];
    const wrapper = setup({ fields, values: { a: "x", b: "y" } });
    expect(wrapper.findAll("h3").map((item) => item.text())).toEqual(["Shown"]);
  });

  it("shows messages and drawings among the fields", () => {
    const fields = [
      { code: "a", type: "str", caption: "A", message: { status: "warning", text: "Check A" } },
      { code: "b", type: "str", caption: "B" },
      { code: "c", type: "drawing", caption: "C", drawing: section, message: { status: "info", text: "About C" } },
      { code: "d", type: "drawing", caption: "D", drawing: section, enabled: false },
    ];
    const wrapper = setup({ fields, values: { a: "x", b: "y" } });
    expect(wrapper.findAll(".eui-verdict").map((item) => [item.attributes("data-status"), item.text()])).toEqual([
      ["warning", "Check A"],
      ["info", "About C"],
    ]);
    expect(wrapper.findAll("svg[role='img']")).toHaveLength(1);
    // Nothing to type into and nothing to reach with Tab
    expect(wrapper.get('[data-field="c"]').findAll("input, button, [tabindex]")).toHaveLength(0);
  });

  it("labels controls from their captions", () => {
    const wrapper = setup();
    const input = wrapper.get('[data-field="sn_kva"] input');
    const label = wrapper.get(`label[for="${input.attributes("id")}"]`);
    expect(label.text()).toBe("Rated power (kVA)");
    const checkbox = wrapper.get('[data-field="mode"] input[type="checkbox"]');
    expect(wrapper.get(`label[for="${checkbox.attributes("id")}"]`).text()).toBe("Inductive");
  });

  it("emits committed text, numbers, booleans and edit requests", async () => {
    const wrapper = setup();
    const power = wrapper.get('[data-field="sn_kva"] input');
    await power.setValue("15");
    await power.trigger("keydown", { key: "Enter" });
    const name = wrapper.get('[data-field="name"] input');
    await name.setValue("Office");
    await name.trigger("keydown", { key: "Enter" });
    await wrapper.get('[data-field="mode"] input[type="checkbox"]').setValue(false);
    await wrapper.get('[data-field="load_profile"] button').trigger("click");
    expect(wrapper.emitted("change")).toEqual([
      [{ code: "sn_kva", value: "15", number: 15 }],
      [{ code: "name", value: "Office" }],
      [{ code: "mode", value: false }],
    ]);
    expect(wrapper.emitted("edit")).toEqual([["load_profile"]]);
  });

  it("shows host errors, mixed values and read-only state", () => {
    const wrapper = setup({ errors: { sn_kva: "Must be positive" }, mixed: ["name", "mode"], readonly: true });
    expect(wrapper.get('[data-field="sn_kva"]').text()).toContain("Must be positive");
    expect(wrapper.get('[data-field="name"] input').attributes("placeholder")).toBe("Multiple values");
    expect(wrapper.get<HTMLInputElement>('[data-field="mode"] input[type="checkbox"]').element.indeterminate).toBe(
      true,
    );
    expect(wrapper.get('[data-field="name"] input').attributes("readonly")).toBeDefined();
  });

  it("filters fields by caption", async () => {
    const wrapper = setup({ filterable: true });
    await wrapper.get('input[type="search"]').setValue("power");
    expect(wrapper.findAll("[data-field]").map((row) => row.attributes("data-field"))).toEqual(["sn_kva"]);
    await wrapper.get('input[type="search"]').setValue("zzz");
    expect(wrapper.text()).toContain("No matching properties");
  });

  it("maps option objects, opens path fields and hides fields behind a click-to-edit message", async () => {
    const fields = [
      {
        code: "profile",
        type: "graph" as const,
        caption: "Profile",
        selection_list: [
          { value: "p1", caption: "Office" },
          { value: "p2", caption: "Night" },
        ],
      },
      { code: "folder", type: "path" as const, caption: "Library", editable: false },
      { code: "font", type: "font" as const, caption: "Font" },
      { code: "rating", type: "float" as const, caption: "Rating", click_to_edit_message: "Click to edit" },
    ];
    const wrapper = mountEui(EuiPropertyInspector, {
      props: { fields, values: { profile: "p2", folder: "/lib", font: "osifont 7", rating: 4 } },
      slots: { "field-after": '<template #field-after="{ field }"><i class="after">{{ field.code }}</i></template>' },
    });
    expect(wrapper.get('[data-field="profile"]').text()).toContain("Night");
    expect(wrapper.get<HTMLInputElement>('[data-field="font"] input').element.value).toBe("osifont 7");
    await wrapper.get('[data-field="folder"] button').trigger("click");
    expect(wrapper.emitted("edit")).toEqual([["folder"]]);
    expect(wrapper.find('[data-field="rating"] input').exists()).toBe(false);
    await wrapper.get('[data-field="rating"] button').trigger("click");
    expect(wrapper.find('[data-field="rating"] input').exists()).toBe(true);
    expect(wrapper.findAll(".after").map((node) => node.text())).toEqual(["profile", "folder", "font", "rating"]);
  });

  it("offers font families and a size for font fields when the host lists families", async () => {
    const fields = [{ code: "report_font", type: "font" as const, caption: "Report font" }];
    const plain = setup({ fields, values: { report_font: "Iosevka 10" } });
    expect(plain.find('[data-field="report_font"] input[type="number"]').exists()).toBe(false);
    const wrapper = setup({ fields, values: { report_font: "Iosevka 10" }, fontFamilies: ["Iosevka", "osifont"] });
    const size = wrapper.get<HTMLInputElement>('[data-field="report_font"] input[type="number"]');
    expect(size.element.value).toBe("10");
    await size.setValue("12"); // input and change events
    expect(wrapper.emitted("change")?.at(-1)).toEqual([{ code: "report_font", value: "Iosevka 12" }]);
  });

  it("offers a default font choice that stores no family", async () => {
    const fields = [{ code: "interface_font", type: "font" as const, caption: "Interface font" }];
    const wrapper = setup({
      fields,
      values: { interface_font: "" },
      fontFamilies: ["Iosevka"],
      fontDefaults: { interface_font: "System font" },
    });
    expect(wrapper.get<HTMLInputElement>('[data-field="interface_font"] input[role="combobox"]').element.value).toBe(
      "System font",
    );
    const size = wrapper.get<HTMLInputElement>('[data-field="interface_font"] input[type="number"]');
    await size.setValue("11");
    expect(wrapper.emitted("change")?.at(-1)).toEqual([{ code: "interface_font", value: "11" }]);
  });

  it("shows numeric selection lists and emits the chosen number", async () => {
    const fields = [
      {
        code: "grid_frequency",
        type: "float" as const,
        caption: "Grid frequency",
        unit: "Hz",
        selection_list: [50, 60],
      },
    ];
    const wrapper = setup({ fields, values: { grid_frequency: 60 } });
    expect(wrapper.get('[data-field="grid_frequency"]').text()).toContain("60");
    wrapper.findComponent({ name: "QSelect" }).vm.$emit("update:modelValue", "50");
    expect(wrapper.emitted("change")?.at(-1)).toEqual([{ code: "grid_frequency", value: "50", number: 50 }]);
  });

  it("emits a boolean for bool fields with a selection list", async () => {
    const fields = [
      {
        code: "i2t_on",
        type: "bool" as const,
        caption: "Enable I2t protection",
        selection_list: [true, false],
      },
    ];
    const wrapper = setup({ fields, values: { i2t_on: true } });
    expect(wrapper.get('[data-field="i2t_on"]').text()).toContain("true");
    wrapper.findComponent({ name: "QSelect" }).vm.$emit("update:modelValue", "false");
    expect(wrapper.emitted("change")?.at(-1)).toEqual([{ code: "i2t_on", value: false }]);
    wrapper.findComponent({ name: "QSelect" }).vm.$emit("update:modelValue", "true");
    expect(wrapper.emitted("change")?.at(-1)).toEqual([{ code: "i2t_on", value: true }]);
  });

  it("shows image fields with a thumbnail, refuses large files and emits data URLs", async () => {
    const fields = [{ code: "logo", type: "image" as const, caption: "Logo" }];
    const logo = "data:image/png;base64,iVBORw0KGgo=";
    const wrapper = setup({ fields, values: { logo }, imageMaxBytes: 10 });
    expect(wrapper.get('[data-field="logo"] img').attributes("src")).toBe(logo);
    await wrapper.get('[data-action="remove-image"]').trigger("click");
    expect(wrapper.emitted("change")?.at(-1)).toEqual([{ code: "logo", value: "" }]);
    const input = wrapper.get<HTMLInputElement>('[data-field="logo"] input[type="file"]');
    const big = new File([new Uint8Array(20)], "big.png", { type: "image/png" });
    Object.defineProperty(input.element, "files", { value: [big], configurable: true });
    await input.trigger("change");
    expect(wrapper.get('[data-field="logo"] [role="alert"]').text()).toContain("too large");
    const small = new File([new Uint8Array(4)], "small.png", { type: "image/png" });
    Object.defineProperty(input.element, "files", { value: [small], configurable: true });
    await input.trigger("change");
    // Reading the file takes longer on a busy machine
    await vi.waitFor(() => {
      const last = wrapper.emitted("change")?.at(-1)?.[0] as { value: string } | undefined;
      expect(last?.value).toMatch(/^data:image\/png;base64,/);
    });
  });

  it("draws selection images given by the host", () => {
    const fields = [
      {
        code: "laying",
        type: "str" as const,
        caption: "Laying",
        selection_list: ["A1", "C"],
        selection_images: ["a1.svg", "c.svg"],
      },
    ];
    const without = setup({ fields, values: { laying: "C" } });
    expect(without.find('[data-field="laying"] img').exists()).toBe(false);
    const wrapper = setup({ fields, values: { laying: "C" }, images: { "c.svg": "data:image/svg+xml,c" } });
    expect(wrapper.get('[data-field="laying"] img').attributes("src")).toBe("data:image/svg+xml,c");
  });
});

describe("font values", () => {
  it("parses and formats family and size", async () => {
    const { parseFontValue, formatFontValue } = await import("../src/inspectors/fontValue");
    expect(parseFontValue("DejaVu Sans Bold 10")).toEqual({ family: "DejaVu Sans Bold", size: 10 });
    expect(parseFontValue("monospace")).toEqual({ family: "monospace", size: null });
    expect(formatFontValue({ family: "osifont", size: 7 })).toBe("osifont 7");
    expect(parseFontValue("11")).toEqual({ family: "", size: 11 });
    expect(formatFontValue({ family: "", size: 11 })).toBe("11");
    expect(formatFontValue({ family: "", size: null })).toBe("");
  });
});

describe("EuiPropertyInspector defaults", () => {
  it("marks changed fields and resets them to the default", async () => {
    const wrapper = setup({ defaults: { sn_kva: 10, mode: true } });
    expect(wrapper.findAll(".eui-inspector__changed")).toHaveLength(1);
    const reset = wrapper.get('[data-action="reset"]');
    expect(reset.attributes("aria-label")).toBe("Reset to default – Rated power");
    expect(reset.attributes("data-tooltip")).toBe("Reset to default: 10");
    await reset.trigger("click");
    expect(wrapper.emitted("change")).toEqual([[{ code: "sn_kva", value: "10", number: 10 }]]);
  });

  it("treats number text equal to the default as unchanged", () => {
    const wrapper = setup({ defaults: { sn_kva: 12.5 }, values: { ...loadValues, sn_kva: "12.50" } });
    expect(wrapper.find(".eui-inspector__changed").exists()).toBe(false);
  });
});
