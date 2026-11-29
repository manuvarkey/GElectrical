#!/usr/bin/env node
// SPDX-License-Identifier: GPL-3.0-or-later
// M7 schematic editor proof of concept: scripted scenario, fidelity checks and
// measurements for the custom SVG editor in Chromium. The maxGraph candidate
// was removed after ADR 0005 was accepted; its figures are in the ADR.
//
// Usage:
//   node tools/schematic_poc_bench.mjs [--url http://127.0.0.1:1430] [--out results.json]
//        [--update] [--headed] [--screenshots DIR] [--scenario-only]
//
// Without --url the modern/ app is built and served with `vite preview`
// (production bundle). The scenario performs scripted pointer and keyboard
// actions; the recorded commands must equal tests/schematic/poc_scenario.json
// (--update rewrites it). The Python
// test tests/services/test_schematic_replay.py replays that file through the
// real backend and the legacy engine.

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { tmpdir, cpus, totalmem } from "node:os";
import { chromium } from "playwright";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SCENARIO_FILE = join(root, "tests", "schematic", "poc_scenario.json");
const args = process.argv.slice(2);
const option = (name) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : undefined;
};
const flag = (name) => args.includes(name);

// -- serving -------------------------------------------------------------------------

async function serve() {
  const given = option("--url");
  if (given) return { url: given.replace(/\/$/, ""), close: async () => {} };
  const { build, preview } = await import("vite");
  const modern = join(root, "modern");
  await build({ root: modern, configFile: join(modern, "vite.config.ts"), logLevel: "warn" });
  const server = await preview({
    root: modern,
    configFile: join(modern, "vite.config.ts"),
    preview: { port: 1431, strictPort: false, host: "127.0.0.1" },
  });
  const url = server.resolvedUrls?.local?.[0]?.replace(/\/$/, "") ?? "http://127.0.0.1:1431";
  return { url, close: () => new Promise((r) => server.httpServer.close(r)) };
}

/** Minified + gzipped size of the editor (Vue and EngineeringUI external). */
async function bundleSizes() {
  const { build } = await import("vite");
  const vue = (await import("@vitejs/plugin-vue")).default;
  const outDir = join(tmpdir(), `gelectrical-m7-sizes-${process.pid}`);
  const result = await build({
    configFile: false,
    logLevel: "silent",
    root: join(root, "modern"),
    plugins: [vue()],
    resolve: { conditions: ["source", "module", "browser", "development|production"] },
    build: {
      outDir,
      emptyOutDir: true,
      minify: true,
      lib: {
        entry: {
          svg: join(root, "modern/src/schematic/svg/SvgSchematic.vue"),
        },
        formats: ["es"],
      },
      rolldownOptions: { external: (id) => id === "vue" || id.startsWith("@kavilgroup/") },
    },
  });
  const outputs = (Array.isArray(result) ? result : [result]).flatMap((r) => r.output);
  const sizes = {};
  // Each entry plus the chunks it imports (shared chunks counted for both)
  const byName = new Map(outputs.filter((o) => o.type === "chunk").map((o) => [o.fileName, o]));
  for (const chunk of byName.values()) {
    if (!chunk.isEntry) continue;
    const seen = new Set();
    const walk = (name) => {
      if (seen.has(name)) return;
      seen.add(name);
      for (const imp of byName.get(name)?.imports ?? []) walk(imp);
    };
    walk(chunk.fileName);
    const code = [...seen].map((n) => byName.get(n)?.code ?? "").join("\n");
    sizes[chunk.name] = { minifiedBytes: Buffer.byteLength(code), gzipBytes: gzipSync(code).length };
  }
  return sizes;
}

// -- page helpers ----------------------------------------------------------------------

const poc = (page, fn, arg) =>
  page.evaluate(
    ([body, a]) => new Function("api", "arg", `return (${body})(api, arg)`)(window.__schematicPoc, a),
    [fn.toString(), arg],
  );

async function client(page, point) {
  return poc(page, (api, p) => api.toClient(p), point);
}

async function click(page, point, options = {}) {
  const p = await client(page, point);
  await page.mouse.click(p.x, p.y, options);
  await poc(page, (api) => api.settle());
}

async function hover(page, point) {
  const p = await client(page, point);
  await page.mouse.move(p.x, p.y, { steps: 2 });
  await poc(page, (api) => api.settle());
}

async function drag(page, from, to) {
  const a = await client(page, from);
  const b = await client(page, to);
  await page.mouse.move(a.x, a.y);
  await page.mouse.down();
  await page.mouse.move((a.x + b.x) / 2, (a.y + b.y) / 2, { steps: 4 });
  await page.mouse.move(b.x, b.y, { steps: 4 });
  await page.mouse.up();
  await poc(page, (api) => api.settle());
}

async function key(page, name) {
  await page.keyboard.press(name);
  await poc(page, (api) => api.settle());
}

async function setTool(page, tool) {
  await poc(page, (api, t) => api.setTool(t), tool);
}

async function focusCanvas(page) {
  await page.locator('[role="application"]').focus();
}

// -- scenario --------------------------------------------------------------------------

/**
 * Scripted user actions (drawing coordinates, sheet s0 of sample.gepro).
 * New elements: new1 breaker, new2 cable (attached by port 1), new3 load (horizontal),
 * new4/new5/new6 wires.
 */
async function scenario(page) {
  await poc(page, (api) => api.setSheet("s0"));
  await poc(page, (api) => api.setView({ scale: 1, tx: -560, ty: -40 }));
  await focusCanvas(page);
  const steps = [];
  const step = async (name, fn) => {
    await fn();
    steps.push(name);
  };
  await step("insert breaker", async () => {
    await setTool(page, { mode: "insert", code: "element_circuitbreaker", orientation: "vertical", port: 0 });
    await hover(page, [722, 158]);
    await click(page, [722, 158]);
  });
  await step("insert cable on port 1 (C)", async () => {
    await setTool(page, { mode: "insert", code: "element_line_cable", orientation: "vertical", port: 0 });
    await hover(page, [720, 320]);
    await key(page, "c");
    await click(page, [720, 320]);
  });
  await step("insert load rotated (R)", async () => {
    await setTool(page, { mode: "insert", code: "element_load", orientation: "vertical", port: 0 });
    await hover(page, [880, 288]);
    await key(page, "r");
    await click(page, [880, 288]);
    await key(page, "Escape");
  });
  await step("wire breaker to cable (ends on a port)", async () => {
    await setTool(page, { mode: "wire", points: [] });
    await click(page, [720, 208]);
    await click(page, [720, 256]);
  });
  await step("wire cable to load, four points", async () => {
    await click(page, [720, 320]);
    await click(page, [800, 322]);
    await click(page, [801, 288]);
    await click(page, [880, 288]);
  });
  await step("wire finished by double click", async () => {
    await click(page, [960, 400]);
    await click(page, [960, 480]);
    const p = await client(page, [1024, 480]);
    await page.mouse.dblclick(p.x, p.y);
    await poc(page, (api) => api.settle());
    await key(page, "Escape");
  });
  await step("rotate load back (select, R)", async () => {
    await setTool(page, { mode: "select" });
    await click(page, [900, 280]);
    await key(page, "r");
  });
  await step("box select breaker and drag it +32", async () => {
    await drag(page, [660, 120], [790, 230]);
    await drag(page, [750, 185], [782, 186]);
  });
  await step("arrow keys move it back", async () => {
    await key(page, "ArrowLeft");
    await key(page, "ArrowLeft");
  });
  await step("delete existing load", async () => {
    await poc(page, (api) => api.setView({ scale: 1, tx: -60, ty: -340 }));
    await click(page, [300, 715]);
    await key(page, "Delete");
  });
  await step("rotate existing single-phase load", async () => {
    await click(page, [440, 600]);
    await key(page, "r");
  });
  const commands = await poc(page, (api) => api.commands());
  const sheets = await poc(page, (api) => api.sheets());
  return { steps, commands, sheets };
}

function expectedGeometry(sheets, commands) {
  const touched = new Set();
  let created = 0;
  for (const { method, params } of commands) {
    if (method === "drawing.insert" || method === "drawing.add_wire") touched.add(`new${++created}`);
    for (const id of params.uids ?? []) touched.add(id);
    if (params.uid) touched.add(params.uid);
  }
  const out = {};
  for (const sheet of sheets) {
    for (const e of sheet.elements) {
      if (touched.has(e.id))
        out[e.id] = {
          code: e.code,
          x: e.x,
          y: e.y,
          orientation: e.orientation,
          ports: e.ports,
          ...(e.points ? { points: e.points } : {}),
        };
    }
  }
  return out;
}

// -- fidelity ---------------------------------------------------------------------------

async function coordinateFidelity(page, fixture) {
  const mismatches = [];
  let checked = 0;
  for (const sheet of fixture.sheets) {
    await poc(page, (api, id) => api.setSheet(id), sheet.id);
    const geometry = await poc(page, (api) => api.renderedGeometry());
    for (const e of sheet.elements) {
      checked++;
      const want = e.transform;
      if (geometry[e.id] !== want) mismatches.push({ id: e.id, want, got: geometry[e.id] });
    }
  }
  const commands = await poc(page, (api) => api.commands());
  return { checked, mismatches, commandsAfterLoad: commands.length };
}

// -- main ---------------------------------------------------------------------------------

async function main() {
  const fixture = JSON.parse(readFileSync(join(root, "modern/src/schematic/fixtures/sample.json"), "utf8"));
  const server = await serve();
  const browser = await chromium.launch({ headless: !flag("--headed") });
  const results = {
    date: new Date().toISOString(),
    machine: {
      cpu: cpus()[0]?.model,
      cores: cpus().length,
      memoryGiB: Math.round(totalmem() / 2 ** 30),
      node: process.version,
      browser: browser.version(),
    },
    url: server.url,
  };
  const shots = option("--screenshots");
  if (shots) mkdirSync(shots, { recursive: true });
  try {
    {
      const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
      const errors = [];
      page.on("pageerror", (e) => errors.push(String(e)));
      page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
      const t0 = Date.now();
      await page.goto(`${server.url}/schematic-poc.html`);
      await page.waitForFunction(() => !!window.__schematicPoc);
      await poc(page, (api) => api.settle());
      const firstLoadMs = Date.now() - t0;
      const out = { firstLoadMs, errors };
      out.coordinates = await coordinateFidelity(page, fixture);
      if (shots) {
        await poc(page, (api) => api.setSheet("s0"));
        await poc(page, (api) => api.fit());
        await page.screenshot({ path: join(shots, "svg-sample.png") });
      }
      out.sampleLoadMs = await poc(page, (api) => api.configure({ dataset: "sample" }));
      out.scenario = await scenario(page);
      if (shots) await page.screenshot({ path: join(shots, "svg-scenario.png") });
      if (!flag("--scenario-only")) {
        // Synthetic sheet: 1,000 elements + 2,000 wire segments
        out.syntheticLoadMs = await poc(page, (api) => api.configure({ dataset: "synthetic" }));
        await poc(page, (api) => api.fit());
        out.syntheticPanZoom = await poc(page, (api) => api.measurePanZoom(120));
        out.syntheticSelection = await poc(page, (api) => api.measureSelection(5));
        await poc(page, (api) => api.setView({ scale: 1.5, tx: -200, ty: -200 }));
        out.syntheticPanZoomZoomedIn = await poc(page, (api) => api.measurePanZoom(120));
        out.syntheticDomNodes = await page.evaluate(() => document.querySelectorAll("*").length);
        if (shots) await page.screenshot({ path: join(shots, "svg-synthetic.png") });
      }
      results.editor = out;
      await page.close();
    }
    if (!flag("--scenario-only")) results.bundle = await bundleSizes();
  } finally {
    await browser.close();
    await server.close();
  }

  const svg = results.editor.scenario;
  results.scenario = { steps: svg.steps, commandCount: svg.commands.length };
  const record = {
    source: "sample_files/sample.gepro",
    generator: "tools/schematic_poc_bench.mjs",
    steps: svg.steps,
    commands: svg.commands,
    expected: expectedGeometry(svg.sheets, svg.commands),
  };
  let committed = null;
  try {
    committed = JSON.parse(readFileSync(SCENARIO_FILE, "utf8"));
  } catch {
    committed = null;
  }
  if (flag("--update") || !committed) {
    mkdirSync(dirname(SCENARIO_FILE), { recursive: true });
    writeFileSync(SCENARIO_FILE, JSON.stringify(record, null, 1) + "\n");
    results.scenario.file = "written";
  } else {
    const same =
      JSON.stringify(committed.commands) === JSON.stringify(record.commands) &&
      JSON.stringify(committed.expected) === JSON.stringify(record.expected);
    results.scenario.file = same ? "matches" : "DIFFERS";
  }
  delete svg.sheets;
  const text = JSON.stringify(results, null, 2);
  if (option("--out")) writeFileSync(option("--out"), text + "\n");
  console.log(text);
  const { coordinates, errors } = results.editor;
  const failed =
    results.scenario.file === "DIFFERS" ||
    coordinates.mismatches.length > 0 ||
    coordinates.commandsAfterLoad > 0 ||
    errors.length > 0;
  process.exit(failed ? 1 : 0);
}

main().catch((error) => {
  console.error(error);
  process.exit(2);
});
