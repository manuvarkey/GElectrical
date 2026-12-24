// SPDX-License-Identifier: MIT
// ECharts option of a stacked log-log plot: panels above each other on one
// x axis (for example time, energy and peak against current), with one
// legend and crosshair, and rows of labelled intervals under them.
//
// Axes are value axes of log10(value), as in logLogOption.ts.

import type { CustomSeriesRenderItem } from "echarts/types/dist/option";
import type { EuiChartOption } from "./echarts";
import { axisCaption } from "./format";
import { decadeSpan, lg, logAxis, logPoints, logValueText, minorGridValues } from "./logLogOption";
import { chartTitle, INSIDE, insideLegend, pickerLabel } from "./optionParts";
import { rangeAt, readoutHeader, readoutLine, valueAt } from "./pick";
import { withAlpha } from "./theme";
import type {
  EuiChartTheme,
  EuiGrouped,
  EuiLegendPosition,
  EuiPlotRow,
  EuiPoint,
  EuiStackedLogData,
  EuiStackedPanel,
} from "./types";

export interface EuiStackedOptions {
  /** Chart height in pixels; the panels share what the rows leave. */
  height: number;
  /** Chart width in pixels: long titles wrap to it (exports). */
  width?: number;
  /** Groups drawn normally; the others are dimmed. Null: none is dimmed. */
  highlight?: string[] | null;
  /** Id of the selected row. */
  selected?: string | null;
  legend?: boolean;
  legendPosition?: EuiLegendPosition | null;
  zoom?: boolean;
  picker?: boolean;
  hatch?: boolean;
  minorGrid?: boolean;
}

export const ROWS_ID = "__eui_rows";
const LEFT = 72;
const RIGHT = 16;
/** Panels and rows must line up, so no grid may move to make room for its own labels. */
const FIXED = { containLabel: false, outerBoundsMode: "none" as const };
/** Between two panels. */
const GAP = 12;
/** Tick labels and name of the x axis, under the last panel. */
const AXIS = 44;
/** Smallest height of a panel of weight 1: room for the name of its y axis. */
const MIN_PANEL = 155;
const LABEL = 16;

/** Height of a row: its name above its bar. */
export function rowHeight(row: EuiPlotRow): number {
  return row.heading ? 24 : LABEL + (row.thin ? 5 : 14) + 7;
}

function rowsHeight(rows: EuiPlotRow[]): number {
  return rows.reduce((sum, row) => sum + rowHeight(row), 0);
}

const weightOf = (panel: EuiStackedPanel) => panel.weight ?? 1;

/** Height that shows every panel and row at a readable size; the host scrolls below it. */
export function stackedMinHeight(data: EuiStackedLogData): number {
  const panels = data.panels.reduce((sum, panel) => sum + weightOf(panel) * MIN_PANEL + GAP, 0);
  return Math.round(panels + AXIS + rowsHeight(data.rows) + 8);
}

/** The polygon's parts on each side of the vertical line at `x`. */
export function splitPolygon(points: EuiPoint[], x: number): [EuiPoint[], EuiPoint[]] {
  const side = (keep: (value: number) => boolean) => {
    const out: EuiPoint[] = [];
    points.forEach((from, index) => {
      const to = points[(index + 1) % points.length]!;
      if (keep(from[0])) out.push(from);
      // An edge that crosses the line adds the crossing point
      if (keep(from[0]) !== keep(to[0]) && from[0] !== to[0]) {
        out.push([x, from[1] + ((to[1] - from[1]) * (x - from[0])) / (to[0] - from[0])]);
      }
    });
    return out;
  };
  return [side((value) => value <= x), side((value) => value > x)];
}

/** The curve's parts on each side of `x` (points in rising x order). */
export function splitCurve(points: EuiPoint[], x: number): [EuiPoint[], EuiPoint[]] {
  const at = valueAt(points, x);
  const below = points.filter((point) => point[0] <= x);
  const above = points.filter((point) => point[0] > x);
  if (at !== null && below.length && above.length) {
    if (below[below.length - 1]![0] < x) below.push([x, at]);
    above.unshift([x, at]);
  }
  return [below, above];
}

function font(theme: EuiChartTheme, bold = false): string {
  return `${bold ? "600 " : ""}${theme.fontSize}px ${theme.fontFamily}`;
}

function hatching(colour: string, dots = false) {
  return dots
    ? { symbol: "circle", symbolSize: 0.5, color: colour, dashArrayX: [1, 5], dashArrayY: [5, 5], rotation: 0 }
    : { symbol: "rect", symbolSize: 1, color: colour, dashArrayX: [1, 0], dashArrayY: [1, 5], rotation: Math.PI / 4 };
}

function polygonRenderer(
  parts: { points: EuiPoint[]; strength: number }[],
  colour: string,
  hatch: boolean,
): CustomSeriesRenderItem {
  return (_params, api) => ({
    type: "group",
    children: parts
      .filter((part) => part.points.length > 2)
      .map((part) => ({
        type: "polygon" as const,
        shape: { points: part.points.map((point) => api.coord(point)) },
        style: {
          fill: withAlpha(colour, 0.18 * part.strength),
          stroke: withAlpha(colour, part.strength),
          lineWidth: 1.5,
          ...(hatch && part.strength === 1 ? { decal: hatching(withAlpha(colour, 0.55)) } : {}),
        },
      })),
  });
}

/** One row: its name, and under it the bar with its intervals, zone and marks. */
function rowRenderer(
  rows: EuiPlotRow[],
  tops: number[],
  theme: EuiChartTheme,
  groupColour: (group: string | undefined) => string,
  selected: string | null,
): CustomSeriesRenderItem {
  return (params, api) => {
    const row = rows[params.dataIndex];
    const area = params.coordSys as unknown as { x: number; y: number; width: number; height: number };
    if (!row) return { type: "group", children: [] };
    const top = area.y + tops[params.dataIndex]!;
    const right = area.x + area.width;
    // Pixel position of a value, kept inside the plot area
    const at = (value: number) => Math.min(right, Math.max(area.x, api.coord([lg(value), 0])[0]!));
    const children: unknown[] = [];
    const height = row.thin ? 5 : 14;
    const barTop = top + LABEL;
    // The whole row takes the click; the selected one has a background
    children.push({
      type: "rect",
      shape: { x: area.x, y: top, width: area.width, height: rowHeight(row) - 2 },
      style: { fill: row.id === selected ? withAlpha(theme.accent, 0.16) : "transparent" },
    });
    children.push({
      type: "text",
      silent: true,
      style: {
        text: row.label,
        x: area.x + 2,
        y: top + (row.heading ? 8 : 2),
        fill: row.heading ? theme.textMuted : theme.text,
        font: font(theme, row.heading || row.id === selected),
        width: area.width - 4,
        overflow: "truncate",
        ellipsis: "…",
      },
    });
    for (const part of row.intervals ?? []) {
      const [x0, x1] = [at(part.from), at(part.to)];
      if (x1 <= x0) continue;
      const colour = row.group ? groupColour(row.group) : theme.tones[part.tone];
      const pattern =
        part.tone === "bad"
          ? { decal: hatching(withAlpha(colour, 0.5)) }
          : part.tone === "unknown"
            ? { decal: hatching(withAlpha(colour, 0.8), true) }
            : {};
      children.push({
        type: "rect",
        silent: true,
        shape: { x: x0, y: barTop, width: x1 - x0, height },
        style: {
          fill: withAlpha(colour, row.thin ? 0.75 : 0.22),
          stroke: colour,
          lineWidth: row.thin ? 0 : 1,
          ...pattern,
        },
      });
      if (part.label && !row.thin && x1 - x0 > 48) {
        children.push({
          type: "text",
          silent: true,
          style: {
            text: part.label,
            x: (x0 + x1) / 2,
            y: barTop + height / 2,
            align: "center",
            verticalAlign: "middle",
            fill: theme.text,
            // A plain ground keeps the text readable on the pattern
            backgroundColor: withAlpha(theme.background, 0.85),
            padding: [0, 3],
            font: `${Math.max(9, theme.fontSize - 1)}px ${theme.fontFamily}`,
            width: x1 - x0 - 10,
            overflow: "truncate",
            ellipsis: "…",
          },
        });
      }
    }
    if (row.zone) {
      const [x0, x1] = [at(row.zone.from), at(row.zone.to)];
      if (x1 > x0) {
        children.push({
          type: "rect",
          silent: true,
          shape: { x: x0, y: barTop + height + 1, width: x1 - x0, height: 2 },
          style: { fill: theme.textMuted },
        });
      }
    }
    for (const mark of row.marks ?? []) {
      const x = at(mark);
      if (x <= area.x || x >= right) continue;
      children.push({
        type: "rect",
        silent: true,
        shape: { x: x - 1, y: barTop - 3, width: 2, height: height + 6 },
        style: { fill: theme.text },
      });
    }
    return { type: "group", children } as ReturnType<CustomSeriesRenderItem>;
  };
}

/** Colour of each group, the same in every panel. */
export function groupColours(data: EuiStackedLogData, theme: EuiChartTheme): Map<string, string> {
  return new Map(data.groups.map((group, index) => [group.id, theme.palette[index % theme.palette.length]!]));
}

/** Lines of the read-out at the log10 x value `lx`: every highlighted curve and band of every panel. */
export function stackedReadout(
  data: EuiStackedLogData,
  theme: EuiChartTheme,
  lx: number,
  highlight: string[] | null = null,
  extra: { label: string; value: string; colour?: string }[] = [],
): string {
  if (!Number.isFinite(lx)) return "";
  const colours = groupColours(data, theme);
  const lines: string[] = [];
  const shown = (item: EuiGrouped) =>
    !item.faint && (!highlight || (item.group !== undefined && highlight.includes(item.group)));
  for (const panel of data.panels) {
    const unit = panel.y.unit;
    for (const band of panel.bands.filter(shown)) {
      const range = rangeAt(logPoints(band.points), lx);
      if (!range) continue;
      const [low, high] = range.map((value) => logValueText(value, unit)) as [string, string];
      lines.push(
        readoutLine(
          colours.get(band.group ?? "") ?? theme.textMuted,
          band.label,
          low === high ? low : `${low} – ${high}`,
        ),
      );
    }
    for (const curve of panel.series.filter(shown)) {
      const value = valueAt(logPoints(curve.points), lx);
      if (value === null) continue;
      lines.push(
        readoutLine(colours.get(curve.group ?? "") ?? theme.textMuted, curve.label, logValueText(value, unit)),
      );
    }
  }
  for (const line of extra) lines.push(readoutLine(line.colour ?? "transparent", line.label, line.value));
  return readoutHeader(data.x.label, logValueText(lx, data.x.unit)) + lines.join("");
}

/** Builds the ECharts option; pure, so it also serves SVG export and tests. */
export function buildStackedOption(
  data: EuiStackedLogData,
  theme: EuiChartTheme,
  options: EuiStackedOptions,
): EuiChartOption {
  const {
    height,
    width,
    highlight = null,
    selected = null,
    legend = true,
    zoom = true,
    picker = true,
    hatch = true,
    minorGrid = true,
  } = options;
  const heading = chartTitle(data.title, theme, width);
  const colours = groupColours(data, theme);
  const names = new Map(data.groups.map((group) => [group.id, group.label]));
  const colourOf = (item: EuiGrouped) => colours.get(item.group ?? "") ?? theme.textMuted;
  /** 1 for a normal curve, less for a dimmed or faint one. */
  const strengthOf = (item: EuiGrouped) =>
    (item.faint ? 0.4 : 1) * (highlight && !highlight.includes(item.group ?? "") ? 0.22 : 1);

  // Step 1: place the panels, then the x axis, then the rows
  const top = 10 + heading.height;
  const rowsTotal = rowsHeight(data.rows);
  const rowsTop = height - rowsTotal - 4;
  const count = Math.max(1, data.panels.length);
  const free = rowsTop - AXIS - top - GAP * (count - 1);
  const weights = data.panels.reduce((sum, panel) => sum + weightOf(panel), 0) || 1;
  let y = top;
  const grids = data.panels.map((panel) => {
    const size = Math.max(40, (free * weightOf(panel)) / weights);
    const grid = { left: LEFT, right: RIGHT, top: y, bottom: Math.max(0, height - y - size), ...FIXED };
    y += size + GAP;
    return grid;
  });
  const hasRows = data.rows.length > 0;
  if (hasRows) grids.push({ left: LEFT, right: RIGHT, top: rowsTop, bottom: 4, ...FIXED });

  // Step 2: the axes. Only the last panel names the x axis.
  const last = data.panels.length - 1;
  const xAxes = data.panels.map((_panel, index) => {
    const axis = logAxis(data.x, theme, "x");
    return {
      ...axis,
      gridIndex: index,
      name: index === last ? axis.name : "",
      axisLabel: { ...axis.axisLabel, show: index === last },
      axisPointer: {
        show: picker,
        snap: false,
        label: { ...pickerLabel(theme, (v) => logValueText(v, data.x.unit)), show: index === last },
      },
    };
  });
  const yAxes: object[] = data.panels.map((panel, index) => {
    const axis = logAxis(panel.y, theme, "y");
    return {
      ...axis,
      gridIndex: index,
      axisPointer: { show: picker, snap: false, label: pickerLabel(theme, (v) => logValueText(v, panel.y.unit)) },
    };
  });
  const rowAxis = data.panels.length;
  if (hasRows) {
    xAxes.push({
      ...logAxis(data.x, theme, "x"),
      gridIndex: rowAxis,
      name: "",
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { show: false },
      axisPointer: { show: picker, snap: false, label: { show: false } },
    } as unknown as (typeof xAxes)[number]);
    yAxes.push({ type: "value", gridIndex: rowAxis, min: 0, max: 1, show: false, axisPointer: { show: false } });
  }

  // Step 3: the curves of each panel
  const series: object[] = [];
  data.panels.forEach((panel, index) => {
    const axes = { xAxisIndex: index, yAxisIndex: index };
    if (minorGrid) {
      // Many decades in a low panel: the decade lines are enough
      const decades = lg(panel.y.range[1]) - lg(panel.y.range[0]);
      series.push({
        ...axes,
        type: "line",
        id: `__eui_minor_${panel.id}`,
        data: [],
        silent: true,
        z: 0,
        markLine: {
          z: 0,
          silent: true,
          symbol: "none",
          animation: false,
          label: { show: false },
          lineStyle: { color: theme.gridMinor, type: "solid", width: 1 },
          data: [
            ...minorGridValues(data.x.range).map((value) => ({ xAxis: lg(value) })),
            ...(decades > 6 ? [] : minorGridValues(panel.y.range).map((value) => ({ yAxis: lg(value) }))),
          ],
        },
      });
    }
    if (data.shade && data.shade.to > data.shade.from) {
      const { from, to } = data.shade;
      series.push({
        ...axes,
        type: "custom",
        id: `__eui_shade_${panel.id}`,
        silent: true,
        clip: true,
        z: 1,
        data: [[lg(from), lg(panel.y.range[0])]],
        renderItem: ((params, api) => {
          const area = params.coordSys as unknown as { y: number; height: number };
          const [x0, x1] = [api.coord([lg(from), 0])[0]!, api.coord([lg(to), 0])[0]!];
          return {
            type: "rect",
            shape: { x: x0, y: area.y, width: x1 - x0, height: area.height },
            style: { fill: withAlpha(theme.accent, 0.08) },
          };
        }) as CustomSeriesRenderItem,
      });
    }
    for (const band of panel.bands) {
      const points = logPoints(band.points);
      const strength = strengthOf(band);
      const [normal, faded] = band.fadeFrom ? splitPolygon(points, lg(band.fadeFrom)) : [points, []];
      series.push({
        ...axes,
        type: "custom",
        id: `${panel.id}/${band.id}`,
        name: names.get(band.group ?? "") ?? band.label,
        coordinateSystem: "cartesian2d",
        clip: true,
        z: strength === 1 ? 3 : 2,
        data: points.slice(0, 1),
        itemStyle: { color: colourOf(band) },
        renderItem: polygonRenderer(
          [
            { points: normal, strength },
            { points: faded, strength: strength * 0.3 },
          ],
          colourOf(band),
          hatch,
        ),
      });
    }
    for (const curve of panel.series) {
      const points = logPoints(curve.points);
      const strength = strengthOf(curve);
      const [normal, faded] = curve.fadeFrom ? splitCurve(points, lg(curve.fadeFrom)) : [points, []];
      const line = (id: string, part: EuiPoint[], opacity: number) => ({
        ...axes,
        type: "line",
        id,
        name: names.get(curve.group ?? "") ?? curve.label,
        data: part,
        symbol: "none",
        clip: true,
        z: strength === 1 ? 4 : 2,
        color: colourOf(curve),
        lineStyle: {
          color: colourOf(curve),
          opacity,
          width: 2,
          type: curve.role === "starting" ? "dotted" : "solid",
        },
        emphasis: { disabled: true },
      });
      series.push(line(`${panel.id}/${curve.id}`, normal, strength));
      if (faded.length > 1) series.push(line(`${panel.id}/${curve.id}/faded`, faded, strength * 0.3));
    }
    for (const level of panel.levels ?? []) {
      const colour = withAlpha(colourOf(level), strengthOf(level));
      series.push({
        ...axes,
        type: "custom",
        id: `${panel.id}/${level.id}`,
        name: names.get(level.group ?? "") ?? level.label,
        clip: true,
        silent: true,
        z: 5,
        data: [[lg(level.from), lg(level.value)]],
        itemStyle: { color: colourOf(level) },
        renderItem: ((params, api) => {
          const area = params.coordSys as unknown as { x: number; y: number; width: number };
          const [x0, y0] = api.coord([lg(level.from), lg(level.value)]) as [number, number];
          const x1 = api.coord([lg(level.to), lg(level.value)])[0]!;
          const end = Math.min(x1, area.x + area.width);
          // Under the line where there is no room above it
          const above = y0 - theme.fontSize - 4 > area.y;
          return {
            type: "group",
            children: [
              {
                type: "line",
                shape: { x1: x0, y1: y0, x2: x1, y2: y0 },
                style: { stroke: colour, lineWidth: 2, lineDash: [6, 3] },
              },
              {
                type: "text",
                style: {
                  text: level.label,
                  x: end - 4,
                  y: above ? y0 - 3 : y0 + 4,
                  align: "right",
                  verticalAlign: above ? "bottom" : "top",
                  fill: withAlpha(theme.text, strengthOf(level)),
                  font: font(theme),
                },
              },
            ],
          };
        }) as CustomSeriesRenderItem,
      });
    }
    for (const marker of panel.markers) {
      const colour = theme.roles[marker.role];
      series.push({
        ...axes,
        type: "line",
        id: `${panel.id}/${marker.id}`,
        name: marker.label,
        data: [],
        color: colour,
        z: 6,
        markLine: {
          symbol: "none",
          animation: false,
          label: { show: false },
          emphasis: {
            label: {
              show: true,
              color: theme.text,
              fontFamily: theme.fontFamily,
              fontSize: theme.fontSize,
              formatter: marker.label,
              position: marker.axis === "x" ? "insideEndTop" : "insideStartTop",
            },
          },
          lineStyle: { color: colour, type: "dashed", width: 1.5 },
          data: [marker.axis === "x" ? { xAxis: lg(marker.value) } : { yAxis: lg(marker.value) }],
        },
      });
    }
  });

  // Step 4: the rows, one item each
  if (hasRows) {
    let offset = 0;
    const tops = data.rows.map((row) => {
      const at = offset;
      offset += rowHeight(row);
      return at;
    });
    series.push({
      type: "custom",
      id: ROWS_ID,
      xAxisIndex: rowAxis,
      yAxisIndex: rowAxis,
      clip: true,
      z: 3,
      data: data.rows.map(() => [lg(data.x.range[0]), 0]),
      renderItem: rowRenderer(data.rows, tops, theme, (group) => colours.get(group ?? "") ?? theme.textMuted, selected),
    });
  }

  const first = grids[0] ?? { top: 10, right: RIGHT, bottom: 10 };
  const used = new Set(
    data.panels
      .flatMap((panel) => [...panel.bands, ...panel.series, ...(panel.levels ?? [])])
      .map((item) => item.group),
  );
  const legendNames = data.groups.filter((group) => used.has(group.id)).map((group) => group.label);
  const everyX = xAxes.map((_axis, index) => index);
  return {
    animation: false,
    backgroundColor: "transparent",
    textStyle: { color: theme.text, fontFamily: theme.fontFamily, fontSize: theme.fontSize },
    aria: {
      enabled: true,
      label: {
        description:
          `${data.title ?? "Stacked log-log plot"}: ` +
          `${data.panels.map((panel) => axisCaption(panel.y.label, panel.y.unit)).join(", ")} ` +
          `against ${axisCaption(data.x.label, data.x.unit)}. ` +
          data.rows.map((row) => row.label).join(". "),
      },
    },
    title: heading.option,
    grid: grids,
    xAxis: xAxes,
    yAxis: yAxes,
    // One crosshair: the pointers of all x axes move together
    axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: theme.axis, type: "dashed" } },
    legend:
      legend && legendNames.length
        ? { ...insideLegend(theme, first, options.legendPosition), data: legendNames }
        : { show: false },
    tooltip: { show: false },
    dataZoom: zoom
      ? [{ ...INSIDE, xAxisIndex: everyX, filterMode: "none", minSpan: decadeSpan(data.x.range) }]
      : undefined,
    series,
  } as EuiChartOption;
}
