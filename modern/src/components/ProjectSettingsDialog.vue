<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Project settings (A10): the pages Information, Simulation, Earthing
     and Rules Check from Python (project.settings / project.set_settings), and Reports. The
     Information page shows how its values appear in the drawing title
     block, updated while typing. The Reports page is the report form of the
     report settings (ReportForm, ADR 0031) without the preview; Apply sends
     the page values and the report definition in one command. -->
<template>
  <FieldPagesDialog
    title="Project settings"
    :pages="pages"
    :errors="errors"
    :page-meta="pageMeta"
    :extra-pages="report ? REPORT_PAGES : []"
    :custom-changed="{ Reports: reportDirty ? 1 : 0 }"
    :extra-dirty="reportDirty"
    @close="emit('close')"
    @apply="apply"
  >
    <template #page-custom="{ page }">
      <div v-if="page === 'Reports' && report && draft" class="reports-page" data-testid="project-report">
        <p v-if="report.warning" class="eui-text-warning" role="note">{{ report.warning }}</p>
        <ReportForm v-model="draft" :settings="report" />
        <div class="reports-page__actions">
          <QBtn
            class="eui-compact"
            flat
            no-caps
            label="Reset report to defaults"
            data-testid="project-report-reset"
            @click="resetReport"
          />
          <span class="eui-hint">The report settings dialog (Analysis › Export) shows a preview.</span>
        </div>
      </div>
    </template>
    <template #page-before="{ page, values }">
      <figure v-if="page === 'Information'" class="titleblock" data-testid="titleblock-preview">
        <figcaption class="titleblock__caption">Title block preview</figcaption>
        <div class="titleblock__sheet" aria-hidden="true">
          <div class="titleblock__cell titleblock__cell--address">{{ text(values.drawing_field_address) }}</div>
          <div class="titleblock__cell">
            <span class="titleblock__key">Dept.</span>{{ text(values.drawing_field_dept) }}
          </div>
          <div class="titleblock__cell">
            <span class="titleblock__key">Tech. ref.</span>{{ text(values.drawing_field_techref) }}
          </div>
          <div class="titleblock__cell">
            <span class="titleblock__key">Created</span>{{ text(values.drawing_field_created) }}
          </div>
          <div class="titleblock__cell">
            <span class="titleblock__key">Approved</span>{{ text(values.drawing_field_approved) }}
          </div>
          <div class="titleblock__cell titleblock__cell--title">{{ text(values.project_name) }}</div>
        </div>
      </figure>
    </template>
  </FieldPagesDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import type { EuiFieldValue } from "@kavilgroup/engineering-ui";
import FieldPagesDialog, { type ExtraPage, type PageMeta, type PageValues } from "./FieldPagesDialog.vue";
import ReportForm from "./ReportForm.vue";
import type { FieldPage, ReportDefinition, ReportSettings } from "../services/types";

const props = defineProps<{
  pages: Record<string, FieldPage> | null;
  /** Report definition and its choices (report.definition); null: no Reports page. */
  report?: ReportSettings | null;
  errors?: Record<string, Record<string, string>>;
}>();
const emit = defineEmits<{ close: []; apply: [values: PageValues, report: ReportDefinition | null] }>();

const draft = ref<ReportDefinition | null>(null);
let initial = "";

watch(
  () => props.report,
  (report, previous) => {
    if (!report || previous) return;
    draft.value = copy(report.definition);
    initial = JSON.stringify(draft.value);
  },
  { immediate: true },
);

const reportDirty = computed(() => !!draft.value && JSON.stringify(draft.value) !== initial);

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function resetReport() {
  if (props.report) draft.value = copy(props.report.defaults);
}

function apply(values: PageValues) {
  emit("apply", values, reportDirty.value && draft.value ? copy(draft.value) : null);
}

const REPORT_PAGES: ExtraPage[] = [
  {
    id: "Reports",
    label: "Reports",
    icon: "file",
    description: "Cover page, sections and options of the project report",
  },
];
const pageMeta: Record<string, PageMeta> = {
  Information: { icon: "info", description: "Project name and the title block fields of every sheet" },
  Simulation: { icon: "calculate", description: "Analysis methods and grid parameters" },
  Earthing: {
    icon: "ground",
    description: "Default earthing system, touch voltage limit and disconnection times (IEC 60364-4-41)",
  },
  "Rules Check": { icon: "success", description: "Limits checked after an analysis" },
};

function text(value: EuiFieldValue | undefined) {
  return value === null || value === undefined ? "" : String(value);
}
</script>

<style scoped>
.titleblock {
  margin: var(--eui-space-2) var(--eui-space-6) var(--eui-space-3);
}
.titleblock__caption {
  margin-bottom: var(--eui-space-2);
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.titleblock__sheet {
  display: grid;
  grid-template-columns: 1.3fr 1fr 1fr;
  grid-template-rows: auto auto auto;
  border: 1.5px solid var(--eui-text);
  background: var(--eui-schematic-background);
  color: var(--eui-text);
  font-family: var(--eui-mono-font-family);
  font-size: var(--eui-font-size-small);
}
.titleblock__cell {
  min-width: 0;
  min-height: 22px;
  padding: var(--eui-space-1) var(--eui-space-2);
  border: 0.5px solid var(--eui-border);
  overflow: hidden;
  overflow-wrap: anywhere;
}
.titleblock__cell--address {
  grid-row: 1 / span 2;
  white-space: pre-line;
}
.titleblock__cell--title {
  grid-column: 1 / -1;
  font-size: var(--eui-font-size);
  font-weight: 700;
  text-align: center;
}
.titleblock__key {
  display: block;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-caption);
}
.reports-page {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  padding: var(--eui-space-2) var(--eui-space-6) var(--eui-space-4);
}
.reports-page__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--eui-space-3);
}
</style>
