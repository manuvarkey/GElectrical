<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Client-side title bar of the desktop window (as GEstimator): the
     document title, which drags the window like the rest of the ribbon tab
     strip, and minimise, maximise and close buttons. Only in the desktop
     shell; a browser keeps its own window frame. -->
<template>
  <span class="window-title" data-tauri-drag-region :title="title">{{ title }}</span>
  <div class="window-controls" role="toolbar" aria-label="Window controls">
    <button
      type="button"
      class="eui-plain-button window-controls__button"
      aria-label="Minimize window"
      data-tooltip="Minimize"
      @click="windowAction('minimize')"
    >
      <EuiIcon name="minimize" :size="16" />
    </button>
    <button
      type="button"
      class="eui-plain-button window-controls__button"
      aria-label="Maximize or restore window"
      data-tooltip="Maximize or restore"
      @click="windowAction('maximize')"
    >
      <EuiIcon name="maximize" :size="15" />
    </button>
    <button
      type="button"
      class="eui-plain-button window-controls__button window-controls__button--close"
      aria-label="Close window"
      data-tooltip="Close"
      @click="windowAction('close')"
    >
      <EuiIcon name="close" :size="16" />
    </button>
  </div>
</template>

<script setup lang="ts">
import { EuiIcon } from "@kavilgroup/engineering-ui/icons";
import { windowAction } from "../services/native";

defineProps<{ title: string }>();
</script>

<style scoped>
.window-title {
  overflow: hidden;
  max-width: 40vw;
  color: var(--eui-text-muted);
  font-size: var(--eui-font-size-small);
  white-space: nowrap;
  text-overflow: ellipsis;
  cursor: default;
}
.window-controls {
  display: flex;
  align-self: stretch;
  margin-right: calc(-1 * var(--eui-space-5));
}
.window-controls__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  color: var(--eui-icon);
}
.window-controls__button:hover {
  background: var(--eui-hover);
}
.window-controls__button--close:hover {
  background: #c42b1c;
  color: #fff;
}
.window-controls__button:focus-visible {
  outline-offset: -2px;
}
</style>
