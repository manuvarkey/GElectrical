<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Link cross references (B15): the selected cross-reference element is
     linked with cross-reference elements chosen on the sheets; Python sets the
     reference and the sheet numbers (ProjectModel.link_references). The legacy
     dialog picked the targets on drawings of every sheet; this one lists them
     by sheet. -->
<template>
  <EuiDialog
    :model-value="!!request"
    title="Link references"
    :width="520"
    @update:model-value="!$event && emit('cancel')"
    @cancel="emit('cancel')"
  >
    <template #description>Select the cross-reference elements to link with {{ request?.label }}.</template>
    <p v-if="request && !request.sheets.some((s) => s.targets.length)" class="link__empty">
      There are no other cross-reference elements in the project.
    </p>
    <div v-for="sheet in request?.sheets ?? []" :key="sheet.uid" class="link__sheet">
      <template v-if="sheet.targets.length">
        <h3 class="link__heading">{{ sheet.name }}</h3>
        <label v-for="target in sheet.targets" :key="target.uid" class="link__option">
          <input v-model="chosen" type="checkbox" :value="target.uid" />
          <span>{{ target.label }}</span>
        </label>
      </template>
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
import { ref, watch } from "vue";
import { QBtn } from "quasar";
import { EuiDialog } from "@kavilgroup/engineering-ui/dialogs";

export interface LinkTarget {
  uid: string;
  label: string;
}

export interface LinkRequest {
  uid: string;
  label: string;
  sheets: { uid: string; name: string; targets: LinkTarget[] }[];
}

const props = defineProps<{ request: LinkRequest | null }>();
const emit = defineEmits<{ cancel: []; apply: [targets: string[]] }>();

const chosen = ref<string[]>([]);
watch(
  () => props.request,
  () => (chosen.value = []),
);
</script>

<style scoped>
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
