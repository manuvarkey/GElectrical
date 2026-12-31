<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inspector of the earthing design workbench. Properties: the selected
     electrodes or outline, or the layout and its earth currents when nothing
     is selected. Results: those of the selected item, or of the active earth
     network; the summary of the layout is in DesignResults.vue. Values, units
     and limits come from Python. -->
<template>
  <div class="inspector">
    <EuiTabs
      v-model="tab"
      :tabs="[
        { id: 'properties', label: 'Properties' },
        { id: 'results', label: 'Results' },
      ]"
      label="Inspector"
    />
    <div v-show="tab === 'properties'" class="inspector__body" data-testid="design-properties">
      <p v-if="!layout" class="inspector__note">No layout.</p>
      <template v-else-if="fields">
        <h2 class="inspector__title">{{ title }}</h2>
        <EuiPropertyInspector
          :fields="fields.schema"
          :values="fields.values"
          :mixed="fields.mixed"
          :errors="design.errors"
          :readonly="!design.editable"
          :label="`Properties of ${title}`"
          edit-label="Soil measurements…"
          @change="onChange"
          @edit="design.measurementsOpen = true"
        />
        <p v-if="design.errors.points" class="inspector__note inspector__note--error">{{ design.errors.points }}</p>
        <PointsTable
          v-if="points"
          :points="points.points"
          :least="points.least"
          @change="design.setItems([design.selection[0]!], { points: $event }, 'points')"
        />
      </template>
      <p v-else class="inspector__note">
        {{ design.selection.length }} items selected. Select electrodes only, or a single outline, to change them.
      </p>
      <template v-if="layout && !design.selection.length && !design.newFields">
        <h3 class="inspector__heading">Earth currents</h3>
        <CurrentsTable class="inspector__table" :design="design" :layout="layout" />
      </template>
    </div>
    <div v-show="tab === 'results'" class="inspector__body" data-testid="design-results">
      <p v-if="!layout" class="inspector__note">No layout.</p>
      <p v-else-if="design.selection.length > 1" class="inspector__note">Select one item to see its results.</p>
      <template v-else>
        <h2 class="inspector__title">{{ component.title }}</h2>
        <p v-if="component.note" class="inspector__note" role="note">{{ component.note }}</p>
        <table v-if="component.rows.length" class="eui-table inspector__table" data-testid="component-results">
          <tbody>
            <tr v-for="row in component.rows" :key="row.caption">
              <th scope="row" :data-tooltip="row.tooltip">{{ row.caption }}</th>
              <td class="eui-numeric">{{ short(row.value, 4) }} {{ UNITS[row.unit] ?? row.unit }}</td>
            </tr>
          </tbody>
        </table>
        <EuiVerdict
          v-if="component.verdict"
          class="inspector__note"
          :status="component.verdict.ok ? 'pass' : 'fail'"
          data-testid="component-verdict"
        >
          {{ component.verdict.text }}
        </EuiVerdict>
        <EuiVerdict
          v-if="component.concrete"
          class="inspector__note"
          :status="component.concrete.ok === null ? 'info' : component.concrete.ok ? 'pass' : 'warning'"
          data-testid="concrete-verdict"
        >
          {{ component.concrete.text }}
        </EuiVerdict>
        <QBtn
          v-if="component.showTouch"
          class="eui-compact inspector__button"
          flat
          no-caps
          color="accent"
          label="Show the touch voltage"
          @click="design.showMap('touch')"
        />
        <p v-if="!design.selection.length" class="eui-hint inspector__note">
          Select an electrode or an outline to see its results.
        </p>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiFieldChange, EuiFieldSchema } from "@kavilgroup/engineering-ui";
import { EuiVerdict } from "@kavilgroup/engineering-ui/controls";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import CurrentsTable from "./CurrentsTable.vue";
import { short } from "./plan";
import PointsTable from "./PointsTable.vue";
import type { FieldValues, PlanPoint, ResultRow } from "./types";
import { changedValue, type EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign }>();
const tab = ref("properties");
const layout = computed(() => props.design.layout);
const UNITS: Record<string, string> = { Ohm: "Ω" };

function name(uid: string | null): string {
  return layout.value?.networks.find((item) => item.uid === uid)?.name ?? "";
}

/** Choices of an outline without an earth network. */
const ISOLATED = "isolated";
const REFERENCE = "";
function networkField(outline?: string): EuiFieldSchema {
  const networks = (layout.value?.networks ?? []).map((item) => ({ value: item.uid, caption: item.name }));
  if (outline === undefined)
    return {
      code: "network",
      type: "str",
      caption: "Earth network",
      selection_list: networks,
      tooltip: "Earth network the electrode belongs to.",
    };
  if (outline === "area")
    return {
      code: "network",
      type: "str",
      caption: "Touch voltage to",
      selection_list: [{ value: REFERENCE, caption: "Not checked" }, ...networks],
      tooltip: "Earth network whose voltage can be touched in this area.",
    };
  return {
    code: "network",
    type: "str",
    caption: "Connected to",
    selection_list: [
      ...networks,
      { value: ISOLATED, caption: "Nothing: isolated metal" },
      { value: REFERENCE, caption: "Nothing: not metal" },
    ],
    tooltip:
      "What the metal is connected to. The touch voltage is checked within 1 m of it.\nIsolated metal: takes the average voltage of the ground along it.\nNot metal: only for reference, not checked.",
  };
}

const title = computed(() => {
  const { electrodes, outlines, tool, types } = props.design;
  if (props.design.newFields) {
    const type = tool.mode === "place" ? tool.type : tool.mode === "draw" ? tool.kind : "";
    return `New ${types?.electrodes.find((item) => item.type === type)?.name.toLowerCase() ?? "electrode"}`;
  }
  if (!props.design.selection.length) return layout.value?.name ?? "";
  if (outlines.length === 1 && !electrodes.length)
    return outlines[0]!.name || props.design.types?.outlines.find((o) => o.kind === outlines[0]!.kind)?.name || "";
  const type = props.design.types?.electrodes.find((item) => item.type === electrodes[0]?.type)?.name ?? "Electrode";
  const same = electrodes.every((item) => item.type === electrodes[0]!.type);
  return electrodes.length === 1
    ? String(electrodes[0]!.values.name || type)
    : `${electrodes.length} electrodes${same ? ` (${type.toLowerCase()})` : ""}`;
});

/** Fields of the selection; null if it has no common fields. */
const fields = computed((): { schema: EuiFieldSchema[]; values: FieldValues; mixed: string[] } | null => {
  const { electrodes, outlines, selection } = props.design;
  if (!layout.value) return null;
  if (props.design.newFields) return { ...props.design.newFields, mixed: [] };
  if (!selection.length) return { schema: layout.value.field_schema, values: layout.value.values, mixed: [] };
  if (outlines.length === 1 && selection.length === 1) {
    const item = outlines[0]!;
    const kinds = (props.design.types?.outlines ?? []).map((o) => ({ value: o.kind, caption: o.name }));
    return {
      schema: [
        { code: "name", type: "str", caption: "Name" },
        { code: "kind", type: "str", caption: "Kind", selection_list: kinds },
        networkField(item.kind),
      ],
      values: { name: item.name, kind: item.kind, network: item.network ?? (item.isolated ? ISOLATED : REFERENCE) },
      mixed: [],
    };
  }
  if (outlines.length || !electrodes.length) return null;
  const first = electrodes[0]!;
  const same = electrodes.every((item) => item.type === first.type);
  const schema = same ? first.field_schema : [];
  const mixed = schema
    .filter((field) => electrodes.some((item) => item.values[field.code] !== first.values[field.code]))
    .map((field) => field.code);
  if (electrodes.some((item) => item.network !== first.network)) mixed.push("network");
  return { schema: [networkField(), ...schema], values: { ...first.values, network: first.network }, mixed };
});

const points = computed((): { points: PlanPoint[]; least: number } | null => {
  if (props.design.selection.length !== 1) return null;
  const strip = props.design.electrodes[0];
  if (strip?.points) return { points: strip.points, least: 2 };
  const outline = props.design.outlines[0];
  return outline ? { points: outline.points, least: outline.kind === "fence" ? 2 : 3 } : null;
});

function onChange(change: EuiFieldChange) {
  const { selection, outlines } = props.design;
  if (props.design.newFields) {
    props.design.setToolValue(change);
    return;
  }
  if (!selection.length) return props.design.setLayoutField(change);
  const value = changedValue(change);
  if (change.code === "network") {
    const loose = value === ISOLATED || value === REFERENCE;
    // Only an outline can be without an earth network
    return props.design.setItems(
      selection,
      loose ? { network: null, isolated: value === ISOLATED } : { network: value },
      "network",
    );
  }
  const changes = outlines.length ? { [change.code]: value } : { values: { [change.code]: value } };
  return props.design.setItems(selection, changes, change.code);
}

// The values of a new electrode are on the Properties tab
watch(
  () => !!props.design.newFields,
  (placing) => {
    if (placing) tab.value = "properties";
  },
);
// With a voltage on the plan the results of what is selected are of interest
watch(
  () => props.design.mapKind,
  (kind) => {
    if (kind) tab.value = "results";
  },
);

interface ComponentResults {
  title: string;
  note: string;
  rows: ResultRow[];
  verdict?: { ok: boolean; text: string };
  /** Can the concrete around the electrode split? Null if it cannot be checked. */
  concrete?: { ok: boolean | null; text: string };
  /** Offer the touch voltage map, to see where the value is. */
  showTouch?: boolean;
}

/** Results of the selected electrode or outline, or of the active earth network. */
const component = computed((): ComponentResults => {
  const { electrodes, outlines, network, outlineResults, outlineError, mapKind } = props.design;
  const item = layout.value!;
  const { result } = item;
  const state = !result
    ? "Not calculated yet. Draw the electrodes, then choose Calculate."
    : result.current
      ? ""
      : "The layout has changed. Run the calculation again.";
  const [outline] = outlines;
  if (outline) {
    const heading = title.value;
    if (!outline.network && !outline.isolated)
      return {
        title: heading,
        rows: [],
        note: "Only for reference, so its touch voltage is not checked. To check it, choose what it is connected to on the Properties tab.",
      };
    // Worked out after each change, without the map
    const found = outlineResults?.outlines[outline.uid];
    if (state || !found) {
      const currents = Object.values(item.currents).some((value) => value);
      return {
        title: heading,
        rows: [],
        note:
          state ||
          (!currents
            ? "Enter the earth currents of the layout, or choose a fault, to see its touch voltage."
            : outlineResults
              ? "No place within reach of it is inside the area of the calculation."
              : mapKind === "touch"
                ? props.design.mapNotice
                : outlineError || "Calculating…"),
      };
    }
    const place = `X ${found.at[0].toFixed(1)} m, Y ${found.at[1].toFixed(1)} m`;
    const { limit } = outlineResults!;
    const { ok } = found;
    return {
      title: heading,
      note: outline.network
        ? ""
        : outline.kind === "equipment"
          ? "Isolated metal. Electrical equipment must be earthed, because a fault inside it can put a much higher voltage on it."
          : "Isolated metal: an estimate for metal that is connected over its whole length and stands on the ground at regular distances.",
      rows: [
        {
          caption: "Voltage of the metal",
          value: found.metal,
          unit: "V",
          tooltip: outline.network
            ? `Voltage of ${name(outline.network)} to remote earth.`
            : "Average voltage of the ground along the outline, to remote earth.",
        },
        {
          caption: "Highest touch voltage",
          value: found.value,
          unit: "V",
          tooltip:
            outline.kind === "area"
              ? `Between metal of ${name(outline.network)} and the ground in this area, at ${place}.`
              : `Between this metal and the ground within 1 m of it, at ${place}.`,
        },
      ],
      verdict: ok === null ? undefined : { ok, text: `${ok ? "Within" : "Above"} the limit of ${short(limit)} V` },
      showTouch: mapKind !== "touch",
    };
  }
  const [electrode] = electrodes;
  if (electrode) {
    const rows = result?.electrode_results[electrode.uid] ?? [];
    const density = result?.current ? result.density : null;
    const value = density?.electrodes[electrode.uid];
    const limit = density?.limits?.[electrode.uid];
    const ok = !density?.over.includes(electrode.uid);
    const layered = props.design.layout?.soil.layer_depth != null;
    const where =
      (density?.metal[electrode.uid] === undefined ? "" : " at the edge of the backfill") +
      (layered && density ? ` in the ${density.layers[electrode.uid]} layer` : "");
    return {
      title: title.value,
      rows,
      concrete: value === undefined ? undefined : result?.concrete?.[electrode.uid],
      verdict:
        value === undefined || !limit
          ? undefined
          : { ok, text: `Current density${where} ${ok ? "within" : "above"} the limit of ${short(limit)} A/m²` },
      note:
        state ||
        (rows.length
          ? ""
          : Object.values(item.currents).some((value) => value)
            ? "Run the calculation again to see the current of each electrode."
            : "Enter the earth currents of the layout, or choose a fault, to see the current of this electrode."),
    };
  }
  return { title: name(network) || item.name, rows: (network && result?.network_results[network]) || [], note: state };
});
</script>

<style scoped>
.inspector {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.inspector__body {
  flex: 1;
  min-height: 0;
  padding-bottom: var(--eui-space-4);
  overflow: auto;
}
.inspector__title {
  margin: var(--eui-space-3) var(--eui-space-4) var(--eui-space-2);
  font-size: var(--eui-font-size);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
.inspector__heading {
  margin: var(--eui-space-4) var(--eui-space-4) var(--eui-space-1);
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
.inspector__note {
  margin: var(--eui-space-2) var(--eui-space-4);
  color: var(--eui-text-muted);
}
.inspector__note--error {
  color: var(--eui-danger);
}
.inspector__table {
  width: calc(100% - 2 * var(--eui-space-4));
  margin: 0 var(--eui-space-4);
  font-variant-numeric: tabular-nums;
}
.inspector__table th[scope="row"] {
  font-weight: 400;
  text-align: left;
}
.inspector__button {
  margin: 0 var(--eui-space-3);
}
</style>
