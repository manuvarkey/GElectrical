<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Earth network editor (ADR 0047): add, rename, delete and set the
     resistance of the project's earth networks (earth electrodes). Changes
     stay in the dialog until Apply, which sends them as one change
     (earthnetworks.set, one undo entry); Python validates them. Removing a
     network disconnects the elements on it. -->
<template>
  <EuiDialog
    :model-value="!!networks"
    title="Earth networks"
    :width="760"
    @update:model-value="(open) => !open && emit('close')"
  >
    <div v-if="draft" class="networks">
      <p class="networks__intro">
        An earth network is one earth electrode or group of electrodes, with its resistance to remote earth. Elements
        connect to it through their earth fields. 0 Ω is an ideal earth.
      </p>
      <div class="networks__scroll">
        <table class="eui-table networks__table" aria-label="Earth networks" data-testid="network-table">
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col" class="networks__r">Resistance (Ω)</th>
              <th scope="col">Notes</th>
              <th scope="col" class="networks__count">Elements</th>
              <th scope="col" class="networks__action"><span class="eui-visually-hidden">Delete</span></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(row, index) in draft"
              :key="row.key"
              :class="{ 'networks__row--start': row.uid && row.uid === start }"
              :data-uid="row.uid ?? ''"
            >
              <td>
                <input
                  :ref="(el) => setRowInput(row.key, el)"
                  v-model="row.name"
                  class="eui-input eui-input--block"
                  :aria-label="`Name of earth network ${index + 1}`"
                  maxlength="100"
                  data-testid="network-name"
                />
              </td>
              <td class="networks__r">
                <input
                  v-model.number="row.r_earth"
                  class="eui-input eui-input--block"
                  type="number"
                  min="0"
                  step="any"
                  :aria-label="`Resistance of ${row.name || 'earth network ' + (index + 1)} in ohm`"
                  data-testid="network-r"
                />
              </td>
              <td>
                <input
                  v-model="row.notes"
                  class="eui-input eui-input--block"
                  :aria-label="`Notes on ${row.name || 'earth network ' + (index + 1)}`"
                  maxlength="2000"
                  data-testid="network-notes"
                />
              </td>
              <td class="networks__count" :title="membersTitle(row)">{{ row.members }}</td>
              <td class="networks__action">
                <QBtn
                  class="eui-compact"
                  flat
                  dense
                  no-caps
                  color="accent"
                  label="Delete"
                  :aria-label="`Delete ${row.name || 'earth network ' + (index + 1)}`"
                  data-testid="network-delete"
                  @click="remove(index)"
                />
              </td>
            </tr>
            <tr v-if="!draft.length">
              <td colspan="5" class="networks__empty">No earth networks</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="networks__buttons">
        <QBtn class="eui-compact" flat no-caps color="accent" label="Add" data-testid="network-add" @click="add" />
      </div>
      <p v-if="error" class="networks__error" role="alert">{{ error }}</p>
    </div>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('close')" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Apply"
        :disable="!changed || !valid"
        data-testid="networks-apply"
        @click="apply"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import type { EarthNetwork, EarthNetworkInput } from "../services/types";

const props = defineProps<{
  networks: EarthNetwork[] | null;
  /** Network to show first (the one chosen in the field the dialog was opened from). */
  start?: string;
  error?: string;
}>();
const emit = defineEmits<{ close: []; apply: [networks: EarthNetworkInput[]] }>();

interface Row {
  key: number;
  uid: string | null;
  name: string;
  r_earth: number | string;
  notes: string;
  members: number;
}

const draft = ref<Row[] | null>(null);
let nextKey = 0;
const inputs = new Map<number, HTMLInputElement>();

function setRowInput(key: number, el: unknown) {
  if (el instanceof HTMLInputElement) inputs.set(key, el);
  else inputs.delete(key);
}

function rows(networks: EarthNetwork[]): Row[] {
  return networks.map((n) => ({
    key: nextKey++,
    uid: n.uid,
    name: n.name,
    r_earth: n.r_earth,
    notes: n.notes,
    members: n.members.length,
  }));
}

watch(
  () => props.networks,
  async (networks) => {
    draft.value = networks ? rows(networks) : null;
    // Focus the network the dialog was opened for
    await nextTick();
    const row = draft.value?.find((r) => r.uid && r.uid === props.start);
    if (row) inputs.get(row.key)?.focus();
  },
  { immediate: true },
);

function payload(): EarthNetworkInput[] {
  return (draft.value ?? []).map((row) => ({
    ...(row.uid ? { uid: row.uid } : {}),
    name: row.name.trim(),
    r_earth: Number(row.r_earth),
    notes: row.notes,
  }));
}

const changed = computed(() => {
  if (!draft.value || !props.networks) return false;
  const before = props.networks.map((n) => ({ uid: n.uid, name: n.name, r_earth: n.r_earth, notes: n.notes }));
  return JSON.stringify(payload()) !== JSON.stringify(before);
});

/** Names given and resistances of 0 or more; Python checks the rest. */
const valid = computed(() =>
  (draft.value ?? []).every(
    (row) => row.name.trim() && row.r_earth !== "" && Number.isFinite(Number(row.r_earth)) && Number(row.r_earth) >= 0,
  ),
);

function membersTitle(row: Row) {
  if (!row.members) return "No element is connected";
  return row.members === 1 ? "1 element is connected" : `${row.members} elements are connected`;
}

async function add() {
  if (!draft.value) return;
  const row: Row = { key: nextKey++, uid: null, name: "", r_earth: 10, notes: "", members: 0 };
  draft.value.push(row);
  await nextTick();
  inputs.get(row.key)?.focus();
}

function remove(index: number) {
  draft.value?.splice(index, 1);
}

function apply() {
  if (draft.value && valid.value) emit("apply", payload());
}
</script>

<style scoped>
.networks {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
}
.networks__intro {
  margin: 0;
  color: var(--eui-text-muted);
}
.networks__scroll {
  max-height: min(55vh, 440px);
  overflow: auto;
}
.networks__table {
  width: 100%;
}
.networks__table td {
  vertical-align: middle;
}
.networks__r {
  width: 9rem;
}
.networks__count {
  width: 5rem;
  text-align: right;
}
.networks__action {
  width: 1%;
  white-space: nowrap;
}
.networks__row--start {
  background: var(--eui-selection);
}
.networks__empty {
  color: var(--eui-text-muted);
  text-align: center;
}
.networks__buttons {
  display: flex;
  gap: var(--eui-space-2);
}
.networks__error {
  margin: 0;
  color: var(--eui-danger);
}
</style>
