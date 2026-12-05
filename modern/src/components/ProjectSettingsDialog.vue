<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Project settings (A10): the pages Information, Simulation, Reports and
     Rules Check from Python (project.settings / project.set_settings). The
     Information page shows how its values appear in the drawing title
     block, updated while typing. The Reports page is the report form of the
     report settings (ReportForm, ADR 0031) without the preview; Apply sends
     the page values and the report definition in one command. -->
<template>
  <FieldPagesDialog
    ref="dialog"
    title="Project settings"
    :pages="pages"
    :errors="errors"
    :page-meta="pageMeta"
    :custom-pages="report ? ['Reports'] : []"
    :custom-changed="{ Reports: reportDirty ? 1 : 0 }"
    :extra-dirty="reportDirty"
    @close="emit('close')"
    @apply="apply"
  >
    <template #page-custom="{ page, valuesOf }">
      <div v-if="page === 'Reports' && report && draft" class="reports-page" data-testid="project-report">
        <p v-if="report.warning" class="eui-text-warning" role="note">{{ report.warning }}</p>
        <ReportForm
          v-model="draft"
          v-model:include-graphs="includeGraphs"
          :settings="report"
          :logo="String(valuesOf('Information').drawing_field_logo ?? '')"
          logo-action="Change logo…"
          @edit-logo="dialog?.showPage('Information')"
        />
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
import FieldPagesDialog, { type PageMeta, type PageValues } from "./FieldPagesDialog.vue";
import ReportForm from "./ReportForm.vue";
import type { FieldPage, ReportDefinition, ReportSettings } from "../services/types";

export interface ReportChange {
  definition: ReportDefinition;
  include_graphs: boolean;
}

const props = defineProps<{
  pages: Record<string, FieldPage> | null;
  /** Report definition and options (report.definition); null: the Reports page shows its fields. */
  report?: ReportSettings | null;
  errors?: Record<string, Record<string, string>>;
}>();
const emit = defineEmits<{ close: []; apply: [values: PageValues, report: ReportChange | null] }>();

const dialog = ref<InstanceType<typeof FieldPagesDialog> | null>(null);
const draft = ref<ReportDefinition | null>(null);
const includeGraphs = ref(false);
let initial = "";

watch(
  () => props.report,
  (report, previous) => {
    if (!report || previous) return;
    draft.value = copy(report.definition);
    includeGraphs.value = report.include_graphs;
    initial = snapshot();
  },
  { immediate: true },
);

const reportDirty = computed(() => !!draft.value && snapshot() !== initial);

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function snapshot() {
  return JSON.stringify([draft.value, includeGraphs.value]);
}

function resetReport() {
  if (!props.report) return;
  draft.value = copy(props.report.defaults);
  includeGraphs.value = props.report.default_include_graphs;
}

function apply(values: PageValues) {
  // The definition owns the Reports page values
  const pagesOnly = Object.fromEntries(
    Object.entries(values).filter(([page]) => !(props.report && page === "Reports")),
  );
  emit(
    "apply",
    pagesOnly,
    reportDirty.value && draft.value ? { definition: copy(draft.value), include_graphs: includeGraphs.value } : null,
  );
}

const pageMeta: Record<string, PageMeta> = {
  Information: { icon: "info", description: "Project name and the title block fields of every sheet" },
  Simulation: { icon: "calculate", description: "Analysis methods and grid parameters" },
  Reports: { icon: "file", description: "Cover page, sections and options of the project report" },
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
