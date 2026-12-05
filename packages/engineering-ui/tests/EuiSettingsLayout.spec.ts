// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import EuiSettingsLayout from "../src/dialogs/EuiSettingsLayout.vue";
import { mountEui } from "./helpers";

const pages = [
  { id: "info", label: "Information", icon: "info" as const, changed: 2 },
  { id: "sim", label: "Simulation", icon: "calculate" as const },
];

describe("EuiSettingsLayout", () => {
  it("marks the current page and shows changed counts", () => {
    const wrapper = mountEui(EuiSettingsLayout, { props: { pages, page: "sim", changedCount: 2 } });
    const items = wrapper.findAll(".eui-settings__page");
    expect(items[1]!.attributes("aria-current")).toBe("page");
    expect(items[0]!.get(".eui-settings__count").text()).toBe("2");
    expect(wrapper.get('[data-testid="settings-changed"]').text()).toBe("Changed (2)");
  });

  it("has no current page while searching and clears the search when a page is chosen", async () => {
    const wrapper = mountEui(EuiSettingsLayout, { props: { pages, page: "sim", query: "volt" } });
    expect(wrapper.find('[aria-current="page"]').exists()).toBe(false);
    await wrapper.findAll(".eui-settings__page")[0]!.trigger("click");
    expect(wrapper.emitted("update:query")).toEqual([[""]]);
    expect(wrapper.emitted("update:page")).toEqual([["info"]]);
  });

  it("moves between pages with arrow keys and toggles the changed filter", async () => {
    const wrapper = mountEui(EuiSettingsLayout, { props: { pages, page: "info", changedCount: 1 } });
    const items = wrapper.findAll<HTMLButtonElement>(".eui-settings__page");
    items[0]!.element.focus();
    await items[0]!.trigger("keydown", { key: "ArrowDown" });
    expect(document.activeElement).toBe(items[1]!.element);
    expect(wrapper.emitted("update:page")).toEqual([["sim"]]);
    await wrapper.get('[data-testid="settings-changed"]').trigger("click");
    expect(wrapper.emitted("update:changedOnly")).toEqual([[true]]);
  });

  it("shows the empty message and clears the search with Escape", async () => {
    const wrapper = mountEui(EuiSettingsLayout, {
      props: { pages, page: "info", query: "xyz", empty: true },
      slots: { default: "<p>rows</p>" },
    });
    expect(wrapper.get('[role="status"]').text()).toContain("“xyz”");
    expect(wrapper.text()).not.toContain("rows");
    await wrapper.get('[data-testid="settings-search"]').trigger("keydown", { key: "Escape" });
    expect(wrapper.emitted("update:query")).toEqual([[""]]);
  });
});
