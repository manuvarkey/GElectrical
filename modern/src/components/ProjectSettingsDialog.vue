<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Project settings (A10): the pages Information, Simulation, Reports and
     Rules Check from Python (project.settings / project.set_settings). The
     Information page shows how its values appear in the drawing title
     block, updated while typing; the Reports page links to the report
     settings (sections, cover and preview, ADR 0031). -->
<template>
  <FieldPagesDialog
    title="Project settings"
    :pages="pages"
    :errors="errors"
    :page-meta="pageMeta"
    @close="emit('close')"
    @apply="emit('apply', $event)"
  >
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
      <div v-else-if="page === 'Reports'" class="reports-note">
        <EuiIcon name="file" :size="16" />
        <span>Section order, cover page, notes, sign-off and a live preview are in the report settings.</span>
        <QBtn
          class="eui-compact"
          flat
          no-caps
          label="Report settings…"
          data-testid="open-report-settings"
          @click="emit('open-report')"
        />
      </div>
    </template>
  </FieldPagesDialog>
</template>

<script setup lang="ts">
import { QBtn } from "quasar";
import type { EuiFieldValue } from "@kavilgroup/engineering-ui";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import FieldPagesDialog, { type PageMeta, type PageValues } from "./FieldPagesDialog.vue";
import type { FieldPage } from "../services/types";

defineProps<{
  pages: Record<string, FieldPage> | null;
  errors?: Record<string, Record<string, string>>;
}>();
const emit = defineEmits<{ close: []; apply: [values: PageValues]; "open-report": [] }>();

const pageMeta: Record<string, PageMeta> = {
  Information: { icon: "info", description: "Project name and the title block fields of every sheet" },
  Simulation: { icon: "calculate", description: "Analysis methods and grid parameters" },
  Reports: { icon: "file", description: "Contents of the project report" },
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
.reports-note {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  margin: var(--eui-space-2) var(--eui-space-6) var(--eui-space-3);
  padding: var(--eui-space-3) var(--eui-space-4);
  border-radius: var(--eui-radius);
  background: var(--eui-info-soft);
}
.reports-note > span {
  flex: 1;
}
</style>
