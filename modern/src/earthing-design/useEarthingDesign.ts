// SPDX-License-Identifier: GPL-3.0-or-later
// State of the earthing design workbench (ADR 0080): the layout shown, the
// selection, the active earth network, the tool and the voltage map. Python
// owns the layouts; they are read again whenever the project changes.
import { computed, reactive, ref, shallowRef, watch } from "vue";
import type { EuiFieldChange, EuiRibbonTab, EuiStatusItem, EuiTableRow } from "@kavilgroup/engineering-ui";
import type { EuiViewport } from "@kavilgroup/engineering-ui/drawing";
import { BackendError } from "../services/backend";
import { backgroundJob, type BackgroundJob } from "../composables/backgroundJob";
import type { Editor } from "../composables/useEditor";
import type { Notice, Workspace } from "../composables/useWorkspace";
import { earthingDesignClient } from "./client";
import { gridStep, SELECT, short, turned, type PlanTool } from "./plan";
import { designRibbonTab } from "./ribbon";
import { setView, viewSize } from "../viewState";
import type {
  DesignTypes,
  ElementMesh,
  FaultList,
  FieldValues,
  FloatingElectrode,
  LayoutDetail,
  LayoutList,
  MapKind,
  PlanPoint,
  OutlineTouch,
  VoltageMap,
  VoltageProfile,
} from "./types";

/** View state of one project. */
interface DocumentView {
  layout: string | null;
  network: string | null;
}

export interface PlanHandle {
  fit(): void;
  zoomStep(direction: 1 | -1): void;
  focus(): void;
}

const MAP_COMMAND = "design-map-";

/** Value of a change of a field: the number, the text or the check mark. */
export function changedValue(change: EuiFieldChange): string | boolean | number {
  return change.number ?? change.value;
}

export function createEarthingDesign(workspace: Workspace, editor: Editor, notify: (notice: Notice) => void) {
  const api = earthingDesignClient(workspace.client);
  /** The workbench is shown in place of the schematic. */
  const active = ref(false);
  const types = shallowRef<DesignTypes | null>(null);
  const list = shallowRef<LayoutList | null>(null);
  const layout = shallowRef<LayoutDetail | null>(null);
  /** Earth faults of the last analysis with currents in the earth networks of the layout. */
  const faults = shallowRef<FaultList | null>(null);
  const selection = ref<string[]>([]);
  const tool = ref<PlanTool>(SELECT);
  const errors = ref<Record<string, string>>({});
  const views = reactive(new Map<string, DocumentView>());
  const planViews = new Map<string, EuiViewport>();
  /** Copied items (Ctrl+C) of the layout shown. */
  const copied = ref<string[]>([]);
  /** Voltage shown over the plan; null for the plan alone. */
  const mapKind = ref<MapKind | null>(null);
  /** Map of the surface potential or the touch voltage, when it is shown. */
  const shownMap = shallowRef<VoltageMap | null>(null);
  /** Map of the step voltage, always worked out: *Checks* needs its highest value. */
  const stepMap = shallowRef<VoltageMap | null>(null);
  const stepError = ref("");
  const map = computed(() => (mapKind.value === "step" ? stepMap.value : shownMap.value));
  const mapError = ref("");
  /** Line drawn on the plan for the voltages along it, the line of the layout it is (if kept), and those voltages. */
  const profileLine = shallowRef<[PlanPoint, PlanPoint] | null>(null);
  const profileUid = ref<string | null>(null);
  const profile = shallowRef<VoltageProfile | null>(null);
  /** The results panel over the drawing is open (a voltage opens it too). */
  const summary = ref(false);
  const grid = ref(viewSize("design_grid", 1) === 1);
  const lines = ref(viewSize("design_lines", 1) === 1);
  /** The lower soil layer is shown in the 3D view. */
  const soilLayers = ref(viewSize("design_soil", 1) === 1);
  watch(soilLayers, (value) => setView("design_soil", value ? 1 : 0));
  watch(grid, (value) => setView("design_grid", value ? 1 : 0));
  watch(lines, (value) => setView("design_lines", value ? 1 : 0));
  // Plain outlines (thin lines only) are a setting of their own for the plan alone and for the plan with colours of
  // a result over it, where they are on unless turned off: fillings and names would hide the colours
  const plainAlone = ref(viewSize("design_plain", 0) === 1);
  const plainOverResults = ref(viewSize("design_plain_results", 1) === 1);
  watch(plainAlone, (value) => setView("design_plain", value ? 1 : 0));
  watch(plainOverResults, (value) => setView("design_plain_results", value ? 1 : 0));
  /** Asks whether the network analysis, which used the old earth resistances, is to run again. */
  const askAnalysis = ref(false);
  /** The 3D view is shown in place of the plan. */
  const space = ref(false);
  /** Current density of the elements of the calculation, in the 3D view. */
  const showDensity = ref(false);
  const mesh = shallowRef<ElementMesh | null>(null);
  /** Colours of a result are drawn: a voltage, or the current density in the 3D view. */
  const colored = computed(() => !!mapKind.value || (space.value && showDensity.value));
  const plain = computed(() => (colored.value ? plainOverResults.value : plainAlone.value));
  const dataOpen = ref(false);
  /** The window of the soil measurements, and the errors of its values. */
  const measurementsOpen = ref(false);
  const measurementErrors = ref<Record<string, string>>({});
  const plan = shallowRef<PlanHandle | null>(null);
  const pointer = shallowRef<PlanPoint | null>(null);
  const pointerValue = ref<number | null>(null);
  const zoom = ref(1);
  const scale = ref(0.1);

  const doc = workspace.active;
  const session = computed(() => doc.value?.id ?? null);
  const editable = computed(() => list.value?.editable ?? false);
  /** Earth network that new electrodes belong to. */
  const network = computed(() => {
    const chosen = views.get(session.value ?? "")?.network;
    const networks = layout.value?.networks ?? [];
    return networks.find((item) => item.uid === chosen)?.uid ?? networks[0]?.uid ?? null;
  });
  const electrodes = computed(() => layout.value?.electrodes.filter((e) => selection.value.includes(e.uid)) ?? []);
  const outlines = computed(() => layout.value?.outlines.filter((o) => selection.value.includes(o.uid)) ?? []);
  const viewKey = computed(() => `${session.value}:${layout.value?.uid ?? ""}`);

  function failed(error: unknown, title: string) {
    notify({ tone: "danger", title, text: error instanceof Error ? error.message : String(error) });
  }

  // -- loading ---------------------------------------------------------------------

  let token = 0;
  async function load() {
    const id = session.value;
    if (!active.value || !id) return;
    const mine = ++token;
    try {
      types.value ??= await api.types(id);
      const layouts = await api.layouts(id);
      const wanted = views.get(id)?.layout;
      const uid = layouts.layouts.find((item) => item.uid === wanted)?.uid ?? layouts.layouts[0]?.uid;
      const [detail, found] = uid ? await Promise.all([api.layout(id, uid), api.faults(id, uid)]) : [null, null];
      if (mine !== token || id !== session.value) return;
      list.value = layouts;
      if (detail?.uid !== layout.value?.uid) reset();
      layout.value = detail;
      faults.value = found;
      const present = new Set([...(detail?.electrodes ?? []), ...(detail?.outlines ?? [])].map((item) => item.uid));
      selection.value = selection.value.filter((item) => present.has(item));
      copied.value = copied.value.filter((item) => present.has(item));
      // The items of a copy that is not put down yet can have moved, for example by undo
      const start = tool.value.mode === "move" && tool.value.copy ? firstPoint(tool.value.uids) : undefined;
      if (start) setTool({ ...(tool.value as Extract<typeof tool.value, { mode: "move" }>), start });
    } catch (error) {
      if (mine === token) failed(error, "Could not show the earthing design");
    }
  }
  function reset() {
    selection.value = [];
    copied.value = [];
    tool.value = SELECT;
    errors.value = {};
    measurementsOpen.value = false;
    measurementErrors.value = {};
    shownMap.value = null;
    mapError.value = "";
    profileLine.value = null;
    profileUid.value = null;
    profile.value = null;
  }
  watch(
    // New analysis results come without a new revision
    () => [active.value, session.value, doc.value?.state.revision, doc.value?.results] as const,
    ([, id], previous) => {
      // Another project: nothing of the last one stays on the screen meanwhile
      if (previous && previous[1] !== id) {
        layout.value = null;
        faults.value = null;
        list.value = null;
        reset();
      }
      void load();
    },
  );
  watch(selection, () => (errors.value = {}));

  function remember(change: Partial<DocumentView>) {
    const id = session.value;
    if (id) views.set(id, { ...(views.get(id) ?? { layout: null, network: null }), ...change });
  }

  function showLayout(uid: string) {
    remember({ layout: uid });
    void load();
  }

  function setNetwork(uid: string) {
    remember({ network: uid });
  }

  // -- commands --------------------------------------------------------------------

  /** Runs a command on the layout shown. `field`: an error of a value is shown at this field of the inspector. */
  async function run<T>(method: string, params: Record<string, unknown>, title: string, field?: string) {
    const uid = layout.value?.uid;
    errors.value = {};
    return editor.run<T>(`earthing_design.${method}`, uid ? { layout: uid, ...params } : params, title, (error) => {
      if (!field) return false;
      errors.value = { [field]: error.message };
      return true;
    });
  }

  async function addLayout(copyFrom?: string) {
    const result = await editor.run<string>(
      "earthing_design.add_layout",
      copyFrom ? { copy_from: copyFrom } : {},
      "Could not add a layout",
    );
    if (result) showLayout(result.value);
  }

  async function removeLayout(uid: string) {
    await editor.run("earthing_design.remove_layout", { layout: uid }, "Could not delete the layout");
  }

  async function addNetwork(uid: string) {
    if (await run("add_network", { network: uid }, "Could not add the earth network")) setNetwork(uid);
  }

  async function removeNetwork(uid: string) {
    await run("remove_network", { network: uid }, "Could not remove the earth network");
  }

  async function setLayoutValue(code: string, value: string | boolean | number) {
    await run("set_layout", { values: { [code]: value } }, "Could not change", code);
  }
  const setLayoutField = (change: EuiFieldChange) => setLayoutValue(change.code, changedValue(change));

  // Soil measurements. A reading can be entered before the answer to the one before it has come: the commands wait for
  // each other, because each one names the revision it changes
  let measuring: Promise<unknown> = Promise.resolve();
  function changeMeasurements(
    params: Record<string, unknown>,
    errorsOf: (error: BackendError) => Record<string, string>,
  ) {
    const next = measuring.then(async () => {
      const uid = layout.value?.uid;
      if (!uid) return;
      measurementErrors.value = {};
      const title = "Could not change the soil measurements";
      await editor.run("earthing_design.set_measurements", { layout: uid, ...params }, title, (error) => {
        measurementErrors.value = errorsOf(error);
        return true;
      });
    });
    measuring = next;
    return next;
  }
  const setMeasurementField = (change: EuiFieldChange) =>
    changeMeasurements({ values: { [change.code]: changedValue(change) } }, (error) => ({
      [change.code]: error.message,
    }));
  /** All readings after an edit of the table. The errors are shown at their cells. */
  const setReadings = (readings: EuiTableRow[]) =>
    changeMeasurements({ readings }, (error) => {
      const { errors: cells } = (error.details ?? {}) as { errors?: Record<string, string> };
      return cells ?? { readings: error.message };
    });

  /** Sets the soil of the layout to the two layers found from the measurements. */
  async function useMeasurements() {
    await measuring;
    if (await run("use_measurements", {}, "Could not use the soil measurements")) measurementsOpen.value = false;
  }

  async function setCurrent(uid: string, value: number) {
    const currents = { ...layout.value?.currents, [uid]: value };
    if (!value) delete currents[uid];
    await run("set_layout", { currents }, "Could not change the earth current");
  }

  /** Earth currents of a fault of the analysis (its node), or typed ones, which start with the values shown. */
  async function setCurrentSource(node: string) {
    if (node) await run("use_fault", { node }, "Could not use the currents of the fault");
    else await run("set_layout", { currents: layout.value?.currents ?? {} }, "Could not change the earth currents");
  }

  async function setItems(uids: string[], changes: Record<string, unknown>, field?: string) {
    await run("set", { uids, changes }, "Could not change", field);
  }

  async function addItems(items: { electrodes?: object[]; outlines?: object[] }) {
    const result = await run<string[]>("add", items, "Could not add it to the layout");
    if (result) selection.value = result.value;
    return !!result;
  }

  async function remove() {
    if (selection.value.length) await run("delete", { uids: selection.value }, "Could not delete");
  }

  async function rotate() {
    if (tool.value.mode === "place") {
      const values = turned({ values: floating.value?.values ?? {} });
      if (values) setTool({ ...tool.value, values: { ...tool.value.values, ...values } });
    } else if (electrodes.value.length === 1) {
      const values = turned(electrodes.value[0]!);
      if (values) await setItems([electrodes.value[0]!.uid], { values });
    }
  }

  async function drop(uids: string[], dx: number, dy: number, copy: boolean) {
    if (!copy) {
      if (dx || dy) await run("move", { uids, dx, dy }, "Could not move");
      return;
    }
    // Copies of electrodes of one earth network go to the active one
    const source = layout.value?.electrodes.filter((e) => uids.includes(e.uid)) ?? [];
    const single = new Set(source.map((e) => e.network)).size === 1;
    const result = await run<string[]>(
      "copy",
      { uids, dx, dy, network: single ? network.value : null },
      "Could not copy",
    );
    if (result) selection.value = result.value;
  }

  // -- tools -----------------------------------------------------------------------

  /** The electrode that is being placed, at (0, 0). */
  const floating = shallowRef<FloatingElectrode | null>(null);
  let floatingToken = 0;
  /** Type and typed values of the new electrode (points that are added to a strip change neither). */
  function newElectrode() {
    const t = tool.value;
    if (t.mode === "place") return [t.type, t.values] as const;
    return t.mode === "draw" && t.what === "strip" ? ([t.kind, t.values] as const) : ([null, null] as const);
  }
  watch(newElectrode, async ([type, values], [previous]) => {
    const mine = ++floatingToken;
    if (previous !== type) floating.value = null;
    if (!type || !session.value) return;
    try {
      const placed: FieldValues = types.value?.electrodes.find((item) => item.type === type)?.drawn
        ? {}
        : { x: 0, y: 0 };
      const shape = await api.shape(session.value, type, { ...values, ...placed });
      if (mine !== floatingToken) return;
      floating.value = shape;
      errors.value = {};
    } catch (error) {
      // The last correct shape stays; the wrong value is marked
      if (mine !== floatingToken) return;
      const field = error instanceof BackendError ? error.field?.split(".").pop() : undefined;
      errors.value = { [field ?? ""]: error instanceof Error ? error.message : String(error) };
    }
  });

  /** Values of the last electrode of each type, offered for the next one. */
  const lastValues = new Map<string, FieldValues>();

  function setTool(next: PlanTool) {
    tool.value = next;
  }

  function cancel() {
    tool.value = SELECT;
    errors.value = {};
  }

  function needsNetwork(): boolean {
    if (network.value) return false;
    notify({
      tone: "warning",
      title: "Add an earth network to the layout first",
      text: "Electrodes belong to an earth network. Choose one under Earth networks in the left panel.",
    });
    return true;
  }

  /** Starts placing or drawing an electrode (or stops, when it is chosen again). */
  function startElectrode(type: string) {
    space.value = false; // drawing is on the plan
    const current = tool.value;
    if (current.mode === "place" && current.type === type) return cancel();
    if (current.mode === "draw" && current.what === "strip" && type === "strip") return cancel();
    if (!layout.value || needsNetwork()) return;
    selection.value = [];
    errors.value = {};
    const values = { ...lastValues.get(type) };
    tool.value = types.value?.electrodes.find((item) => item.type === type)?.drawn
      ? { mode: "draw", what: "strip", kind: type, points: [], values }
      : { mode: "place", type, values };
    plan.value?.focus();
  }

  function startOutline(kind: string) {
    space.value = false;
    const current = tool.value;
    if (current.mode === "draw" && current.what === "outline" && current.kind === kind) return cancel();
    if (!layout.value) return;
    selection.value = [];
    errors.value = {};
    tool.value = { mode: "draw", what: "outline", kind, points: [], values: {} };
    plan.value?.focus();
  }

  /** Fields of the electrode that is being placed or drawn. Its name comes later, its place from the pointer. */
  const newFields = computed(() => {
    const item = floating.value;
    if (!item || tool.value.mode === "select" || tool.value.mode === "move") return null;
    return {
      schema: item.field_schema.filter((field) => !["name", "x", "y"].includes(field.code)),
      values: item.values,
    };
  });

  /** A value typed while an electrode is placed or drawn. */
  function setToolValue(change: EuiFieldChange) {
    const current = tool.value;
    if (current.mode !== "place" && current.mode !== "draw") return;
    const values = { ...current.values, [change.code]: changedValue(change) };
    tool.value = { ...current, values };
  }

  async function place([x, y]: PlanPoint, again: boolean) {
    const current = tool.value;
    if (current.mode !== "place") return;
    // The checked values, or those typed if the click comes before the answer of the backend
    const values = { ...(floating.value?.values ?? current.values) };
    delete values.name; // each electrode has its own name
    lastValues.set(current.type, values);
    if (!again) cancel();
    await addItems({ electrodes: [{ type: current.type, network: network.value, values: { ...values, x, y } }] });
  }

  async function finishDrawing(points: PlanPoint[]) {
    const current = tool.value;
    if (current.mode !== "draw") return;
    if (current.what === "profile") {
      if (points.length === 2) {
        profileLine.value = [points[0]!, points[1]!];
        profileUid.value = null;
      }
      cancel();
      return;
    }
    const least = current.what === "strip" || current.kind === "fence" ? 2 : 3;
    if (points.length < least) return;
    const { kind } = current;
    const values = { ...(floating.value?.values ?? current.values) };
    const done =
      current.what === "strip"
        ? await addItems({ electrodes: [{ type: kind, network: network.value, values, points }] })
        : // Metal of a building, a fence or equipment is normally connected to the earth network below it, but only
          // the user knows. Until a network is chosen, a fence and equipment are checked as isolated metal
          await addItems({ outlines: [{ kind, name: "", network: null, points }] });
    if (!done) return;
    if (current.what === "strip") lastValues.set(kind, values);
    cancel();
  }

  /** The point of the first of these items, by which a copy of them is put down. */
  function firstPoint(uids: string[]): PlanPoint | undefined {
    const electrode = layout.value?.electrodes.find((e) => uids.includes(e.uid));
    if (!electrode) return layout.value?.outlines.find((o) => uids.includes(o.uid))?.points[0];
    const line = electrode.shape.lines[0];
    return line ? [line[0], line[1]] : [electrode.shape.plates[0]![0]![0], electrode.shape.plates[0]![0]![1]];
  }

  function paste() {
    const start = firstPoint(copied.value);
    if (!start) return;
    space.value = false;
    selection.value = [];
    tool.value = { mode: "move", uids: [...copied.value], start, copy: true };
    plan.value?.focus();
  }

  // -- calculation and maps ----------------------------------------------------------

  /** Finished calculations. One of an unchanged layout changes no data, but puts the elements in memory. */
  const solves = ref(0);

  async function solve() {
    const id = session.value;
    const uid = layout.value?.uid;
    if (!id || !uid) return;
    await workspace.runJob("Earthing calculation", () => api.solve(id, uid), {
      finished: async (job) => {
        const result = await api.jobResult<{ applied: boolean }>(id, job);
        solves.value++;
        if (result.applied) {
          notify({ tone: "success", title: "Earth resistances calculated" });
          summary.value = true;
          const analysis = (await workspace.client.state(id)).analysis;
          askAnalysis.value = !!analysis?.completed && analysis.stale;
        } else
          notify({
            tone: "warning",
            title: "The layout changed during the calculation",
            text: "The result was not used. Run the calculation again.",
          });
      },
    });
  }

  /** Runs the network analysis with its last settings, then takes the new currents of the fault of the layout. */
  async function runAnalysis() {
    askAnalysis.value = false;
    const id = session.value;
    const uid = layout.value?.uid;
    if (!id || !uid) return;
    await workspace.rerunAnalysis(async () => {
      const fault = (await api.layout(id, uid)).fault;
      if (fault?.current !== false) return;
      const listed = (await api.faults(id, uid)).faults.some((item) => item.node === fault.node);
      if (listed && layout.value?.uid === uid) await setCurrentSource(fault.node);
      else
        notify({
          tone: "warning",
          title: `The analysis has no earth current for the fault at ${fault.name}`,
          text: "The earth currents of the layout are still the old ones. Choose another fault.",
        });
    });
  }

  function showMap(kind: MapKind | null) {
    mapKind.value = kind;
    if (kind) summary.value = true;
  }
  function closeResults() {
    summary.value = false;
    mapKind.value = null;
  }

  /** What a map depends on; it is worked out again when this changes. Null: it cannot be worked out. */
  function mapKeyOf(kind: MapKind): string | null {
    const item = layout.value;
    if (!active.value || !item?.result?.current) return null;
    if (!Object.values(item.currents).some((value) => value)) return null;
    const { map_margin, map_steps } = item.values;
    return JSON.stringify([
      item.uid,
      kind,
      item.currents,
      item.fault,
      item.electrodes.map((e) => [e.network, e.shape]),
      item.outlines.map((o) => [o.kind, o.network, o.isolated, o.points]),
      kind === "touch" ? network.value : null,
      [item.soil, item.values.element_size, item.values.limit, item.limits, item.duration],
      [map_margin, map_steps],
    ]);
  }
  const mapKey = computed(() => (mapKind.value && mapKind.value !== "step" ? mapKeyOf(mapKind.value) : null));
  let shownKey: string | null = null;
  watch(
    () => [mapKey.value, !!doc.value?.job] as const,
    ([key, busy]) => {
      if (key !== shownKey) shownMap.value = null;
      if (!key || busy || key === shownKey) {
        if (!key) shownKey = null;
        return;
      }
      shownKey = key;
      void loadMap(key);
    },
  );
  async function loadMap(key: string) {
    const id = session.value!;
    const uid = layout.value!.uid;
    const kind = mapKind.value!;
    mapError.value = "";
    await workspace.runJob(
      types.value?.maps.find((item) => item.kind === kind)?.name ?? "Voltage",
      () => api.map(id, uid, kind, network.value),
      {
        finished: async (job) => {
          const result = await api.jobResult<VoltageMap>(id, job);
          if (mapKey.value === key) shownMap.value = result;
        },
        stopped: (message) => {
          mapError.value = message ?? "The calculation was cancelled. Choose the voltage again to repeat it.";
        },
      },
    );
  }

  // The step voltage map takes some seconds, so it is worked out in the background after each change. Everything else
  // goes first: the job is cancelled when another one starts, and starts again after it
  const stepKey = computed(() => mapKeyOf("step"));
  const STEP_DELAY = 300; // ms: changes that follow each other quickly, and the job for the outlines, go first
  let stepJob: BackgroundJob<VoltageMap> | null = null;
  let stepTimer: ReturnType<typeof setTimeout> | undefined;
  let stepDone: string | null = null;
  watch(
    () => [stepKey.value, !!doc.value?.job] as const,
    ([key, busy]) => {
      clearTimeout(stepTimer);
      stepJob?.cancel();
      stepJob = null;
      if (key !== stepDone) {
        stepDone = null;
        stepMap.value = null;
        stepError.value = "";
      }
      if (key && !busy && key !== stepDone) stepTimer = setTimeout(() => void loadStep(key), STEP_DELAY);
    },
  );
  async function loadStep(key: string) {
    const id = session.value!;
    const uid = layout.value!.uid;
    const job = backgroundJob<VoltageMap>(workspace.client, id, () => api.map(id, uid, "step", null));
    stepJob = job;
    try {
      const result = await job.done;
      if (stepJob !== job || !result) return;
      stepMap.value = result;
    } catch (error) {
      if (stepJob !== job) return;
      stepError.value = error instanceof Error ? error.message : String(error);
    }
    stepJob = null;
    stepDone = key; // a failure is tried again after the next change
  }

  // Highest touch voltage of each outline that is checked, worked out after each change without the map. The touch
  // voltage map gives the same values, so they are taken from it while it is shown
  const outlineTouch = shallowRef<OutlineTouch | null>(null);
  const outlineError = ref("");
  const outlineKey = computed(() => {
    const item = layout.value;
    if (!active.value || !item?.result?.current) return null;
    if (!Object.values(item.currents).some((value) => value)) return null;
    if (!item.outlines.some((o) => o.network || o.isolated)) return null;
    return JSON.stringify([
      item.uid,
      item.result.hash,
      item.currents,
      item.outlines.map((o) => [o.kind, o.network, o.isolated, o.points]),
      [item.limits, item.duration, item.values.map_margin, item.extent],
    ]);
  });
  let outlineShown: string | null = null;
  watch(
    () => [outlineKey.value, !!doc.value?.job, mapKind.value === "touch"] as const,
    ([key, busy, touchShown]) => {
      if (key !== outlineShown) outlineTouch.value = null;
      // The touch voltage map brings these results with it
      if (!key || busy || key === outlineShown || touchShown) {
        if (!key) outlineShown = null;
        return;
      }
      outlineShown = key;
      void loadOutlines(key);
    },
  );
  async function loadOutlines(key: string) {
    const id = session.value!;
    const uid = layout.value!.uid;
    outlineError.value = "";
    await workspace.runJob("Touch voltage of the outlines", () => api.outlines(id, uid), {
      finished: async (job) => {
        const result = await api.jobResult<OutlineTouch>(id, job);
        if (outlineKey.value === key) outlineTouch.value = result;
      },
      stopped: (message) => {
        // Tried again after the next change
        outlineShown = null;
        outlineError.value = message ?? "The calculation was cancelled.";
      },
    });
  }
  /** Touch voltage results of the outlines, from the touch voltage map while it is shown. */
  const outlineResults = computed((): OutlineTouch | null => {
    if (mapKind.value === "touch") return map.value && { outlines: map.value.outlines, limit: map.value.limit };
    return outlineTouch.value;
  });

  // Voltages along a line drawn on the plan (profileLine, profile). They are worked out again when the layout or its
  // currents change
  const profileError = ref("");
  function startProfile() {
    space.value = false; // the line is drawn on the plan
    const current = tool.value;
    if (current.mode === "draw" && current.what === "profile") return cancel();
    if (!layout.value) return;
    errors.value = {};
    tool.value = { mode: "draw", what: "profile", kind: "profile", points: [], values: {} };
    plan.value?.focus();
  }
  function closeProfile() {
    profileLine.value = null;
    profileUid.value = null;
    profile.value = null;
  }
  /** Shows the voltages along a line kept in the layout. */
  function showLine(uid: string) {
    const found = layout.value?.lines.find((item) => item.uid === uid);
    if (!found) return;
    space.value = false;
    profileLine.value = found.points;
    profileUid.value = uid;
  }
  /** Keeps the line shown in the layout under `name`, so that the report prints it. */
  async function saveProfile(name: string) {
    const points = profileLine.value;
    if (!points) return;
    const result = await run<string[]>("add", { lines: [{ name, points }] }, "Could not keep the line");
    if (result) profileUid.value = result.value[0] ?? null;
  }
  async function removeLine(uid: string) {
    if (!(await run("delete", { uids: [uid] }, "Could not remove the line"))) return;
    if (profileUid.value === uid) closeProfile();
  }
  async function renameLine(uid: string, name: string) {
    await run("set", { uids: [uid], changes: { name } }, "Could not rename the line");
  }
  const profileKey = computed(() => {
    const item = layout.value;
    const points = profileLine.value;
    if (!active.value || !points || !item?.result?.current) return null;
    if (!Object.values(item.currents).some((value) => value)) return null;
    return JSON.stringify([item.uid, item.result.hash, item.currents, points, item.limits]);
  });
  let profileShown: string | null = null;
  watch(
    () => [profileKey.value, !!doc.value?.job] as const,
    ([key, busy]) => {
      if (key !== profileShown) profile.value = null;
      if (!key || busy || key === profileShown) {
        if (!key) profileShown = null;
        return;
      }
      profileShown = key;
      void loadProfile(key);
    },
  );
  async function loadProfile(key: string) {
    const id = session.value!;
    const uid = layout.value!.uid;
    const [start, end] = profileLine.value!;
    profileError.value = "";
    await workspace.runJob("Voltages along the line", () => api.profile(id, uid, start, end), {
      finished: async (job) => {
        const result = await api.jobResult<VoltageProfile>(id, job);
        if (profileKey.value === key) profile.value = result;
      },
      stopped: (message) => {
        profileShown = null;
        profileError.value = message ?? "The calculation was cancelled. Draw the line again to repeat it.";
      },
    });
  }
  /** Why no voltages along the line are shown. */
  const profileNotice = computed(() => {
    const item = layout.value;
    if (!profileLine.value || !item) return "";
    if (!item.result) return "Run the calculation to see the voltages.";
    if (!item.result.current) return "The layout has changed. Run the calculation again.";
    if (!Object.values(item.currents).some((value) => value))
      return "Enter the earth current of at least one earth network.";
    return profile.value ? "" : profileError.value || "Calculating…";
  });

  /** Why no voltage is shown, for the panel over the plan. */
  const mapNotice = computed(() => {
    const item = layout.value;
    if (!mapKind.value || !item) return "";
    if (!item.result) return "Run the calculation to see the voltages.";
    if (!item.result.current) return "The layout has changed. Run the calculation again.";
    if (!Object.values(item.currents).some((value) => value))
      return "Enter the earth current of at least one earth network.";
    const problem = mapKind.value === "step" ? stepError.value : mapError.value;
    return map.value ? "" : problem || "Calculating…";
  });

  // Elements and electrode currents for the 3D view. They are known only while the solution is in memory: after a
  // project is opened they need a new calculation
  watch(
    () => [space.value, layout.value, map.value, stepMap.value, solves.value] as const,
    async ([shown, item]) => {
      const id = session.value;
      if (!shown || !id || !item?.result?.current) {
        mesh.value = null;
        return;
      }
      const found = await api.mesh(id, item.uid).catch(() => null);
      if (layout.value === item) mesh.value = found;
    },
  );

  // -- shell -----------------------------------------------------------------------

  const ribbon = computed<EuiRibbonTab>(() =>
    designRibbonTab({
      connected: workspace.connected.value,
      running: !!doc.value?.job,
      editable: editable.value,
      types: types.value,
      list: list.value,
      layout: layout.value,
      selected: selection.value.length,
      copied: copied.value.length,
      map: mapKind.value,
      results: summary.value,
      space: space.value,
      grid: grid.value,
      lines: lines.value,
      soil: soilLayers.value,
      density: space.value && showDensity.value,
      plain: plain.value,
      profile: tool.value.mode === "draw" && tool.value.what === "profile",
    }),
  );

  /** A command of the ribbon or a shortcut; true if it was for this workbench. */
  function command(id: string): boolean {
    if (!active.value) return false;
    if (id.startsWith(MAP_COMMAND)) {
      // The button of the map that is shown turns it off
      const kind = id.slice(MAP_COMMAND.length) as MapKind;
      showMap(mapKind.value === kind ? null : kind);
    } else
      switch (id) {
        case "design-3d":
          space.value = !space.value;
          break;
        case "design-density":
          // A result of the 3D view: from the plan it opens the 3D view with it
          if (space.value && showDensity.value) showDensity.value = false;
          else {
            showDensity.value = true;
            space.value = true;
            summary.value = true;
          }
          break;
        case "design-profile":
          // The dialog is modeless: a new line can be drawn while it shows the last one, and replaces it
          startProfile();
          break;
        case "design-plain":
          if (colored.value) plainOverResults.value = !plainOverResults.value;
          else plainAlone.value = !plainAlone.value;
          break;
        case "design-data":
          dataOpen.value = true;
          break;
        case "design-solve":
          void solve();
          break;
        case "design-new-layout":
          void addLayout();
          break;
        case "design-results":
          if (summary.value) closeResults();
          else summary.value = true;
          break;
        case "design-soil":
          soilLayers.value = !soilLayers.value;
          break;
        case "design-grid":
          grid.value = !grid.value;
          break;
        case "design-lines":
          lines.value = !lines.value;
          break;
        case "copy":
        case "design-copy":
          copied.value = [...selection.value];
          break;
        case "paste":
        case "design-paste":
          paste();
          break;
        case "delete":
        case "design-delete":
          void remove();
          break;
        case "rotate":
          void rotate();
          break;
        case "select-all":
          selection.value = [...(layout.value?.electrodes ?? []), ...(layout.value?.outlines ?? [])].map((i) => i.uid);
          break;
        case "zoom-in":
          plan.value?.zoomStep(1);
          break;
        case "zoom-out":
          plan.value?.zoomStep(-1);
          break;
        case "zoom-fit":
          plan.value?.fit();
          break;
        // Commands of the schematic that have no meaning here
        case "cut":
        case "wire":
        case "group":
        case "ungroup":
        case "add-sheet":
          break;
        default:
          return false;
      }
    return true;
  }

  function select(id: string, value: string): boolean {
    if (id === "design-layout") showLayout(value);
    else return id === "design-module";
    return true;
  }

  const statusItems = computed<EuiStatusItem[]>(() => {
    const count = selection.value.length;
    const items: EuiStatusItem[] = [{ id: "selection", text: count ? `${count} selected` : "Nothing selected" }];
    const result = layout.value?.result;
    if (layout.value)
      items.push({
        id: "results",
        text: !result
          ? "Not calculated"
          : result.current
            ? "Earth resistances current"
            : "Earth resistances out of date",
        tone: !result ? "neutral" : result.current ? "success" : "warning",
        icon: !result ? "info" : result.current ? "check" : "warning",
      });
    if (pointerValue.value !== null && map.value)
      items.push({ id: "value", text: `${map.value.name} ${short(pointerValue.value)} V`, align: "end" });
    if (pointer.value)
      items.push({
        id: "coords",
        text: `X ${pointer.value[0].toFixed(2)} m  Y ${pointer.value[1].toFixed(2)} m`,
        align: "end",
      });
    if (!space.value) items.push({ id: "grid", text: `Grid ${gridStep(scale.value) / 1000} m`, align: "end" });
    items.push({ id: "zoom", text: `${Math.round(zoom.value * 100)} %`, align: "end" });
    return items;
  });

  return reactive({
    active,
    types,
    list,
    layout,
    faults,
    editable,
    selection,
    electrodes,
    outlines,
    network,
    tool,
    floating,
    newFields,
    errors,
    mapKind,
    map,
    mapNotice,
    stepKey,
    stepMap,
    stepError,
    summary,
    showMap,
    closeResults,
    grid,
    lines,
    soilLayers,
    askAnalysis,
    runAnalysis,
    dataOpen,
    measurementsOpen,
    measurementErrors,
    space,
    showDensity,
    plain,
    mesh,
    outlineResults,
    outlineError,
    profileLine,
    profileUid,
    profile,
    showLine,
    saveProfile,
    removeLine,
    renameLine,
    profileNotice,
    closeProfile,
    plan,
    pointer,
    pointerValue,
    zoom,
    scale,
    viewKey,
    ribbon,
    statusItems,
    command,
    select,
    showLayout,
    addLayout,
    removeLayout,
    setNetwork,
    addNetwork,
    removeNetwork,
    setLayoutField,
    setMeasurementField,
    setReadings,
    useMeasurements,
    setLayoutValue,
    setCurrent,
    setCurrentSource,
    setItems,
    remove,
    rotate,
    drop,
    place,
    finishDrawing,
    startElectrode,
    startOutline,
    setTool,
    setToolValue,
    cancel,
    solve,
    viewFor: (key: string) => planViews.get(key) ?? null,
    rememberView: (key: string, view: EuiViewport) => void planViews.set(key, view),
  });
}

export type EarthingDesign = ReturnType<typeof createEarthingDesign>;
