// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import EuiChoiceCards from "../src/controls/EuiChoiceCards.vue";
import { mountEui } from "./helpers";

const options = [
  { value: "system", label: "System" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark", disabled: true },
];

describe("EuiChoiceCards", () => {
  it("is a radio group with one tab stop on the chosen card", () => {
    const wrapper = mountEui(EuiChoiceCards, { props: { modelValue: "light", options, label: "Theme" } });
    expect(wrapper.get('[role="radiogroup"]').attributes("aria-label")).toBe("Theme");
    const cards = wrapper.findAll('[role="radio"]');
    expect(cards.map((c) => c.attributes("aria-checked"))).toEqual(["false", "true", "false"]);
    expect(cards.map((c) => c.attributes("tabindex"))).toEqual(["-1", "0", "-1"]);
    expect(cards[2]!.attributes("disabled")).toBeDefined();
  });

  it("chooses by click and arrow keys, skipping disabled cards", async () => {
    const wrapper = mountEui(EuiChoiceCards, { props: { modelValue: "system", options, label: "Theme" } });
    const cards = wrapper.findAll<HTMLButtonElement>('[role="radio"]');
    await cards[1]!.trigger("click");
    await cards[0]!.trigger("click");
    cards[0]!.element.focus();
    await cards[0]!.trigger("keydown", { key: "ArrowLeft" });
    expect(document.activeElement).toBe(cards[1]!.element);
    expect(wrapper.emitted("update:modelValue")).toEqual([["light"], ["light"]]);
  });

  it("ignores input while disabled", async () => {
    const wrapper = mountEui(EuiChoiceCards, {
      props: { modelValue: "system", options, label: "Theme", disabled: true },
    });
    await wrapper.findAll('[role="radio"]')[1]!.trigger("click");
    expect(wrapper.emitted("update:modelValue")).toBeUndefined();
  });
});
