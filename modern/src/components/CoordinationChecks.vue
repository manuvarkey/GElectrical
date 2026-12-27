<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Checks of the combined coordination view (ADR 0075): the groups with their
     checks and verdicts, and the help. A check is selected by a click. -->
<template>
  <section class="checks" aria-label="Checks" data-testid="coordination-checks">
    <div class="checks__bar">
      <p class="checks__note" role="status">{{ note }}</p>
      <button
        type="button"
        class="eui-plain-button checks__help"
        aria-label="About the checks"
        data-testid="coordination-help"
      >
        <EuiIcon name="help" :size="16" />
        <QMenu anchor="bottom right" self="top right">
          <dl class="checks__help-text">
            <template v-for="[term, text] in HELP" :key="term">
              <dt>{{ term }}</dt>
              <dd>{{ text }}</dd>
            </template>
          </dl>
        </QMenu>
      </button>
    </div>
    <div v-for="group in groups" :key="group.id" class="checks__group">
      <button
        type="button"
        class="eui-plain-button checks__heading"
        :aria-expanded="open.has(group.id)"
        @click="emit('toggle', group.id)"
      >
        <EuiIcon name="chevron" :size="14" :class="{ 'checks__chevron--open': open.has(group.id) }" />
        <span class="checks__name">{{ group.label }} ({{ group.checks.length }})</span>
        <!-- A closed group still shows that something in it does not pass -->
        <span
          v-if="!open.has(group.id) && group.status !== 'passed'"
          class="checks__dot"
          :data-status="group.status"
          role="img"
          :aria-label="groupVerdict(group)"
          :data-tooltip="groupVerdict(group)"
        />
      </button>
      <template v-if="open.has(group.id)">
        <button
          v-for="check in group.checks"
          :key="checkId(check)"
          type="button"
          class="eui-plain-button checks__check"
          :aria-pressed="selected === checkId(check)"
          :data-tooltip="check.reasons.join('\n\n') || undefined"
          :data-tooltip-heading="checkName(check, refs)"
          @click="selected = selected === checkId(check) ? null : checkId(check)"
        >
          <span class="checks__name">{{ checkName(check, refs) }}</span>
          <span class="checks__verdict" :data-status="check.status">{{ check.verdict }}</span>
        </button>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import { QMenu } from "quasar";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { checkId, checkName, type StudyGroup } from "../combined";

defineProps<{
  groups: StudyGroup[];
  /** Groups that show their checks. */
  open: ReadonlySet<StudyGroup["id"]>;
  /** References of the elements by uid. */
  refs: Record<string, string>;
  /** What the checks stand on. */
  note: string;
}>();
const emit = defineEmits<{ toggle: [id: StudyGroup["id"]] }>();
/** Selected check (`checkId`). */
const selected = defineModel<string | null>("selected", { default: null });

/** Verdict of the worst check of a group. */
function groupVerdict(group: StudyGroup): string {
  return group.checks.find((check) => check.status === group.status)!.verdict;
}

/** Help of the combined view: what the graph shows. */
const HELP = [
  ["Bars", "Currents at which a check is met (tick), not met (cross) or not proven (question mark)."],
  ["Tinted range", "The bar of the selected check, on the graph that decides it."],
  ["Faint curves", "Above the largest fault current of the device."],
  ["Second faint curve", "Where a device above a transformer trips on a fault of one phase (L-G or L-N) below it."],
  ["Is", "Selectivity limit: up to this current only the lower device trips."],
  ["Ik min", "Not known for faults on the other side of a transformer."],
  ["Ground", "Earth faults with the ground and line curves of both devices. The first to act counts."],
] as const;
</script>

<style scoped>
.checks {
  flex: 0 1 auto;
  max-height: 55%;
  overflow: auto;
  scrollbar-gutter: stable;
  padding: var(--eui-space-2) var(--eui-space-4);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.checks__bar {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-2);
}
.checks__help {
  margin-left: auto;
  padding: var(--eui-space-1);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.checks__help:hover {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.checks__help-text {
  max-width: 320px;
  margin: 0;
  padding: var(--eui-space-4) var(--eui-space-5);
  font-size: var(--eui-font-size-small);
}
.checks__help-text dt {
  font-weight: 600;
}
.checks__help-text dd {
  margin: 0 0 var(--eui-space-3);
  color: var(--eui-text-muted);
}
.checks__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--eui-text-muted);
}
.checks__dot[data-status="warning"] {
  background: var(--eui-warning);
}
.checks__dot[data-status="failed"],
.checks__dot[data-status="program_error"] {
  background: var(--eui-danger);
}
.checks__note {
  margin: var(--eui-space-1) 0;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.checks__heading,
.checks__check {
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
.checks__heading {
  font-weight: 600;
}
.checks__check {
  padding-left: calc(14px + var(--eui-space-4));
}
.checks__heading:hover,
.checks__check:hover {
  background: var(--eui-hover);
}
.checks__check[aria-pressed="true"] {
  background: var(--eui-selection);
  box-shadow: inset 2px 0 0 var(--eui-accent);
}
.checks__name {
  flex: 1;
}
.checks__chevron--open {
  transform: rotate(90deg);
}
.checks__verdict {
  font-size: var(--eui-font-size-small);
  font-weight: 600;
  color: var(--eui-text-muted);
}
.checks__verdict[data-status="passed"] {
  color: var(--eui-success);
}
.checks__verdict[data-status="warning"] {
  color: var(--eui-warning);
}
.checks__verdict[data-status="failed"],
.checks__verdict[data-status="program_error"] {
  color: var(--eui-danger);
}
</style>
