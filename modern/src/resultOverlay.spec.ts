// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { quantityGroups, stateColor, valueColor, valueSign } from "./resultOverlay";
import { modeShortcuts } from "./shortcuts";
import type { ResultQuantity, ResultValue } from "./services/types";

const quantity = (id: string, group: string) => ({ id, group, caption: id }) as ResultQuantity;
const value = (item: Partial<ResultValue>) => ({ state: null, ...item }) as ResultValue;

describe("results overlay display", () => {
  it("groups the results in the order of the backend", () => {
    const groups = quantityGroups([quantity("a", "Flow"), quantity("b", "Faults"), quantity("c", "Flow")]);
    expect(groups.map((group) => [group.name, group.items.map((item) => item.id)])).toEqual([
      ["Flow", ["a", "c"]],
      ["Faults", ["b"]],
    ]);
  });

  it("takes the sign of a state from the backend, and gives bands a colour without a sign", () => {
    const loading = {
      ...quantity("loading", "Flow"),
      states: { over: { label: "Over the limit", sign: "M2 2 L8 8" } },
    };
    expect(valueSign(loading as ResultQuantity, value({ state: "over" }))).toBe("M2 2 L8 8");
    expect(valueSign(loading as ResultQuantity, value({ band: 2 }))).toBeNull();
    expect(valueColor(value({ band: 0 }))).not.toBe(valueColor(value({ band: 4 })));
    expect(valueColor(value({ state: "over" }))).toBe(stateColor("over"));
  });
});

describe("mouse and keys of the modes", () => {
  it("lists only the keys that do something", () => {
    const keys = (items: [string, string][]) => items.map(([key]) => key);
    expect(keys(modeShortcuts("insert", { rotatable: false, ports: 1 }))).not.toContain("R");
    expect(keys(modeShortcuts("insert", { rotatable: true, ports: 2 }))).toEqual(
      expect.arrayContaining(["R", "C", "Shift+click"]),
    );
    expect(keys(modeShortcuts("move"))).toEqual(["Click", "Escape", "Right click"]);
  });
});
