// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import { nextTick } from "vue";
import EuiRibbon from "../src/navigation/EuiRibbon.vue";
import type { EuiRibbonTab } from "../src/navigation/types";
import { mountEui } from "./helpers";

const tabs: EuiRibbonTab[] = [
  {
    id: "home",
    label: "Home",
    groups: [
      {
        id: "file",
        label: "File",
        commands: [
          { id: "save", label: "Save", icon: "save", shortcut: "Ctrl+S" },
          { id: "undo", label: "Undo", icon: "undo", disabled: true },
          { id: "grid", label: "Grid", icon: "grid", pressed: true },
        ],
      },
    ],
  },
  {
    id: "analysis",
    label: "Analysis",
    groups: [{ id: "run", label: "Run", commands: [{ id: "pf", label: "Power flow", icon: "power-flow" }] }],
  },
];

describe("EuiRibbon", () => {
  it("switches tabs with arrow keys and keeps one tab stop", async () => {
    const wrapper = mountEui(EuiRibbon, { props: { tabs, modelValue: "home" } });
    const tabButtons = wrapper.findAll('[role="tab"]');
    expect(tabButtons.map((tab) => tab.attributes("tabindex"))).toEqual(["0", "-1"]);
    await tabButtons[0]!.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual(["analysis"]);
    await wrapper.setProps({ modelValue: "analysis" });
    expect(wrapper.find('[role="tabpanel"]').text()).toContain("Power flow");
  });

  it("emits enabled commands only and exposes toggle and shortcut state", async () => {
    const wrapper = mountEui(EuiRibbon, { props: { tabs, modelValue: "home" } });
    const save = wrapper.get('[data-command="save"]');
    expect(save.attributes("aria-keyshortcuts")).toBe("Control+S");
    expect(save.attributes("data-tooltip")).toBe("Ctrl+S");
    expect(wrapper.get('[data-command="grid"]').attributes("aria-pressed")).toBe("true");
    await save.trigger("click");
    await wrapper.get('[data-command="undo"]').trigger("click");
    expect(wrapper.emitted("command")).toEqual([["save"]]);
  });

  it("moves focus between enabled commands, skipping disabled ones", async () => {
    const wrapper = mountEui(EuiRibbon, { props: { tabs, modelValue: "home" } });
    const save = wrapper.get<HTMLButtonElement>('[data-command="save"]');
    save.element.focus();
    await save.trigger("keydown", { key: "ArrowRight" });
    expect(document.activeElement?.getAttribute("data-command")).toBe("grid");
    await nextTick();
    expect(wrapper.get('[data-command="grid"]').attributes("tabindex")).toBe("0");
  });

  it("switches to the compact ribbon and back through v-model:compact", async () => {
    const wrapper = mountEui(EuiRibbon, { props: { tabs, modelValue: "home", compact: false } });
    const toggle = wrapper.get(".eui-ribbon__mode-button");
    expect(toggle.attributes("aria-label")).toBe("Compact ribbon");
    await toggle.trigger("click");
    expect(wrapper.emitted("update:compact")?.[0]).toEqual([true]);
    await wrapper.setProps({ compact: true });
    expect(wrapper.classes()).toContain("eui-ribbon--compact");
    expect(toggle.attributes("aria-label")).toBe("Expand ribbon");
  });

  it("hides the compact switch with compact-toggle false", () => {
    const wrapper = mountEui(EuiRibbon, { props: { tabs, modelValue: "home", compactToggle: false } });
    expect(wrapper.find(".eui-ribbon__mode-button").exists()).toBe(false);
  });

  it("marks small commands", () => {
    const small: EuiRibbonTab[] = [
      {
        id: "home",
        label: "Home",
        groups: [{ id: "g", label: "G", commands: [{ id: "cut", label: "Cut", icon: "cut", small: true }] }],
      },
    ];
    const wrapper = mountEui(EuiRibbon, { props: { tabs: small, modelValue: "home" } });
    expect(wrapper.get('[data-command="cut"]').classes()).toContain("eui-ribbon__command--small");
  });

  it("keeps whileBusy commands enabled while busy", async () => {
    const busyTabs: EuiRibbonTab[] = [
      {
        id: "run",
        label: "Run",
        groups: [
          {
            id: "g",
            label: "G",
            commands: [
              { id: "pf", label: "Power flow", icon: "power-flow" },
              { id: "cancel", label: "Cancel", icon: "stop", whileBusy: true },
            ],
          },
        ],
      },
    ];
    const wrapper = mountEui(EuiRibbon, { props: { tabs: busyTabs, modelValue: "run", busy: true } });
    expect(wrapper.get('[data-command="pf"]').attributes("disabled")).toBeDefined();
    const cancel = wrapper.get('[data-command="cancel"]');
    expect(cancel.attributes("disabled")).toBeUndefined();
    await cancel.trigger("click");
    expect(wrapper.emitted("command")).toEqual([["cancel"]]);
  });

  it("disables every command while busy", () => {
    const wrapper = mountEui(EuiRibbon, { props: { tabs, modelValue: "home", busy: true } });
    expect(wrapper.findAll(".eui-ribbon__command").every((button) => button.attributes("disabled") !== undefined)).toBe(
      true,
    );
  });

  it("shows status items and reports choices of choice commands with select", async () => {
    const assistant: EuiRibbonTab[] = [
      {
        id: "assistant",
        label: "Assistant",
        groups: [
          {
            id: "server",
            label: "Server",
            commands: [
              {
                id: "state",
                label: "Running",
                icon: "link",
                status: "success",
                details: ["Read only", "3 requests"],
                tooltip: "Read only, 3 requests",
              },
              {
                id: "set",
                label: "Skill set",
                icon: "book",
                options: [
                  { value: "generic", label: "Generic" },
                  { value: "india", label: "India" },
                ],
                value: "generic",
              },
            ],
          },
        ],
      },
    ];
    const wrapper = mountEui(EuiRibbon, {
      props: { tabs: assistant, modelValue: "assistant" },
      attachTo: document.body,
    });
    const state = wrapper.get('[data-command="state"]');
    expect(state.attributes("role")).toBe("status");
    expect(state.text()).toContain("Running");
    expect(state.findAll(".eui-ribbon__status-detail").map((line) => line.text())).toEqual(["Read only", "3 requests"]);
    expect(state.attributes("tabindex")).toBeUndefined();
    const choice = wrapper.get('[data-command="set"]');
    expect(choice.attributes("aria-label")).toBe("Skill set: Generic");
    expect(choice.attributes("tabindex")).toBe("0");
    await choice.trigger("click");
    await nextTick();
    await nextTick();
    const items = Array.from(document.querySelectorAll<HTMLElement>('[role="menuitemradio"]'));
    expect(items.map((item) => item.getAttribute("aria-checked"))).toEqual(["true", "false"]);
    expect(document.activeElement).toBe(items[0]);
    items[1]!.click();
    await nextTick();
    expect(wrapper.emitted("select")).toEqual([["set", "india"]]);
    expect(wrapper.emitted("command")).toBeUndefined();
    expect(document.querySelector('[role="menu"]')).toBeNull();
    wrapper.unmount();
  });

  it("shows a switcher with its value and a list of things to add in their own styles", async () => {
    const options = [
      { value: "a", label: "Sheet A", icon: "file" as const, detail: "12 elements" },
      { value: "b", label: "Sheet B" },
    ];
    const wrapper = mountEui(EuiRibbon, {
      props: {
        modelValue: "home",
        tabs: [
          {
            id: "home",
            label: "Home",
            groups: [
              {
                id: "sheets",
                label: "Sheets",
                commands: [
                  { id: "sheet", label: "Sheet", icon: "folder", choice: "switch", value: "a", options },
                  { id: "insert", label: "Insert", icon: "file", choice: "add", options },
                ],
              },
            ],
          },
        ] satisfies EuiRibbonTab[],
      },
    });
    const sheet = wrapper.get('[data-command="sheet"]');
    expect(sheet.classes()).toContain("eui-ribbon__command--switch");
    expect(sheet.text()).toContain("Sheet A");
    expect(wrapper.get('[data-command="insert"]').classes()).toContain("eui-ribbon__command--add");
    await sheet.trigger("click");
    const items = [...document.querySelectorAll('[role="menuitemradio"]')];
    expect(items.map((item) => item.textContent?.trim())).toEqual([expect.stringContaining("12 elements"), "Sheet B"]);
    (items[1] as HTMLElement).click();
    expect(wrapper.emitted("select")).toEqual([["sheet", "b"]]);
  });
});
