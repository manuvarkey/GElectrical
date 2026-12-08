<!--
  SPDX-License-Identifier: MIT
  Copyright (c) 2026 Manu Varkey
  Adapted from GEstimator modern/src/components/ButtonTooltips.vue at 09cc2b88a86b01581351f46b16125d6a0495360f

  One themed tooltip overlay for the whole window. Mount it once near the
  root. Any element with `data-tooltip` gets help on hover (after a short
  delay) and on keyboard focus: its accessible name is the heading and the
  `data-tooltip` text the detail below it. Escape, a click or leaving the
  element closes it. `data-tooltip-heading` overrides the heading, for
  example a field caption on a wrapper around a control.
  `data-tooltip-image` adds a large image (URL) below the text, for example
  the picture of the selected entry of a list. Use it instead of
  `title`, which the platform draws unthemed and never shows on keyboard
  focus.
-->
<template>
  <Teleport to="body">
    <div
      v-if="content"
      :id="tooltipId"
      ref="panel"
      role="tooltip"
      class="eui-tooltip"
      :class="{ 'eui-tooltip--image': !!content.image }"
      :style="placement ? { left: `${placement.left}px`, top: `${placement.top}px` } : { visibility: 'hidden' }"
    >
      <strong class="eui-tooltip__heading" :aria-hidden="content.detail ? 'true' : undefined">{{
        content.heading
      }}</strong>
      <span v-if="content.detail" class="eui-tooltip__detail">
        <span v-for="(paragraph, index) in paragraphs(content.detail)" :key="index" class="eui-tooltip__paragraph">{{
          paragraph
        }}</span>
      </span>
      <img v-if="content.image" class="eui-tooltip__image" :src="content.image" alt="" @load="position" />
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useId } from "vue";

export interface EuiTooltipsProps {
  /** Hover delay in milliseconds before the tooltip appears. */
  delay?: number;
}

const props = withDefaults(defineProps<EuiTooltipsProps>(), { delay: 300 });

const tooltipId = `eui-tooltip-${useId()}`;
const panel = ref<HTMLElement>();
const content = ref<{ heading: string; detail: string; image?: string }>();
const placement = ref<{ left: number; top: number }>();
let anchor: HTMLElement | undefined;
// The element the help describes: the focused control inside the anchor, or the anchor.
let described: HTMLElement | undefined;
let showTimer: ReturnType<typeof setTimeout> | undefined;
let hideTimer: ReturnType<typeof setTimeout> | undefined;
let observer: MutationObserver | undefined;
let pointerInPanel = false;

// Node-type checks rather than instanceof, which fails across window globals.
function isElement(value: unknown): value is HTMLElement {
  return (value as Node | null)?.nodeType === 1;
}
function isNode(value: unknown): value is Node {
  return typeof (value as Node | null)?.nodeType === "number";
}

const EDITING =
  "input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]), textarea, select, " +
  "[contenteditable='true'], [role=combobox], [aria-expanded='true']";

/** A control inside `element` has focus for editing, or a dropdown in it is open. */
function editing(element: HTMLElement): boolean {
  if (element.matches("[aria-expanded='true']") || element.querySelector("[aria-expanded='true']")) return true;
  const focused = document.activeElement;
  return isElement(focused) && element.contains(focused) && focused.matches(EDITING);
}

function describe(element: HTMLElement, add: boolean) {
  const ids = new Set(element.getAttribute("aria-describedby")?.split(/\s+/).filter(Boolean));
  if (add) ids.add(tooltipId);
  else ids.delete(tooltipId);
  if (ids.size) element.setAttribute("aria-describedby", [...ids].join(" "));
  else element.removeAttribute("aria-describedby");
}

function close() {
  clearTimeout(showTimer);
  clearTimeout(hideTimer);
  observer?.disconnect();
  if (described) describe(described, false);
  anchor = undefined;
  described = undefined;
  content.value = undefined;
  placement.value = undefined;
  pointerInPanel = false;
}

function position() {
  if (!anchor || !panel.value) return;
  const target = anchor.getBoundingClientRect();
  if (target.bottom <= 0 || target.top >= window.innerHeight || target.right <= 0 || target.left >= window.innerWidth)
    return close();
  const box = panel.value.getBoundingClientRect();
  const margin = 8;
  const gap = 5;
  // Large image help goes beside its element (left, then right), so it never
  // covers the control; vertically it stays inside the window
  if (content.value?.image) {
    const top = Math.max(margin, Math.min(target.top, window.innerHeight - box.height - margin));
    if (target.left - gap - box.width >= margin) {
      placement.value = { left: target.left - gap - box.width, top };
      return;
    }
    if (target.right + gap + box.width <= window.innerWidth - margin) {
      placement.value = { left: target.right + gap, top };
      return;
    }
  }
  const below = target.bottom + gap;
  placement.value = {
    left: Math.max(margin, Math.min(target.left, window.innerWidth - box.width - margin)),
    top: below + box.height + margin <= window.innerHeight ? below : Math.max(margin, target.top - box.height - gap),
  };
}

function ownName(element: Element): string {
  const labelled = element
    .getAttribute("aria-labelledby")
    ?.split(/\s+/)
    .map((id) => document.getElementById(id)?.textContent ?? "")
    .join(" ");
  return labelled || element.getAttribute("aria-label") || "";
}

/** Paragraphs of the detail text: separated by blank lines; other line breaks are kept. */
function paragraphs(detail: string): string[] {
  return detail
    .split(/\n\s*\n/)
    .map((paragraph) => paragraph.trim())
    .filter(Boolean);
}

function heading(element: HTMLElement): string {
  const control = element.matches("input, select, textarea")
    ? (element as HTMLInputElement)
    : element.querySelector<HTMLInputElement>("input, select, textarea");
  // The control's own label, not a wrapping label that also holds units or values.
  const label = control && Array.from(control.labels ?? []).find((item) => !item.contains(control));
  const name =
    element.dataset.tooltipHeading ||
    ownName(element) ||
    (control && (ownName(control) || label?.textContent)) ||
    element.textContent ||
    "";
  return name.replace(/\s+/g, " ").trim();
}

async function show(element: HTMLElement) {
  if (anchor !== element || !element.isConnected || editing(element)) return close();
  const detail = element.dataset.tooltip?.trim() ?? "";
  const image = element.dataset.tooltipImage?.trim() || undefined;
  if (!detail && !image) return close();
  const title = heading(element);
  content.value = { heading: title || detail, detail: title && detail !== title ? detail : "", image };
  if (content.value.detail) {
    const focused = document.activeElement;
    described = isElement(focused) && focused !== element && element.contains(focused) ? focused : element;
    describe(described, true);
  }
  // A view can unmount the anchor while its help is visible.
  observer = new MutationObserver(() => {
    if (!element.isConnected || !element.getClientRects().length) close();
  });
  observer.observe(document.body, { childList: true, subtree: true });
  await nextTick();
  position();
}

function enter(target: EventTarget | null, delay: number) {
  if (!isElement(target)) return;
  const element = target.closest<HTMLElement>("[data-tooltip], [data-tooltip-image]");
  if (!element) return;
  if (editing(element)) return close();
  clearTimeout(hideTimer);
  if (element === anchor) return;
  close();
  anchor = element;
  showTimer = setTimeout(() => void show(element), delay);
}

function overPanel(event: PointerEvent) {
  const box = panel.value?.getBoundingClientRect();
  return (
    !!box &&
    event.clientX >= box.left &&
    event.clientX <= box.right &&
    event.clientY >= box.top &&
    event.clientY <= box.bottom
  );
}

function followPointer(event: PointerEvent) {
  if (overPanel(event)) {
    pointerInPanel = true;
    clearTimeout(hideTimer);
  } else if (pointerInPanel) {
    pointerInPanel = false;
    if (!anchor?.matches(":hover, :focus-visible")) hideTimer = setTimeout(close, 100);
  }
}

function pointerOver(event: PointerEvent) {
  if (event.pointerType === "touch") return;
  if (overPanel(event)) followPointer(event);
  else enter(event.target, props.delay);
}

function pointerOut(event: PointerEvent) {
  const from = event.target;
  const to = event.relatedTarget;
  if (!isNode(from) || !anchor?.contains(from)) return;
  if (isNode(to) && anchor.contains(to)) return;
  if (anchor === document.activeElement && anchor.matches(":focus-visible")) return;
  clearTimeout(showTimer);
  hideTimer = setTimeout(close, 100);
}

function focusIn(event: FocusEvent) {
  if (!isElement(event.target)) return;
  // Editing starts: no help over the control (or its dropdown)
  if (event.target.matches(EDITING)) return close();
  if (event.target.matches(":focus-visible")) enter(event.target, 0);
}

function focusOut(event: FocusEvent) {
  if (anchor && event.target === anchor && !anchor.matches(":hover")) close();
}

function escape(event: KeyboardEvent) {
  if (event.key === "Escape" || (anchor && editing(anchor))) close();
}

onMounted(() => {
  document.addEventListener("pointerover", pointerOver, true);
  document.addEventListener("pointerout", pointerOut, true);
  document.addEventListener("pointermove", followPointer, true);
  document.addEventListener("pointerdown", close, true);
  document.addEventListener("click", close, true);
  document.addEventListener("focusin", focusIn, true);
  document.addEventListener("focusout", focusOut, true);
  document.addEventListener("keydown", escape, true);
  window.addEventListener("resize", position);
  window.addEventListener("scroll", position, true);
});
onBeforeUnmount(() => {
  document.removeEventListener("pointerover", pointerOver, true);
  document.removeEventListener("pointerout", pointerOut, true);
  document.removeEventListener("pointermove", followPointer, true);
  document.removeEventListener("pointerdown", close, true);
  document.removeEventListener("click", close, true);
  document.removeEventListener("focusin", focusIn, true);
  document.removeEventListener("focusout", focusOut, true);
  document.removeEventListener("keydown", escape, true);
  window.removeEventListener("resize", position);
  window.removeEventListener("scroll", position, true);
  close();
});
</script>

<style>
.eui-tooltip {
  position: fixed;
  z-index: var(--eui-z-tooltip);
  pointer-events: none;
  display: grid;
  gap: var(--eui-space-1);
  inline-size: max-content;
  max-inline-size: min(300px, calc(100vw - 16px));
  padding: var(--eui-space-3) var(--eui-space-4);
  border: var(--eui-border-width) solid var(--eui-border);
  border-radius: var(--eui-radius);
  background: var(--eui-raised);
  box-shadow: var(--eui-shadow);
  color: var(--eui-text);
  font-family: var(--eui-font-family);
  font-size: var(--eui-font-size);
  line-height: var(--eui-line-height);
  overflow-wrap: anywhere;
}
.eui-tooltip__heading {
  font-weight: 600;
}
.eui-tooltip__detail {
  display: grid;
  gap: var(--eui-space-3);
  color: var(--eui-text-muted);
}
.eui-tooltip__paragraph {
  white-space: pre-line;
}
.eui-tooltip--image {
  max-inline-size: calc(100vw - 16px);
}
.eui-tooltip__image {
  display: block;
  block-size: min(400px, 60vh);
  inline-size: auto;
  max-inline-size: calc(100vw - 40px);
  object-fit: contain;
  background: #fff;
  border-radius: var(--eui-radius);
}
</style>
