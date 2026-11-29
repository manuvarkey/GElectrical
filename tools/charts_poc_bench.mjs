#!/usr/bin/env node
// SPDX-License-Identifier: GPL-3.0-or-later
// M8 charts proof of concept: render and interaction timings of the
// EngineeringUI chart options (Apache ECharts) in Chromium, SVG export, and the
// minified + gzipped size of the charts subpath.
//
// Usage:
//   node tools/charts_poc_bench.mjs [--out results.json] [--svg DIR] [--runs N] [--headed]
//
// The page tools/charts_bench/ is bundled with Vite (production build) and
// served with `vite preview`. Each case is rendered `runs` times on a fresh
// chart (900 × 560 px, canvas renderer); medians are reported. --svg writes
// the ECharts SVG export of the coordination fixtures for comparison with
// `pixi run python tools/charts/export.py report-svg`.

import { mkdirSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { tmpdir, cpus, totalmem } from "node:os";
import { chromium } from "playwright";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const args = process.argv.slice(2);
const option = (name) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : undefined;
};
const runs = Number(option("--runs") ?? 7);

const median = (values) => {
  const sorted = [...values].sort((a, b) => a - b);
  return Number(sorted[Math.floor(sorted.length / 2)].toFixed(1));
};

async function serve() {
  const { build, preview } = await import("vite");
  const vue = (await import("@vitejs/plugin-vue")).default;
  const benchRoot = join(root, "tools", "charts_bench");
  const outDir = join(tmpdir(), `gelectrical-m8-bench-${process.pid}`);
  const config = {
    configFile: false,
    root: benchRoot,
    base: "./",
    logLevel: "warn",
    plugins: [vue()],
    server: { fs: { allow: [root] } },
    build: { outDir, emptyOutDir: true, target: "es2022" },
    preview: { port: 1441, strictPort: false, host: "127.0.0.1" },
  };
  await build(config);
  const server = await preview(config);
  const url = server.resolvedUrls?.local?.[0]?.replace(/\/$/, "") ?? "http://127.0.0.1:1441";
  return { url, close: () => new Promise((r) => server.httpServer.close(r)) };
}

/** Minified + gzipped size of the charts subpath (Vue external; ECharts bundled, tree-shaken). */
async function bundleSize() {
  const { build } = await import("vite");
  const vue = (await import("@vitejs/plugin-vue")).default;
  const outDir = join(tmpdir(), `gelectrical-m8-sizes-${process.pid}`);
  const measure = async (external) => {
    const result = await build({
      configFile: false,
      logLevel: "silent",
      plugins: [vue()],
      build: {
        outDir,
        emptyOutDir: true,
        minify: true,
        lib: { entry: join(root, "packages/engineering-ui/src/charts/index.ts"), formats: ["es"], fileName: "charts" },
        rolldownOptions: { external },
      },
    });
    const code = (Array.isArray(result) ? result : [result])
      .flatMap((r) => r.output)
      .filter((o) => o.type === "chunk")
      .map((o) => o.code)
      .join("\n");
    return { minifiedBytes: Buffer.byteLength(code), gzipBytes: gzipSync(code).length };
  };
  return {
    withECharts: await measure((id) => id === "vue"),
    componentsOnly: await measure((id) => id === "vue" || id.startsWith("echarts") || id.startsWith("zrender")),
  };
}

const CASES = [
  "loglog-sample",
  "loglog-advanced",
  "loglog-25",
  "loglog-50",
  "editor-24",
  "series-24x3",
  "series-8760x10",
];

async function main() {
  const server = await serve();
  const browser = await chromium.launch({ headless: !args.includes("--headed") });
  const page = await browser.newPage({ viewport: { width: 1000, height: 700 } });
  const results = {
    generated: new Date().toISOString(),
    machine: { cpus: cpus()[0]?.model, cores: cpus().length, memoryGB: Math.round(totalmem() / 2 ** 30) },
    browser: `chromium ${browser.version()}`,
    runs,
    renderMs: {},
    zoomMs: {},
    updateMs: {},
    svg: {},
  };
  try {
    await page.goto(`${server.url}/index.html`);
    await page.waitForFunction(() => window.__chartsBench?.ready);
    const bench = (fn, arg) =>
      page.evaluate(
        ([body, a]) => new Function("b", "a", `return (${body})(b, a)`)(window.__chartsBench, a),
        [fn.toString(), arg],
      );

    for (const name of CASES) {
      await bench((b, n) => b.render(n), name); // warm-up
      const times = [];
      for (let i = 0; i < runs; i++) times.push(await bench((b, n) => b.render(n), name));
      results.renderMs[name] = median(times);
    }
    results.renderMs["loglog-sample (svg renderer)"] = median(
      await Promise.all([...Array(runs)].map(() => 0)).then(async () => {
        const t = [];
        for (let i = 0; i < runs; i++) t.push(await bench((b) => b.render("loglog-sample", "svg")));
        return t;
      }),
    );

    // Zoom steps (inside x zoom) on the coordination plot and the year series
    for (const name of ["loglog-sample", "loglog-50", "series-8760x10"]) {
      await bench((b, n) => b.render(n), name);
      const times = [];
      for (let i = 0; i < runs; i++) {
        times.push(await bench((b, w) => b.zoom(w[0], w[1]), [10 + i, 60 + i]));
        times.push(await bench((b) => b.zoom(0, 100)));
      }
      results.zoomMs[name] = median(times);
    }

    // Selection highlight (option update with series replaced, zoom kept)
    await bench((b) => b.render("loglog-sample"));
    const times = [];
    for (let i = 0; i < runs; i++)
      times.push(await bench((b, s) => b.update("loglog-sample", s), i % 2 ? null : "s1e1.pcurve_l.0"));
    results.updateMs["loglog-sample selection"] = median(times);

    const svgDir = option("--svg");
    for (const name of ["loglog-sample", "loglog-advanced"]) {
      const exportTimes = [];
      let last;
      for (let i = 0; i < runs; i++) {
        last = await bench((b, n) => b.svg(n), name);
        exportTimes.push(last.ms);
      }
      results.svg[name] = { ms: median(exportTimes), bytes: last.bytes, gzipBytes: gzipSync(last.text).length };
      if (svgDir) {
        mkdirSync(svgDir, { recursive: true });
        writeFileSync(join(svgDir, `echarts-${name}.svg`), last.text);
      }
    }
  } finally {
    await browser.close();
    await server.close();
  }
  results.bundle = await bundleSize();
  const text = JSON.stringify(results, null, 2);
  console.log(text);
  const out = option("--out");
  if (out) writeFileSync(out, text + "\n");
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
