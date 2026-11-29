// SPDX-License-Identifier: GPL-3.0-or-later
// M8 charts benchmark page: renders EngineeringUI chart options with ECharts and
// reports timings to tools/charts_poc_bench.mjs (window.__chartsBench).
import { init, renderSvg, type ECharts, type EuiChartOption } from "../../packages/engineering-ui/src/charts/echarts";
import { buildLogLogOption } from "../../packages/engineering-ui/src/charts/logLogOption";
import { buildCurveEditorOption, buildSeriesOption } from "../../packages/engineering-ui/src/charts/linearOption";
import { readChartTheme } from "../../packages/engineering-ui/src/charts/theme";
import { coordination, manyDevices, profiles, yearSeries } from "../../packages/engineering-ui/stories/fixtures/charts";

const host = document.getElementById("chart") as HTMLDivElement;
let chart: ECharts | null = null;

function finished(instance: ECharts): Promise<void> {
  return new Promise((resolve) => instance.on("finished", () => resolve()));
}

function option(name: string, theme = readChartTheme(document.documentElement)): EuiChartOption {
  const sample = coordination["sample-s1/line"]!;
  const office = profiles[1]!;
  switch (name) {
    case "loglog-sample":
      return buildLogLogOption(sample, theme);
    case "loglog-advanced":
      return buildLogLogOption(coordination["advanced/line"]!, theme);
    case "loglog-25":
      return buildLogLogOption(manyDevices(sample, 25), theme);
    case "loglog-50":
      return buildLogLogOption(manyDevices(sample, 50), theme);
    case "editor-24":
      return buildCurveEditorOption(office.points, theme, { label: office.label, x: office.x, y: office.y, xStep: 1 });
    case "series-24x3":
      return buildSeriesOption(
        yearSeries(3, 24),
        theme,
        { x: { label: "Time", unit: "h", range: [0, 23] }, y: { label: "P", unit: "kW", range: [0, 100] } },
      );
    case "series-8760x10":
      return buildSeriesOption(yearSeries(10), theme, {
        x: { label: "Time", unit: "h", range: [0, 8759] },
        y: { label: "P", unit: "kW", range: [0, 200] },
      });
    default:
      throw new Error(`unknown case ${name}`);
  }
}

/** Time from a fresh init + setOption to the "finished" event (all progressive frames). */
async function render(name: string, renderer: "canvas" | "svg" = "canvas"): Promise<number> {
  chart?.dispose();
  const opt = option(name);
  const t0 = performance.now();
  chart = init(host, undefined, { renderer });
  const done = finished(chart);
  chart.setOption(opt);
  await done;
  return performance.now() - t0;
}

/** Time of one dataZoom step on the current chart until "finished". */
async function zoom(start: number, end: number, index = 0): Promise<number> {
  if (!chart) throw new Error("no chart");
  const done = finished(chart);
  const t0 = performance.now();
  chart.dispatchAction({ type: "dataZoom", dataZoomIndex: index, start, end });
  await done;
  return performance.now() - t0;
}

/** Re-render with a changed option (theme switch / selection highlight). */
async function update(name: string, selected: string | null): Promise<number> {
  if (!chart) throw new Error("no chart");
  const sample = coordination["sample-s1/line"]!;
  const opt = name.startsWith("loglog") ? buildLogLogOption(sample, readChartTheme(document.documentElement), { selected }) : option(name);
  const done = finished(chart);
  const t0 = performance.now();
  chart.setOption(opt, { replaceMerge: ["series"] });
  await done;
  return performance.now() - t0;
}

function svg(name: string): { ms: number; bytes: number; text: string } {
  const opt = buildLogLogOption(name === "loglog-sample" ? coordination["sample-s1/line"]! : coordination["advanced/line"]!, readChartTheme(document.documentElement), {
    zoom: false,
  });
  const t0 = performance.now();
  const text = renderSvg(opt, 800, 600);
  return { ms: performance.now() - t0, bytes: text.length, text };
}

(window as unknown as { __chartsBench: unknown }).__chartsBench = { render, zoom, update, svg, ready: true };
