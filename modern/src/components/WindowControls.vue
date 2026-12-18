<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- Window buttons of the client-side title bar (as GEstimator): minimise,
     maximise and close, at the end of the header bar. Only in the desktop
     shell; a browser keeps its own window frame. The desktop theme styles
     give the buttons each desktop's shape (styles at the end). -->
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
  border-radius: var(--eui-tool-radius);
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

/* Desktop theme styles (data-theme-style on the root element): the buttons
   take the shape of the desktop's own window buttons, so the window fits in.
   The close button's red is the desktop's warning red for that action. */

/* GNOME (Adwaita): small round buttons with a grey fill, no separator. */
:root[data-theme-style="adwaita"] .window-controls {
  gap: 10px;
  padding: 0 4px 0 8px;
  border-left: 0;
}
:root[data-theme-style="adwaita"] .window-controls__button {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--eui-hover-fill);
  color: var(--eui-text);
}
:root[data-theme-style="adwaita"] .window-controls__button:hover {
  background: var(--eui-pressed-fill);
  box-shadow: none;
  color: var(--eui-text);
}

/* KDE (Breeze): plain icons; hover shows a round tint, red for close. */
:root[data-theme-style="breeze"] .window-controls {
  gap: 6px;
  padding: 0 4px 0 8px;
  border-left: 0;
}
:root[data-theme-style="breeze"] .window-controls__button {
  width: 24px;
  height: 24px;
  border-radius: 50%;
}
:root[data-theme-style="breeze"] .window-controls__button:hover {
  background: var(--eui-hover-fill);
  box-shadow: none;
  color: var(--eui-text);
}
:root[data-theme-style="breeze"] .window-controls__button--close:hover {
  background: #da4453;
  color: #fff;
}

/* Windows (Fluent): wide square caption buttons that fill the title bar's
   full height and end at the window's right edge, as Windows draws them:
   the toolbar stretches to the header bar's height and cancels its 8 px
   end padding; the buttons stretch with it. Red close on hover. */
:root[data-theme-style="fluent"] .window-controls {
  align-self: stretch;
  align-items: stretch;
  gap: 0;
  margin-inline-end: -8px;
  padding-left: 8px;
  border-left: 0;
}
:root[data-theme-style="fluent"] .window-controls__button {
  width: 46px;
  height: auto;
  border-radius: 0;
}
:root[data-theme-style="fluent"] .window-controls__button:hover {
  background: var(--eui-hover-fill);
  box-shadow: none;
  color: var(--eui-text);
}
:root[data-theme-style="fluent"] .window-controls__button--close:hover {
  background: #c42b1c;
  color: #fff;
}
</style>
