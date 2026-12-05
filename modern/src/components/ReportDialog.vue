<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Report settings (ADR 0031), as GEstimator's report workspace: cover
     fields and logo, paper size, the ordered sections of the report (enable,
     reorder, rename, page orientation; notes and sign-off sections can be
     added) and a live preview rendered by Python. Changes stay in the
     dialog until Apply, which stores them as one undoable command. -->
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
      <form class="report__form" data-testid="report-form" @submit.prevent>
        <section class="report__card" aria-labelledby="report-cover">
          <h3 id="report-cover" class="report__card-title"><EuiIcon name="file" :size="16" />Cover page</h3>
          <div class="report__grid">
            <div class="report__field report__wide">
              <label :for="`${uid}-title`">Report title</label>
              <QInput
                v-model="draft.title"
                :for="`${uid}-title`"
                class="eui-compact"
                dense
                outlined
                placeholder="For example: Electrical design report"
                maxlength="200"
                data-testid="report-title"
              />
            </div>
            <div class="report__field">
              <label :for="`${uid}-reference`">Reference</label>
              <QInput
                v-model="draft.reference"
                :for="`${uid}-reference`"
                class="eui-compact"
                dense
                outlined
                maxlength="200"
              />
            </div>
            <div class="report__field">
              <label :for="`${uid}-revision`">Revision</label>
              <QInput
                v-model="draft.revision"
                :for="`${uid}-revision`"
                class="eui-compact"
                dense
                outlined
                maxlength="200"
              />
            </div>
            <div class="report__field report__wide">
              <label :for="`${uid}-date`">Issue date</label>
              <span class="report__inline">
                <QInput
                  v-model="draft.issue_date"
                  :for="`${uid}-date`"
                  class="eui-compact report__grow"
                  dense
                  outlined
                  maxlength="200"
                />
                <QBtn class="eui-compact" flat no-caps label="Today" @click="draft.issue_date = today()" />
              </span>
            </div>
          </div>
          <div class="report__logo">
            <div class="report__logo-box" :class="{ 'report__logo-box--empty': !draft.logo }">
              <img v-if="draft.logo" :src="draft.logo" alt="Report logo" />
              <span v-else>No logo</span>
            </div>
            <div class="report__logo-actions">
              <span class="report__label">Logo</span>
              <span class="eui-hint">PNG, JPEG, GIF, WebP or SVG up to 384 KiB, embedded in the project.</span>
              <span class="report__inline">
                <QBtn
                  class="eui-compact"
                  flat
                  no-caps
                  label="Choose image…"
                  data-testid="report-logo"
                  @click="logoInput?.click()"
                />
                <QBtn v-if="draft.logo" class="eui-compact" flat no-caps label="Remove" @click="draft.logo = ''" />
              </span>
              <input ref="logoInput" type="file" hidden :accept="LOGO_TYPES.join(',')" @change="chooseLogo" />
              <span v-if="logoError" class="eui-text-error" role="alert">{{ logoError }}</span>
            </div>
          </div>
          <span class="report__label">Paper</span>
          <EuiChoiceCards v-model="draft.paper" :options="paperOptions" label="Paper size">
            <template #visual="{ option }">
              <PaperSketch :paper="option.value" />
            </template>
          </EuiChoiceCards>
        </section>

        <section class="report__card" aria-labelledby="report-sections">
          <h3 id="report-sections" class="report__card-title"><EuiIcon name="rows" :size="16" />Sections</h3>
          <p class="eui-hint">The cover and the table of contents come first. Disabled sections are left out.</p>
          <ol class="report__sections">
            <li
              v-for="(section, index) in draft.sections"
              :key="section.id"
              class="report__section"
              :class="{ 'report__section--off': !section.enabled, 'report__section--open': expanded === section.id }"
              :data-section="section.id"
            >
              <div class="report__section-head">
                <label class="eui-check report__section-check">
                  <input v-model="section.enabled" type="checkbox" :aria-label="`Include ${sectionTitle(section)}`" />
                </label>
                <EuiIcon :name="KIND_ICONS[section.kind]" :size="16" class="report__kind-icon" />
                <button
                  type="button"
                  class="report__section-name eui-plain-button"
                  :aria-expanded="expanded === section.id"
                  @click="toggle(section.id)"
                >
                  <span class="report__section-title">{{ sectionTitle(section) }}</span>
                  <span class="report__section-kind"
                    >{{ kindInfo(section.kind)?.label }} ·
                    {{ orientationOf(section) === "landscape" ? "Landscape" : "Portrait" }}</span
                  >
                </button>
                <span class="report__section-tools">
                  <button
                    type="button"
                    class="eui-plain-button report__tool"
                    :disabled="index === 0"
                    :aria-label="`Move ${sectionTitle(section)} up`"
                    data-tooltip="Move up"
                    @click="move(index, -1)"
                  >
                    <EuiIcon name="up" :size="14" />
                  </button>
                  <button
                    type="button"
                    class="eui-plain-button report__tool"
                    :disabled="index === draft.sections.length - 1"
                    :aria-label="`Move ${sectionTitle(section)} down`"
                    data-tooltip="Move down"
                    @click="move(index, 1)"
                  >
                    <EuiIcon name="down" :size="14" />
                  </button>
                  <button
                    v-if="kindInfo(section.kind)?.repeatable"
                    type="button"
                    class="eui-plain-button report__tool"
                    :aria-label="`Remove ${sectionTitle(section)}`"
                    data-tooltip="Remove"
                    @click="remove(index)"
                  >
                    <EuiIcon name="trash" :size="14" />
                  </button>
                  <button
                    type="button"
                    class="eui-plain-button report__tool"
                    :aria-label="`Edit ${sectionTitle(section)}`"
                    data-tooltip="Edit"
                    @click="toggle(section.id)"
                  >
                    <EuiIcon :name="expanded === section.id ? 'collapse' : 'expand'" :size="14" />
                  </button>
                </span>
              </div>
              <div v-if="expanded === section.id" class="report__section-body">
                <div class="report__field">
                  <label :for="`${uid}-${section.id}-title`">Title</label>
                  <QInput
                    v-model="section.title"
                    :for="`${uid}-${section.id}-title`"
                    class="eui-compact"
                    dense
                    outlined
                    :placeholder="kindInfo(section.kind)?.default_title"
                    maxlength="200"
                  />
                </div>
                <span class="report__label">Pages</span>
                <EuiChoiceCards
                  v-model="section.orientation"
                  compact
                  :options="orientationOptions(section)"
                  :label="`Page orientation of ${sectionTitle(section)}`"
                >
                  <template #visual="{ option }">
                    <PaperSketch
                      :landscape="(option.value || kindInfo(section.kind)?.default_orientation) === 'landscape'"
                      small
                    />
                  </template>
                </EuiChoiceCards>
                <div v-if="section.kind === 'notes' || section.kind === 'signoff'" class="report__field">
                  <label :for="`${uid}-${section.id}-body`">{{
                    section.kind === "notes" ? "Text" : "Text above the signatures"
                  }}</label>
                  <QInput
                    v-model="section.body"
                    :for="`${uid}-${section.id}-body`"
                    class="eui-compact"
                    dense
                    outlined
                    type="textarea"
                    autogrow
                    maxlength="20000"
                  />
                  <span class="eui-hint">Plain text; a blank line starts a new paragraph.</span>
                </div>
                <template v-if="section.kind === 'signoff'">
                  <span class="report__label">Signatures</span>
                  <div v-for="(signature, k) in section.signatures" :key="k" class="report__signature">
                    <QInput
                      v-model="signature.caption"
                      class="eui-compact"
                      dense
                      outlined
                      placeholder="Caption"
                      :aria-label="`Caption of signature ${k + 1}`"
                      maxlength="200"
                    />
                    <QInput
                      v-model="signature.name"
                      class="eui-compact"
                      dense
                      outlined
                      placeholder="Name"
                      :aria-label="`Name of signature ${k + 1}`"
                      maxlength="200"
                    />
                    <button
                      type="button"
                      class="eui-plain-button report__tool"
                      :aria-label="`Remove signature ${k + 1}`"
                      @click="section.signatures!.splice(k, 1)"
                    >
                      <EuiIcon name="close" :size="14" />
                    </button>
                  </div>
                  <QBtn
                    class="eui-compact report__add"
                    flat
                    no-caps
                    label="Add signature"
                    :disable="(section.signatures?.length ?? 0) >= settings.limits.signatures"
                    @click="(section.signatures ??= []).push({ caption: '', name: '' })"
                  />
                </template>
              </div>
            </li>
          </ol>
          <div class="report__inline">
            <QBtn
              class="eui-compact"
              flat
              no-caps
              label="Add notes"
              data-testid="report-add-notes"
              :disable="draft.sections.length >= settings.limits.sections"
              @click="add('notes')"
            />
            <QBtn
              class="eui-compact"
              flat
              no-caps
              label="Add sign-off"
              data-testid="report-add-signoff"
              :disable="draft.sections.length >= settings.limits.sections"
              @click="add('signoff')"
            />
          </div>
          <label class="eui-check">
            <input v-model="includeGraphs" type="checkbox" data-testid="report-graphs" />Include graphs in element and
            result tables
          </label>
        </section>
      </form>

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
        @click="emit('apply', clean(draft!), includeGraphs)"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, watch } from "vue";
import { QBtn, QInput } from "quasar";
import type { EuiIconName } from "@kavilgroup/engineering-ui";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { EuiChoiceCards } from "@kavilgroup/engineering-ui/controls";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import PaperSketch from "./PaperSketch.vue";
import type { ReportDefinition, ReportKind, ReportPreview, ReportSection, ReportSettings } from "../services/types";

const props = defineProps<{
  settings: ReportSettings | null;
  /** Renders a preview of a definition (backend). */
  preview: (definition: ReportDefinition, includeGraphs: boolean) => Promise<ReportPreview>;
  /** Backend message of a rejected Apply. */
  error?: string;
  busy?: boolean;
}>();
const emit = defineEmits<{ close: []; apply: [definition: ReportDefinition, includeGraphs: boolean] }>();

const LOGO_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"];
const LOGO_MAX = 384 * 1024;
const KIND_ICONS: Record<ReportKind, EuiIconName> = {
  elements: "grid",
  boq: "rows",
  loadprofiles: "chart",
  analysis: "calculate",
  notes: "edit",
  signoff: "check",
};
const PAPER_SIZES: Record<string, string> = { A4: "210 × 297 mm", A3: "297 × 420 mm", Letter: "8.5 × 11 in" };

const uid = useId();
const draft = ref<ReportDefinition | null>(null);
const includeGraphs = ref(false);
const expanded = ref<string | null>(null);
const logoInput = ref<HTMLInputElement | null>(null);
const logoError = ref("");
const previewHtml = ref("");
const previewError = ref("");
const previewResults = ref(true);
const previewing = ref(false);
let initial = "";
let timer: ReturnType<typeof setTimeout> | undefined;
let request = 0;

const paperOptions = computed(() =>
  (props.settings?.papers ?? []).map((paper) => ({ value: paper, label: paper, description: PAPER_SIZES[paper] })),
);

watch(
  () => props.settings,
  (settings, previous) => {
    if (!settings || (previous && previous === settings)) return;
    if (!previous) {
      draft.value = copy(settings.definition);
      includeGraphs.value = settings.include_graphs;
      initial = snapshot();
      expanded.value = null;
      logoError.value = "";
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
  if (previewing.value) return "Updating…";
  if (!previewResults.value) return "Analysis results are not current; run the analysis to include them.";
  return "";
});

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function snapshot() {
  return JSON.stringify([draft.value, includeGraphs.value]);
}

/** The definition as sent: empty orientations and texts as Python stores them. */
function clean(definition: ReportDefinition): ReportDefinition {
  return copy(definition);
}

function kindInfo(kind: ReportKind) {
  return props.settings?.kinds.find((info) => info.kind === kind);
}

function sectionTitle(section: ReportSection) {
  return section.title.trim() || kindInfo(section.kind)?.default_title || section.kind;
}

function orientationOf(section: ReportSection) {
  return section.orientation || kindInfo(section.kind)?.default_orientation || "portrait";
}

function orientationOptions(section: ReportSection) {
  const fallback = kindInfo(section.kind)?.default_orientation === "landscape" ? "landscape" : "portrait";
  return [
    { value: "", label: `Default (${fallback})` },
    { value: "portrait", label: "Portrait" },
    { value: "landscape", label: "Landscape" },
  ];
}

function toggle(id: string) {
  expanded.value = expanded.value === id ? null : id;
}

function move(index: number, step: number) {
  const sections = draft.value!.sections;
  const [section] = sections.splice(index, 1);
  sections.splice(index + step, 0, section!);
}

function remove(index: number) {
  const [section] = draft.value!.sections.splice(index, 1);
  if (section && expanded.value === section.id) expanded.value = null;
}

function add(kind: "notes" | "signoff") {
  const ids = new Set(draft.value!.sections.map((section) => section.id));
  let n = 1;
  while (ids.has(`${kind}-${n}`)) n += 1;
  const section = { ...copy(props.settings!.templates[kind]), id: `${kind}-${n}` } as ReportSection;
  draft.value!.sections.push(section);
  expanded.value = section.id;
}

/** Back to a new project's report: cover fields, logo, paper, sections and graphs option (applied with Apply). */
function resetDefaults() {
  if (!props.settings) return;
  draft.value = copy(props.settings.defaults);
  includeGraphs.value = props.settings.default_include_graphs;
  expanded.value = null;
  logoError.value = "";
}

function today() {
  return new Date().toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

function chooseLogo(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  logoError.value = "";
  if (!file) return;
  if (!LOGO_TYPES.includes(file.type)) {
    logoError.value = "Choose a PNG, JPEG, GIF, WebP or SVG image.";
    return;
  }
  if (file.size > LOGO_MAX) {
    logoError.value = "Choose an image up to 384 KiB.";
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    if (draft.value && typeof reader.result === "string") draft.value.logo = reader.result;
  };
  reader.onerror = () => (logoError.value = "The image could not be read.");
  reader.readAsDataURL(file);
}

/** Renders the preview after a pause in editing (Python validates the definition). */
function refresh(delay = 500) {
  clearTimeout(timer);
  timer = setTimeout(async () => {
    if (!draft.value) return;
    const id = ++request;
    previewing.value = true;
    try {
      const result = await props.preview(clean(draft.value), includeGraphs.value);
      if (id !== request) return;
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
.report__card {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  padding: var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius-large);
  background: var(--eui-panel);
}
.report__card-title {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
}
.report__grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--eui-space-3);
}
.report__field {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-1);
  min-width: 0;
}
.report__field > label {
  color: var(--eui-text-muted);
}
.report__wide {
  grid-column: 1 / -1;
}
.report__inline {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--eui-space-2);
}
.report__grow {
  flex: 1;
}
.report__label {
  color: var(--eui-text-muted);
}
.report__logo {
  display: flex;
  gap: var(--eui-space-4);
}
.report__logo-box {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 112px;
  height: 72px;
  padding: var(--eui-space-2);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-schematic-background);
}
.report__logo-box img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}
.report__logo-box--empty {
  border-style: dashed;
  color: var(--eui-text-hint);
  font-size: var(--eui-font-size-small);
}
.report__logo-actions {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-1);
  min-width: 0;
}
.report__sections {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}
.report__section {
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
}
.report__section--open {
  border-color: var(--eui-accent);
}
.report__section--off .report__section-name,
.report__section--off .report__kind-icon {
  opacity: 0.55;
}
.report__section-head {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  padding: var(--eui-space-1) var(--eui-space-2);
}
.report__section-check {
  margin: 0;
}
.report__kind-icon {
  flex: none;
  color: var(--eui-icon-accent);
}
.report__section-name {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  padding: var(--eui-space-1);
  text-align: start;
}
.report__section-title {
  font-weight: 600;
  overflow-wrap: anywhere;
}
.report__section-kind {
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
}
.report__section-tools {
  display: flex;
  flex: none;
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
.report__section-body {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-3);
  padding: var(--eui-space-3);
  border-top: var(--eui-border-width) solid var(--eui-border-soft);
}
.report__signature {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: var(--eui-space-2);
  align-items: center;
}
.report__add {
  align-self: flex-start;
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
