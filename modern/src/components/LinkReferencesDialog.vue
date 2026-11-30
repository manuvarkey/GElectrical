<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Link cross references (B15): the selected cross-reference element is
     linked with cross-reference elements chosen on the sheets; Python sets the
     reference and the sheet numbers (ProjectModel.link_references). The legacy
     dialog picked the targets on drawings of every sheet; this one lists them
     by sheet next to the drawing of the sheet in view, where they can be
     picked too (owner decision B15, 2026-11-30). -->
<template>
  <EuiDialog
    :model-value="!!request"
    title="Link references"
    :width="960"
    @update:model-value="!$event && emit('cancel')"
    @cancel="emit('cancel')"
  >
    <template #description>
      Select the cross-reference elements to link with {{ request?.label }}, in the list or on the drawing.
    </template>
    <p v-if="request && !request.sheets.some((s) => s.targets.length)" class="link__empty">
      There are no other cross-reference elements in the project.
    </p>
    <div v-else-if="request" class="link">
      <div class="link__list">
        <div v-for="sheet in request.sheets" :key="sheet.uid" class="link__sheet">
          <template v-if="sheet.targets.length">
            <h3 class="link__heading">
              <button
                type="button"
                class="link__sheet-button"
                :class="{ 'link__sheet-button--shown': sheet.uid === shown }"
                :aria-pressed="sheet.uid === shown"
                @click="shown = sheet.uid"
              >
                {{ sheet.name }}
              </button>
            </h3>
            <label v-for="target in sheet.targets" :key="target.uid" class="link__option" @focusin="shown = sheet.uid">
              <input v-model="chosen" type="checkbox" :value="target.uid" />
              <span>{{ target.label }}</span>
            </label>
          </template>
        </div>
      </div>
      <div class="link__drawing" data-testid="link-drawing">
        <SheetPreview
          v-if="shownSheet && request.scenes?.[shownSheet.uid]"
          :scene="request.scenes[shownSheet.uid]!"
          :targets="shownSheet.targets"
          :chosen="chosen"
          :source="request.uid"
          :label="`Drawing of ${shownSheet.name}`"
          @toggle="toggle"
        />
        <p v-else class="link__empty">Drawing not available.</p>
      </div>
    </div>
    <template #actions>
      <QBtn flat no-caps label="Cancel" @click="emit('cancel')" />
      <QBtn
        unelevated
        no-caps
        color="primary"
        label="Link"
        :disabled="!chosen.length"
        data-testid="link-apply"
        @click="emit('apply', [...chosen])"
      />
    </template>
  </EuiDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";
import SheetPreview from "./SheetPreview.vue";
import type { BackendScene } from "../services/types";

export interface LinkTarget {
  uid: string;
  label: string;
}

export interface LinkRequest {
  uid: string;
  label: string;
  sheets: { uid: string; name: string; targets: LinkTarget[] }[];
  /** Scenes by sheet uid for the drawing next to the list. */
  scenes?: Record<string, BackendScene>;
  /** Sheet of the element being linked. */
  sheet?: string;
}

const props = defineProps<{ request: LinkRequest | null }>();
const emit = defineEmits<{ cancel: []; apply: [targets: string[]] }>();

const chosen = ref<string[]>([]);
const shown = ref("");
watch(
  () => props.request,
  (request) => {
    chosen.value = [];
    const sheets = request?.sheets.filter((s) => s.targets.length) ?? [];
    shown.value = sheets.find((s) => s.uid !== request?.sheet)?.uid ?? sheets[0]?.uid ?? "";
  },
);
const shownSheet = computed(() => props.request?.sheets.find((s) => s.uid === shown.value) ?? null);

function toggle(uid: string) {
  chosen.value = chosen.value.includes(uid) ? chosen.value.filter((u) => u !== uid) : [...chosen.value, uid];
}
</script>

<style scoped>
.link {
  display: grid;
  grid-template-columns: minmax(200px, 1fr) 2fr;
  gap: var(--eui-space-4);
  min-height: 360px;
}
.link__list {
  overflow: auto;
  max-height: 60vh;
}
.link__drawing {
  min-height: 360px;
  border: var(--eui-border-width) solid var(--eui-border-soft);
  border-radius: var(--eui-radius);
  overflow: hidden;
}
.link__sheet-button {
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.link__sheet-button--shown {
  color: var(--eui-accent);
}
.link__sheet-button:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.link__heading {
  margin: var(--eui-space-3) 0 var(--eui-space-1);
  font-size: var(--eui-font-size);
  font-weight: 600;
}
.link__option {
  display: flex;
  align-items: center;
  gap: var(--eui-space-2);
  min-height: var(--eui-row-height);
}
.link__empty {
  color: var(--eui-text-muted);
}
</style>
