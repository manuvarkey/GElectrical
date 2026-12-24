// SPDX-License-Identifier: MIT
// ECharts option of a stacked log-log plot: panels above each other on one
// x axis (for example time, energy and peak against current), with one
// legend and crosshair, and rows of intervals under them. The marks of each
// panel are those of the single plot (logLogMarks.ts).

import type { CustomSeriesRenderItem } from "echarts/types/dist/option";
import type { EuiChartOption } from "./echarts";
import { axisCaption, formatEngineering } from "./format";
import { badgeMargin, badges, chartFont, hatching, panelSeries, type MarkContext } from "./logLogMarks";
import { decadeSpan, lg, logAxis, logPoints, logValueText } from "./logScale";
import { chartTitle, INSIDE, insideLegend, legendState, pickerLabel } from "./optionParts";
import { rangeAt, readoutHeader, readoutLine, valueAt } from "./pick";
import { withAlpha } from "./theme";
import type {
  EuiChartTheme,
  EuiGrouped,
  EuiLegendPosition,
  EuiPlotRow,
  EuiReadoutLine,
  EuiRowInterval,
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
  /** Groups that are not drawn; their legend entries stay. */
  hidden?: readonly string[];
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
const RIGHT = 16;
/** Panels and rows must line up, so no grid may move to make room for its own labels. */
const FIXED = { containLabel: false, outerBoundsMode: "none" as const };
/** Between two panels. */
const GAP = 12;
/** Tick labels, badges and name of the x axis, under the last panel. */
const AXIS = 48;
/** Smallest height of a panel of weight 1: room for a short name of its y axis. */
const MIN_PANEL = 100;
/** Room for the y axis, and for the names of the rows left of their bars. */
const LEFT = [72, 170] as const;
const BAR = 14;
const ROW = 20;
const ROW_GAP = 6;

/** Left margin of the panels and rows. */
export function leftMargin(rows: EuiPlotRow[], theme: EuiChartTheme): number {
  const longest = Math.max(0, ...rows.map((row) => row.label.length));
  return Math.round(Math.min(LEFT[1], Math.max(LEFT[0], longest * theme.fontSize * 0.62 + 16)));
}

/** Top of each row from the top of the first one, and the height of them all. */
function rowTops(rows: EuiPlotRow[]): { tops: number[]; total: number } {
  let total = 0;
  const tops = rows.map((row, index) => {
    if (row.first && index) total += ROW_GAP;
    total += ROW;
    return total - ROW;
  });
  return { tops, total };
}

/** Row at `y` pixels in a chart of `height`, or null. */
export function rowAt(rows: EuiPlotRow[], height: number, y: number): EuiPlotRow | null {
  const { tops, total } = rowTops(rows);
  const at = y - (height - total - 4);
  return rows.find((_row, index) => at >= tops[index]! && at < tops[index]! + ROW) ?? null;
}

const weightOf = (panel: EuiStackedPanel) => panel.weight ?? 1;

/** Height that shows every panel and row at a readable size; the host scrolls below it. */
export function stackedMinHeight(data: EuiStackedLogData): number {
  const panels = data.panels.reduce((sum, panel) => sum + weightOf(panel) * MIN_PANEL + GAP, 0);
  return Math.round(panels + AXIS + rowTops(data.rows).total + 8);
}

/** Tick, cross or question mark in the middle of a bar: the tone is not told by colour alone. */
function toneSign(tone: EuiRowInterval["tone"], x: number, y: number, theme: EuiChartTheme): object[] {
  const style = { stroke: theme.tones[tone], lineWidth: 2, fill: "none", lineCap: "round", lineJoin: "round" };
  const line = (points: number[][]) => ({ type: "polyline", silent: true, shape: { points }, style });
  if (tone === "ok")
    return [
      line([
        [x - 4, y],
        [x - 1, y + 3],
        [x + 4, y - 3],
      ]),
    ];
  if (tone === "bad")
    return [
      line([
        [x - 3, y - 3],
        [x + 3, y + 3],
      ]),
      line([
        [x - 3, y + 3],
        [x + 3, y - 3],
      ]),
    ];
  if (tone !== "unknown") return [];
  return [
    {
      type: "text",
      silent: true,
      style: {
        text: "?",
        x,
        y,
        align: "center",
        verticalAlign: "middle",
        fill: theme.tones[tone],
        font: chartFont(theme, true),
      },
    },
  ];
}

/** Bar of one interval, with its text or the sign of its tone. */
function intervalMarks(part: EuiRowInterval, x0: number, x1: number, top: number, theme: EuiChartTheme): object[] {
  const colour = theme.tones[part.tone];
  const none = part.tone === "none";
  const pattern =
    part.tone === "bad" || none
      ? { decal: hatching(withAlpha(colour, none ? 0.25 : 0.4)) }
      : part.tone === "unknown"
        ? { decal: hatching(withAlpha(colour, 0.8), true) }
        : {};
  const width = x1 - x0;
  const middle = [(x0 + x1) / 2, top + BAR / 2] as const;
  const marks: object[] = [
    {
      type: "rect",
      silent: true,
      shape: { x: x0, y: top, width, height: BAR },
      style: {
        fill: withAlpha(colour, none ? 0.08 : 0.22),
        stroke: none ? "transparent" : colour,
        lineWidth: none ? 0 : 1,
        ...pattern,
      },
    },
  ];
  if (part.label) {
    if (width < part.label.length * theme.fontSize * 0.62 + 6) return marks;
    marks.push({
      type: "text",
      silent: true,
      style: {
        text: part.label,
        x: middle[0],
        y: middle[1],
        align: "center",
        verticalAlign: "middle",
        fill: none ? theme.textMuted : theme.text,
        // A plain ground keeps the text readable on the pattern
        backgroundColor: withAlpha(theme.background, 0.85),
        padding: [0, 3],
        font: `${Math.max(9, theme.fontSize - 1)}px ${theme.fontFamily}`,
      },
    });
  } else if (width > 18) {
    if (part.tone === "ok" || part.tone === "bad" || part.tone === "unknown")
      marks.push({
        type: "circle",
        silent: true,
        shape: { cx: middle[0], cy: middle[1], r: 6.5 },
        style: { fill: withAlpha(theme.background, 0.9) },
      });
    marks.push(...toneSign(part.tone, middle[0], middle[1], theme));
  }
  return marks;
}

/** One row: its name left of the plot area, and the bar with its intervals and marks. */
function rowRenderer(
  rows: EuiPlotRow[],
  tops: number[],
  theme: EuiChartTheme,
  selected: string | null,
): CustomSeriesRenderItem {
  return (params, api) => {
    const row = rows[params.dataIndex];
    const area = params.coordSys as unknown as { x: number; y: number; width: number };
    if (!row) return { type: "group", children: [] };
    const top = area.y + tops[params.dataIndex]!;
    const barTop = top + (ROW - BAR) / 2;
    const right = area.x + area.width;
    // Pixel position of a value, kept inside the plot area
    const at = (value: number) => Math.min(right, Math.max(area.x, api.coord([lg(value), 0])[0]!));
    const children: object[] = [
      // The whole row takes the click; the selected one has a background
      {
        type: "rect",
        shape: { x: 2, y: top, width: right - 2, height: ROW },
        style: { fill: row.id === selected ? withAlpha(theme.accent, 0.16) : "transparent" },
      },
      {
        type: "text",
        silent: true,
        style: {
          text: row.label,
          x: area.x - 6,
          y: top + ROW / 2,
          align: "right",
          verticalAlign: "middle",
          fill: theme.text,
          font: chartFont(theme, row.id === selected),
          width: area.x - 10,
          overflow: "truncate",
          ellipsis: "…",
        },
      },
    ];
    for (const part of row.intervals) {
      const [x0, x1] = [at(part.from), at(part.to)];
      if (x1 > x0) children.push(...intervalMarks(part, x0, x1, barTop, theme));
    }
    for (const mark of row.marks ?? []) {
      const x = at(mark);
      if (x <= area.x || x >= right) continue;
      children.push({
        type: "rect",
        silent: true,
        shape: { x: x - 1, y: barTop - 2, width: 2, height: BAR + 4 },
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
  options: { highlight?: string[] | null; hidden?: readonly string[]; extra?: EuiReadoutLine[] } = {},
): string {
  if (!Number.isFinite(lx)) return "";
  const { highlight = null, hidden = [], extra = [] } = options;
  const colours = groupColours(data, theme);
  const colourOf = (item: EuiGrouped) => colours.get(item.group ?? "") ?? theme.textMuted;
  const shown = (item: EuiGrouped) =>
    !item.faint &&
    !hidden.includes(item.group ?? "") &&
    (!highlight || (item.group !== undefined && highlight.includes(item.group)));
  const lines: string[] = [];
  for (const panel of data.panels) {
    const unit = panel.y.unit;
    for (const band of panel.bands.filter(shown)) {
      const range = rangeAt(logPoints(band.points), lx);
      if (!range) continue;
      const [low, high] = range.map((value) => logValueText(value, unit)) as [string, string];
      lines.push(readoutLine(colourOf(band), band.label, low === high ? low : `${low} – ${high}`));
    }
    for (const curve of panel.series.filter(shown)) {
      const value = valueAt(logPoints(curve.points), lx);
      if (value !== null) lines.push(readoutLine(colourOf(curve), curve.label, logValueText(value, unit)));
    }
    for (const limit of (panel.levels ?? []).filter(shown)) {
      const x = 10 ** lx;
      if (x < limit.from || x > limit.to) continue;
      lines.push(
        readoutLine(colourOf(limit), limit.label, formatEngineering(Number(limit.value.toPrecision(4)), unit)),
      );
    }
  }
  for (const line of extra) lines.push(readoutLine("transparent", line.label, line.value));
  return readoutHeader(data.x.label, logValueText(lx, data.x.unit)) + lines.join("");
}

/** Read-out of a row: its details, and what holds at the log10 x value `lx`. */
export function rowReadout(row: EuiPlotRow, data: EuiStackedLogData, theme: EuiChartTheme, lx: number): string {
  const x = 10 ** lx;
  const part = row.intervals.find((item) => item.detail && x >= item.from && x <= item.to);
  return (
    readoutHeader(row.title ?? row.label, "") +
    (row.detail ?? []).map((line) => readoutLine("transparent", line.label, line.value)).join("") +
    (part ? readoutLine(theme.tones[part.tone], `At ${logValueText(lx, data.x.unit)}`, part.detail!) : "")
  );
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
    hidden = [],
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
  const left = badgeMargin(data.panels, theme, leftMargin(data.rows, theme));

  // Step 1: place the panels, then the x axis, then the rows
  const top = 10 + heading.height;
  const { tops, total } = rowTops(data.rows);
  const rowsTop = height - total - 4;
  const count = Math.max(1, data.panels.length);
  const free = rowsTop - AXIS - top - GAP * (count - 1);
  const weights = data.panels.reduce((sum, panel) => sum + weightOf(panel), 0) || 1;
  let y = top;
  const grids = data.panels.map((panel) => {
    const size = Math.max(40, (free * weightOf(panel)) / weights);
    const grid = { left, right: RIGHT, top: y, bottom: Math.max(0, height - y - size), ...FIXED };
    y += size + GAP;
    return grid;
  });
  const hasRows = data.rows.length > 0;
  if (hasRows) grids.push({ left, right: RIGHT, top: rowsTop, bottom: 4, ...FIXED });

  // Step 2: the axes. Only the last panel names the x axis.
  const last = data.panels.length - 1;
  const xAxes = data.panels.map((_panel, index) => {
    const axis = logAxis(data.x, theme, "x");
    return {
      ...axis,
      gridIndex: index,
      name: index === last ? axis.name : "",
      nameGap: 30,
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
      // At the left edge, clear of the badges
      nameGap: left - theme.fontSize - 6,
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

  // Step 3: the marks of each panel. The common lines cross them all, with badges under the last one.
  const common = data.markers ?? [];
  const series = data.panels.flatMap((panel, index) => {
    const context: MarkContext = {
      theme,
      x: data.x.range,
      axes: { xAxisIndex: index, yAxisIndex: index },
      prefix: `${panel.id}/`,
      colour: (item) => colours.get(item.group ?? "") ?? theme.textMuted,
      name: (item) => names.get(item.group ?? "") ?? item.label,
      strength: (item) => (highlight && !highlight.includes(item.group ?? "") ? 0.22 : 1),
      hidden: (item) => item.group !== undefined && hidden.includes(item.group),
      hatch,
      minorGrid,
    };
    return [
      ...panelSeries({ ...panel, markers: [...panel.markers, ...common] }, context),
      ...badges({ ...panel, markers: index === last ? [...panel.markers, ...common] : panel.markers }, context),
    ];
  });

  // The chart lists only names that a series has: one for each group whose curves the host left out
  for (const group of data.groups.filter((item) => hidden.includes(item.id))) {
    series.push({
      type: "line",
      id: `__eui_group_${group.id}`,
      name: group.label,
      data: [],
      color: colours.get(group.id),
    });
  }

  // Step 4: the rows, one item each
  if (hasRows) {
    series.push({
      type: "custom",
      id: ROWS_ID,
      xAxisIndex: rowAxis,
      yAxisIndex: rowAxis,
      // The names are left of the plot area
      clip: false,
      z: 3,
      data: data.rows.map(() => [lg(data.x.range[0]), 0]),
      renderItem: rowRenderer(data.rows, tops, theme, selected),
    });
  }

  const first = grids[0] ?? { top: 10, right: RIGHT, bottom: 10 };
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
          data.rows.map(rowText).join(". "),
      },
    },
    title: heading.option,
    grid: grids,
    xAxis: xAxes,
    yAxis: yAxes,
    // One crosshair: the pointers of all x axes move together
    axisPointer: { link: [{ xAxisIndex: "all" }], lineStyle: { color: theme.axis, type: "dashed" } },
    legend:
      legend && data.groups.length
        ? {
            ...insideLegend(theme, first, options.legendPosition),
            data: data.groups.map((group) => group.label),
            selected: legendState(data.groups, (group) => hidden.includes(group.id)),
          }
        : { show: false },
    tooltip: { show: false },
    dataZoom: zoom
      ? [{ ...INSIDE, xAxisIndex: everyX, filterMode: "none", minSpan: decadeSpan(data.x.range) }]
      : undefined,
    series,
  } as EuiChartOption;
}

/** A row in words, for screen readers and the status line. */
export function rowText(row: EuiPlotRow): string {
  const detail = (row.detail ?? []).map((line) => `${line.label} ${line.value}`).join(", ");
  return (row.title ?? row.label) + (detail ? `: ${detail}` : "");
}
