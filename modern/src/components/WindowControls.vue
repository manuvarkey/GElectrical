<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Window buttons of the client-side title bar (as GEstimator): minimise,
     maximise and close, at the end of the header bar. Only in the desktop
     shell; a browser keeps its own window frame. -->
<template>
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
</script>

<style scoped>
.window-controls {
  display: flex;
  align-items: center;
  gap: 1px;
  padding-left: 4px;
  border-left: var(--eui-border-width) solid var(--eui-border);
}
.window-controls__button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  color: var(--eui-icon);
}
.window-controls__button:hover {
  background: var(--eui-accent-soft);
  box-shadow: inset 0 0 0 1px var(--eui-accent);
  color: var(--eui-accent);
}
.window-controls__button--close:hover {
  background: #b91c1c;
  box-shadow: inset 0 0 0 1px #b91c1c;
  color: #fff;
}
.window-controls__button:focus-visible {
  outline-offset: -2px;
}
</style>
