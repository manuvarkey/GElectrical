<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Menu of the coordination view to show or hide curves: a check box for each
     element or node, and one for each of its curves. -->
<template>
  <QBtn
    class="eui-compact curves__button"
    flat
    no-caps
    :label="hiddenCount ? `Curves (${hiddenCount} hidden)` : 'Curves'"
    icon-right="arrow_drop_down"
    :disable="!groups.length"
    data-testid="coordination-curves"
  >
    <!-- Room kept for the menu's scroll bar so it never covers the curve names -->
    <QMenu anchor="bottom left" self="top left" style="scrollbar-gutter: stable">
      <div class="curves">
        <div class="curves__actions">
          <QBtn class="eui-compact" flat no-caps label="Show all" @click="hidden = new Set()" />
          <QBtn class="eui-compact" flat no-caps label="Hide all" @click="hideAll" />
        </div>
        <fieldset v-for="group in groups" :key="group.uid ?? ''" class="curves__group">
          <legend class="eui-visually-hidden">{{ group.label }}</legend>
          <label class="eui-check curves__element">
            <input
              type="checkbox"
              :checked="groupState(group) === 'all'"
              :indeterminate="groupState(group) === 'some'"
              @change="setGroup(group, ($event.target as HTMLInputElement).checked)"
            />{{ group.label }}
          </label>
          <div class="curves__list">
            <label v-for="curve in group.curves" :key="curve.key" class="eui-check curves__curve">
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
</template>

<script setup lang="ts">
import { computed } from "vue";
import { QBtn, QMenu } from "quasar";
import { withCurves, type CoordinationGroup } from "../charts";

const props = defineProps<{ groups: CoordinationGroup[] }>();
/** Curves switched off (`coordinationKey`). */
const hidden = defineModel<ReadonlySet<string>>("hidden", { required: true });

const hiddenCount = computed(() =>
  props.groups.reduce((n, g) => n + g.curves.filter((c) => hidden.value.has(c.key)).length, 0),
);

function groupState(group: CoordinationGroup): "all" | "some" | "none" {
  const shown = group.curves.filter((c) => !hidden.value.has(c.key)).length;
  return shown === group.curves.length ? "all" : shown ? "some" : "none";
}

function update(keys: string[], visible: boolean) {
  hidden.value = withCurves(hidden.value, keys, visible);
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

function hideAll() {
  update(
    props.groups.flatMap((g) => g.curves.map((c) => c.key)),
    false,
  );
}
</script>

<style scoped>
.curves__button {
  color: var(--eui-accent);
}
.curves {
  padding: var(--eui-space-3) var(--eui-space-6) var(--eui-space-5) var(--eui-space-4);
}
.curves__actions {
  display: flex;
  gap: var(--eui-space-2);
  padding-bottom: var(--eui-space-3);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.curves__group {
  display: flex;
  flex-direction: column;
  margin: var(--eui-space-4) 0 0;
  padding: 0;
  border: 0;
}
.curves__element {
  padding: var(--eui-space-2) 0;
  font-weight: 600;
}
/* Tree guides: a vertical line below the element's checkbox and a tick to
   each curve; the line stops at the last curve. */
.curves__list {
  --guide-x: 7.5px;
  --guide-indent: 22px;
}
.curves__curve {
  position: relative;
  padding: var(--eui-space-2) 0 var(--eui-space-2) var(--guide-indent);
}
.curves__curve::before,
.curves__curve::after {
  content: "";
  position: absolute;
  left: var(--guide-x);
  border-color: var(--eui-border);
  border-style: solid;
  border-width: 0;
  pointer-events: none;
}
.curves__curve::before {
  top: 0;
  bottom: 0;
  border-left-width: var(--eui-border-width);
}
.curves__curve:last-child::before {
  bottom: 50%;
}
.curves__curve::after {
  top: 50%;
  width: calc(var(--guide-indent) - var(--guide-x) - 4px);
  border-top-width: var(--eui-border-width);
}
</style>
