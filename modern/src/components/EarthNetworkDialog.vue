<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Earth network editor (ADR 0047): add, rename, delete and set the
     resistance of the project's earth networks (earth electrodes). Changes
     stay in the dialog until Apply, which sends them as one change
     (earthnetworks.set, one undo entry); Python validates them. Removing a
     network disconnects the elements on it and removes its links. Earth
     links (phase 3c) join two saved networks through an impedance. -->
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
                  :readonly="!!row.layout"
                  :data-tooltip="layoutNote(row)"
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
                  :disable="!!row.layout"
                  :data-tooltip="layoutNote(row)"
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
      <h3 class="networks__heading">Earth links</h3>
      <p class="networks__intro">
        A link is a buried conductor between two earth networks that is not part of a line, such as a bond between two
        earth grids. Enter its resistance and reactance; for no impedance, use one network. Apply a new network before
        you link it.
      </p>
      <div class="networks__scroll networks__scroll--links">
        <table class="eui-table networks__table" aria-label="Earth links" data-testid="link-table">
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">From network</th>
              <th scope="col">To network</th>
              <th scope="col" class="networks__r">Resistance (Ω)</th>
              <th scope="col" class="networks__r">Reactance (Ω)</th>
              <th scope="col" class="networks__action"><span class="eui-visually-hidden">Delete</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(link, index) in linkDraft" :key="link.key" :data-uid="link.uid ?? ''">
              <td>
                <input
                  v-model="link.name"
                  class="eui-input eui-input--block"
                  :aria-label="`Name of earth link ${index + 1}`"
                  maxlength="100"
                  data-testid="link-name"
                />
              </td>
              <td>
                <select
                  v-model="link.a"
                  class="eui-input eui-input--block"
                  :aria-label="`First network of earth link ${index + 1}`"
                  data-testid="link-a"
                >
                  <option v-for="choice in choices" :key="choice.uid" :value="choice.uid">{{ choice.name }}</option>
                </select>
              </td>
              <td>
                <select
                  v-model="link.b"
                  class="eui-input eui-input--block"
                  :aria-label="`Second network of earth link ${index + 1}`"
                  data-testid="link-b"
                >
                  <option v-for="choice in choices" :key="choice.uid" :value="choice.uid">{{ choice.name }}</option>
                </select>
              </td>
              <td class="networks__r">
                <input
                  v-model.number="link.r_ohm"
                  class="eui-input eui-input--block"
                  type="number"
                  min="0"
                  step="any"
                  :aria-label="`Resistance of earth link ${index + 1} in ohm`"
                  data-testid="link-r"
                />
              </td>
              <td class="networks__r">
                <input
                  v-model.number="link.x_ohm"
                  class="eui-input eui-input--block"
                  type="number"
                  min="0"
                  step="any"
                  :aria-label="`Reactance of earth link ${index + 1} in ohm`"
                  data-testid="link-x"
                />
              </td>
              <td class="networks__action">
                <QBtn
                  class="eui-compact"
                  flat
                  dense
                  no-caps
                  color="accent"
                  label="Delete"
                  :aria-label="`Delete earth link ${index + 1}`"
                  data-testid="link-delete"
                  @click="linkDraft.splice(index, 1)"
                />
              </td>
            </tr>
            <tr v-if="!linkDraft.length">
              <td colspan="6" class="networks__empty">No earth links</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="networks__buttons">
        <QBtn
          class="eui-compact"
          flat
          no-caps
          color="accent"
          label="Add link"
          :disable="choices.length < 2"
          data-testid="link-add"
          @click="addLink"
        />
      </div>
      <template v-if="couplings?.length">
        <h3 class="networks__heading">Soil coupling</h3>
        <p class="networks__intro">
          Earth networks close to each other: a current into one also raises the voltage of the other through the soil.
          The transfer resistance is that voltage for 1 A. It is calculated in the earthing design, and the network
          analysis uses it.
        </p>
        <div class="networks__scroll networks__scroll--links">
          <table class="eui-table networks__table" aria-label="Soil coupling" data-testid="coupling-table">
            <thead>
              <tr>
                <th scope="col">Network</th>
                <th scope="col">Network</th>
                <th scope="col" class="networks__r">Transfer resistance (Ω)</th>
                <th scope="col">Layout</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in couplings" :key="`${item.a}-${item.b}`">
                <td>{{ networkName(item.a) }}</td>
                <td>{{ networkName(item.b) }}</td>
                <td class="networks__r eui-numeric">{{ Number(item.r_ohm.toPrecision(4)) }}</td>
                <td>{{ item.layout }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <p v-if="linkProblem" class="networks__error" role="status">{{ linkProblem }}</p>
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
import type { EarthLink, EarthLinkInput, EarthNetwork, EarthNetworkInput, SoilCoupling } from "../services/types";

const props = defineProps<{
  networks: EarthNetwork[] | null;
  /** Earth links between the networks (phase 3c). */
  links?: EarthLink[];
  /** Networks coupled through the soil, from the earthing design (read only). */
  couplings?: SoilCoupling[];
  /** Network to show first (the one chosen in the field the dialog was opened from). */
  start?: string;
  error?: string;
}>();
const networkName = (uid: string) => props.networks?.find((network) => network.uid === uid)?.name ?? "";
const emit = defineEmits<{ close: []; apply: [networks: EarthNetworkInput[], links: EarthLinkInput[]] }>();

interface Row {
  key: number;
  uid: string | null;
  name: string;
  r_earth: number | string;
  notes: string;
  members: number;
  layout: EarthNetwork["layout"];
}

interface LinkRow {
  key: number;
  uid: string | null;
  name: string;
  a: string;
  b: string;
  r_ohm: number | string;
  x_ohm: number | string;
  notes: string;
}

const draft = ref<Row[] | null>(null);
const linkDraft = ref<LinkRow[]>([]);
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
    layout: n.layout ?? null,
  }));
}

watch(
  () => props.networks,
  async (networks) => {
    draft.value = networks ? rows(networks) : null;
    linkDraft.value = (props.links ?? []).map((link) => ({ key: nextKey++, ...link }));
    // Focus the network the dialog was opened for
    await nextTick();
    const row = draft.value?.find((r) => r.uid && r.uid === props.start);
    if (row) inputs.get(row.key)?.focus();
  },
  { immediate: true },
);

/** Why the resistance cannot be typed: the earthing design works it out. */
function layoutNote(row: Row): string | undefined {
  if (!row.layout) return undefined;
  const state = row.layout.current ? "" : " The layout has not been calculated since its last change.";
  return `Set by the layout ${row.layout.name} of the earthing design (Design tab).${state}`;
}

function payload(): EarthNetworkInput[] {
  return (draft.value ?? []).map((row) => ({
    ...(row.uid ? { uid: row.uid } : {}),
    name: row.name.trim(),
    r_earth: Number(row.r_earth),
    notes: row.notes,
  }));
}

function linkPayload(): EarthLinkInput[] {
  return linkDraft.value.map((link) => ({
    ...(link.uid ? { uid: link.uid } : {}),
    name: link.name.trim(),
    a: link.a,
    b: link.b,
    r_ohm: Number(link.r_ohm),
    x_ohm: Number(link.x_ohm),
    notes: link.notes,
  }));
}

/** Networks a link can join: those already applied and still listed. */
const choices = computed(() =>
  (draft.value ?? [])
    .filter((row): row is Row & { uid: string } => !!row.uid)
    .map((row) => ({
      uid: row.uid,
      name: row.name || row.uid,
    })),
);

const changed = computed(() => {
  if (!draft.value || !props.networks) return false;
  const before = props.networks.map((n) => ({ uid: n.uid, name: n.name, r_earth: n.r_earth, notes: n.notes }));
  const beforeLinks = (props.links ?? []).map((l) => ({
    uid: l.uid,
    name: l.name,
    a: l.a,
    b: l.b,
    r_ohm: l.r_ohm,
    x_ohm: l.x_ohm,
    notes: l.notes,
  }));
  return (
    JSON.stringify(payload()) !== JSON.stringify(before) ||
    JSON.stringify(linkPayload()) !== JSON.stringify(beforeLinks)
  );
});

function nonNegative(value: number | string) {
  return value !== "" && Number.isFinite(Number(value)) && Number(value) >= 0;
}

/** What is wrong with the links, in plain words ("" if nothing); Python checks the rest. */
const linkProblem = computed(() => {
  const listed = new Set(choices.value.map((choice) => choice.uid));
  for (const [index, link] of linkDraft.value.entries()) {
    const which = `Earth link ${index + 1}`;
    if (!listed.has(link.a) || !listed.has(link.b)) return `${which}: choose two networks of the list.`;
    if (link.a === link.b) return `${which}: choose two different networks.`;
    if (!nonNegative(link.r_ohm) || !nonNegative(link.x_ohm)) return `${which}: enter values of 0 Ω or more.`;
    if (!Number(link.r_ohm) && !Number(link.x_ohm)) return `${which}: enter an impedance, or use one network.`;
  }
  return "";
});

/** Names given and resistances of 0 or more; Python checks the rest. */
const valid = computed(
  () => (draft.value ?? []).every((row) => row.name.trim() && nonNegative(row.r_earth)) && !linkProblem.value,
);

function membersTitle(row: Row) {
  if (!row.members) return "No element is connected";
  return row.members === 1 ? "1 element is connected" : `${row.members} elements are connected`;
}

async function add() {
  if (!draft.value) return;
  const row: Row = { key: nextKey++, uid: null, name: "", r_earth: 10, notes: "", members: 0, layout: null };
  draft.value.push(row);
  await nextTick();
  inputs.get(row.key)?.focus();
}

function remove(index: number) {
  const removed = draft.value?.splice(index, 1)[0];
  // A removed network takes its links with it, as Python does
  if (removed?.uid) linkDraft.value = linkDraft.value.filter((l) => l.a !== removed.uid && l.b !== removed.uid);
}

function addLink() {
  const [first, second] = choices.value;
  if (!first || !second) return;
  linkDraft.value.push({
    key: nextKey++,
    uid: null,
    name: "",
    a: first.uid,
    b: second.uid,
    r_ohm: 1,
    x_ohm: 0,
    notes: "",
  });
}

function apply() {
  if (draft.value && valid.value) emit("apply", payload(), linkPayload());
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
.networks__heading {
  margin: var(--eui-space-2) 0 0;
  font-size: inherit;
  font-weight: 600;
}
.networks__scroll--links {
  max-height: min(30vh, 240px);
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
