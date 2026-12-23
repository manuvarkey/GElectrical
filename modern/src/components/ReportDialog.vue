<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Report settings (ADR 0031), as GEstimator's report workspace: the
     report form (ReportForm: cover fields, paper, sections, graphs) and a
     live preview rendered by Python. Changes stay in the dialog until
     Apply, which stores them as one undoable command. -->
<template>
  <EuiDialog
    :model-value="!!settings"
    title="Report settings"
    :width="1180"
    :height="760"
    :busy="busy"
    @update:model-value="(open) => !open && emit('close')"
  >
    <template v-if="settings?.warning" #description>
      <span class="eui-text-warning" role="note">{{ settings.warning }}</span>
    </template>
    <div v-if="draft && settings" class="report">
      <div class="report__form">
        <ReportForm v-model="draft" v-model:include-graphs="includeGraphs" :settings="settings" />
      </div>

      <section class="report__preview" aria-label="Preview">
        <header class="report__preview-head">
          <span class="report__card-title">Preview</span>
          <span class="report__preview-state" role="status">{{ previewState }}</span>
          <button
            type="button"
            class="eui-plain-button report__tool"
            aria-label="Refresh preview"
            data-tooltip="Refresh preview"
            @click="refresh()"
          >
            <EuiIcon name="refresh" :size="14" />
          </button>
        </header>
        <p v-if="previewError || error" class="eui-text-error report__preview-error" role="alert">
          {{ error || previewError }}
        </p>
        <iframe
          v-if="previewHtml"
          class="report__frame"
          title="Report preview"
          sandbox=""
          :srcdoc="previewHtml"
          data-testid="report-preview"
        />
      </section>
    </div>
    <template #actions>
      <QBtn flat no-caps label="Reset to defaults" :disable="busy" data-testid="report-reset" @click="resetDefaults" />
      <span class="report__spacer" />
      <QBtn flat no-caps label="Cancel" :disable="busy" @click="emit('close')" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Apply"
        :loading="busy"
        :disable="!dirty"
        data-testid="report-apply"
        @click="emit('apply', copy(draft!), includeGraphs)"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import ReportForm from "./ReportForm.vue";
import type { ReportDefinition, ReportPreview, ReportSettings } from "../services/types";

const props = defineProps<{
  settings: ReportSettings | null;
  /** Renders a preview of a definition (backend); `null`: a newer one took its place. */
  preview: (definition: ReportDefinition, includeGraphs: boolean) => Promise<ReportPreview | null>;
  /** Another job runs; the preview waits for it. */
  waiting?: boolean;
  /** Backend message of a rejected Apply. */
  error?: string;
  busy?: boolean;
}>();
const emit = defineEmits<{ close: []; apply: [definition: ReportDefinition, includeGraphs: boolean] }>();

const draft = ref<ReportDefinition | null>(null);
const includeGraphs = ref(false);
const previewHtml = ref("");
const previewError = ref("");
const previewResults = ref(true);
const previewing = ref(false);
let initial = "";
let timer: ReturnType<typeof setTimeout> | undefined;
let request = 0;

watch(
  () => props.settings,
  (settings, previous) => {
    if (!settings || (previous && previous === settings)) return;
    if (!previous) {
      draft.value = copy(settings.definition);
      includeGraphs.value = settings.include_graphs;
      initial = snapshot();
      previewHtml.value = "";
      refresh(0);
    }
  },
  { immediate: true },
);

watch([draft, includeGraphs], () => draft.value && refresh(), { deep: true });
onBeforeUnmount(() => clearTimeout(timer));

const dirty = computed(() => !!draft.value && snapshot() !== initial);
const previewState = computed(() => {
  if (previewing.value) return props.waiting ? "Waiting for the running calculation or export…" : "Updating…";
  if (!previewResults.value) return "Analysis results are not current; run the analysis to include them.";
  return "";
});

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function snapshot() {
  return JSON.stringify([draft.value, includeGraphs.value]);
}

/** Back to a new project's report: cover fields, paper, sections and graphs option (applied with Apply). */
function resetDefaults() {
  if (!props.settings) return;
  draft.value = copy(props.settings.defaults);
  includeGraphs.value = props.settings.default_include_graphs;
}

/** Renders the preview after a pause in editing (Python validates the definition). */
function refresh(delay = 500) {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!draft.value) return;
    const id = ++request;
    previewing.value = true;
    try {
      const result = await props.preview(copy(draft.value), includeGraphs.value);
      if (id !== request || !result) return;
      previewHtml.value = result.html;
      previewResults.value = result.results;
      previewError.value = "";
    } catch (cause) {
      if (id === request) previewError.value = cause instanceof Error ? cause.message : String(cause);
    } finally {
      if (id === request) previewing.value = false;
    }
  }, delay);
}
</script>

<style scoped>
.report {
  display: grid;
  grid-template-columns: minmax(360px, 440px) minmax(0, 1fr);
  height: calc(100% + 2 * var(--eui-space-5));
  margin: calc(-1 * var(--eui-space-5)) calc(-1 * var(--eui-space-6));
}
.report__form {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-4);
  min-height: 0;
  padding: var(--eui-space-4);
  overflow-y: auto;
  border-inline-end: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-frame);
}
.report__card-title {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
}
.report__tool {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.report__tool:hover:not(:disabled) {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.report__preview {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: var(--eui-workspace);
}
.report__preview-head {
  display: flex;
  align-items: center;
  gap: var(--eui-space-3);
  padding: var(--eui-space-2) var(--eui-space-4);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
  background: var(--eui-panel);
}
.report__preview-state {
  flex: 1;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.report__preview-error {
  margin: var(--eui-space-3) var(--eui-space-4);
}
.report__frame {
  flex: 1;
  width: 100%;
  min-height: 0;
  border: 0;
  background: #e6e9ed;
}
.report__spacer {
  flex: 1;
}
</style>
