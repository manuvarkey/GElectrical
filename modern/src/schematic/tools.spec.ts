// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { gridPoint, portAt, shortcutAction, snapPoint, steppedScale, wirePoints } from "./tools";
import type { SceneElement } from "./types";

function element(id: string, ports: [number, number][], code = "element_load"): SceneElement {
  return { id, code, x: 0, y: 0, orientation: "vertical", transform: "", ports, bbox: [0, 0, 0, 0], layers: [] };
}

function key(k: string, mods: Partial<KeyboardEvent> = {}): KeyboardEvent {
  return { key: k, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...mods } as KeyboardEvent;
}

describe("legacy zoom steps", () => {
  it("steps by 0.2 within 0.4–2.6", () => {
    expect(steppedScale(1, 1)).toBe(1.2);
    expect(steppedScale(1, -1)).toBe(0.8);
    expect(steppedScale(2.6, 1)).toBe(2.6);
    expect(steppedScale(0.4, -1)).toBe(0.4);
  });

  it("snaps a fitted scale to the step grid first", () => {
    expect(steppedScale(0.93, 1)).toBe(1);
    expect(steppedScale(0.93, -1)).toBe(0.8);
    expect(steppedScale(0.1, 1)).toBe(0.4);
  });
});

describe("snapping (display; the backend snaps again with the same rules)", () => {
  const elements = [
    element("a", [[160, 96]]),
    element("b", [
      [160, 104],
      [400, 400],
    ]),
  ];

  it("takes the first port inside the 16-unit pick box, in element order", () => {
    expect(portAt([165, 100], elements)).toEqual([160, 96]);
    // rect_contains_point: x0 <= x < x0 + w
    expect(portAt([152, 96], elements)).toEqual(null);
    expect(portAt([153, 89], elements)).toEqual([160, 96]);
  });

  it("ignores node markers", () => {
    expect(portAt([0, 0], [element("n", [[0, 0]], "element_display_node")])).toBeNull();
  });

  it("falls back to the grid point", () => {
    expect(gridPoint([23, 41], 16)).toEqual([16, 48]);
    expect(snapPoint([395, 402], elements, 16)).toEqual([400, 400]);
    expect(snapPoint([300, 300], elements, 16)).toEqual([304, 304]);
  });

  it("drops repeated wire points", () => {
    expect(
      wirePoints([
        [0, 0],
        [0, 0],
        [16, 0],
        [16, 0],
      ]),
    ).toEqual([
      [0, 0],
      [16, 0],
    ]);
  });
});

describe("drawing keys", () => {
  it("maps the legacy keys", () => {
    expect(shortcutAction(key("r"), 16)).toBe("rotate");
    expect(shortcutAction(key("C"), 16)).toBe("cycle-port");
    expect(shortcutAction(key("Escape"), 16)).toBe("cancel");
    expect(shortcutAction(key("Delete"), 16)).toBe("delete");
  });

  it("pans with arrows and moves the selection with Shift+arrows", () => {
    expect(shortcutAction(key("ArrowLeft"), 16)).toEqual({ pan: [48, 0] });
    expect(shortcutAction(key("ArrowDown", { shiftKey: true }), 16)).toEqual({ move: [0, 16] });
  });

  it("leaves Ctrl shortcuts to the shell", () => {
    expect(shortcutAction(key("c", { ctrlKey: true }), 16)).toBeNull();
  });
});
