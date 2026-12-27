// SPDX-License-Identifier: GPL-3.0-or-later
// Schematic editing (M10): the active tool, the insert preview, the element
// palette and every editing command. Each edit is one backend command
// (one undo entry, one revision); the scene that the `changed` event reloads
// is the committed result. Nothing here decides geometry or connectivity.
import { computed, ref, shallowRef, watch } from "vue";
import type { EuiFieldChange, EuiFieldValue } from "@kavilgroup/engineering-ui";
import type { EuiViewport } from "@kavilgroup/engineering-ui/drawing";
import { BackendError } from "../services/backend";
import { readClipboard, writeClipboard } from "../services/native";
import type { CommandResult, ElementCatalog, FloatingScene } from "../services/types";
import { SELECT_TOOL, type EditorTool, type PlaceSource, type PlacedBlock } from "../schematic/tools";
import type { Point } from "../schematic/types";
import type { Notice, Workspace } from "./useWorkspace";

export const RENUMBER_MODES = ["All", "New elements only", "Selected elements only"] as const;
export type RenumberMode = (typeof RENUMBER_MODES)[number];

/** Field code of a VALIDATION_ERROR (`values.<code>` or `fields.<code>`). */
function errorField(error: unknown): string | null {
  if (!(error instanceof BackendError) || !error.field) return null;
  const parts = error.field.split(".");
  return parts.length > 1 ? parts.slice(1).join(".") : null;
}

function changeValue(change: EuiFieldChange): EuiFieldValue {
  return change.value;
}

export function createEditor(workspace: Workspace, notify: (notice: Notice) => void) {
  const client = workspace.client;
  const tool = ref<EditorTool>(SELECT_TOOL);
  const floating = shallowRef<FloatingScene | null>(null);
  const insertErrors = ref<Record<string, string>>({});
  const fieldErrors = ref<Record<string, string>>({});
  const sheetErrors = ref<Record<string, string>>({});
  const catalog = shallowRef<ElementCatalog | null>(null);
  const icons = shallowRef<Record<string, string>>({});
  /** Selection list images (C01) as data URLs by name, loaded on first use. */
  const images = shallowRef<Record<string, string>>({});
  const requestedImages = new Set<string>();

  async function ensureImages(fields: { selection_images?: (string | null)[] | null }[] | undefined | null) {
    const names = [
      ...new Set((fields ?? []).flatMap((field) => field.selection_images ?? []).filter((n): n is string => !!n)),
    ].filter((name) => !requestedImages.has(name));
    if (!names.length) return;
    names.forEach((name) => requestedImages.add(name));
    try {
      const svg = await client.images(names);
      const urls = { ...images.value };
      for (const [name, text] of Object.entries(svg)) urls[name] = `data:image/svg+xml,${encodeURIComponent(text)}`;
      images.value = urls;
    } catch {
      names.forEach((name) => requestedImages.delete(name));
    }
  }
  const advanced = ref(false);
  const views = new Map<string, EuiViewport>();

  const active = workspace.active;
  const placing = computed(() => (tool.value.mode === "place" ? tool.value.source : null));
  const insertType = computed(() => {
    const source = placing.value;
    return source?.kind === "element" ? (catalog.value?.types.find((t) => t.code === source.code) ?? null) : null;
  });
  /** Selected elements (result nodes excluded). */
  const selectedElements = computed(() => (active.value?.selection ?? []).filter((id) => !id.startsWith("N[")));

  function report(error: unknown, title: string) {
    notify({ tone: "danger", title, text: error instanceof Error ? error.message : String(error) });
  }

  // -- catalogue (B01, A14) ----------------------------------------------------

  async function loadCatalog() {
    try {
      const settings = await client.settings();
      advanced.value = settings.pages.Interface?.values.advanced_mode === true;
      const [types, svg] = await Promise.all([client.elementTypes(advanced.value), client.icons()]);
      catalog.value = types;
      icons.value = svg;
      void ensureImages(types.types.flatMap((type) => type.fields));
    } catch (error) {
      report(error, "Element palette unavailable");
    }
  }

  /** Advanced mode is a program setting (legacy Interface page); the palette follows it at once. */
  async function setAdvanced(value: boolean) {
    try {
      await client.setSettings({ Interface: { advanced_mode: value } });
      advanced.value = value;
      catalog.value = await client.elementTypes(value);
    } catch (error) {
      report(error, "Could not change advanced mode");
    }
  }

  // -- commands -------------------------------------------------------------------

  /** Runs one command on the active document with `if_revision`; reports failures. */
  async function run<T>(
    method: string,
    params: Record<string, unknown>,
    title: string,
    onValidation?: (error: BackendError) => boolean,
  ): Promise<CommandResult<T> | null> {
    const doc = active.value;
    if (!doc) return null;
    await workspace.settled();
    try {
      const result = await client.command<T>(doc.id, method, params, doc.state.revision);
      if (result.revision > doc.state.revision) doc.state = { ...doc.state, revision: result.revision };
      return result;
    } catch (error) {
      if (error instanceof BackendError && error.code === "STALE_REVISION") {
        notify({ tone: "warning", title: "The project changed", text: "The drawing was updated; try again." });
        await workspace.refreshActive();
      } else if (!(error instanceof BackendError && error.code === "VALIDATION_ERROR" && onValidation?.(error))) {
        report(error, title);
      }
      return null;
    }
  }

  function selectNew(result: CommandResult<{ uids?: string[]; uid?: string }> | null) {
    const value = result?.value;
    const uids = value?.uids ?? (value?.uid ? [value.uid] : []);
    if (uids.length) workspace.select(uids);
  }

  // -- tools ------------------------------------------------------------------------

  function setTool(next: EditorTool) {
    tool.value = next;
  }

  function cancel() {
    tool.value = SELECT_TOOL;
  }

  /** Palette element (B02): the floating model follows the pointer. */
  function startInsert(code: string) {
    insertErrors.value = {};
    tool.value = { mode: "place", source: { kind: "element", code, fields: {} }, orientation: "vertical", port: 0 };
  }

  function startWire() {
    tool.value = { mode: "wire", points: [] };
  }

  /** Insert-time properties (B03): kept with the tool, validated by the preview query. */
  function setInsertField(change: EuiFieldChange) {
    const t = tool.value;
    if (t.mode !== "place" || t.source.kind !== "element") return;
    const fields = { ...t.source.fields, [change.code]: changeValue(change) };
    const errors = { ...insertErrors.value };
    delete errors[change.code];
    insertErrors.value = errors;
    tool.value = { ...t, source: { ...t.source, fields }, port: 0 };
  }

  let previewToken = 0;
  async function loadFloating(source: PlaceSource, orientation: string, port: number) {
    const doc = active.value;
    if (!doc?.activeSheet) return;
    const token = ++previewToken;
    const options: Record<string, unknown> = { orientation, attachment_port: port };
    if (source.kind === "element" && Object.keys(source.fields).length) options.fields = source.fields;
    try {
      const scene = await client.floatingScene(
        doc.id,
        doc.activeSheet,
        source.kind === "element" ? { code: source.code } : { text: source.text },
        options,
      );
      if (token === previewToken) floating.value = scene;
    } catch (error) {
      if (token !== previewToken) return;
      const raw = error instanceof BackendError ? (error.field ?? "") : "";
      if (raw.startsWith("fields.")) {
        const code = raw.slice("fields.".length);
        insertErrors.value = { ...insertErrors.value, [code]: (error as Error).message };
        // Insert without the rejected value
        const t = tool.value;
        if (t.mode === "place" && t.source.kind === "element") {
          const fields = { ...t.source.fields };
          delete fields[code];
          tool.value = { ...t, source: { ...t.source, fields } };
        }
      } else if (error instanceof BackendError && error.field === "text") {
        notify({ tone: "warning", title: "Nothing to paste", text: error.message });
        cancel();
      } else {
        report(error, "Could not show the element");
        cancel();
      }
    }
  }

  watch(
    () => {
      const t = tool.value;
      const doc = active.value;
      return t.mode === "place" ? JSON.stringify([doc?.id, doc?.activeSheet, t.source, t.orientation, t.port]) : "";
    },
    (key) => {
      const t = tool.value;
      if (!key || t.mode !== "place") {
        previewToken++;
        floating.value = null;
        return;
      }
      void loadFloating(t.source, t.orientation, t.port);
    },
  );

  // Another document or sheet ends the current tool
  watch(
    () => [workspace.activeId.value, active.value?.activeSheet],
    () => cancel(),
  );

  /** Click while placing (B02, B12): the floating model becomes permanent. */
  async function place(point: Point, keep: boolean) {
    const doc = active.value;
    const t = tool.value;
    if (!doc || t.mode !== "place") return;
    const base = {
      sheet: doc.activeSheet,
      x: point[0],
      y: point[1],
      orientation: t.orientation,
      attachment_port: t.port,
    };
    let result;
    if (t.source.kind === "element") {
      const fields = Object.keys(t.source.fields).length ? { fields: t.source.fields } : {};
      result = await run<{ uids: string[] }>(
        "drawing.insert",
        { ...base, code: t.source.code, ...fields },
        "Could not insert",
      );
    } else {
      result = await run<{ uids: string[] }>("drawing.paste", { ...base, text: t.source.text }, "Could not paste");
    }
    if (!result) return;
    selectNew(result);
    if (!keep) cancel();
  }

  async function addWire(points: Point[]) {
    const doc = active.value;
    if (!doc) return;
    selectNew(await run("drawing.add_wire", { sheet: doc.activeSheet, points }, "Could not add the wire"));
  }

  async function move(uids: string[], dx: number, dy: number) {
    if (uids.length) await run("drawing.move", { uids, dx, dy }, "Could not move");
  }

  async function remove(uids = selectedElements.value) {
    if (!uids.length) return;
    if (await run("drawing.delete", { uids }, "Could not delete")) workspace.select([]);
  }

  async function rotate(uid: string) {
    await run("drawing.rotate", { uid }, "Could not rotate");
  }

  function selectAll() {
    const scene = workspace.activeScene.value;
    if (scene) workspace.select(scene.elements.map((e) => e.id));
  }

  // -- clipboard (B12) -------------------------------------------------------------

  async function copy(): Promise<boolean> {
    const doc = active.value;
    const uids = selectedElements.value;
    if (!doc || !uids.length) return false;
    try {
      const { text } = await client.copy(doc.id, uids);
      await writeClipboard(text);
      return true;
    } catch (error) {
      report(error, "Could not copy");
      return false;
    }
  }

  async function cut() {
    if (await copy()) await remove();
  }

  /** Paste becomes a floating model (legacy): placed with a click, R and C apply. */
  async function paste() {
    const text = await readClipboard();
    if (!text) {
      notify({ tone: "warning", title: "Nothing to paste" });
      return;
    }
    placeText(text);
  }

  /** Places clipboard text; `block` is the library block it comes from (ADR 0085). */
  function placeText(text: string, block?: PlacedBlock) {
    tool.value = { mode: "place", source: { kind: "paste", text, block }, orientation: "vertical", port: 0 };
  }

  // -- assemblies (B13) --------------------------------------------------------------

  async function assemble() {
    const uids = selectedElements.value;
    if (!uids.length) return;
    selectNew(await run<{ uid: string }>("drawing.assemble", { uids }, "Could not group"));
  }

  async function ungroup() {
    const scene = workspace.activeScene.value;
    const uid = selectedElements.value.find(
      (id) => scene?.elements.find((e) => e.id === id)?.code === "element_assembly",
    );
    if (uid && (await run("drawing.ungroup", { uid }, "Could not ungroup"))) workspace.select([]);
  }

  // -- properties (C01 subset for B03, B14, B17, B19) -------------------------------

  async function setFields(uids: string[], change: EuiFieldChange) {
    if (!uids.length) return;
    const errors = { ...fieldErrors.value };
    delete errors[change.code];
    fieldErrors.value = errors;
    await run(
      "drawing.set_fields",
      { uids, values: { [change.code]: changeValue(change) } },
      "Could not change",
      (error) => {
        fieldErrors.value = { ...fieldErrors.value, [errorField(error) ?? change.code]: error.message };
        return true;
      },
    );
  }

  async function setSheetField(change: EuiFieldChange) {
    const doc = active.value;
    if (!doc) return;
    const errors = { ...sheetErrors.value };
    delete errors[change.code];
    sheetErrors.value = errors;
    await run(
      "drawing.set_sheet_fields",
      { sheet: doc.activeSheet, values: { [change.code]: changeValue(change) } },
      "Could not change the sheet",
      (error) => {
        sheetErrors.value = { ...sheetErrors.value, [errorField(error) ?? change.code]: error.message };
        return true;
      },
    );
  }

  // -- sheets (B18) ----------------------------------------------------------------

  /** New sheet with the fields of the active sheet (legacy Ctrl+N). */
  async function addSheet() {
    const doc = active.value;
    if (!doc) return;
    const result = await run<{ uid: string }>(
      "drawing.add_sheet",
      { copy_from: doc.activeSheet },
      "Could not add a sheet",
    );
    if (result) {
      await workspace.refreshActive();
      await workspace.showSheet(result.value.uid);
    }
  }

  async function removeSheet(uid: string) {
    await run("drawing.remove_sheet", { sheet: uid }, "Could not delete the sheet");
  }

  async function reorderSheet(uid: string, index: number) {
    await run("drawing.reorder_sheet", { sheet: uid, index }, "Could not move the sheet");
  }

  // -- references (B15, B16) ---------------------------------------------------------

  async function renumber(mode: RenumberMode) {
    const params: Record<string, unknown> = { mode };
    if (mode === "Selected elements only") {
      if (!selectedElements.value.length) {
        notify({ tone: "warning", title: "Select the elements to renumber" });
        return false;
      }
      params.uids = selectedElements.value;
    }
    const result = await run("drawing.renumber", params, "Could not renumber");
    if (result) notify({ tone: "success", title: "Elements renumbered" });
    return !!result;
  }

  async function linkReferences(uid: string, targets: string[]) {
    const result = await run<{ reference: string }>("drawing.link_references", { uid, targets }, "Could not link");
    if (result) notify({ tone: "success", title: "References linked", text: result.value.reference });
    return !!result;
  }

  // -- view memory (B21) ---------------------------------------------------------------

  function viewFor(key: string): EuiViewport | null {
    return views.get(key) ?? null;
  }

  function rememberView(key: string, view: EuiViewport) {
    views.set(key, view);
  }

  return {
    tool,
    floating,
    catalog,
    icons,
    images,
    ensureImages,
    advanced,
    insertType,
    insertErrors,
    fieldErrors,
    sheetErrors,
    selectedElements,
    loadCatalog,
    setAdvanced,
    run,
    setTool,
    cancel,
    startInsert,
    startWire,
    setInsertField,
    place,
    addWire,
    move,
    remove,
    rotate,
    selectAll,
    copy,
    cut,
    paste,
    placeText,
    assemble,
    ungroup,
    setFields,
    setSheetField,
    addSheet,
    removeSheet,
    reorderSheet,
    renumber,
    linkReferences,
    viewFor,
    rememberView,
  };
}

export type Editor = ReturnType<typeof createEditor>;
