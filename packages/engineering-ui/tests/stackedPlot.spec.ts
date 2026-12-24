// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import { renderSvg } from "../src/charts/echarts";
import {
  buildStackedOption,
  ROWS_ID,
  splitCurve,
  splitPolygon,
  stackedMinHeight,
  stackedReadout,
} from "../src/charts/stackedOption";
import { FALLBACK_CHART_THEME } from "../src/charts/theme";
import { stacked } from "../stories/fixtures/stacked";

const theme = FALLBACK_CHART_THEME;

interface Built {
  grid: { left: number; right: number; top: number; bottom: number }[];
  xAxis: { name: string; min: number; max: number; axisLabel: { show: boolean } }[];
  dataZoom: { xAxisIndex: number[] }[];
  legend: { data: string[] };
  series: {
    id: string;
    name?: string;
    color?: string;
    itemStyle?: { color: string };
    lineStyle?: { opacity: number };
  }[];
}
const build = (options = {}, data = stacked) =>
  buildStackedOption(data, theme, { height: 800, ...options }) as unknown as Built;

describe("stacked log-log plot", () => {
  it("lines up the panels and the rows on one x axis", () => {
    const option = build();
    expect(option.grid).toHaveLength(4);
    expect(new Set(option.grid.map((grid) => `${grid.left}/${grid.right}`)).size).toBe(1);
    expect(new Set(option.xAxis.map((axis) => `${axis.min}/${axis.max}`)).size).toBe(1);
    // From top to bottom without an overlap
    option.grid.slice(1).forEach((grid, index) => {
      expect(grid.top).toBeGreaterThanOrEqual(800 - option.grid[index]!.bottom);
    });
    // Only the last panel names the axis, and one zoom drives them all
    expect(option.xAxis.map((axis) => axis.axisLabel.show)).toEqual([false, false, true, false]);
    expect(option.dataZoom[0]!.xAxisIndex).toEqual([0, 1, 2, 3]);
  });

  it("gives a group one colour and one legend entry in every panel", () => {
    const option = build();
    expect(option.legend.data).toEqual(["Q1 (Breaker)", "Q2 (Breaker)", "W2 (Cable)"]);
    const lower = option.series.filter((series) => series.name === "Q2 (Breaker)");
    expect(lower.map((series) => series.id)).toEqual(["time/q2", "energy/e2", "peak/p2"]);
    expect(new Set(lower.map((series) => series.color ?? series.itemStyle?.color)).size).toBe(1);
  });

  it("dims what is not highlighted", () => {
    const opacity = (highlight: string[] | null) =>
      build({ highlight }).series.find((series) => series.id === "time/w2")!.lineStyle!.opacity;
    expect(opacity(null)).toBe(1);
    expect(opacity(["cable"])).toBe(1);
    expect(opacity(["upper"])).toBeLessThan(0.5);
  });

  it("leaves out the rows' grid without rows", () => {
    const option = build({}, { ...stacked, rows: [] });
    expect(option.grid).toHaveLength(3);
    expect(option.series.some((series) => series.id === ROWS_ID)).toBe(false);
    expect(stackedMinHeight(stacked)).toBeGreaterThan(stackedMinHeight({ ...stacked, rows: [] }));
  });

  it("splits a polygon and a curve at a value", () => {
    const [left, right] = splitPolygon(
      [
        [0, 0],
        [4, 0],
        [4, 2],
        [0, 2],
      ],
      1,
    );
    expect(left).toEqual([
      [0, 0],
      [1, 0],
      [1, 2],
      [0, 2],
    ]);
    expect(right).toEqual([
      [1, 0],
      [4, 0],
      [4, 2],
      [1, 2],
    ]);
    const line: [number, number][] = [
      [0, 0],
      [2, 2],
    ];
    expect(splitCurve(line, 1)).toEqual([
      [
        [0, 0],
        [1, 1],
      ],
      [
        [1, 1],
        [2, 2],
      ],
    ]);
    expect(splitCurve(line, 5)).toEqual([line, []]);
  });

  it("reads every panel at the pointer, faint curves left out", () => {
    const html = stackedReadout(stacked, theme, 3, null, [{ label: "Time <margin>", value: "0.2 s" }]);
    expect(html).toContain("Current: <strong>1 kA</strong>");
    for (const label of ["Q1", "Q2", "W2", "I²t Q2", "Peak Q2", "Time &lt;margin&gt;"])
      expect(html).toContain(`>${label}<`);
    expect(html).not.toContain("second position");
    expect(stackedReadout(stacked, theme, 3, ["cable"])).not.toContain(">Q1<");
  });

  it("renders the rows with their names and states in the SVG", () => {
    const svg = renderSvg(buildStackedOption(stacked, theme, { height: 800, width: 900, zoom: false }), 900, 800);
    for (const text of ["Feeder study", "Q1 → Q2: Partial", "Selective", "Fault currents", "k²S² W2"])
      expect(svg).toContain(text);
  });
});
