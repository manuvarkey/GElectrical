// SPDX-License-Identifier: MIT
import { describe, expect, it } from "vitest";
import { renderSvg } from "../src/charts/echarts";
import {
  buildStackedOption,
  leftMargin,
  rowAt,
  rowReadout,
  ROWS_ID,
  stackedMinHeight,
  stackedReadout,
} from "../src/charts/stackedOption";
import { placeBadges, sideArea, splitCurve, splitPolygon } from "../src/charts/logLogMarks";
import { legendState } from "../src/charts/optionParts";
import { withHidden } from "../src/charts/useLegendToggle";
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

  it("draws each curve above its own edge and below the next one, whatever the order of the series", () => {
    const series = build().series as unknown as { id: string; z: number }[];
    const z = (id: string) => series.find((item) => item.id === id)!.z;
    expect(z("time/w2/edge")).toBeLessThan(z("time/w2"));
    expect(z("time/w2")).toBeLessThan(z("time/m1/edge"));
    expect(z("time/m1/edge")).toBeLessThan(z("time/m1"));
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
    const html = stackedReadout(stacked, theme, 3, { extra: [{ label: "Time <margin>", value: "0.2 s" }] });
    expect(html).toContain("Current: <strong>1 kA</strong>");
    for (const label of ["Q1", "Q2", "W2", "I²t Q2", "Peak Q2", "Time &lt;margin&gt;"])
      expect(html).toContain(`>${label}<`);
    expect(html).not.toContain("second position");
    expect(stackedReadout(stacked, theme, 3, { highlight: ["cable"] })).not.toContain(">Q1<");
  });

  it("renders the rows with their names and states in the SVG", () => {
    const svg = renderSvg(buildStackedOption(stacked, theme, { height: 800, width: 900, zoom: false }), 900, 800);
    for (const text of ["Feeder study", "Q1 → Q2", "&gt; Ik max", "Is = 4.03 kA", "5 s", "k²S² W2"])
      expect(svg).toContain(text);
  });

  it("keeps the legend entry of a hidden group, and drops its curves and values", () => {
    const option = build({ hidden: ["lower"] }) as Built & { legend: { selected: Record<string, boolean> } };
    expect(option.legend.selected).toEqual({ "Q1 (Breaker)": true, "Q2 (Breaker)": false, "W2 (Cable)": true });
    const band = option.series.find((series) => series.id === "time/q2") as unknown as { type: string; data: [] };
    expect([band.type, band.data]).toEqual(["line", []]);
    // Also when the host leaves the curves of the group out
    const without = {
      ...stacked,
      panels: stacked.panels.map((panel) => ({ ...panel, bands: [], series: [], levels: [] })),
    };
    expect(build({ hidden: ["lower"] }, without).series.map((series) => series.name)).toContain("Q2 (Breaker)");
    expect(stackedReadout(stacked, theme, 3, { hidden: ["lower"] })).not.toContain(">Q2<");
    expect(withHidden(["a"], ["b"], false)).toEqual(["a", "b"]);
    expect(withHidden(["a", "b"], ["b"], true)).toEqual(["a"]);
    // Two items with one name: the entry is on while one of them is shown
    expect(
      legendState(
        [
          { label: "A", off: true },
          { label: "A", off: false },
        ],
        (item) => item.off,
      ),
    ).toEqual({ A: true });
  });

  it("finds the row under the pointer and reads what holds there", () => {
    const [first, second] = stacked.rows;
    expect(rowAt(stacked.rows, 800, 797)).toBe(null);
    expect(rowAt(stacked.rows, 800, 790)).toBe(second);
    expect(rowAt(stacked.rows, 800, 755)).toBe(first);
    expect(rowAt(stacked.rows, 800, 700)).toBeNull();
    const at = (value: number) => rowReadout(first!, stacked, theme, Math.log10(value));
    expect(at(1000)).toContain(">Selective<");
    expect(at(5500)).toContain(">Not selective<");
    expect(at(12)).toContain(">Q2 does not trip<");
    // Long names get more room, up to a limit
    const named = (label: string) => leftMargin([{ id: "a", label, intervals: [] }], theme);
    expect(named("A")).toBe(72);
    expect(named("A1-Q10 → A1-Q12")).toBeGreaterThan(110);
    expect(named("x".repeat(80))).toBe(170);
  });

  it("places badges without an overlap, and drops the last ones where there is no room", () => {
    expect(placeBadges([50, 200], [40, 40], 0, 300)).toEqual([30, 180]);
    const close = placeBadges([100, 105, 110], [40, 40, 40], 0, 300) as number[];
    expect(close[1]! - close[0]!).toBeGreaterThanOrEqual(43);
    expect(close[2]! - close[1]!).toBeGreaterThanOrEqual(43);
    // At the edge they move back
    expect(placeBadges([295], [40], 0, 300)).toEqual([260]);
    expect(placeBadges([10, 20, 30], [40, 40, 40], 0, 90)).toEqual([0, 43, null]);
  });

  it("outlines the area on either side of a curve", () => {
    const curve: [number, number][] = [
      [1, 2],
      [2, 0],
    ];
    expect(sideArea(curve, "above", [1, 1000], [1, 1000])).toEqual([...curve, [3, 0], [3, 3], [1, 3]]);
    expect(sideArea(curve, "below", [1, 1000], [1, 1000])).toEqual([...curve, [2, 0], [0, 0], [0, 2]]);
  });
});
