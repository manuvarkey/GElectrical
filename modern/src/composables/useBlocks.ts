// SPDX-License-Identifier: GPL-3.0-or-later
// Reusable blocks (ADR 0085): the list of both libraries, placing a block and
// adding or deleting one of the user. The backend reads and writes the files;
// a block is placed as clipboard text, so it needs no command of its own.
import { computed, ref, shallowRef } from "vue";
import type { EuiFieldChange, EuiFieldSchema } from "@kavilgroup/engineering-ui";
import { blockKey, optionValues, pickVariant, variantsOf } from "../blocks";
import { BackendError } from "../services/backend";
import type { BlockEntry } from "../services/types";
import type { DialogActions } from "./useDialogs";
import type { Editor } from "./useEditor";
import type { Notice, Workspace } from "./useWorkspace";

export function createBlocks(
  workspace: Workspace,
  editor: Editor,
  dialogs: DialogActions,
  notify: (notice: Notice) => void,
) {
  const client = workspace.client;
  const blocks = shallowRef<BlockEntry[] | null>(null);
  const error = ref("");
  const busy = ref(false);
  const categories = computed(() => [...new Set((blocks.value ?? []).map((block) => block.category).filter(Boolean))]);
  /** `source:id` of the block being placed. */
  const active = computed(() => {
    const tool = editor.tool.value;
    return tool.mode === "place" && tool.source.kind === "paste" ? (tool.source.block?.key ?? null) : null;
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
  async function insert(block: BlockEntry) {
    const token = ++insertToken;
    const before = editor.tool.value;
    try {
      const { text } = await client.block(block.source, block.id);
      // Another block was chosen, or the user cancelled or changed the tool
      if (token !== insertToken || editor.tool.value !== before) return;
      editor.placeText(text, { key: blockKey(block), name: block.family || block.name });
    } catch (cause) {
      report(cause, "Could not place the block");
    }
  }

  /** Options of the block being placed, as fields of the insert panel; null for a block without variants. */
  const options = computed(() => {
    const list = blocks.value ?? [];
    const block = list.find((item) => blockKey(item) === active.value);
    if (!block?.family) return null;
    const variants = variantsOf(list, block);
    const fields: EuiFieldSchema[] = Object.keys(block.options).map((name) => ({
      code: name,
      type: "str",
      caption: name,
      selection_list: optionValues(variants, name),
    }));
    return { name: block.family, fields, values: block.options, errors: {}, block, variants };
  });

  /** Another option value selects another variant, which is then placed instead. */
  async function setOption(change: EuiFieldChange) {
    const current = options.value;
    const next = current && pickVariant(current.variants, current.block, change.code, String(change.value));
    if (next && next !== current.block) await insert(next);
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

  async function remove(block: BlockEntry) {
    try {
      await client.deleteBlock(block.id);
    } catch (cause) {
      report(cause, "Could not delete the block");
    }
    await load();
  }

  return { blocks, categories, active, error, busy, load, insert, options, setOption, openSave, save, remove };
}
