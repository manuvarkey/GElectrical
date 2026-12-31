// SPDX-License-Identifier: MIT
import { describe, expect, it, vi } from "vitest";
import { nextTick } from "vue";
import EuiDialog from "../src/dialogs/EuiDialog.vue";
import { mountEui } from "./helpers";

async function open(props: Record<string, unknown> = {}) {
  const wrapper = mountEui(EuiDialog, {
    props: { modelValue: true, title: "Analysis options", applyLabel: "Run", ...props },
    slots: { default: '<input aria-label="Tolerance" class="field" /><textarea aria-label="Notes"></textarea>' },
  });
  await nextTick();
  await nextTick();
  const dialog = document.querySelector<HTMLElement>('[role="dialog"]')!;
  return { wrapper, dialog };
}

describe("EuiDialog", () => {
  it("is a labelled modal dialog", async () => {
    const { dialog, wrapper } = await open();
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(document.getElementById(dialog.getAttribute("aria-labelledby")!)?.textContent).toBe("Analysis options");
    wrapper.unmount();
  });

  it("applies on Enter in a field but not in a multi-line field", async () => {
    const { dialog, wrapper } = await open();
    dialog.querySelector("input")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    dialog.querySelector("textarea")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(wrapper.emitted("apply")).toHaveLength(1);
    wrapper.unmount();
  });

  it("cancels on Escape", async () => {
    const { dialog, wrapper } = await open();
    dialog.querySelector("input")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(wrapper.emitted("cancel")).toHaveLength(1);
    wrapper.unmount();
  });

  it("cancels from the close button and blocks everything while busy", async () => {
    const { dialog, wrapper } = await open();
    dialog.querySelector<HTMLButtonElement>(".eui-dialog__close")!.click();
    expect(wrapper.emitted("cancel")).toHaveLength(1);
    expect(wrapper.emitted("update:modelValue")?.[0]).toEqual([false]);
    wrapper.unmount();

    const busy = await open({ busy: true });
    busy.dialog.querySelector<HTMLButtonElement>(".eui-dialog__close")!.click();
    busy.dialog.querySelector("input")!.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    expect(busy.wrapper.emitted("cancel")).toBeUndefined();
    expect(busy.wrapper.emitted("apply")).toBeUndefined();
    busy.wrapper.unmount();
  });

  it("is modeless when asked: no modal flag, and the title bar moves it", async () => {
    const { dialog, wrapper } = await open({ modeless: true });
    expect(dialog.getAttribute("aria-modal")).toBe("false");
    const card = dialog.querySelector<HTMLElement>(".eui-dialog")!;
    const header = card.querySelector<HTMLElement>(".eui-dialog__header")!;
    header.setPointerCapture = () => {};
    header.dispatchEvent(new PointerEvent("pointerdown", { button: 0, clientX: 100, clientY: 100, bubbles: true }));
    header.dispatchEvent(new PointerEvent("pointermove", { clientX: 130, clientY: 80, bubbles: true }));
    header.dispatchEvent(new PointerEvent("pointerup", { bubbles: true }));
    await nextTick();
    expect(card.style.transform).toBe("translate(30px, -20px)");
    wrapper.unmount();
  });

  it("keeps the size a resizable dialog was resized to when it is moved", async () => {
    const { dialog, wrapper } = await open({ modeless: true, resizable: true, width: 400, height: 300 });
    const card = dialog.querySelector<HTMLElement>(".eui-dialog")!;
    const header = card.querySelector<HTMLElement>(".eui-dialog__header")!;
    header.setPointerCapture = () => {};
    // The user dragged the size grip: the browser sets the inline size
    Object.defineProperty(card, "offsetWidth", { value: 610, configurable: true });
    Object.defineProperty(card, "offsetHeight", { value: 455, configurable: true });
    header.dispatchEvent(new PointerEvent("pointerdown", { button: 0, clientX: 100, clientY: 100, bubbles: true }));
    header.dispatchEvent(new PointerEvent("pointermove", { clientX: 140, clientY: 100, bubbles: true }));
    header.dispatchEvent(new PointerEvent("pointerup", { bubbles: true }));
    await nextTick();
    expect([card.style.width, card.style.height]).toEqual(["610px", "455px"]);
    wrapper.unmount();
  });

  it("reports the size that the user drags it to, not a change of its content", async () => {
    const callbacks: (() => void)[] = [];
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          callbacks.push(callback);
        }
        observe() {}
        disconnect() {}
      },
    );
    // The size is known before the dialog opens
    const width = vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(400);
    const height = vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(300);
    const { dialog, wrapper } = await open({ resizable: true, width: 400 });
    const card = dialog.querySelector<HTMLElement>(".eui-dialog")!;
    const settled = async () => {
      callbacks.forEach((callback) => callback());
      await new Promise((resolve) => setTimeout(resolve, 300));
    };
    const reports = () => wrapper.emitted("resize") ?? [];
    height.mockReturnValue(500); // longer content
    await settled();
    expect(reports()).toEqual([]);
    card.style.width = "450px"; // the browser, while the user drags
    card.style.height = "520px";
    width.mockReturnValue(450);
    height.mockReturnValue(520);
    await settled();
    expect(reports()).toEqual([[450, 520]]);
    expect(card.style.height).toBe("520px");
    wrapper.unmount();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });
});
