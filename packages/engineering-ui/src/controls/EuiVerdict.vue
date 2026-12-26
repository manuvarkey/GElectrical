<!-- SPDX-License-Identifier: MIT -->
<!-- One line of a check result: an icon and a text in the colour of the
     status (passed, failed, warning or information), with optional actions
     after the text, such as a link that selects the items concerned. -->
<template>
  <p class="eui-verdict" :data-status="status" :role="status === 'fail' || status === 'warning' ? 'status' : undefined">
    <EuiIcon class="eui-verdict__icon" :name="ICONS[status]" :size="16" />
    <span class="eui-verdict__text">
      <slot />
      <span v-if="$slots.actions" class="eui-verdict__actions"><slot name="actions" /></span>
    </span>
  </p>
</template>

<script setup lang="ts">
import { EuiIcon } from "../icons";
import type { EuiIconName } from "../icons";

export type EuiVerdictStatus = "pass" | "fail" | "warning" | "info";

export interface EuiVerdictProps {
  /** Result of the check; it sets the icon and the colour. */
  status: EuiVerdictStatus;
}

defineProps<EuiVerdictProps>();

const ICONS: Record<EuiVerdictStatus, EuiIconName> = {
  pass: "success",
  fail: "error",
  warning: "warning",
  info: "info",
};
</script>

<style scoped>
.eui-verdict {
  display: flex;
  align-items: flex-start;
  gap: var(--eui-space-1);
  margin: 0;
  color: var(--eui-text);
}
.eui-verdict__icon {
  flex: none;
  /* On the first line of the text */
  margin-top: 1px;
}
.eui-verdict[data-status="pass"] {
  color: var(--eui-success);
}
.eui-verdict[data-status="fail"] {
  color: var(--eui-danger);
}
.eui-verdict[data-status="warning"] {
  color: var(--eui-warning);
}
.eui-verdict[data-status="info"] .eui-verdict__icon {
  color: var(--eui-icon);
}
.eui-verdict__actions {
  margin-left: var(--eui-space-1);
}
</style>
