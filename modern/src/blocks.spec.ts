// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { blockItems, optionValues, pickVariant, variantLabel } from "./blocks";
import type { BlockEntry } from "./services/types";

const block = (id: string, options: Record<string, string>, values: Partial<BlockEntry> = {}): BlockEntry => ({
  id,
  source: "bundled",
  name: id,
  category: "Boards",
  description: "16 A outgoing",
  family: "DB",
  options,
  count: 1,
  error: null,
  note: null,
  ...values,
});
const small = block("DB, 4 way", { Ways: "4", Incomer: "MCB", Outgoing: "MCB" });
const mixed = block("DB, 6 way", { Ways: "6", Incomer: "MCCB", Outgoing: "MCB" });
const large = block("DB, 12 way", { Ways: "12", Incomer: "MCCB", Outgoing: "MCCB" });
const six = block("DB MCCB, 6 way", { Ways: "6", Incomer: "MCCB", Outgoing: "MCCB" });
const DB = [small, mixed, large, six];

describe("block variants", () => {
  it("makes one item of a family in one library and category", () => {
    const own = block("own", { Ways: "4" }, { source: "user" });
    const single = block("single", {}, { family: "" });
    const items = blockItems([...DB, own, single]);
    expect(items.map((item) => [item.name, item.variants.length])).toEqual([
      ["DB", 4],
      ["DB", 1],
      ["single", 1],
    ]);
    expect(items[0]!.selected).toBe(small);
  });

  it("selects the variant that the search names", () => {
    expect(blockItems(DB, "12 way db")[0]!.selected).toBe(large);
    expect(blockItems(DB, "6")[0]!.selected).toBe(mixed);
    expect(blockItems(DB, "6 mccb")[0]!.variants).toHaveLength(4);
    expect(blockItems(DB, "transformer")).toEqual([]);
  });

  it("orders the values by number", () => {
    expect(optionValues(DB, "Ways")).toEqual(["4", "6", "12"]);
  });

  it("selects only variants that exist and keeps the other options where it can", () => {
    expect(pickVariant(DB, mixed, "Ways", "12")).toBe(large);
    expect(pickVariant(DB, large, "Ways", "6")).toBe(six);
    expect(pickVariant(DB, small, "Outgoing", "MCCB")!.options.Incomer).toBe("MCCB");
    expect(pickVariant(DB, small, "Ways", "99")).toBeNull();
  });

  it("names a variant by its options", () => {
    expect(variantLabel(small)).toBe("DB (Ways: 4, Incomer: MCB, Outgoing: MCB)");
  });
});
