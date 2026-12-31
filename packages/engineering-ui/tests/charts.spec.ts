// SPDX-License-Identifier: MIT
import { describe, expect, it, vi } from "vitest";
import { nextTick, shallowRef } from "vue";
import { mount } from "@vue/test-utils";
import EuiCurveEditor from "../src/charts/EuiCurveEditor.vue";
import {
  insertPoint,
  movePoint,
  nextFreeX,
  removePoint,
  snapValue,
  type EuiEditConstraints,
} from "../src/charts/editing";
import { renderSvg } from "../src/charts/echarts";
import { axisCaption, formatEngineering, isDecade } from "../src/charts/format";
import { buildCurveEditorOption, buildSeriesOption, seriesReadout } from "../src/charts/linearOption";
import { MINOR_GRID_ID, buildLogLogOption, logLogReadout, minorGridValues } from "../src/charts/logLogOption";
import { escapeHtml, rangeAt, valueAt } from "../src/charts/pick";
import { FALLBACK_CHART_THEME, exportChartTheme, readChartTheme, withAlpha } from "../src/charts/theme";
import type { EuiPoint } from "../src/charts/types";
import { useBoxZoom } from "../src/charts/useBoxZoom";
import { zoomToBox } from "../src/charts/zoom";
import type { ECharts } from "../src/charts/echarts";
import { legendPositionAt } from "../src/charts/useLegendDrag";
import { coordination, profiles, yearSeries } from "../stories/fixtures/charts";

const theme = FALLBACK_CHART_THEME;

describe("formatEngineering", () => {
  it.each([
    [1, "", "1"],
    [1000, "", "1 k"],
    [10000, "", "10 k"],
    [100000, "", "100 k"],
    [1500, "A", "1.5 kA"],
    [2.5e6, "W", "2.5 MW"],
    [0.01, "s", "0.01 s"],
    [3600, "s", "3.6 ks"],
    [0, "", "0"],
    [-1200, "", "-1.2 k"],
    [0.00001, "", "1.000e-5"],
    [Number.NaN, "", ""],
  ])("%s %s → %s", (value, unit, text) => {
    expect(formatEngineering(value, unit)).toBe(text);
  });

  it("captions and decades", () => {
    expect(axisCaption("Current", "A")).toBe("Current (A)");
    expect(axisCaption("Diversity factor", "")).toBe("Diversity factor");
    expect([0.01, 1, 1000, 1e5].every(isDecade)).toBe(true);
    expect([0, -10, 2, 3600].some(isDecade)).toBe(false);
  });

  it("adds alpha to hex colours only", () => {
    expect(withAlpha("#2563eb", 0.2)).toBe("#2563eb33");
    expect(withAlpha("rgb(1,2,3)", 0.2)).toBe("rgb(1,2,3)");
  });
});

describe("minorGridValues", () => {
  it("lists 2…9 × decades inside the range", () => {
    expect(minorGridValues([1, 100])).toEqual([2, 3, 4, 5, 6, 7, 8, 9, 20, 30, 40, 50, 60, 70, 80, 90]);
    const time = minorGridValues([0.01, 3600]);
    expect(time[0]).toBe(0.02);
    expect(time.at(-1)).toBe(3000);
    expect(time).toHaveLength(8 * 5 + 2); // five full decades, then 2000 and 3000
    expect(minorGridValues([0, 10])).toEqual([]);
  });
});

describe("curve editing", () => {
  const c: EuiEditConstraints = { x: [0, 23], y: [0, 1.5], xStep: 1, yStep: 0.05, mode: "profile", minPoints: 2 };
  const pts: EuiPoint[] = [
    [0, 0.5],
    [6, 0.8],
    [12, 1],
    [23, 0.4],
  ];

  it("snaps and clamps", () => {
    expect(snapValue(5.4, [0, 23], 1)).toBe(5);
    expect(snapValue(0.333, [0, 1.5], 0.05)).toBe(0.35);
    expect(snapValue(30, [0, 23], 1)).toBe(23);
    expect(snapValue(-1, [0, 23])).toBe(0);
  });

  it("moves points without reordering profiles", () => {
    expect(movePoint(pts, 1, [7.4, 0.92], c)[1]).toEqual([7, 0.9]);
    expect(movePoint(pts, 1, [20, 2], c)[1]).toEqual([11, 1.5]);
    expect(movePoint(pts, 1, [-5, 0], c)[1]).toEqual([1, 0]);
    expect(movePoint(pts, 0, [3, 0.5], c)[0]).toEqual([3, 0.5]);
    expect(movePoint(pts, 9, [3, 0.5], c)).toBe(pts);
  });

  it("free curves move anywhere in the domain", () => {
    expect(movePoint(pts, 1, [20, 2], { ...c, mode: "free" })[1]).toEqual([20, 1.5]);
  });

  it("inserts in order, replaces equal x, honours limits", () => {
    expect(insertPoint(pts, [8.2, 0.71], c)).toEqual({
      points: [pts[0], pts[1], [8, 0.7], pts[2], pts[3]],
      index: 2,
    });
    expect(insertPoint(pts, [12, 0.2], c).points[2]).toEqual([12, 0.2]);
    expect(insertPoint(pts, [3, 0.2], { ...c, maxPoints: 4 }).index).toBe(-1);
    expect(insertPoint(pts, [3, 0.2], { ...c, mode: "free" }).index).toBe(4);
  });

  it("removes down to the minimum", () => {
    expect(removePoint(pts, 1, c)).toHaveLength(3);
    const two = pts.slice(0, 2);
    expect(removePoint(two, 0, c)).toBe(two);
  });

  it("finds the next free x", () => {
    expect(nextFreeX(pts, 0, c)).toBe(1);
    expect(nextFreeX(pts, -1, c)).toBe(1);
    const full = Array.from({ length: 24 }, (_, h) => [h, 1] as EuiPoint);
    expect(nextFreeX(full, 3, c)).toBeNull();
  });
});

describe("log-log option", () => {
  const data = coordination["sample-s1/line"]!;

  it("uses fixed log10 value axes, a series for each band, curve and marker", () => {
    const option = buildLogLogOption(data, theme) as Record<string, any>;
    expect(option.xAxis).toMatchObject({ type: "value", min: 0, max: 5, minInterval: 1, maxInterval: 1 });
    expect(option.yAxis).toMatchObject({ type: "value", min: -2, minInterval: 1, maxInterval: 1 });
    expect(option.yAxis.max).toBeCloseTo(Math.log10(3600));
    const series = option.series as { id: string; type: string }[];
    expect(series[0]!.id).toBe(MINOR_GRID_ID);
    const ids = series.map((s) => s.id);
    for (const item of [...data.bands, ...data.series, ...data.markers])
      expect(ids.filter((id) => id === item.id)).toHaveLength(1);
    expect(option.legend.data).toEqual([...data.bands, ...data.series, ...data.markers].map((i) => i.label));
    expect(option.xAxis.axisLabel.formatter(3)).toBe("1 k");
    expect(option.xAxis.axisLabel.formatter(-2)).toBe("0.01");
    expect(option.xAxis.axisLabel.formatter(Math.log10(2000))).toBe("");
    // Points are plotted in log10 space
    const curve = (option.series as any[]).find((s) => s.id === data.series[0]!.id);
    const [x, y] = data.series[0]!.points[0]!;
    expect(curve.data[0][0]).toBeCloseTo(Math.log10(x));
    expect(curve.data[0][1]).toBeCloseTo(Math.log10(y));
  });

  it("gives starting curves a long dash, reference lines a neutral colour and markers their role colours", () => {
    const option = buildLogLogOption(data, theme, { zoom: false, minorGrid: false }) as Record<string, any>;
    const series = option.series as any[];
    const starting = data.series.find((s) => s.role === "starting")!;
    expect(series.find((s) => s.id === starting.id).lineStyle.type).toEqual([14, 3]);
    const reference = { ...data, series: [{ ...starting, role: "reference" as const }] };
    const plain = (buildLogLogOption(reference, theme) as Record<string, any>).series as any[];
    expect(plain.find((s) => s.id === starting.id).lineStyle).toMatchObject({ color: theme.textMuted, type: "solid" });
    const limit = data.markers.find((m) => m.role === "limit")!;
    const marker = series.find((s) => s.id === limit.id);
    expect(marker.markLine.lineStyle.color).toBe(theme.roles.limit);
    expect(marker.markLine.data).toEqual([{ yAxis: Math.log10(limit.value) }]);
    expect(option.dataZoom).toBeUndefined();
  });

  it("leaves hidden items out of the plot and the read-out, but not out of the legend", () => {
    const curve = data.series[0]!;
    const option = buildLogLogOption(data, theme, { hidden: [curve.id] }) as Record<string, any>;
    expect((option.series as any[]).find((s) => s.id === curve.id).data).toEqual([]);
    expect(option.legend.data).toContain(curve.label);
    expect(option.legend.selected[curve.label]).toBe(false);
    const lx = Math.log10(curve.points[1]![0]);
    expect(logLogReadout(data, theme, lx)).toContain(escapeHtml(curve.label));
    expect(logLogReadout(data, theme, lx, [curve.id])).not.toContain(`>${escapeHtml(curve.label)}<`);
  });

  it("draws separate points without a line, hollow ones in the colour of the background, and reads no value between them", () => {
    const points: EuiPoint[] = [
      [1, 100],
      [10, 200],
    ];
    const data = {
      x: { label: "Spacing", unit: "m", range: [0.8, 30] as [number, number], fineLabels: true },
      y: { label: "Resistivity", unit: "", range: [80, 300] as [number, number] },
      bands: [],
      markers: [],
      series: [
        { id: "on", label: "On", symbols: "filled" as const, points },
        { id: "off", label: "Off", symbols: "hollow" as const, points },
      ],
    };
    const option = buildLogLogOption(data, theme) as unknown as {
      xAxis: { axisLabel: { customValues: number[]; formatter: (value: number) => string } };
      yAxis: { axisLabel: { customValues?: number[] } };
      series: { id: string; lineStyle: { width: number }; itemStyle: { color: string } }[];
    };
    const [on, off] = ["on", "off"].map((id) => option.series.find((item) => item.id === id)!);
    expect([on!.lineStyle.width, off!.lineStyle.width]).toEqual([0, 0]);
    expect(off!.itemStyle.color).toBe(theme.background);
    expect(on!.itemStyle.color).not.toBe(theme.background);
    const { customValues, formatter } = option.xAxis.axisLabel;
    expect(customValues.map(formatter)).toEqual(["1", "2", "5", "10", "20"]);
    expect(option.yAxis.axisLabel.customValues).toBeUndefined();
    expect(logLogReadout(data, theme, 0.5)).not.toContain("On");
  });

  it("exports SVG with hatched polygon bands (server-side rendering)", () => {
    const svg = renderSvg(buildLogLogOption(data, theme, { zoom: false }), 800, 600);
    expect(svg.startsWith("<svg")).toBe(true);
    expect(svg).toContain("<pattern");
    expect((svg.match(/<path /g) ?? []).length).toBeGreaterThan(data.bands.length + data.series.length);
    expect(svg).toContain("Line protection");
  });

  it("exports multi-line, wrapped titles as well-formed SVG with a quoted font family", () => {
    const quoted = { ...theme, fontFamily: "'Iosevka', sans-serif" };
    const title = "A long protection coordination heading that needs wrapping\\nSecond line";
    const option = buildLogLogOption({ ...data, title }, quoted, { zoom: false, width: 320 });
    expect((option.title as { text: string }).text.split("\n")).toHaveLength(2);
    expect((option.grid as { top: number }).top).toBeGreaterThan(28 + 17);
    const svg = renderSvg(option, 320, 400);
    // ECharts writes the family unescaped into style attributes: no double quotes
    expect(svg).toContain("font-family:'Iosevka', sans-serif;");
    expect(svg).not.toMatch(/font-family:"/);
    expect(svg).toContain("Second line");
  });
});

describe("linear options", () => {
  it("curve editor highlights the selected point", () => {
    const profile = profiles[0]!;
    const option = buildCurveEditorOption(profile.points, theme, {
      label: profile.label,
      x: profile.x,
      y: profile.y,
      xStep: 1,
      selected: 1,
    }) as Record<string, any>;
    expect(option.xAxis.interval).toBe(1);
    const edited = option.series.at(-1);
    expect(edited.data[1].symbolSize).toBe(13);
    expect(edited.data[0]).toEqual({ value: profile.points[0] });
  });

  it("series chart samples large series", () => {
    const option = buildSeriesOption(yearSeries(2, 5000), theme, {
      x: { label: "Time", unit: "h", range: [0, 5000] },
      y: { label: "Load", unit: "kW", range: [0, 100] },
    }) as Record<string, any>;
    expect(option.series[0]).toMatchObject({ sampling: "lttb", showSymbol: false, progressive: 4000 });
    const small = buildSeriesOption(yearSeries(1, 24), theme, {
      x: { label: "Time", unit: "h", range: [0, 23] },
      y: { label: "Load", unit: "kW", range: [0, 100] },
      step: true,
    }) as Record<string, any>;
    expect(small.series[0]).toMatchObject({ step: "end", showSymbol: true });
    expect(small.series[0].sampling).toBeUndefined();
  });
});

describe("series chart places along x", () => {
  const axes = {
    x: { label: "Distance", unit: "m", range: [0, 20] as [number, number] },
    y: { label: "Voltage", unit: "V", range: [0, 100] as [number, number] },
  };
  const series = [
    {
      id: "u",
      label: "Voltage",
      points: [
        [0, 10],
        [10, 50],
        [20, 30],
      ] as [number, number][],
    },
    {
      id: "limit",
      label: "Limit",
      role: "reference" as const,
      points: [
        [0, 40],
        [20, 40],
      ] as [number, number][],
    },
  ];

  it("draws reference lines dashed, labelled marks and edged spans without legend entries, and no markers when asked", () => {
    const option = buildSeriesOption(series, theme, {
      ...axes,
      symbols: false,
      marks: [{ id: "rod", label: "Rod 1", value: 5, color: "#123456" }],
      spans: [{ id: "b", label: "Building", from: 8, to: 12 }],
    }) as Record<string, any>;
    expect(option.series[0].showSymbol).toBe(false);
    expect(option.series[1]).toMatchObject({ showSymbol: false, lineStyle: { type: "dashed", width: 1 } });
    const places = option.series[2];
    expect(places.data).toEqual([]);
    // The two ends of the span (dashed, no label), then the mark with its label in its colour
    expect(places.markLine.data.map((item: any) => item.xAxis)).toEqual([8, 12, 5]);
    expect(places.markLine.data[0]).toMatchObject({ lineStyle: { type: "dashed" }, label: { show: false } });
    expect(places.markLine.data[2].lineStyle.color).toBe("#123456");
    expect(places.markLine.data[2].label).toMatchObject({ show: true, formatter: "Rod 1", color: "#123456" });
    expect(places.labelLayout).toEqual({ hideOverlap: true });
    expect(places.markArea.data).toEqual([[{ xAxis: 8, name: "Building" }, { xAxis: 12 }]]);
  });

  it("names the marks near the pointer and the spans that hold it in the read-out", () => {
    const options = {
      ...axes,
      marks: [{ id: "rod", label: "Rod 1", value: 5 }],
      spans: [{ id: "b", label: "Building", from: 8, to: 12 }],
    };
    expect(seriesReadout(series, theme, options, 5.1)).toContain("Rod 1");
    expect(seriesReadout(series, theme, options, 9)).toContain("Building");
    expect(seriesReadout(series, theme, options, 15)).not.toMatch(/Rod 1|Building/);
  });
});

describe("chart layout and point picker", () => {
  const axes = {
    x: { label: "Time", unit: "h", range: [0, 23] as [number, number] },
    y: { label: "Load", unit: "kW", range: [0, 100] as [number, number] },
  };

  it("draws the legend inside the plot area and no slider bars", () => {
    const option = buildSeriesOption(yearSeries(3, 24), theme, axes) as Record<string, any>;
    expect(option.legend).toMatchObject({ show: true, orient: "vertical" });
    expect(option.legend.right).toBeGreaterThan(option.grid.right);
    expect(option.legend.top).toBeGreaterThan(option.grid.top);
    expect(option.dataZoom.every((zoom: { type: string }) => zoom.type === "inside")).toBe(true);
    const loglog = buildLogLogOption(coordination["sample-s1/line"]!, theme) as Record<string, any>;
    expect(loglog.legend.right).toBeGreaterThan(loglog.grid.right);
    expect(loglog.grid.right).toBeLessThan(40);
    expect(loglog.dataZoom.every((zoom: { type: string }) => zoom.type === "inside")).toBe(true);
  });

  it("places a dragged legend at its percent position and clears the other corner", () => {
    const position = { left: 10, top: 20 };
    const option = buildSeriesOption(yearSeries(3, 24), theme, { ...axes, legendPosition: position }) as Record<
      string,
      any
    >;
    expect(option.legend).toMatchObject({ left: "10%", top: "20%", right: null });
    const loglog = buildLogLogOption(coordination["sample-s1/line"]!, theme, { legendPosition: position }) as Record<
      string,
      any
    >;
    expect(loglog.legend).toMatchObject({ left: "10%", top: "20%", right: null });
    // Back at the top right: the left corner is cleared for merged updates
    expect((buildSeriesOption(yearSeries(3, 24), theme, axes) as Record<string, any>).legend.left).toBeNull();
    // Exports render with the moved legend
    expect(
      renderSvg({ ...buildSeriesOption(yearSeries(3, 24), theme, { ...axes, legendPosition: position }) }, 640, 400),
    ).toContain("<svg");
  });

  it("keeps a dragged legend inside the chart", () => {
    const chart = { width: 800, height: 400 };
    const size = { width: 200, height: 100 };
    expect(legendPositionAt({ x: 80, y: 40 }, size, chart)).toEqual({ left: 10, top: 10 });
    expect(legendPositionAt({ x: -50, y: 390 }, size, chart)).toEqual({ left: 0, top: 75 });
    expect(legendPositionAt({ x: 700, y: -5 }, size, chart)).toEqual({ left: 75, top: 0 });
    expect(legendPositionAt({ x: 0, y: 0 }, size, { width: 0, height: 0 })).toBeNull();
  });

  it("hides the title and legend with show: false (merged option updates drop them)", () => {
    const option = buildSeriesOption(yearSeries(2, 24), theme, { ...axes, legend: false }) as Record<string, any>;
    expect(option.legend).toEqual({ show: false });
    expect(option.title.show).toBe(false);
  });

  it("interpolates between points, holds steps and finds band ranges", () => {
    const points: EuiPoint[] = [
      [0, 0],
      [10, 100],
      [20, 50],
    ];
    expect(valueAt(points, 5)).toBe(50);
    expect(valueAt(points, 15)).toBe(75);
    expect(valueAt(points, 25)).toBeNull();
    expect(valueAt(points, 15, true)).toBe(100);
    expect(valueAt(points, 9.9, true)).toBe(0);
    const band: EuiPoint[] = [
      [0, 0],
      [10, 0],
      [10, 10],
      [0, 20],
    ];
    expect(rangeAt(band, 5)).toEqual([0, 15]);
    expect(rangeAt(band, 11)).toBeNull();
  });

  it("reads out every series at the pointer, with escaped names", () => {
    const series = [
      {
        id: "a",
        label: "Pa <b>",
        points: [
          [0, 10],
          [10, 20],
        ] as EuiPoint[],
      },
    ];
    const html = seriesReadout(series, theme, axes, 5);
    expect(html).toContain("5 h");
    expect(html).toContain("15 kW");
    expect(html).toContain(escapeHtml("Pa <b>"));
    expect(html).not.toContain("<b>");
    expect(seriesReadout(series, theme, { ...axes, hidden: ["a"] }, 5)).not.toContain("15 kW");
  });

  it("reads out curve times and band ranges at a current", () => {
    const data = coordination["sample-s1/line"]!;
    const curve = data.series[0]!;
    const [x] = curve.points[1]!;
    const html = logLogReadout(data, theme, Math.log10(x));
    expect(html).toContain(escapeHtml(curve.label));
    expect(logLogReadout(data, theme, Number.NaN)).toBe("");
  });
});

describe("EuiCurveEditor keyboard", () => {
  const props = {
    points: [
      [0, 0.5],
      [6, 0.8],
      [23, 0.4],
    ] as EuiPoint[],
    label: "Load profile",
    x: { label: "Time", unit: "h", range: [0, 23] as [number, number] },
    y: { label: "Diversity factor", unit: "", range: [0, 1.5] as [number, number] },
    xStep: 1,
    yStep: 0.05,
    minPoints: 2,
    renderer: "svg" as const,
  };

  async function setup(extra: Record<string, unknown> = {}) {
    const wrapper = mount(EuiCurveEditor, { props: { ...props, ...extra }, attachTo: document.body });
    await nextTick();
    return { wrapper, plot: wrapper.get('[role="group"]') };
  }

  it("selects, changes, inserts and removes points", async () => {
    const { wrapper, plot } = await setup();
    await plot.trigger("keydown", { key: "ArrowRight" });
    expect(wrapper.text()).toContain("Point 1 of 3: 0 h, 0.5");
    await plot.trigger("keydown", { key: "ArrowUp" });
    expect(wrapper.emitted("change")?.at(-1)).toEqual([
      [
        [0, 0.55],
        [6, 0.8],
        [23, 0.4],
      ],
    ]);
    await plot.trigger("keydown", { key: "ArrowRight", shiftKey: true });
    expect((wrapper.emitted("change")?.at(-1)?.[0] as EuiPoint[])[0]).toEqual([1, 0.55]);
    await plot.trigger("keydown", { key: "Insert" });
    expect((wrapper.emitted("change")?.at(-1)?.[0] as EuiPoint[])[1]).toEqual([2, 0.55]);
    expect(wrapper.text()).toContain("Point 2 of 4");
    await plot.trigger("keydown", { key: "Delete" });
    expect(wrapper.emitted("change")?.at(-1)?.[0]).toHaveLength(3);
    wrapper.unmount();
  });

  it("read-only selects but never changes", async () => {
    const { wrapper, plot } = await setup({ readonly: true });
    await plot.trigger("keydown", { key: "End" });
    await plot.trigger("keydown", { key: "ArrowUp" });
    await plot.trigger("keydown", { key: "Delete" });
    expect(wrapper.text()).toContain("Point 3 of 3");
    expect(wrapper.emitted("change")).toBeUndefined();
    wrapper.unmount();
  });

  it("shows the host's validation message", async () => {
    const { wrapper, plot } = await setup({ error: "Values must not exceed 1.2" });
    expect(plot.attributes("aria-invalid")).toBe("true");
    expect(wrapper.text()).toContain("Values must not exceed 1.2");
    wrapper.unmount();
  });
});

describe("chart theme font", () => {
  it("uses the host chart font in single quotes and exports it with light colours", () => {
    const element = document.createElement("div");
    element.style.setProperty("--eui-chart-font-family", '"Iosevka", sans-serif');
    element.style.setProperty("--eui-chart-font-size", "11px");
    document.body.append(element);
    const read = readChartTheme(element);
    element.remove();
    expect(read.fontFamily).toBe("'Iosevka', sans-serif");
    expect(read.fontSize).toBe(11);
    const exported = exportChartTheme({ ...read, background: "#000000" });
    expect(exported.background).toBe(FALLBACK_CHART_THEME.background);
    expect(exported.fontFamily).toBe(read.fontFamily);
  });
});

describe("box zoom", () => {
  function fakeChart() {
    const actions: Record<string, unknown>[] = [];
    const chart = {
      getOption: () => ({
        dataZoom: [
          { xAxisIndex: 0, start: 0, end: 100 },
          { yAxisIndex: 0, start: 20, end: 60 },
        ],
        grid: [{ left: 50, top: 10, right: 10, bottom: 40 }],
      }),
      getWidth: () => 460,
      getHeight: () => 250,
      dispatchAction: (action: Record<string, unknown>) => actions.push(action),
    } as unknown as ECharts;
    return { chart, actions };
  }

  it("zooms each axis to the part of its window the rectangle spans", () => {
    const { chart, actions } = fakeChart();
    // Plot area 400 x 200 at (50, 10); drawn from right to left and bottom to top
    zoomToBox(chart, [250, 110], [150, 60]);
    expect(actions).toEqual([
      { type: "dataZoom", dataZoomIndex: 0, start: 25, end: 50 },
      { type: "dataZoom", dataZoomIndex: 1, start: 40, end: 50 },
    ]);
  });

  it("leaves axes that do not zoom alone and keeps the smallest window", () => {
    const { chart, actions } = fakeChart();
    zoomToBox(chart, [150, 60], [151, 200], ["x"]);
    expect(actions).toEqual([{ type: "dataZoom", dataZoomIndex: 0, start: 24.625, end: 25.625 }]);
  });
});

describe("box zoom", () => {
  it("keeps the press from the chart as a pointer and as a mouse event", () => {
    const chart = {
      getDom: () => ({ getBoundingClientRect: () => ({ left: 0, top: 0 }) }),
      getOption: () => ({ grid: [{ left: 10, right: 10, top: 10, bottom: 10 }] }),
      getWidth: () => 200,
      getHeight: () => 200,
    } as unknown as ECharts;
    let zoom!: ReturnType<typeof useBoxZoom>;
    const wrapper = mount({ setup: () => ((zoom = useBoxZoom(shallowRef(chart))), () => null) });
    const press = (type: string, x: number) => {
      const event = new MouseEvent(type, { clientX: x, clientY: 50, button: 0, cancelable: true });
      const stop = vi.spyOn(event, "stopPropagation");
      return { event, stop };
    };
    const plain = press("pointerdown", 50);
    zoom.onPointerDown(plain.event as PointerEvent);
    expect(plain.stop).not.toHaveBeenCalled(); // a plain drag pans
    zoom.toggle(true);
    const boxed = press("pointerdown", 50);
    zoom.onPointerDown(boxed.event as PointerEvent);
    expect(boxed.stop).toHaveBeenCalled();
    const outside = press("pointerdown", 2);
    zoom.onPointerDown(outside.event as PointerEvent);
    expect(outside.stop).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});
