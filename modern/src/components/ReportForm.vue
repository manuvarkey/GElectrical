<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Report definition editor (ADR 0031), shared by the report settings
     dialog (with a preview) and the Reports page of the project settings:
     cover fields, paper size, report text and graph fonts, the ordered
     sections of the report (enable, reorder, rename, page orientation;
     notes and sign-off sections can be added; tables and columns of the
     bill of quantities) and the graphs option. The logo is set in the
     project settings (Information). Edits change the bound definition;
     the host applies it. -->
<template>
  <form class="report-form" data-testid="report-form" @submit.prevent>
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
      <span class="report__label">Paper</span>
      <EuiChoiceCards v-model="draft.paper" :options="paperOptions" label="Paper size">
        <template #visual="{ option }">
          <PaperSketch :paper="option.value" />
        </template>
      </EuiChoiceCards>
    </section>

    <section class="report__card" aria-labelledby="report-fonts">
      <h3 id="report-fonts" class="report__card-title"><EuiIcon name="edit" :size="16" />Fonts</h3>
      <div class="report__field">
        <label :for="`${uid}-font`">Text</label>
        <ReportFontField
          :id="`${uid}-font`"
          v-model="draft.font"
          label="Report font"
          :default-font="settings.default_font"
          :families="settings.font_families"
          :limits="settings.font_sizes"
          testid="report-font"
        />
      </div>
      <div class="report__field">
        <label :for="`${uid}-graph-font`">Graphs</label>
        <ReportFontField
          :id="`${uid}-graph-font`"
          v-model="draft.graph_font"
          label="Report graph font"
          :default-font="settings.default_graph_font"
          :families="settings.font_families"
          :limits="settings.font_sizes"
          testid="report-graph-font"
        />
      </div>
      <span class="eui-hint"
        >Defaults come from the program settings. Graph text stays at least one point smaller than the report
        text.</span
      >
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
            <EuiIcon :name="KIND_ICONS[section.kind] ?? 'rows'" :size="16" class="report__kind-icon" />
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
            <template v-for="option in kindInfo(section.kind)?.options" :key="option.key">
              <label v-if="!option.choices.length" class="eui-check" :data-tooltip="option.tooltip || undefined">
                <input
                  type="checkbox"
                  :checked="optionOf(section, option) === true"
                  :data-option="option.key"
                  @change="setOption(section, option.key, ($event.target as HTMLInputElement).checked)"
                />{{ option.caption }}
              </label>
              <div v-else class="report__field">
                <label :for="`${uid}-${section.id}-${option.key}`">{{ option.caption }}</label>
                <select
                  :id="`${uid}-${section.id}-${option.key}`"
                  :value="optionOf(section, option)"
                  :data-option="option.key"
                  :data-tooltip="option.tooltip || undefined"
                  @change="setOption(section, option.key, ($event.target as HTMLSelectElement).value)"
                >
                  <option v-for="choice in option.choices" :key="choice.value" :value="choice.value">
                    {{ choice.label }}
                  </option>
                </select>
              </div>
            </template>
            <template v-if="section.kind === 'boq' && section.tables">
              <span class="report__label">Tables</span>
              <ReportColumns
                v-for="info in settings.boq_tables"
                :key="info.key"
                v-model:enabled="tableOf(section, info.key).enabled"
                v-model:columns="tableOf(section, info.key).columns"
                :table-key="info.key"
                :label="info.label"
                :choices="info.columns"
              />
            </template>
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
</template>

<script setup lang="ts">
import { computed, ref, useId } from "vue";
import { QBtn, QInput } from "quasar";
import type { EuiIconName } from "@kavilgroup/engineering-ui";
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { EuiChoiceCards } from "@kavilgroup/engineering-ui/controls";
import PaperSketch from "./PaperSketch.vue";
import ReportColumns from "./ReportColumns.vue";
import ReportFontField from "./ReportFontField.vue";
import type { ReportDefinition, ReportKind, ReportOptionInfo, ReportSection, ReportSettings } from "../services/types";

const props = defineProps<{ settings: ReportSettings }>();
const draft = defineModel<ReportDefinition>({ required: true });
const includeGraphs = defineModel<boolean>("includeGraphs", { default: false });

/** Icons of the known kinds; a kind added by the backend works without one. */
const KIND_ICONS: Partial<Record<ReportKind, EuiIconName>> = {
  summary: "info",
  rulescheck: "check",
  elements: "grid",
  boq: "rows",
  loadprofiles: "chart",
  analysis: "calculate",
  notes: "edit",
  signoff: "edit",
};
const PAPER_SIZES: Record<string, string> = { A4: "210 × 297 mm", A3: "297 × 420 mm", Letter: "8.5 × 11 in" };

const uid = useId();
const expanded = ref<string | null>(null);
const settings = computed(() => props.settings);

const paperOptions = computed(() =>
  props.settings.papers.map((paper) => ({ value: paper, label: paper, description: PAPER_SIZES[paper] })),
);

function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

/** Table entry of a bill of quantities section (created with the defaults when missing). */
function tableOf(section: ReportSection, key: string) {
  const tables = (section.tables ??= {});
  return (tables[key] ??= { enabled: true, columns: null });
}

function optionOf(section: ReportSection, option: ReportOptionInfo) {
  return section.options?.[option.key] ?? option.default;
}

function setOption(section: ReportSection, key: string, value: boolean | string) {
  section.options = { ...section.options, [key]: value };
}

function kindInfo(kind: ReportKind) {
  return props.settings.kinds.find((info) => info.kind === kind);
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
  const sections = draft.value.sections;
  const [section] = sections.splice(index, 1);
  sections.splice(index + step, 0, section!);
}

function remove(index: number) {
  const [section] = draft.value.sections.splice(index, 1);
  if (section && expanded.value === section.id) expanded.value = null;
}

function add(kind: "notes" | "signoff") {
  const ids = new Set(draft.value.sections.map((section) => section.id));
  let n = 1;
  while (ids.has(`${kind}-${n}`)) n += 1;
  const section = { ...copy(props.settings.templates[kind]), id: `${kind}-${n}` } as ReportSection;
  draft.value.sections.push(section);
  expanded.value = section.id;
}

function today() {
  return new Date().toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

defineExpose({ collapse: () => (expanded.value = null) });
</script>

<style scoped>
.report-form {
  display: flex;
  flex-direction: column;
  gap: var(--eui-space-4);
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
</style>
