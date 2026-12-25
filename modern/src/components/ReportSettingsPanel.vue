<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Report settings beside the preview of the Report tab (ADR 0083, as
     GEstimator's report workspace): the report form (ReportForm, ADR 0031).
     Edits are stored after a pause in typing, each one undo entry. -->
<template>
  <section class="report-settings" aria-label="Report settings" data-testid="report-settings">
    <header class="report-settings__head">
      <h2 class="report-settings__title">Report settings</h2>
      <QBtn
        class="eui-compact"
        flat
        no-caps
        label="Reset to defaults"
        :disable="!settings || locked"
        data-testid="report-reset"
        @click="emit('reset')"
      />
    </header>
    <div v-if="settings?.warning" class="report-settings__notice" role="note">
      <p class="eui-text-warning">{{ settings.warning }}</p>
      <QBtn
        v-if="locked"
        class="eui-compact"
        flat
        no-caps
        label="Replace these settings"
        data-testid="report-replace"
        @click="emit('replace')"
      />
    </div>
    <div v-if="error" class="report-settings__notice">
      <p class="eui-text-error" role="alert">{{ error }}</p>
      <QBtn
        class="eui-compact"
        flat
        no-caps
        label="Discard changes"
        data-testid="report-discard"
        @click="emit('discard')"
      />
    </div>
    <div v-if="settings && draft" class="report-settings__form" :inert="locked">
      <ReportForm v-model="draft" :settings="settings" />
    </div>
  </section>
</template>

<script setup lang="ts">
import { QBtn } from "quasar";
import ReportForm from "./ReportForm.vue";
import type { ReportDefinition, ReportSettings } from "../services/types";

defineProps<{
  settings: ReportSettings | null;
  /** Settings this version cannot read: shown, changed only after Replace. */
  locked?: boolean;
  /** Backend message about edits that could not be stored. */
  error?: string;
}>();
const draft = defineModel<ReportDefinition | null>({ required: true });
const emit = defineEmits<{ reset: []; replace: []; discard: [] }>();
</script>

<style scoped>
.report-settings {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  background: var(--eui-frame);
}
.report-settings__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--eui-space-2);
  padding: var(--eui-space-2) var(--eui-space-4);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-panel);
}
.report-settings__title {
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
  line-height: inherit;
}
.report-settings__notice {
  padding: var(--eui-space-3) var(--eui-space-4) 0;
}
.report-settings__notice p {
  margin: 0;
}
.report-settings__form {
  flex: 1;
  min-height: 0;
  padding: var(--eui-space-4);
  overflow-y: auto;
}
.report-settings__form[inert] {
  opacity: 0.55;
}
</style>
