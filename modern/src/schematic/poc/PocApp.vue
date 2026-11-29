<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- M7 proof of concept page for the custom SVG editor (ADR 0005): fixture, tools and command recorder. -->
<template>
  <div class="poc">
    <header class="poc__bar" role="toolbar" aria-label="Schematic proof of concept">
      <label>
        Data
        <select v-model="dataset" data-test="dataset">
          <option value="sample">sample.gepro</option>
          <option value="synthetic">Synthetic 1,000</option>
        </select>
      </label>
      <label v-if="dataset === 'sample'">
        Sheet
        <select v-model="sheetId">
          <option v-for="s in backend.sheets.value" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
      </label>
      <span class="poc__sep" />
      <button type="button" :aria-pressed="tool.mode === 'select'" @click="tool = { mode: 'select' }">Select</button>
      <button type="button" :aria-pressed="tool.mode === 'wire'" @click="tool = { mode: 'wire', points: [] }">
        Wire
      </button>
      <label>
        Insert
        <select
          :value="tool.mode === 'insert' ? tool.code : ''"
          @change="startInsert(($event.target as HTMLSelectElement).value)"
        >
          <option value="">—</option>
          <option v-for="t in catalog.types" :key="t.code" :value="t.code">{{ t.name }}</option>
        </select>
      </label>
      <button type="button" @click="editor?.fit()">Fit</button>
      <button type="button" @click="toggleTheme">{{ dark ? "Light" : "Dark" }}</button>
      <span class="poc__status" aria-live="polite">
        {{ toolText }} · {{ pointer[0] }}, {{ pointer[1] }} · {{ selection.length }} selected ·
        {{ commandCount }} commands
      </span>
    </header>
    <main class="poc__canvas">
      <SvgSchematic
        :key="generation"
        ref="editor"
        v-model:tool="tool"
        v-model:selection="selection"
        :backend="backend"
        :sheet-id="sheetId"
        :stroke-widths="fixture.strokeWidths"
        @pointer="pointer = $event"
      />
    </main>
    <footer class="poc__log" aria-label="Recorded commands">
      <code v-for="(cmd, i) in lastCommands" :key="i">{{ cmd.method }} {{ JSON.stringify(cmd.params) }}</code>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from "vue";
import { useTheme } from "@kavilgroup/engineering-ui/theme";
import type { EuiPoint, EuiViewport } from "@kavilgroup/engineering-ui/drawing";
import SvgSchematic from "../svg/SvgSchematic.vue";
import { StubBackend } from "../stubBackend";
import { syntheticSheet } from "../synthetic";
import type { EditorTool } from "../editing";
import type { Catalog, Point, SceneFixture } from "../types";
import sampleJson from "../fixtures/sample.json";
import catalogJson from "../fixtures/catalog.json";

type Dataset = "sample" | "synthetic";

interface EditorApi {
  fit(): void;
  getView(): EuiViewport;
  setView(view: EuiViewport): void;
  toClient(point: Point): EuiPoint;
  renderedGeometry(): Record<string, string>;
}

const fixture = sampleJson as unknown as SceneFixture;
const catalog = catalogJson as unknown as Catalog;
const params = new URLSearchParams(location.search);

const dataset = ref<Dataset>(params.get("data") === "synthetic" ? "synthetic" : "sample");
const backend = shallowRef(makeBackend(dataset.value));
const sheetId = ref(backend.value.sheets.value[0]?.id ?? "");
const tool = ref<EditorTool>({ mode: "select" });
const selection = ref<string[]>([]);
const pointer = ref<Point>([0, 0]);
const editor = ref<EditorApi | null>(null);
const theme = useTheme();
const dark = computed(() => theme.resolved.value === "dark");
const revision = ref(0);
const generation = ref(0); // remounts the editor for a new stub backend

function makeBackend(data: Dataset): StubBackend {
  const sheets = data === "synthetic" ? [syntheticSheet(catalog)] : fixture.sheets;
  const stub = new StubBackend(sheets, catalog);
  stub.listeners.add(() => revision.value++);
  return stub;
}

function reset(): void {
  backend.value = makeBackend(dataset.value);
  sheetId.value = backend.value.sheets.value[0]?.id ?? "";
  tool.value = { mode: "select" };
  selection.value = [];
  revision.value++;
  generation.value++;
}

watch(dataset, reset);

const commandCount = computed(() => (void revision.value, backend.value.commands.length));
const lastCommands = computed(() => (void revision.value, backend.value.commands.slice(-4)));
const toolText = computed(() => {
  const t = tool.value;
  if (t.mode === "insert") return `Insert ${t.code.replace("element_", "")} (${t.orientation}, port ${t.port})`;
  if (t.mode === "wire") return `Wire (${t.points.length} points)`;
  return "Select";
});

function startInsert(code: string): void {
  tool.value = code ? { mode: "insert", code, orientation: "vertical", port: 0 } : { mode: "select" };
}

async function toggleTheme(): Promise<void> {
  theme.setPreference(dark.value ? "light" : "dark");
  await nextTick();
}

function frame(): Promise<number> {
  return new Promise((resolve) => requestAnimationFrame(resolve));
}

async function settle(): Promise<void> {
  await nextTick();
  await frame();
  await frame();
}

function stats(values: number[]): { median: number; p95: number; max: number; n: number } {
  const sorted = [...values].sort((a, b) => a - b);
  const at = (q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))] ?? 0;
  return { median: at(0.5), p95: at(0.95), max: sorted[sorted.length - 1] ?? 0, n: sorted.length };
}

/** Automation and measurement hooks for tools/schematic_poc_bench.mjs. */
const api = {
  async configure(next: { dataset?: Dataset }): Promise<number> {
    const start = performance.now();
    if (next.dataset && next.dataset !== dataset.value) dataset.value = next.dataset;
    else reset();
    await settle();
    return performance.now() - start;
  },
  setSheet: async (id: string) => {
    sheetId.value = id;
    await settle();
  },
  setTool: async (next: EditorTool) => {
    tool.value = next;
    await settle();
  },
  toClient: (point: Point) => editor.value?.toClient(point) ?? { x: 0, y: 0 },
  commands: () => structuredClone(backend.value.commands),
  sheets: () => structuredClone(backend.value.sheets.value),
  selection: () => [...selection.value],
  renderedGeometry: () => editor.value?.renderedGeometry() ?? {},
  settle,
  fit: async () => {
    editor.value?.fit();
    await settle();
  },
  setView: async (view: EuiViewport) => {
    editor.value?.setView(view);
    await settle();
  },
  getView: () => editor.value?.getView(),
  /** Pan/zoom frames: frame-to-frame time while the view changes every frame. */
  async measurePanZoom(frames = 120) {
    const el = editor.value;
    if (!el) return null;
    const base = el.getView();
    const intervals: number[] = [];
    const scripting: number[] = [];
    // Frame pacing of the browser with nothing changing (headless Chromium paces at its own rate)
    const idle: number[] = [];
    let last = await frame();
    for (let i = 0; i < 30; i++) {
      const now = await frame();
      idle.push(now - last);
      last = now;
    }
    for (let i = 0; i < frames; i++) {
      const t0 = performance.now();
      const zoom = 1 + 0.25 * Math.sin(i / 10);
      el.setView({ scale: base.scale * zoom, tx: base.tx + (i % 40) * 4, ty: base.ty + (i % 30) * 3 });
      scripting.push(performance.now() - t0);
      const now = await frame();
      intervals.push(now - last);
      last = now;
    }
    el.setView(base);
    return { idle: stats(idle), frame: stats(intervals), scripting: stats(scripting) };
  },
  /** Selection update: from setting the selection to the second animation frame after it. */
  async measureSelection(repeats = 5) {
    const ids = backend.value.sheet(sheetId.value).elements.map((e) => e.id);
    const all: number[] = [];
    const one: number[] = [];
    for (let i = 0; i < repeats; i++) {
      let t0 = performance.now();
      selection.value = ids;
      await settle();
      all.push(performance.now() - t0);
      t0 = performance.now();
      selection.value = [ids[i] ?? ""];
      await settle();
      one.push(performance.now() - t0);
      selection.value = [];
      await settle();
    }
    return { all: stats(all), one: stats(one), elements: ids.length };
  },
};
(window as unknown as { __schematicPoc: typeof api }).__schematicPoc = api;
</script>

<style scoped>
.poc {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: var(--eui-background);
  color: var(--eui-text);
  font: var(--eui-font-size-body, 13px) / 1.4 var(--eui-font-sans, sans-serif);
}
.poc__bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--eui-space-3, 8px);
  padding: var(--eui-space-2, 4px) var(--eui-space-4, 12px);
  background: var(--eui-panel);
  border-bottom: 1px solid var(--eui-border-soft);
}
.poc__bar button[aria-pressed="true"] {
  outline: 2px solid var(--eui-accent);
}
.poc__sep {
  flex: 0 0 1px;
  align-self: stretch;
  background: var(--eui-border-soft);
}
.poc__status {
  margin-left: auto;
  color: var(--eui-text-muted);
  font-variant-numeric: tabular-nums;
}
.poc__canvas {
  display: flex;
  flex: 1;
  min-height: 0;
}
.poc__log {
  display: flex;
  flex-direction: column;
  max-height: 6em;
  overflow: auto;
  padding: var(--eui-space-2, 4px) var(--eui-space-4, 12px);
  background: var(--eui-panel);
  border-top: 1px solid var(--eui-border-soft);
  font-size: 11px;
}
</style>
