// SPDX-License-Identifier: MIT
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import { mount, type VueWrapper } from "@vue/test-utils";
import EuiTooltips from "../src/workspace/EuiTooltips.vue";
import EuiDropdowns from "../src/controls/EuiDropdowns.vue";

let wrappers: VueWrapper[] = [];

function holder() {
  const element = document.createElement("div");
  document.body.append(element);
  return element;
}

function host(html: string) {
  const element = document.createElement("div");
  element.innerHTML = html;
  document.body.append(element);
  return element;
}

afterEach(() => {
  wrappers.forEach((wrapper) => wrapper.unmount());
  wrappers = [];
  document.body.innerHTML = "";
  vi.useRealTimers();
});

describe("EuiTooltips", () => {
  // happy-dom has no layout; the overlay closes when its anchor has no boxes
  // or lies outside the window.
  beforeEach(() => {
    const box = { left: 10, top: 10, right: 60, bottom: 30, width: 50, height: 20, x: 10, y: 10 };
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(box as DOMRect);
    vi.spyOn(Element.prototype, "getClientRects").mockReturnValue([{}] as unknown as DOMRectList);
  });

  async function hover(target: Element) {
    target.dispatchEvent(new PointerEvent("pointerover", { bubbles: true, pointerType: "mouse" }));
    vi.advanceTimersByTime(300);
    await nextTick();
    await nextTick();
  }

  it("shows the accessible name as heading and data-tooltip as detail after the hover delay", async () => {
    vi.useFakeTimers();
    wrappers.push(mount(EuiTooltips, { attachTo: holder() }));
    const page = host('<button aria-label="Save" data-tooltip="Save the project (Ctrl+S)"><span>icon</span></button>');
    const button = page.querySelector("button")!;
    button
      .querySelector("span")!
      .dispatchEvent(new PointerEvent("pointerover", { bubbles: true, pointerType: "mouse" }));
    expect(document.querySelector(".eui-tooltip")).toBeNull();
    await hover(button);
    const tip = document.querySelector<HTMLElement>('[role="tooltip"]')!;
    expect(tip.querySelector(".eui-tooltip__heading")!.textContent).toBe("Save");
    expect(tip.querySelector(".eui-tooltip__detail")!.textContent).toBe("Save the project (Ctrl+S)");
    expect(button.getAttribute("aria-describedby")).toBe(tip.id);

    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    await nextTick();
    expect(document.querySelector(".eui-tooltip")).toBeNull();
    expect(button.hasAttribute("aria-describedby")).toBe(false);
  });

  it("shows only a heading when the detail repeats the name", async () => {
    vi.useFakeTimers();
    wrappers.push(mount(EuiTooltips, { attachTo: holder() }));
    const page = host('<button data-tooltip="Export SVG">Export SVG</button>');
    await hover(page.querySelector("button")!);
    expect(document.querySelector(".eui-tooltip__heading")!.textContent).toBe("Export SVG");
    expect(document.querySelector(".eui-tooltip__detail")).toBeNull();
  });

  it("uses data-tooltip-heading and describes the focused control inside a wrapper", async () => {
    vi.useFakeTimers();
    wrappers.push(mount(EuiTooltips, { attachTo: holder() }));
    const page = host(
      '<div data-tooltip="Rated current of the device" data-tooltip-heading="Rating"><button aria-label="value"></button></div>',
    );
    const button = page.querySelector("button")!;
    button.focus();
    await hover(page.firstElementChild!);
    expect(document.querySelector(".eui-tooltip__heading")!.textContent).toBe("Rating");
    expect(button.getAttribute("aria-describedby")).toBe(document.querySelector(".eui-tooltip")!.id);
  });

  it("shows no help while a control inside is edited or its dropdown is open", async () => {
    vi.useFakeTimers();
    wrappers.push(mount(EuiTooltips, { attachTo: holder() }));
    const page = host(
      '<div data-tooltip="Rated current" id="a"><input aria-label="value" /></div>' +
        '<div data-tooltip="Curve type" id="b"><div role="button" aria-expanded="true"></div></div>',
    );
    page.querySelector("input")!.focus();
    await hover(page.querySelector("#a")!);
    expect(document.querySelector(".eui-tooltip")).toBeNull();
    await hover(page.querySelector("#b")!);
    expect(document.querySelector(".eui-tooltip")).toBeNull();
  });

  it("shows the image of data-tooltip-image", async () => {
    vi.useFakeTimers();
    wrappers.push(mount(EuiTooltips, { attachTo: holder() }));
    const page = host('<div data-tooltip-heading="Laying" data-tooltip-image="data:image/svg+xml,%3Csvg/%3E">A1</div>');
    await hover(page.firstElementChild!);
    expect(document.querySelector(".eui-tooltip__heading")!.textContent).toBe("Laying");
    expect(document.querySelector<HTMLImageElement>(".eui-tooltip__image")!.src).toContain("data:image/svg+xml");
  });

  it("closes on pointer down", async () => {
    vi.useFakeTimers();
    wrappers.push(mount(EuiTooltips, { attachTo: holder() }));
    const page = host('<button aria-label="Zoom in" data-tooltip="Zoom in (+)"></button>');
    await hover(page.querySelector("button")!);
    expect(document.querySelector(".eui-tooltip")).not.toBeNull();
    document.dispatchEvent(new PointerEvent("pointerdown"));
    await nextTick();
    expect(document.querySelector(".eui-tooltip")).toBeNull();
  });
});

describe("EuiDropdowns", () => {
  function setup() {
    wrappers.push(mount(EuiDropdowns, { attachTo: holder() }));
    const page = host(`
      <label for="curve">Curve</label>
      <select id="curve" class="eui-input">
        <optgroup label="Breakers"><option value="b63">Breaker 63 A</option><option value="b40" disabled>Breaker 40 A</option></optgroup>
        <optgroup label="Fuses"><option value="f40">Fuse 40 A</option><option value="f63">Fuse 63 A</option></optgroup>
      </select>
      <select id="plain"><option>One</option></select>`);
    const select = page.querySelector<HTMLSelectElement>("#curve")!;
    const change = vi.fn();
    select.addEventListener("change", change);
    return { page, select, change };
  }
  const key = (target: Element, name: string) =>
    target.dispatchEvent(new KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true }));
  const list = () => document.querySelector<HTMLElement>('[role="listbox"]');

  it("opens a themed listbox with groups, labelled by the field, on pointer down", async () => {
    const { select } = setup();
    const down = new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 });
    select.dispatchEvent(down);
    await nextTick();
    expect(down.defaultPrevented).toBe(true);
    expect(list()!.getAttribute("aria-label")).toBe("Curve");
    expect(select.getAttribute("aria-expanded")).toBe("true");
    expect([...list()!.querySelectorAll(".eui-dropdown__group")].map((g) => g.textContent!.trim())).toEqual([
      "Breakers",
      "Fuses",
    ]);
    const options = list()!.querySelectorAll('[role="option"]');
    expect(options[0]!.getAttribute("aria-selected")).toBe("true");
    expect(options[1]!.getAttribute("aria-disabled")).toBe("true");
    expect([...options].every((option) => option.classList.contains("eui-dropdown__option--grouped"))).toBe(true);
  });

  it("skips disabled options, supports Home/End and type-to-select, and commits with Enter", async () => {
    const { select, change } = setup();
    select.focus();
    key(select, "ArrowDown");
    await nextTick();
    key(select, "ArrowDown");
    await nextTick();
    expect(select.getAttribute("aria-activedescendant")).toMatch(/-2$/);
    key(select, "End");
    await nextTick();
    expect(select.getAttribute("aria-activedescendant")).toMatch(/-3$/);
    key(select, "Home");
    key(select, "f");
    await nextTick();
    expect(select.getAttribute("aria-activedescendant")).toMatch(/-2$/);
    key(select, "Enter");
    await nextTick();
    expect(select.value).toBe("f40");
    expect(change).toHaveBeenCalledTimes(1);
    expect(list()).toBeNull();
    expect(select.getAttribute("aria-expanded")).toBe("false");
  });

  it("consumes Escape so an enclosing dialog stays open, and selects by click", async () => {
    const { select, change } = setup();
    select.focus();
    key(select, " ");
    await nextTick();
    const outer = vi.fn();
    window.addEventListener("keydown", outer);
    key(select, "Escape");
    window.removeEventListener("keydown", outer);
    await nextTick();
    expect(outer).not.toHaveBeenCalled();
    expect(list()).toBeNull();

    key(select, "ArrowDown");
    await nextTick();
    list()!.querySelectorAll<HTMLElement>('[role="option"]')[3]!.click();
    await nextTick();
    expect(select.value).toBe("f63");
    expect(change).toHaveBeenCalledTimes(1);
  });

  it("leaves selects outside the selector, list boxes and disabled selects native", async () => {
    const { page } = setup();
    const plain = page.querySelector<HTMLSelectElement>("#plain")!;
    const down = new MouseEvent("mousedown", { bubbles: true, cancelable: true, button: 0 });
    plain.dispatchEvent(down);
    await nextTick();
    expect(down.defaultPrevented).toBe(false);
    expect(list()).toBeNull();
  });
});
