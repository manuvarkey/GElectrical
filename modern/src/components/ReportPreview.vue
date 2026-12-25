<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Main view of the Report tab (ADR 0083): the report as pages, rendered by
     Python. While the results are out of date the last preview stays, under a
     banner that offers a new analysis. -->
<template>
  <section class="report-preview" aria-label="Report preview" :aria-busy="previewing">
    <div v-if="banner" class="report-preview__banner" role="status" data-testid="report-banner">
      <EuiIcon name="warning" :size="16" />
      <p>
        <strong>{{ banner.title }}</strong> {{ banner.text }}
      </p>
      <QBtn
        class="eui-compact"
        unelevated
        no-caps
        color="primary"
        label="Run analysis"
        :disable="running"
        data-testid="report-analyse"
        @click="emit('analyse')"
      />
    </div>
    <p v-if="error" class="eui-text-error report-preview__message" role="alert">{{ error }}</p>
    <p v-if="state" class="report-preview__message report-preview__state" role="status">{{ state }}</p>
    <iframe
      v-if="preview"
      class="report-preview__frame"
      title="Report preview"
      sandbox=""
      :srcdoc="preview.html"
      data-testid="report-preview"
    />
  </section>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { QBtn } from "quasar";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import type { ReportResults } from "../composables/useReport";
import type { ReportPreview } from "../services/types";

const props = defineProps<{
  preview: ReportPreview | null;
  results: ReportResults;
  /** The preview is the last one before the project changed. */
  kept?: boolean;
  previewing?: boolean;
  /** A calculation or export runs; the preview waits for it. */
  running?: boolean;
  error?: string;
}>();
const emit = defineEmits<{ analyse: [] }>();

const banner = computed(() => {
  const missing = "This preview has no results. Run the analysis to add them and to export the report.";
  switch (props.results) {
    case "current":
      return null;
    case "stale":
      return {
        title: "Results changed since the last run.",
        text: props.kept
          ? "This is the last preview. Run the analysis to update it and to export the report."
          : missing,
      };
    case "failed":
      return { title: "The last analysis did not complete.", text: missing };
    default:
      return { title: "No analysis results.", text: missing };
  }
});
const state = computed(() => {
  if (!props.previewing) return "";
  return props.running ? "Waiting for the running calculation or export…" : "Updating the preview…";
});
</script>

<style scoped>
.report-preview {
  position: relative;
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
}
.report-preview__banner {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  padding: var(--eui-space-2) var(--eui-space-4);
  border-bottom: var(--eui-border-width) solid var(--eui-warning);
  background: var(--eui-warning-soft);
  color: var(--eui-text);
}
.report-preview__banner > .eui-icon {
  flex: none;
  color: var(--eui-warning);
}
.report-preview__banner p {
  flex: 1;
  margin: 0;
}
.report-preview__message {
  margin: 0;
  padding: var(--eui-space-2) var(--eui-space-4);
}
/* Over the pages, so they do not move at every update */
.report-preview__state {
  position: absolute;
  right: var(--eui-space-5);
  bottom: var(--eui-space-4);
  z-index: 1;
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-panel);
  color: var(--eui-text-muted);
  box-shadow: var(--eui-shadow);
}
.report-preview__frame {
  flex: 1;
  width: 100%;
  min-height: 0;
  border: 0;
  background: #e6e9ed;
}
</style>
