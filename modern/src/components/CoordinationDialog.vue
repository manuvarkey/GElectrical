<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Protection coordination view (D03-D06): the time-current plot of the
     selected protection devices, damage curves and nodes (line or ground
     protection), and per curve the element fields and curve parameters. Each
     change is one backend command; the plot is redrawn from Python's
     protection.coordination after it. The combined graph (ADR 0075) stacks
     time, let-through and peak on one current axis, with the checks of
     protection.study as strips under them. -->
<template>
  <EuiDialog
    :model-value="!!data"
    title="Coordination view"
    :width="size[0]"
    :height="size[1]"
    resizable
    @resize="(w, h) => setView('coordination_dialog', [w, h])"
    @update:model-value="(open) => !open && emit('close')"
  >
    <SplitPane
      v-if="data"
      class="coordination"
      :fraction="2 / 3"
      label="Resize the graph"
      :min-end="240"
      :collapsed="sideHidden"
    >
      <template #start>
        <div class="coordination__main">
          <div class="coordination__modes">
            <span class="coordination__radios" role="radiogroup" aria-label="View">
              <label class="eui-check">
                <input
                  type="radio"
                  name="coordination-view"
                  :checked="!combined"
                  data-testid="coordination-separate"
                  @change="emit('mode', false)"
                />Separate
              </label>
              <label class="eui-check">
                <input
                  type="radio"
                  name="coordination-view"
                  :checked="combined"
                  data-testid="coordination-combined"
                  @change="emit('mode', true)"
                />Combined
              </label>
            </span>
            <span class="coordination__divider" aria-hidden="true" />
            <span v-if="combined && hasGround(data)" class="coordination__radios" role="radiogroup" aria-label="Faults">
              <label v-for="item in FAULT_MODES" :key="item.id" class="eui-check">
                <input
                  v-model="faultChoice"
                  type="radio"
                  name="coordination-faults"
                  :value="item.id"
                  :data-tooltip="item.help"
                  :data-testid="`coordination-faults-${item.id}`"
                />{{ item.label }}
              </label>
            </span>
            <span v-if="combined && faultMode === 'line'" class="coordination__radios" role="group" aria-label="Panels">
              <label v-for="panel in optionalPanels" :key="panel.id" class="eui-check">
                <input
                  type="checkbox"
                  :checked="panel.on"
                  @change="panels = { ...panels, [panel.id]: ($event.target as HTMLInputElement).checked }"
                />{{ panel.label }}
              </label>
            </span>
            <span v-if="!combined" class="coordination__radios" role="radiogroup" aria-label="Graph">
              <label v-for="mode in modes" :key="mode.id" class="eui-check">
                <input v-model="graphId" type="radio" name="coordination-mode" :value="mode.id" />{{ mode.label }}
              </label>
            </span>
            <QBtn
              class="eui-compact coordination__curves-button"
              flat
              no-caps
              :label="hiddenCount ? `Curves (${hiddenCount} hidden)` : 'Curves'"
              icon-right="arrow_drop_down"
              :disable="!groups.length"
              data-testid="coordination-curves"
            >
              <!-- Room kept for the menu's scroll bar so it never covers the curve names -->
              <QMenu anchor="bottom left" self="top left" style="scrollbar-gutter: stable">
                <div class="coordination__curves">
                  <div class="coordination__curves-actions">
                    <QBtn class="eui-compact" flat no-caps label="Show all" @click="hidden = new Set()" />
                    <QBtn class="eui-compact" flat no-caps label="Hide all" @click="setAll(false)" />
                  </div>
                  <fieldset v-for="group in groups" :key="group.uid ?? ''" class="coordination__curve-group">
                    <legend class="eui-visually-hidden">{{ group.label }}</legend>
                    <label class="eui-check coordination__curve-element">
                      <input
                        type="checkbox"
                        :checked="groupState(group) === 'all'"
                        :indeterminate="groupState(group) === 'some'"
                        @change="setGroup(group, ($event.target as HTMLInputElement).checked)"
                      />{{ group.label }}
                    </label>
                    <div class="coordination__curve-list">
                      <label v-for="curve in group.curves" :key="curve.key" class="eui-check coordination__curve">
                        <input
                          type="checkbox"
                          :checked="!hidden.has(curve.key)"
                          @change="setCurve(curve.key, ($event.target as HTMLInputElement).checked)"
                        />{{ curve.label }}
                      </label>
                    </div>
                  </fieldset>
                </div>
              </QMenu>
            </QBtn>
            <label
              v-if="voltages.length > 1"
              class="coordination__voltage"
              data-tooltip="Voltage that the current axis is drawn for. It moves the curves, not the results."
            >
              Voltage
              <select
                class="coordination__voltage-list"
                :value="data.base_kv"
                data-testid="coordination-voltage"
                @change="emit('base', Number(($event.target as HTMLSelectElement).value))"
              >
                <option v-for="kv in voltages" :key="kv" :value="kv">{{ kv }} kV</option>
              </select>
            </label>
            <button
              type="button"
              class="eui-plain-button coordination__side-toggle"
              :aria-pressed="!sideHidden"
              :aria-label="sideHidden ? 'Show curve details' : 'Hide curve details'"
              :data-tooltip="
                sideHidden ? 'Show the curve fields and parameters' : 'Hide the curve fields and parameters'
              "
              data-testid="coordination-side-toggle"
              @click="toggleSide"
            >
              <EuiIcon name="chevron" :size="16" :class="{ 'coordination__side-icon--hidden': sideHidden }" />
              {{ sideHidden ? "Show details" : "Hide details" }}
            </button>
          </div>
          <div class="coordination__plot" data-testid="coordination-plot">
            <EuiStackedLogPlot
              v-if="combined && stacked"
              v-model:selected="selectedCheck"
              :data="stacked"
              label="Combined coordination"
              :show-title="false"
              :highlight="highlight"
              :hidden="stacked.hiddenGroups"
              :readout="readout"
              renderer="svg"
              :exportable="!!exportPdf"
              export-label="Export PDF"
              @update:hidden="setHiddenGroups"
              @export="exportPdf?.($event, 'Coordination')"
            />
            <EuiLogLogPlot
              v-else-if="plot"
              :data="plot.data"
              :hidden="plot.hidden"
              :label="plot.data.title || 'Coordination'"
              :show-title="false"
              renderer="svg"
              :exportable="!!exportPdf"
              export-label="Export PDF"
              @update:hidden="setHiddenItems"
              @export="exportPdf?.($event, plot.data.title || 'Coordination')"
            />
            <p v-else class="eui-empty coordination__empty">
              Select protection devices, cables, transformers, motors or result nodes to coordinate.
            </p>
          </div>
        </div>
      </template>
      <template #end>
        <div class="coordination__side">
          <section v-if="combined" class="coordination__checks" aria-label="Checks" data-testid="coordination-checks">
            <div class="coordination__checks-bar">
              <p class="coordination__note" role="status">{{ note }}</p>
              <button
                type="button"
                class="eui-plain-button coordination__help"
                aria-label="About the checks"
                data-testid="coordination-help"
              >
                <EuiIcon name="help" :size="16" />
                <QMenu anchor="bottom right" self="top right">
                  <dl class="coordination__help-text">
                    <template v-for="[term, text] in HELP" :key="term">
                      <dt>{{ term }}</dt>
                      <dd>{{ text }}</dd>
                    </template>
                  </dl>
                </QMenu>
              </button>
            </div>
            <div v-for="group in checkGroups" :key="group.id" class="coordination__check-group">
              <button
                type="button"
                class="eui-plain-button coordination__check-heading"
                :aria-expanded="openGroups.has(group.id)"
                @click="toggleGroup(group.id)"
              >
                <EuiIcon
                  name="chevron"
                  :size="14"
                  :class="{ 'coordination__check-chevron--open': openGroups.has(group.id) }"
                />
                <span class="coordination__check-name">{{ group.label }} ({{ group.checks.length }})</span>
                <!-- A closed group still shows that something in it does not pass -->
                <span
                  v-if="!openGroups.has(group.id) && group.status !== 'passed'"
                  class="coordination__dot"
                  :data-status="group.status"
                  role="img"
                  :aria-label="groupVerdict(group)"
                  :data-tooltip="groupVerdict(group)"
                />
              </button>
              <template v-if="openGroups.has(group.id)">
                <button
                  v-for="check in group.checks"
                  :key="checkId(check)"
                  type="button"
                  class="eui-plain-button coordination__check"
                  :aria-pressed="selectedCheck === checkId(check)"
                  :data-tooltip="checkReasons(check).join('\n\n') || undefined"
                  :data-tooltip-heading="checkName(check, study?.refs ?? {})"
                  @click="selectedCheck = selectedCheck === checkId(check) ? null : checkId(check)"
                >
                  <span class="coordination__check-name">{{ checkName(check, study?.refs ?? {}) }}</span>
                  <span class="coordination__verdict" :data-status="check.status">{{ checkVerdict(check) }}</span>
                </button>
              </template>
            </div>
          </section>
          <!-- Same dropdown as the inspector's selection fields; the chosen
               curve names itself, so the caption is for assistive technology only -->
          <label class="eui-visually-hidden" :for="`${uid}-tab`">Curve</label>
          <div class="coordination__tab-row">
            <QSelect
              v-model="tabIndex"
              class="eui-compact coordination__tab"
              dense
              outlined
              options-dense
              hide-bottom-space
              :for="`${uid}-tab`"
              :options="tabOptions"
              emit-value
              map-options
              :disable="!data.tabs.length"
              data-testid="coordination-tab"
            />
          </div>
          <!-- Only the curve's fields and parameters scroll; the curve choice stays in view -->
          <div v-if="tab" class="coordination__details">
            <EuiPropertyInspector
              v-if="tab.element.fields.length"
              :fields="tab.element.fields"
              :values="tab.element.values"
              :errors="errors"
              :label="`Fields of ${tab.title}`"
              data-testid="coordination-fields"
              @change="emit('element-change', tab.uid, $event)"
            />
            <EuiPropertyInspector
              :fields="tab.parameters.fields"
              :values="tab.parameters.values"
              :errors="parameterErrors"
              :label="`Parameters of ${tab.title}`"
              empty-label="No parameters"
              data-testid="coordination-parameters"
              @change="emit('parameter-change', tab.uid, tab.curve, $event)"
            />
          </div>
        </div>
      </template>
    </SplitPane>
    <template #actions>
      <QBtn
        flat
        no-caps
        label="Export settings…"
        :disable="!data?.tabs.length"
        data-testid="coordination-export"
        @click="emit('export')"
      />
      <span class="coordination__spacer" />
      <QBtn unelevated no-caps color="primary" label="Close" @click="emit('close')" />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, useId, watch } from "vue";
import { QBtn, QMenu, QSelect } from "quasar";
import type { EuiFieldChange } from "@kavilgroup/engineering-ui";
import { EuiLogLogPlot, EuiStackedLogPlot } from "@kavilgroup/engineering-ui/charts";
import { useChartExport } from "../chartExport";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { coordinationData, coordinationGroups, coordinationKey, itemId, type CoordinationGroup } from "../charts";
import {
  checkId,
  checkName,
  checkReadout,
  checkVerdict,
  combinedData,
  combinedGraph,
  hasGround,
  studyGroups,
  studyNote,
  studyOf,
  studyPanels,
  type FaultMode,
  type StudyGroup,
} from "../combined";
import type { Coordination, CoordinationItem, Study, StudyCheck } from "../services/types";
import SplitPane from "./SplitPane.vue";
import { setView, viewBox, viewSize } from "../viewState";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";

const props = withDefaults(
  defineProps<{
    data: Coordination | null;
    /** Combined graph with the checks; else the separate graphs. */
    combined?: boolean;
    study?: Study | null;
    errors?: Record<string, string>;
    parameterErrors?: Record<string, string>;
  }>(),
  { combined: false, study: null, errors: () => ({}), parameterErrors: () => ({}) },
);
/** Curve details pane hidden (kept with the view state). */
const sideHidden = ref(viewSize("coordination_side_hidden", 0) === 1);
function toggleSide() {
  sideHidden.value = !sideHidden.value;
  setView("coordination_side_hidden", sideHidden.value ? 1 : 0);
}

/** Saved dialog size (read when the dialog opens). */
const size = computed<[number, number]>(() => (props.data ? viewBox("coordination_dialog", [1100, 720]) : [1100, 720]));
const emit = defineEmits<{
  close: [];
  export: [];
  mode: [combined: boolean];
  base: [kv: number];
  "element-change": [uid: string, change: EuiFieldChange];
  "parameter-change": [uid: string, curve: string, change: EuiFieldChange];
}>();
const exportPdf = useChartExport();

const uid = useId();
type GraphId = "line" | "ground" | "energy" | "peak";
const graphId = ref<GraphId>("line");
const tabIndex = ref(0);
const tabOptions = computed(() => (props.data?.tabs ?? []).map((item, index) => ({ value: index, label: item.title })));

const modes = computed(() => {
  const graphs = props.data?.graphs ?? {};
  return [
    ...(graphs.line ? [{ id: "line" as const, label: "Line protection" }] : []),
    ...(graphs.ground ? [{ id: "ground" as const, label: "Ground protection" }] : []),
    ...(graphs.energy ? [{ id: "energy" as const, label: "Let-through I²t" }] : []),
    ...(graphs.peak ? [{ id: "peak" as const, label: "Cut-off peak" }] : []),
  ];
});

watch(
  () => props.data,
  (data, previous) => {
    if (!data) return;
    if (!data.graphs[graphId.value]) graphId.value = modes.value[0]?.id ?? "line";
    if (!previous || tabIndex.value >= data.tabs.length) tabIndex.value = 0;
  },
  { immediate: true },
);

/** Curves switched off in the plot (coordinationKey), kept while the view is open. */
const hidden = ref<ReadonlySet<string>>(new Set());
/** Curves listed so far: the backend's initial visibility applies once per curve. */
let seen = new Set<string>();
watch(
  () => !!props.data,
  (open) => {
    if (!open) {
      hidden.value = new Set();
      seen = new Set();
      panels.value = {};
      selectedCheck.value = null;
      groupChoice.value = {};
    }
  },
);

// -- combined view --------------------------------------------------------------------------

const voltages = computed(() => props.data?.voltages ?? []);
const FAULT_MODES = [
  { id: "line", label: "Line", help: "All faults, with the line protection." },
  { id: "ground", label: "Ground", help: "Earth faults, with the ground and the line protection." },
] as const;
const faultChoice = ref<FaultMode>("line");
/** The ground mode needs a ground protection curve in the selection. */
const faultMode = computed<FaultMode>(() => (hasGround(props.data) ? faultChoice.value : "line"));
/** The checks of the mode. A selected check of the other mode is not found in it, so it dims nothing. */
const shownStudy = computed(() => studyOf(props.study, faultMode.value));
/** Panels switched on or off by the user; the others follow the checks. */
const panels = ref<Partial<Record<"energy" | "peak", boolean>>>({});
const optionalPanels = computed(() => {
  const used = studyPanels(shownStudy.value);
  return (
    [
      ["energy", "Let-through I²t"],
      ["peak", "Cut-off peak"],
    ] as const
  )
    .filter(([id]) => props.data?.graphs[id])
    .map(([id, label]) => ({ id, label, on: panels.value[id] ?? used.has(id) }));
});
const checkGroups = computed(() => studyGroups(shownStudy.value));
const note = computed(() => studyNote(shownStudy.value, faultMode.value));
/** Groups opened or closed by the user; at first all are open. */
const groupChoice = ref<Partial<Record<StudyGroup["id"], boolean>>>({});
const openGroups = computed(
  () => new Set(checkGroups.value.filter((g) => groupChoice.value[g.id] ?? true).map((g) => g.id)),
);
function toggleGroup(id: StudyGroup["id"]) {
  // A check that is no longer listed must not keep the other curves dimmed
  if (openGroups.value.has(id) && chosen.value?.group === id) selectedCheck.value = null;
  groupChoice.value = { ...groupChoice.value, [id]: !openGroups.value.has(id) };
}
/** Verdict of the worst check of a group. */
function groupVerdict(group: StudyGroup): string {
  return checkVerdict(group.checks.find((check) => check.status === group.status)!);
}
/** Help of the combined view: what the graph shows. */
const HELP = [
  ["Bars", "Currents at which a check is met (tick), not met (cross) or not proven (question mark)."],
  ["Tinted range", "The bar of the selected check, on the graph that decides it."],
  ["Faint curves", "Above the largest fault current of the device."],
  ["Second faint curve", "Where a device above a transformer trips on an L-G fault below it."],
  ["Is", "Selectivity limit: up to this current only the lower device trips."],
  ["Ik min", "Not known for faults on the other side of a transformer."],
  ["Ground", "Earth faults with the ground and line curves of both devices. The first to act counts."],
] as const;
/** Why a check has its verdict: the reasons, and the rules that do not pass. */
function checkReasons(check: StudyCheck): string[] {
  const rules = check.rules.filter((rule) => rule.status !== "passed");
  const named = rules.map((rule) => `${rule.id} ${rule.caption}${rule.reason ? `. Missing data: ${rule.reason}` : ""}`);
  return named.length ? named : check.reason ? [check.reason] : [];
}
const selectedCheck = ref<string | null>(null);
const chosen = computed(() => shownStudy.value?.checks.find((check) => checkId(check) === selectedCheck.value));
/** The elements of the selected check; the others are dimmed. */
const highlight = computed(() => (chosen.value ? [chosen.value.device, chosen.value.element] : null));
const stacked = computed(() =>
  props.combined && props.data && combinedGraph(props.data, faultMode.value)
    ? combinedData(props.data, props.study, {
        mode: faultMode.value,
        hidden: hidden.value,
        panels: panels.value,
        open: openGroups.value,
        selected: selectedCheck.value,
      })
    : null,
);
const readout = (x: number) => (props.data ? checkReadout(chosen.value, props.data, props.study, x) : []);

const groups = computed(() => {
  const data = props.data;
  const graph = props.combined && data ? combinedGraph(data, faultMode.value) : data?.graphs[graphId.value];
  return graph ? coordinationGroups(graph, data?.labels) : [];
});
watch(
  groups,
  (list) => {
    const fresh = list.flatMap((g) => g.curves).filter((c) => !seen.has(c.key));
    for (const curve of fresh) seen.add(curve.key);
    const initial = fresh.filter((c) => c.hidden).map((c) => c.key);
    if (initial.length) update(initial, false);
  },
  { immediate: true },
);
const hiddenCount = computed(() =>
  groups.value.reduce((n, g) => n + g.curves.filter((c) => hidden.value.has(c.key)).length, 0),
);

function groupState(group: CoordinationGroup): "all" | "some" | "none" {
  const shown = group.curves.filter((c) => !hidden.value.has(c.key)).length;
  return shown === group.curves.length ? "all" : shown ? "some" : "none";
}

function update(keys: string[], visible: boolean) {
  const next = new Set(hidden.value);
  for (const key of keys) {
    if (visible) next.delete(key);
    else next.add(key);
  }
  hidden.value = next;
}

function setCurve(key: string, visible: boolean) {
  update([key], visible);
}

function setGroup(group: CoordinationGroup, visible: boolean) {
  update(
    group.curves.map((c) => c.key),
    visible,
  );
}

function setAll(visible: boolean) {
  update(
    groups.value.flatMap((g) => g.curves.map((c) => c.key)),
    visible,
  );
}

/**
 * The separate graph. A curve that is switched off stays in the legend, so that
 * a click there brings it back; those that start switched off are left out.
 */
const plot = computed(() => {
  const graph = props.data?.graphs[graphId.value];
  if (!graph) return null;
  const isOff = (item: CoordinationItem) => hidden.value.has(coordinationKey(item));
  const unused = new Set(graph.items.filter((item) => item.hidden && isOff(item)).map(coordinationKey));
  return {
    data: coordinationData(graph, unused),
    hidden: graph.items.flatMap((item, order) => (isOff(item) ? [itemId(item, order)] : [])),
  };
});
/** A legend click in the separate graph. */
function setHiddenItems(ids: string[]) {
  const items = props.data?.graphs[graphId.value]?.items ?? [];
  const keys = (off: boolean) =>
    items
      .filter(
        (item, order) => !hidden.value.has(coordinationKey(item)) === off && ids.includes(itemId(item, order)) === off,
      )
      .map(coordinationKey);
  update(keys(false), true);
  update(keys(true), false);
}
/** A legend click in the combined graph: an element with all of its curves. */
function setHiddenGroups(uids: string[]) {
  const before = stacked.value?.hiddenGroups ?? [];
  for (const group of groups.value) {
    if (group.uid === null || uids.includes(group.uid) === before.includes(group.uid)) continue;
    setGroup(group, !uids.includes(group.uid));
  }
}
const tab = computed(() => props.data?.tabs[tabIndex.value] ?? null);
</script>

<style scoped>
/* Fills the dialog, which the user can resize */
.coordination {
  height: 100%;
  min-height: 320px;
}
.coordination__main,
.coordination__side {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: var(--eui-space-2);
  min-width: 0;
  min-height: 0;
}
/* The curve choice stays at the top; the details below scroll on their own */
.coordination__side {
  overflow: hidden;
}
/* Same side room as the inspector rows below, and the same scroll bar
   gutter as the details, so the select lines up with the fields */
.coordination__tab-row {
  flex: none;
  overflow: hidden;
  scrollbar-gutter: stable;
}
.coordination__tab {
  margin: var(--eui-space-2) var(--eui-space-6) 0;
}
.coordination__details {
  flex: 1;
  min-height: 0;
  overflow: auto;
  scrollbar-gutter: stable;
}
.coordination__modes {
  display: flex;
  align-items: center;
  gap: var(--eui-space-4);
}
.coordination__radios {
  display: flex;
  gap: var(--eui-space-4);
}
.coordination__modes {
  flex-wrap: wrap;
}
.coordination__divider {
  align-self: stretch;
  border-left: var(--eui-border-width) solid var(--eui-border);
}
.coordination__voltage {
  display: inline-flex;
  align-items: center;
  gap: var(--eui-space-2);
  color: var(--eui-text-muted);
}
.coordination__voltage-list {
  height: var(--eui-control-height);
  padding: 0 var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  color: var(--eui-text);
  font: inherit;
}
.coordination__voltage-list:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.coordination__checks {
  flex: 0 1 auto;
  max-height: 55%;
  overflow: auto;
  scrollbar-gutter: stable;
  padding: var(--eui-space-2) var(--eui-space-4);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.coordination__checks-bar {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-2);
}
.coordination__help {
  margin-left: auto;
  padding: var(--eui-space-1);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.coordination__help:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.coordination__help-text {
  max-width: 320px;
  margin: 0;
  padding: var(--eui-space-4) var(--eui-space-5);
  font-size: var(--eui-font-size-small);
}
.coordination__help-text dt {
  font-weight: 600;
}
.coordination__help-text dd {
  margin: 0 0 var(--eui-space-3);
  color: var(--eui-text-muted);
}
.coordination__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--eui-text-muted);
}
.coordination__dot[data-status="warning"] {
  background: var(--eui-warning);
}
.coordination__dot[data-status="failed"],
.coordination__dot[data-status="program_error"] {
  background: var(--eui-danger);
}
.coordination__note {
  margin: var(--eui-space-1) 0;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.coordination__check-heading,
.coordination__check {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--eui-space-2);
  width: 100%;
  padding: var(--eui-space-2);
  border-radius: var(--eui-radius);
  color: var(--eui-text);
  text-align: left;
}
.coordination__check-heading {
  font-weight: 600;
}
.coordination__check {
  padding-left: calc(14px + var(--eui-space-4));
}
.coordination__check-heading:hover,
.coordination__check:hover {
  background: var(--eui-hover);
}
.coordination__check[aria-pressed="true"] {
  background: var(--eui-selection);
  box-shadow: inset 2px 0 0 var(--eui-accent);
}
.coordination__check-name {
  flex: 1;
}
.coordination__check-chevron--open {
  transform: rotate(90deg);
}
.coordination__verdict {
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  color: var(--eui-text-muted);
}
.coordination__verdict[data-status="passed"] {
  color: var(--eui-success);
}
.coordination__verdict[data-status="warning"] {
  color: var(--eui-warning);
}
.coordination__verdict[data-status="failed"],
.coordination__verdict[data-status="program_error"] {
  color: var(--eui-danger);
}
.coordination__curves-button {
  color: var(--eui-accent);
}
.coordination__curves {
  padding: var(--eui-space-3) var(--eui-space-6) var(--eui-space-5) var(--eui-space-4);
}
.coordination__curves-actions {
  display: flex;
  gap: var(--eui-space-2);
  padding-bottom: var(--eui-space-3);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.coordination__curve-group {
  display: flex;
  flex-direction: column;
  margin: var(--eui-space-4) 0 0;
  padding: 0;
  border: 0;
}
.coordination__curve-element {
  padding: var(--eui-space-2) 0;
  font-weight: 600;
}
/* Tree guides: a vertical line below the element's checkbox and a tick to
   each curve; the line stops at the last curve. */
.coordination__curve-list {
  --guide-x: 7.5px;
  --guide-indent: 22px;
}
.coordination__curve {
  position: relative;
  padding: var(--eui-space-2) 0 var(--eui-space-2) var(--guide-indent);
}
.coordination__curve::before,
.coordination__curve::after {
  content: "";
  position: absolute;
  left: var(--guide-x);
  border-color: var(--eui-border);
  border-style: solid;
  border-width: 0;
  pointer-events: none;
}
.coordination__curve::before {
  top: 0;
  bottom: 0;
  border-left-width: var(--eui-border-width);
}
.coordination__curve:last-child::before {
  bottom: 50%;
}
.coordination__curve::after {
  top: 50%;
  width: calc(var(--guide-indent) - var(--guide-x) - 4px);
  border-top-width: var(--eui-border-width);
}
.coordination__side-toggle {
  display: inline-flex;
  align-items: center;
  gap: var(--eui-space-1);
  margin-left: auto;
  padding: var(--eui-space-1) var(--eui-space-2);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.coordination__side-toggle:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.coordination__side-icon--hidden {
  transform: rotate(180deg);
}
.coordination__plot {
  flex: 1;
  min-height: 0;
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.coordination__empty {
  margin: var(--eui-space-4);
}
.coordination__spacer {
  flex: 1;
}
</style>
