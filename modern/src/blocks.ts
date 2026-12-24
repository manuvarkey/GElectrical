// SPDX-License-Identifier: GPL-3.0-or-later
// Items of the Blocks panel (ADR 0085 D10): blocks of one library, category
// and family are the variants of one item. An option value only selects
// another block; it changes nothing in it.
import type { BlockEntry } from "./services/types";

export interface BlockItem {
  key: string;
  name: string;
  category: string;
  /** All variants, in the order of the list. A block without a family is its own only variant. */
  variants: BlockEntry[];
  /** The variant that a click places: the best match of the search, else the first. */
  selected: BlockEntry;
}

export function blockKey(block: BlockEntry) {
  return `${block.source}:${block.id}`;
}

export function itemKey(block: BlockEntry) {
  return block.family ? JSON.stringify([block.source, block.category, block.family]) : blockKey(block);
}

/** "SPN DB (Ways: 8, RCCB: None)", or the name of a block without variants. */
export function variantLabel(block: BlockEntry) {
  const options = Object.entries(block.options).map(([name, value]) => `${name}: ${value}`);
  return block.family ? `${block.family} (${options.join(", ")})` : block.name;
}

/** Items with a variant that has every word of the search. */
export function blockItems(blocks: BlockEntry[], query = ""): BlockItem[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const items = new Map<string, { variants: BlockEntry[]; found: BlockEntry | null; score: number }>();
  for (const block of blocks) {
    const key = itemKey(block);
    const item = items.get(key) ?? { variants: [], found: null, score: -1 };
    items.set(key, item);
    item.variants.push(block);
    const label = `${block.name} ${block.family} ${Object.values(block.options).join(" ")}`.toLowerCase();
    if (!words.every((word) => `${label} ${block.category} ${block.description}`.toLowerCase().includes(word)))
      continue;
    // Whole words count: "6" is the 6 way board, not the 16 A in a description
    const whole = new Set(label.split(/[^\p{L}\p{N}.]+/u));
    const score = words.filter((word) => whole.has(word)).length;
    if (score > item.score) Object.assign(item, { found: block, score });
  }
  return [...items].flatMap(([key, { variants, found }]) =>
    found ? [{ key, name: found.family || found.name, category: found.category, variants, selected: found }] : [],
  );
}

/** The variants of the item that `block` belongs to. */
export function variantsOf(blocks: BlockEntry[], block: BlockEntry) {
  const key = itemKey(block);
  return blocks.filter((item) => itemKey(item) === key);
}

/** The values of each option, in the order of the list and numbers by size. */
export function optionValues(variants: BlockEntry[], name: string) {
  const values = [...new Set(variants.map((block) => block.options[name] ?? ""))];
  return values.sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
}

/** The variant with `value` for `name` that keeps most of the other options of `current`. */
export function pickVariant(variants: BlockEntry[], current: BlockEntry, name: string, value: string) {
  const kept = (block: BlockEntry) =>
    Object.entries(current.options).filter(([other, text]) => other !== name && block.options[other] === text).length;
  return variants
    .filter((block) => block.options[name] === value)
    .reduce<BlockEntry | null>((best, block) => (best && kept(best) >= kept(block) ? best : block), null);
}
