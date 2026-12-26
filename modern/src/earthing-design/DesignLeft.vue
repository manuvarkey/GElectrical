<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Left panel of the earthing design workbench: earth networks of the layout
     and the electrodes and outlines to draw, and the list of layouts. -->
<template>
  <div class="left">
    <EuiTabs
      v-model="tab"
      :tabs="[
        { id: 'elements', label: 'Elements' },
        { id: 'layouts', label: 'Layouts' },
      ]"
      label="Left panel"
    />
    <div v-show="tab === 'elements'" class="left__body">
      <section aria-label="Earth networks of the layout">
        <h3 class="left__heading">Earth networks</h3>
        <ul class="left__list" data-testid="layout-networks">
          <li v-for="item in design.layout?.networks ?? []" :key="item.uid" class="left__row">
            <button
              type="button"
              class="left__item"
              :class="{ 'left__item--active': item.uid === design.network }"
              :aria-pressed="item.uid === design.network"
              data-tooltip="New electrodes belong to the active earth network."
              @click="design.setNetwork(item.uid)"
            >
              <span class="left__swatch" :style="{ background: networkColor(design.layout!, item.uid) }" />
              <span class="left__name">{{ item.name }}</span>
              <span class="left__value">{{ short(item.r_earth) }} Ω</span>
            </button>
            <button
              type="button"
              class="left__action"
              :aria-label="`Remove ${item.name} from the layout`"
              data-tooltip="Remove from the layout. Its electrodes are deleted; the earth network stays in the project with its last resistance."
              :disabled="!design.editable"
              @click="design.removeNetwork(item.uid)"
            >
              <EuiIcon name="trash" :size="14" />
            </button>
          </li>
        </ul>
        <p v-if="design.layout && !design.layout.networks.length" class="eui-hint left__hint">
          No earth network in this layout yet.
        </p>
        <select
          v-if="design.layout && design.list?.free_networks.length"
          class="eui-input eui-input--block left__add"
          aria-label="Add an earth network to the layout"
          data-testid="layout-add-network"
          value=""
          :disabled="!design.editable"
          @change="onAdd"
        >
          <option value="" disabled>+ Add an earth network</option>
          <option v-for="item in design.list.free_networks" :key="item.uid" :value="item.uid">{{ item.name }}</option>
        </select>
        <QBtn
          v-else-if="design.layout"
          class="eui-compact"
          flat
          no-caps
          color="accent"
          label="Earth networks…"
          @click="emit('networks')"
        />
      </section>
      <section aria-label="Electrodes">
        <h3 class="left__heading">Electrodes</h3>
        <ul class="left__list">
          <li v-for="item in design.types?.electrodes ?? []" :key="item.type">
            <button
              type="button"
              class="left__item"
              :class="{ 'left__item--active': electrodeActive(item.type) }"
              :aria-pressed="electrodeActive(item.type)"
              :data-tooltip="item.tooltip"
              :data-testid="`draw-${item.type}`"
              :disabled="!design.layout || !design.editable"
              @click="design.startElectrode(item.type)"
            >
              <EuiIcon :name="item.icon as EuiIconName" :size="22" />
              <span class="left__name">{{ item.name }}</span>
            </button>
          </li>
        </ul>
      </section>
      <section aria-label="Outlines">
        <h3 class="left__heading">Outlines</h3>
        <ul class="left__list">
          <li v-for="item in design.types?.outlines ?? []" :key="item.kind">
            <button
              type="button"
              class="left__item"
              :class="{ 'left__item--active': outlineActive(item.kind) }"
              :aria-pressed="outlineActive(item.kind)"
              :data-tooltip="OUTLINE_TOOLTIPS[item.kind]"
              :data-testid="`draw-${item.kind}`"
              :disabled="!design.layout || !design.editable"
              @click="design.startOutline(item.kind)"
            >
              <OutlineSymbol :symbol="item.symbol" :size="22" :style="{ color: outlineColor(item.kind) }" />
              <span class="left__name">{{ item.name }}</span>
            </button>
          </li>
        </ul>
      </section>
      <!-- Lines of the voltages along them, kept for the report -->
      <section v-if="design.layout" aria-label="Lines">
        <h3 class="left__heading">Lines</h3>
        <ul class="left__list" data-testid="layout-lines">
          <li v-for="item in design.layout.lines" :key="item.uid" class="left__row">
            <button
              type="button"
              class="left__item"
              :class="{ 'left__item--active': item.uid === design.profileUid }"
              data-tooltip="Show the voltages along this line. The report prints them too."
              @click="design.showLine(item.uid)"
            >
              <EuiIcon name="voltage-profile" :size="16" />
              <span class="left__name">{{ item.name }}</span>
            </button>
            <button
              type="button"
              class="left__action"
              :aria-label="`Remove ${item.name}`"
              data-tooltip="Remove the line from the layout and the report."
              :disabled="!design.editable"
              @click="design.removeLine(item.uid)"
            >
              <EuiIcon name="trash" :size="14" />
            </button>
          </li>
        </ul>
        <p v-if="!design.layout.lines.length" class="eui-hint left__hint">
          Choose Along a line on the Design tab, draw a line and keep it for the report.
        </p>
      </section>
    </div>
    <nav v-show="tab === 'layouts'" class="left__body" aria-label="Layouts">
      <QBtn
        class="eui-compact left__new"
        flat
        no-caps
        color="accent"
        label="New layout"
        data-testid="layout-add"
        :disable="!design.editable"
        @click="design.addLayout()"
      />
      <ol class="left__list">
        <li v-for="item in design.list?.layouts ?? []" :key="item.uid" class="left__row">
          <button
            type="button"
            class="left__item"
            :class="{ 'left__item--active': item.uid === design.layout?.uid }"
            :aria-current="item.uid === design.layout?.uid ? 'page' : undefined"
            @click="design.showLayout(item.uid)"
          >
            <EuiIcon name="sheet" :size="16" />
            <span class="left__name">{{ item.name }}</span>
            <span class="left__value">{{ item.current ? "Calculated" : item.solved ? "Out of date" : "" }}</span>
          </button>
          <button
            type="button"
            class="left__action"
            :aria-label="`Copy ${item.name}`"
            data-tooltip="Copy the layout. The copy gets new earth networks, because an earth network is in one layout only."
            @click="design.addLayout(item.uid)"
          >
            <EuiIcon name="copy" :size="14" />
          </button>
          <button
            type="button"
            class="left__action"
            :aria-label="`Delete ${item.name}`"
            data-tooltip="Delete the layout. Its earth networks stay in the project with their last resistance."
            @click="design.removeLayout(item.uid)"
          >
            <EuiIcon name="trash" :size="14" />
          </button>
        </li>
      </ol>
    </nav>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { QBtn } from "quasar";
import { EuiIcon, type EuiIconName } from "@kavilgroup/engineering-ui/icons";
import { EuiTabs } from "@kavilgroup/engineering-ui/navigation";
import OutlineSymbol from "./OutlineSymbol.vue";
import { networkColor, outlineColor, short } from "./plan";
import type { EarthingDesign } from "./useEarthingDesign";

const props = defineProps<{ design: EarthingDesign }>();
const emit = defineEmits<{ networks: [] }>();
const tab = ref("elements");
const OUTLINE_TOOLTIPS: Record<string, string> = {
  building: "Draw the outline of a building corner by corner",
  equipment: "Draw the outline of equipment corner by corner",
  fence: "Draw a fence point by point. A click on its first point closes it",
  area: "Draw an area in which the touch voltage is checked everywhere",
};

function electrodeActive(type: string): boolean {
  const t = props.design.tool;
  return (t.mode === "place" && t.type === type) || (t.mode === "draw" && t.what === "strip" && t.kind === type);
}
function outlineActive(kind: string): boolean {
  const t = props.design.tool;
  return t.mode === "draw" && t.what === "outline" && t.kind === kind;
}
function onAdd(event: Event) {
  const select = event.target as HTMLSelectElement;
  if (select.value) void props.design.addNetwork(select.value);
  select.value = "";
}
</script>

<style scoped>
.left {
  display: flex;
  flex-direction: column;
  min-height: 100%;
}
.left__body {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-4);
  padding: var(--eui-space-2);
}
.left__body > section + section {
  padding-top: var(--eui-space-3);
  border-top: var(--eui-border-width) solid var(--eui-border);
}
.left__heading {
  margin: var(--eui-space-1) var(--eui-space-1) var(--eui-space-2);
  font-size: var(--eui-font-size);
  font-weight: 600;
  line-height: var(--eui-line-height);
}
.left__hint {
  margin: 0 var(--eui-space-1) var(--eui-space-2);
}
/* A dashed frame: a list of things to add, not a choice */
.left__add {
  margin-top: var(--eui-space-2);
  border-style: dashed;
  background-color: transparent;
}
.left__list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.left__row {
  display: flex;
  align-items: center;
}
.left__new {
  align-self: flex-start;
}
.left__item {
  display: flex;
  flex: 1;
  align-items: center;
  gap: var(--eui-space-3);
  width: 100%;
  min-width: 0;
  min-height: var(--eui-row-height);
  padding: 1px var(--eui-space-2);
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.left__item:hover:not(:disabled) {
  background: var(--eui-hover);
}
.left__item:disabled,
.left__action:disabled {
  opacity: 0.38;
  cursor: default;
}
.left__item--active,
.left__item--active:hover:not(:disabled) {
  background: var(--eui-selection);
}
.left__item:focus-visible,
.left__action:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.left__name {
  flex: 1;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.left__value {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
}
.left__swatch {
  flex: none;
  width: 12px;
  height: 12px;
  border-radius: 50%;
}
.left__action {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: 0;
  border-radius: var(--eui-radius);
  background: transparent;
  color: var(--eui-icon);
  cursor: pointer;
}
.left__action:hover:not(:disabled) {
  background: var(--eui-hover);
}
</style>
