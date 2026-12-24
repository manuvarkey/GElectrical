// SPDX-License-Identifier: GPL-3.0-or-later
// Reusable blocks (ADR 0085): the list of both libraries, placing a block and
// adding or deleting one of the user. The backend reads and writes the files;
// a block is placed as clipboard text, so it needs no command of its own.
import { computed, ref, shallowRef } from "vue";
import type { EuiFieldChange, EuiFieldSchema } from "@kavilgroup/engineering-ui";
import { BackendError } from "../services/backend";
import type { PlacedBlock } from "../schematic/tools";
import type { BlockItem } from "../services/types";
import type { DialogActions } from "./useDialogs";
import type { Editor } from "./useEditor";
import type { Notice, Workspace } from "./useWorkspace";

/** "1 phase DB (Ways: 8, RCCB: None)", or the name of a block without variants. */
export function blockLabel({ item, variant }: PlacedBlock) {
  const options = Object.entries(variant.options).map(([name, value]) => `${name}: ${value}`);
  return options.length ? `${item.name} (${options.join(", ")})` : item.name;
}

/** Blocks that have every word of the search, each with the variant that fits it best. */
export function findBlocks(items: BlockItem[], query: string): PlacedBlock[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found: PlacedBlock[] = [];
  for (const item of items) {
    let best = -1;
    let match: PlacedBlock | null = null;
    for (const variant of item.variants) {
      const label = `${item.name} ${variant.name} ${Object.values(variant.options).join(" ")}`.toLowerCase();
      const text = `${label} ${item.category} ${variant.description}`.toLowerCase();
      if (!words.every((word) => text.includes(word))) continue;
      // Whole words count: "6" is the 6 way board, not the 16 A in a description
      const whole = label.split(/[^\p{L}\p{N}.]+/u);
      const score = words.filter((word) => whole.includes(word)).length;
      if (score > best) [best, match] = [score, { item, variant }];
    }
    if (match) found.push(match);
  }
  return found;
}

/** The variant with `value` for the option `name` that keeps most of the other options. */
export function pickVariant({ item, variant }: PlacedBlock, name: string, value: string): PlacedBlock | null {
  let best = -1;
  let picked: PlacedBlock | null = null;
  for (const other of item.variants) {
    if (other.options[name] !== value) continue;
    const kept = Object.keys(other.options).filter((key) => other.options[key] === variant.options[key]).length;
    if (kept > best) [best, picked] = [kept, { item, variant: other }];
  }
  return picked;
}

export function createBlocks(
  workspace: Workspace,
  editor: Editor,
  dialogs: DialogActions,
  notify: (notice: Notice) => void,
) {
  const client = workspace.client;
  const blocks = shallowRef<BlockItem[] | null>(null);
  const error = ref("");
  const busy = ref(false);
  const categories = computed(() => [...new Set((blocks.value ?? []).map((item) => item.category).filter(Boolean))]);
  /** The block being placed. */
  const placed = computed(() => {
    const tool = editor.tool.value;
    return tool.mode === "place" && tool.source.kind === "paste" ? (tool.source.block ?? null) : null;
  });

  function report(cause: unknown, title: string) {
    notify({ tone: "danger", title, text: cause instanceof Error ? cause.message : String(cause) });
  }

  async function load() {
    try {
      blocks.value = (await client.blocks()).blocks;
    } catch (cause) {
      report(cause, "Could not read the blocks");
    }
  }

  let insertToken = 0;
  async function insert(block: PlacedBlock) {
    const token = ++insertToken;
    const before = editor.tool.value;
    try {
      const { text } = await client.block(block.item.source, block.variant.id);
      // Another block was chosen, or the user cancelled or changed the tool
      if (token === insertToken && editor.tool.value === before) editor.placeText(text, block);
    } catch (cause) {
      report(cause, "Could not place the block");
    }
  }

  /** Options of the block being placed, as fields of the insert panel; null for a block without variants. */
  const options = computed(() => {
    if (!placed.value) return null;
    const { item, variant } = placed.value;
    const fields: EuiFieldSchema[] = Object.keys(variant.options).map((name) => ({
      code: name,
      type: "str",
      caption: name,
      selection_list: [...new Set(item.variants.map((other) => other.options[name]!))],
    }));
    return fields.length ? { name: item.name, fields, values: variant.options, errors: {} } : null;
  });

  /** Another option value selects another variant, which is then placed instead. */
  async function setOption(change: EuiFieldChange) {
    const next = placed.value && pickVariant(placed.value, change.code, String(change.value));
    if (next && next.variant !== placed.value?.variant) await insert(next);
  }

  function openSave() {
    if (!editor.selectedElements.value.length) return;
    error.value = "";
    dialogs.state.saveBlock = true;
    void load();
  }

  async function save(values: { name: string; category: string; description: string }) {
    const doc = workspace.active.value;
    if (!doc) return;
    busy.value = true;
    try {
      await client.saveBlock(doc.id, editor.selectedElements.value, values);
      dialogs.state.saveBlock = false;
      notify({ tone: "success", title: "Block saved", text: `“${values.name.trim()}” is in the Blocks panel.` });
      await load();
    } catch (cause) {
      // Shown in the dialog, where the user can correct it
      if (cause instanceof BackendError && cause.code === "VALIDATION_ERROR") error.value = cause.message;
      else report(cause, "Could not save the block");
    } finally {
      busy.value = false;
    }
  }

  async function remove(block: PlacedBlock) {
    try {
      await client.deleteBlock(block.variant.id);
    } catch (cause) {
      report(cause, "Could not delete the block");
    }
    await load();
  }

  return { blocks, categories, placed, error, busy, load, insert, options, setOption, openSave, save, remove };
}
