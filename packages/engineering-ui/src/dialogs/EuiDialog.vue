<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/components/PersistentDialog.vue at e4e4fb295899feda5253ba216613c70c1f256d4e

  Modal dialog for bounded tasks, built on Quasar's QDialog (focus trap and
  focus restore). Enter applies (outside multi-line fields and buttons),
  Escape cancels; both are blocked while busy. A `resizable` dialog has a
  size grip at its lower right corner and reports the size the user drags
  it to (`resize`), so the host can keep it. A `modeless` dialog has no
  backdrop and no focus trap: the page behind it stays usable (for example
  a graph that follows what the user changes), and it can be moved by its
  title bar.
-->
<template>
  <QDialog
    :model-value="modelValue"
    :aria-labelledby="`${uid}-title`"
    :aria-describedby="$slots.description ? `${uid}-description` : undefined"
    no-backdrop-dismiss
    no-esc-dismiss
    :seamless="modeless"
    :transition-duration="120"
    @update:model-value="update"
    @keydown="keydown"
    @show="emit('show')"
    @before-hide="measure"
  >
    <QCard
      ref="card"
      class="eui-dialog"
      :class="{ 'eui-dialog--resizable': resizable, 'eui-dialog--modeless': modeless }"
      :style="{
        width: `${size?.[0] ?? width}px`,
        height: size ? `${size[1]}px` : height ? `${height}px` : undefined,
        transform: offset[0] || offset[1] ? `translate(${offset[0]}px, ${offset[1]}px)` : undefined,
      }"
    >
      <header class="eui-dialog__header" @pointerdown="startMove">
        <h2 :id="`${uid}-title`" class="eui-dialog__title">{{ title }}</h2>
        <span
          v-if="help"
          class="eui-dialog__help"
          tabindex="0"
          role="img"
          :aria-label="`About ${title}`"
          :data-tooltip-heading="title"
          :data-tooltip="help"
        >
          <EuiIcon name="help" :size="16" />
        </span>
        <button
          type="button"
          class="eui-dialog__close eui-plain-button"
          :aria-label="closeLabel"
          :data-tooltip="closeLabel"
          :disabled="busy"
          @click="cancel"
        >
          <EuiIcon name="close" :size="16" />
        </button>
      </header>
      <p v-if="$slots.description" :id="`${uid}-description`" class="eui-dialog__description">
        <slot name="description" />
      </p>
      <div class="eui-dialog__content">
        <slot />
      </div>
      <footer v-if="applyLabel || $slots.actions" class="eui-dialog__actions">
        <slot name="actions">
          <QBtn
            class="eui-compact eui-dialog__cancel"
            flat
            no-caps
            :label="cancelLabel"
            :disable="busy"
            @click="cancel"
          />
          <QBtn
            class="eui-compact eui-dialog__apply"
            unelevated
            no-caps
            :label="applyLabel"
            :loading="busy"
            :disable="applyDisabled || busy"
            @click="apply"
          />
        </slot>
      </footer>
    </QCard>
  </QDialog>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, useId, watch } from "vue";
import { QBtn, QCard, QDialog } from "quasar";
import EuiIcon from "../icons/EuiIcon.vue";

export interface EuiDialogProps {
  modelValue: boolean;
  title: string;
  /** Explanation behind a "?" in the title bar, for text that is not needed each time. */
  help?: string;
  /** Label of the primary button; omit for dialogs with custom actions or none. */
  applyLabel?: string;
  cancelLabel?: string;
  closeLabel?: string;
  applyDisabled?: boolean;
  /** Blocks closing and applying while an operation runs. */
  busy?: boolean;
  /** Card width in px (capped to the viewport). */
  width?: number;
  /** Card height in px (capped to the viewport); default fits the content. */
  height?: number;
  /** The user can drag the lower right corner to resize the dialog. */
  resizable?: boolean;
  /** No backdrop or focus trap, so the page stays usable; the title bar moves the dialog. */
  modeless?: boolean;
}

const props = withDefaults(defineProps<EuiDialogProps>(), {
  help: "",
  applyLabel: "",
  cancelLabel: "Cancel",
  closeLabel: "Close dialog",
  applyDisabled: false,
  busy: false,
  width: 480,
  height: undefined,
  resizable: false,
  modeless: false,
});
const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  apply: [];
  cancel: [];
  show: [];
  /** Size the user resized a `resizable` dialog to (px, after the drag settles). */
  resize: [width: number, height: number];
}>();

const uid = useId();
const card = ref<{ $el: HTMLElement } | null>(null);
let observer: ResizeObserver | undefined;
let settle: ReturnType<typeof setTimeout> | undefined;
/** Inline size at the opening or after the last change. */
let opening: string | null = null;
let observed: HTMLElement | undefined;

/** Keeps and reports the card size when the user changed it. The browser writes a dragged size in the inline style;
 *  other changes, such as longer content, leave the style alone and do not count. */
function measure() {
  const element = observed;
  if (!element?.isConnected || !element.offsetWidth) return;
  const styled = `${element.style.width} ${element.style.height}`;
  if (opening === null) opening = styled;
  if (styled === opening) return;
  opening = styled;
  size.value = [element.offsetWidth, element.offsetHeight];
  emit("resize", ...size.value);
}

function observe(element: HTMLElement | undefined) {
  observer?.disconnect();
  observed = props.resizable ? element : undefined;
  opening = null;
  if (!observed) return;
  measure(); // the opening size
  if (typeof ResizeObserver === "function") {
    observer = new ResizeObserver(() => {
      clearTimeout(settle);
      settle = setTimeout(measure, 250);
    });
    observer.observe(observed);
  }
}

// Moving a modeless dialog by its title bar: `offset` is added to the centred
// place, and starts again at the centre each time the dialog opens.
const offset = ref<[number, number]>([0, 0]);
// Size the user resized the dialog to (null: the size of the props). The
// browser keeps a resized size in the inline style, which Vue writes again on
// each change of the style or the content, so it is kept here too.
const size = ref<[number, number] | null>(null);
watch(
  () => props.modelValue,
  (open) => {
    if (!open) return;
    offset.value = [0, 0];
    size.value = null;
  },
);

function startMove(event: PointerEvent) {
  if (!props.modeless || event.button !== 0 || (event.target as HTMLElement).closest("button")) return;
  const header = event.currentTarget as HTMLElement;
  const element = card.value?.$el as HTMLElement | undefined;
  if (props.resizable && element) size.value = [element.offsetWidth, element.offsetHeight];
  const [startX, startY] = [event.clientX - offset.value[0], event.clientY - offset.value[1]];
  header.setPointerCapture(event.pointerId);
  // Keep the title bar on the screen, so the dialog can always be moved back
  const [limitX, limitY] = [window.innerWidth / 2, window.innerHeight / 2];
  const move = (next: PointerEvent) => {
    offset.value = [
      Math.max(-limitX, Math.min(limitX, next.clientX - startX)),
      Math.max(-limitY, Math.min(limitY, next.clientY - startY)),
    ];
  };
  const stop = () => {
    header.removeEventListener("pointermove", move);
    header.removeEventListener("pointerup", stop);
    header.removeEventListener("pointercancel", stop);
  };
  header.addEventListener("pointermove", move);
  header.addEventListener("pointerup", stop);
  header.addEventListener("pointercancel", stop);
  event.preventDefault();
}

watch(
  () => card.value?.$el as HTMLElement | undefined,
  (element) => observe(element),
);
onBeforeUnmount(() => {
  clearTimeout(settle);
  observer?.disconnect();
});

function update(value: boolean) {
  if (!value && props.busy) return;
  emit("update:modelValue", value);
}

function cancel() {
  if (props.busy) return;
  emit("cancel");
  emit("update:modelValue", false);
}

function apply() {
  if (props.busy || props.applyDisabled || !props.applyLabel) return;
  emit("apply");
}

function keydown(event: KeyboardEvent) {
  if (event.key === "Escape") {
    // Leave Escape to an open child popup (for example a selector menu).
    if (event.defaultPrevented || (event.target as HTMLElement).closest("[aria-expanded='true']")) return;
    event.preventDefault();
    cancel();
    return;
  }
  if (event.key !== "Enter" || event.defaultPrevented || event.shiftKey || event.altKey || event.ctrlKey) return;
  const target = event.target as HTMLElement;
  if (target.closest("textarea, button, a, [role='combobox'], [role='listbox'], [role='checkbox']")) return;
  event.preventDefault();
  apply();
}
</script>

<style scoped>
.eui-dialog {
  display: flex;
  flex-direction: column;
  max-width: calc(100vw - 2 * var(--eui-space-6));
  max-height: calc(100vh - 2 * var(--eui-space-6));
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius-large);
  box-shadow: var(--eui-shadow);
  font-family: var(--eui-font-family);
  font-size: var(--eui-font-size);
}
.eui-dialog--resizable {
  resize: both;
  overflow: hidden;
  min-width: 360px;
  min-height: 240px;
}
.eui-dialog__header {
  display: flex;
  align-items: center;
  gap: var(--eui-space-4);
  padding: var(--eui-space-4) var(--eui-space-4) var(--eui-space-4) var(--eui-space-6);
  border-bottom: var(--eui-border-width) solid var(--eui-border-soft);
}
.eui-dialog--modeless .eui-dialog__header {
  cursor: move;
  user-select: none;
}
.eui-dialog__title {
  flex: 1;
  margin: 0;
  font-size: var(--eui-font-size-heading);
  font-weight: 600;
  line-height: var(--eui-line-height);
  letter-spacing: normal;
}
.eui-dialog__help {
  display: flex;
  padding: var(--eui-space-2);
  border-radius: var(--eui-radius);
  color: var(--eui-icon);
}
.eui-dialog__help:focus-visible {
  outline: var(--eui-focus-width) solid var(--eui-focus-ring);
}
.eui-dialog__close {
  display: flex;
  padding: var(--eui-space-2);
  border-radius: var(--eui-radius);
  color: var(--eui-text-muted);
}
.eui-dialog__close:hover:not(:disabled) {
  background: var(--eui-hover);
  color: var(--eui-text);
}
.eui-dialog__description {
  margin: 0;
  padding: var(--eui-space-4) var(--eui-space-6) 0;
  color: var(--eui-text-muted);
}
.eui-dialog__content {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: var(--eui-space-5) var(--eui-space-6);
}
.eui-dialog__actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--eui-space-4);
  padding: var(--eui-space-4) var(--eui-space-6);
  border-top: var(--eui-border-width) solid var(--eui-border-soft);
}
.eui-dialog__cancel {
  color: var(--eui-text);
}
.eui-dialog__apply {
  background: var(--eui-accent-fill);
  color: var(--eui-on-accent);
  font-weight: 600;
}
</style>
