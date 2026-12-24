// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { blockLabel, findBlocks, pickVariant } from "./useBlocks";
import type { BlockItem } from "../services/types";

const variant = (Ways: string, Incomer: string, Outgoing: string) => ({
  id: `${Ways}-${Incomer}-${Outgoing}`,
  name: `Board ${Incomer}, ${Ways} way`,
  description: "16 A outgoing",
  options: { Ways, Incomer, Outgoing },
});
const small = variant("4", "MCB", "MCB");
const mixed = variant("6", "MCCB", "MCB");
const six = variant("6", "MCCB", "MCCB");
const large = variant("12", "MCCB", "MCCB");
const item: BlockItem = {
  source: "bundled",
  category: "Boards",
  name: "DB",
  variants: [small, mixed, six, large],
  error: null,
};

describe("block variants", () => {
  it("finds a block with the variant that the search names", () => {
    const found = (query: string) => findBlocks([item], query)[0]?.variant;
    expect(found("")).toBe(small);
    expect(found("12 way db")).toBe(large);
    expect(found("6")).toBe(mixed);
    expect(found("transformer")).toBeUndefined();
  });

  it("selects only variants that exist and keeps the other options where it can", () => {
    expect(pickVariant({ item, variant: mixed }, "Ways", "12")?.variant).toBe(large);
    expect(pickVariant({ item, variant: large }, "Ways", "6")?.variant).toBe(six);
    expect(pickVariant({ item, variant: small }, "Outgoing", "MCCB")?.variant.options.Incomer).toBe("MCCB");
    expect(pickVariant({ item, variant: small }, "Ways", "99")).toBeNull();
  });

  it("names a variant by its options", () => {
    expect(blockLabel({ item, variant: small })).toBe("DB (Ways: 4, Incomer: MCB, Outgoing: MCB)");
  });
});
