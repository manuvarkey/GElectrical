<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Inspector of the earthing design workbench. Properties: the selected
     electrodes or outline, or the layout when nothing is selected. Results:
     the summary of the layout. Values, units and limits come from Python. -->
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
    <div v-show="tab === 'properties'" class="inspector__body">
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
          data-testid="design-properties"
          @change="onChange"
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
    </div>
    <div v-show="tab === 'results'" class="inspector__body" data-testid="design-results">
      <p v-if="!layout" class="inspector__note">No layout.</p>
      <template v-else>
        <h2 class="inspector__title">{{ layout.name }}</h2>
        <p v-if="!result" class="inspector__note">Not calculated yet. Draw the electrodes, then choose Calculate.</p>
        <template v-else>
          <p v-if="!result.current" class="inspector__note inspector__note--warning" role="note">
            The layout has changed since these results. Run the calculation again.
          </p>
          <h3 class="inspector__heading">Earth resistances</h3>
          <table class="eui-table inspector__table" data-testid="design-resistances">
            <thead>
              <tr>
                <th scope="col">Earth network</th>
                <th scope="col" class="eui-numeric" data-tooltip="Resistance of the earth network to remote earth.">
                  R (Ω)
                </th>
                <th
                  scope="col"
                  class="eui-numeric"
                  data-tooltip="Voltage of the earth network to remote earth with the earth currents below."
                >
                  UE (V)
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(uid, index) in result.networks" :key="uid">
                <th scope="row">
                  <span class="inspector__swatch" :style="{ background: networkColor(layout, uid) }" />{{ name(uid) }}
                </th>
                <td class="eui-numeric">{{ short(result.r[index]![index], 4) }}</td>
                <td class="eui-numeric">{{ short(result.voltages?.[uid]) }}</td>
              </tr>
            </tbody>
          </table>
          <template v-if="pairs.length">
            <h3
              class="inspector__heading"
              data-tooltip="Voltage that 1 A in one earth network causes in the other one through the soil."
            >
              Transfer resistances
            </h3>
            <table class="eui-table inspector__table" data-testid="design-transfer">
              <tbody>
                <tr v-for="pair in pairs" :key="pair.key">
                  <th scope="row">{{ pair.names }}</th>
                  <td class="eui-numeric">{{ short(pair.value, 3) }} Ω</td>
                </tr>
              </tbody>
            </table>
          </template>
        </template>
        <h3 class="inspector__heading">Earth currents</h3>
        <CurrentsTable class="inspector__table" :design="design" :layout="layout" />
        <h3 class="inspector__heading">Permissible voltages</h3>
        <table class="eui-table inspector__table">
          <tbody>
            <tr>
              <th scope="row">Touch voltage</th>
              <td class="eui-numeric">{{ short(layout.limits.touch) }} V</td>
            </tr>
            <tr>
              <th scope="row">Step voltage</th>
              <td class="eui-numeric">
                {{ layout.limits.step === null ? "No limit" : `${short(layout.limits.step)} V` }}
              </td>
            </tr>
          </tbody>
        </table>
        <p class="inspector__note">
          {{ layout.values.limit }}, fault duration {{ layout.values.fault_time }} s. Choose Touch voltage or Step
          voltage on the Design tab to compare them with the plan.
        </p>
        <template v-if="result">
          <h3 class="inspector__heading">Calculation</h3>
          <p class="inspector__note">
            Uniform soil of {{ short(layout.rho) }} Ω·m, {{ result.elements }} elements.
            <template v-if="result.check !== null">
              With elements of twice the size the resistances differ by up to
              {{ short(100 * result.check, 2) }} %.
            </template>
          </p>
          <p v-if="!result.check_ok" class="inspector__note inspector__note--warning" role="note">
            The result still depends on the element size (more than {{ 100 * result.check_limit }} %). Use a smaller
            element size.
          </p>
          <p v-if="pairs.length" class="inspector__note">
            The network analysis uses the earth resistances, but not the transfer resistances: there, each earth network
            is independent of the others.
          </p>
        </template>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { EuiFieldChange, EuiFieldSchema } from "@kavilgroup/engineering-ui";
import { EuiPropertyInspector } from "@kavilgroup/engineering-ui/inspectors";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import CurrentsTable from "./CurrentsTable.vue";
import { networkColor, short } from "./plan";
import PointsTable from "./PointsTable.vue";
import type { FieldValues, PlanPoint } from "./types";
import { changedValue, type EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign }>();
const tab = ref("properties");
const layout = computed(() => props.design.layout);
const result = computed(() => layout.value?.result ?? null);

function name(uid: string | null): string {
  return layout.value?.networks.find((item) => item.uid === uid)?.name ?? "";
}

const NOT_CONNECTED = "";
function networkField(outline?: string): EuiFieldSchema {
  const networks = (layout.value?.networks ?? []).map((item) => ({ value: item.uid, caption: item.name }));
  return {
    code: "network",
    type: "str",
    caption: outline === undefined ? "Earth network" : outline === "area" ? "Touch voltage to" : "Connected to",
    selection_list:
      outline === undefined ? networks : [{ value: NOT_CONNECTED, caption: "Not connected" }, ...networks],
    tooltip:
      outline === undefined
        ? "Earth network the electrode belongs to."
        : outline === "area"
          ? "Earth network whose voltage can be touched in this area."
          : "Earth network the metal is connected to. The touch voltage is checked within 1 m of it.",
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
      values: { name: item.name, kind: item.kind, network: item.network ?? NOT_CONNECTED },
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
  if (change.code === "network")
    return props.design.setItems(selection, { network: value === NOT_CONNECTED ? null : value }, "network");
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

/** Transfer resistance of each pair of earth networks. */
const pairs = computed(() => {
  const { networks, r } = result.value ?? { networks: [], r: [] };
  return networks.flatMap((a, i) =>
    networks.slice(i + 1).map((b, k) => ({
      key: `${a}|${b}`,
      names: `${name(a)} – ${name(b)}`,
      value: r[i]![i + 1 + k]!,
    })),
  );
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
.inspector__note--warning {
  color: var(--eui-warning);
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
.inspector__swatch {
  display: inline-block;
  width: 10px;
  height: 10px;
  margin-right: var(--eui-space-2);
  border-radius: 50%;
}
</style>
