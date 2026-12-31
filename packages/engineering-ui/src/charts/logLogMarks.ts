// SPDX-License-Identifier: MIT
// The marks of a log-log plot area, shared by the single and the stacked plot:
// tinted ranges, bands, curves, level lines, marker lines and their badges on
// the axes. Everything is drawn by ECharts, so exports show it too.

import type { CustomSeriesRenderItem } from "echarts/types/dist/option";
import { fineValues, lg, logPoints, minorGridValues } from "./logScale";
import { valueAt } from "./pick";
import { withAlpha } from "./theme";
import type {
  EuiBand,
  EuiChartTheme,
  EuiCurveRole,
  EuiCurveSeries,
  EuiGrouped,
  EuiLevelLine,
  EuiLogLogPanel,
  EuiMarker,
  EuiPoint,
  EuiRange,
} from "./types";

type Item = EuiGrouped & { id: string; label: string };

/** How the marks of one plot area are drawn. */
export interface MarkContext {
  theme: EuiChartTheme;
  /** Range of the x axis. */
  x: EuiRange;
  /** The x axis has its own lines at 2 and 5 of each decade (`fineLabels`). */
  fineX?: boolean;
  /** Axes of the plot area in a chart with several. */
  axes?: { xAxisIndex: number; yAxisIndex: number };
  /** Before the ids of the items, to keep the plot areas apart. */
  prefix?: string;
  colour: (item: Item) => string;
  /** Legend entry of an item. */
  name: (item: Item) => string;
  /** 1 for a normal item, less for a dimmed one. */
  strength?: (item: Item) => number;
  hidden?: (item: Item) => boolean;
  selected?: string | null;
  hatch?: boolean;
  minorGrid?: boolean;
  /** Curves grow under the pointer. */
  emphasis?: boolean;
}

export const MINOR_GRID_ID = "__eui_minor_grid";
/** Curves are drawn at part of their strength above `fadeFrom`. */
const FADED = 0.3;
const FAINT = 0.4;

/** Line style of each role. A long dash keeps turns and crossings readable. */
const DASHES: Record<EuiCurveRole, "solid" | number[]> = {
  curve: "solid",
  damage: "solid",
  starting: [14, 3],
  reference: "solid",
};

const isShown = (ctx: MarkContext) => (item: Item) => !ctx.hidden?.(item);
const strengthOf = (ctx: MarkContext, item: Item) => (item.faint ? FAINT : 1) * (ctx.strength?.(item) ?? 1);
const idOf = (ctx: MarkContext, id: string) => `${ctx.prefix ?? ""}${id}`;

export function chartFont(theme: EuiChartTheme, bold = false): string {
  return `${bold ? "600 " : ""}${theme.fontSize}px ${theme.fontFamily}`;
}

export function hatching(colour: string, dots = false) {
  return dots
    ? { symbol: "circle", symbolSize: 0.5, color: colour, dashArrayX: [1, 5], dashArrayY: [5, 5], rotation: 0 }
    : { symbol: "rect", symbolSize: 1, color: colour, dashArrayX: [1, 0], dashArrayY: [1, 5], rotation: Math.PI / 4 };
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

/** Outline of the area above (and right of) or below (and left of) a falling curve, in log10 space. */
export function sideArea(points: EuiPoint[], side: "above" | "below", x: EuiRange, y: EuiRange): EuiPoint[] {
  if (points.length < 2) return [];
  const [first, last] = [points[0]!, points[points.length - 1]!];
  const [x0, x1, y0, y1] = [lg(x[0]), lg(x[1]), lg(y[0]), lg(y[1])];
  return side === "above"
    ? [...points, [x1, last[1]], [x1, y1], [first[0], y1]]
    : [...points, [last[0], y0], [x0, y0], [x0, first[1]]];
}

/** The area on one side of a limit: sparse lines, so that tinted ranges under it stay readable. */
function sideStyle(colour: string, strength: number) {
  return {
    fill: withAlpha(colour, 0.05 * strength),
    decal: { ...hatching(withAlpha(colour, 0.35 * strength)), dashArrayY: [1, 11] },
  };
}

function polygons(parts: { points: EuiPoint[]; style: object }[]): CustomSeriesRenderItem {
  return ((_params, api) => ({
    type: "group",
    children: parts
      .filter((part) => part.points.length > 2)
      .map((part) => ({
        type: "polygon",
        shape: { points: part.points.map((point) => api.coord(point)) },
        // ECharts changes the style it gets (the pattern), so each drawing has its own
        style: { ...part.style },
      })),
  })) as CustomSeriesRenderItem;
}

function minorGrid(panel: EuiLogLogPanel, ctx: MarkContext): object {
  // Without the lines that the axis draws itself
  const values = (range: EuiRange, fine = false) => {
    const drawn = fine ? fineValues(range) : [];
    return minorGridValues(range).filter((value) => !drawn.includes(value));
  };
  // Many decades in a low plot area: the decade lines are enough
  const crowded = !!ctx.axes && lg(panel.y.range[1]) - lg(panel.y.range[0]) > 6;
  return {
    ...ctx.axes,
    type: "line",
    id: idOf(ctx, MINOR_GRID_ID),
    data: [],
    silent: true,
    z: 0,
    tooltip: { show: false },
    markLine: {
      z: 0, // mark lines default above series; the grid stays below the curves
      silent: true,
      symbol: "none",
      animation: false,
      label: { show: false },
      lineStyle: { color: ctx.theme.gridMinor, type: "solid", width: 1 },
      data: [
        ...values(ctx.x, ctx.fineX).map((value) => ({ xAxis: lg(value) })),
        ...(crowded ? [] : values(panel.y.range, panel.y.fineLabels).map((value) => ({ yAxis: lg(value) }))),
      ],
    },
  };
}

/** Tinted ranges of x over the whole height, in the colours of the row intervals. */
function regions(panel: EuiLogLogPanel, ctx: MarkContext): object[] {
  if (!panel.regions?.length) return [];
  const items = panel.regions;
  return [
    {
      ...ctx.axes,
      type: "custom",
      id: idOf(ctx, "__eui_regions"),
      silent: true,
      clip: true,
      z: 1,
      data: items.map((item) => [lg(item.from), lg(panel.y.range[0])]),
      renderItem: ((params, api) => {
        const item = items[params.dataIndex];
        if (!item) return { type: "group", children: [] };
        const area = params.coordSys as unknown as { y: number; height: number };
        const [x0, x1] = [api.coord([lg(item.from), 0])[0]!, api.coord([lg(item.to), 0])[0]!];
        return {
          type: "rect",
          shape: { x: x0, y: area.y, width: Math.max(0, x1 - x0), height: area.height },
          style: { fill: withAlpha(ctx.theme.tones[item.tone], 0.09) },
        };
      }) as CustomSeriesRenderItem,
    },
  ];
}

/**
 * Drawing order inside one level. An update puts new series after the old ones,
 * so an edge that comes back would cover its own curve if the order were left
 * to the list.
 */
const STEP = 0.001;

function band(item: EuiBand, index: number, ctx: MarkContext): object {
  const colour = ctx.colour(item);
  const selected = item.id === ctx.selected;
  const strength = strengthOf(ctx, item);
  const points = logPoints(item.points);
  const [normal, faded] = item.fadeFrom ? splitPolygon(points, lg(item.fadeFrom)) : [points, []];
  const style = (part: number) => ({
    fill: withAlpha(colour, (selected ? 0.32 : 0.18) * part),
    stroke: withAlpha(colour, part),
    lineWidth: selected ? 3 : 1.5,
    ...(ctx.hatch && part === 1 ? { decal: hatching(withAlpha(colour, 0.55)) } : {}),
  });
  return {
    ...ctx.axes,
    type: "custom",
    id: idOf(ctx, item.id),
    name: ctx.name(item),
    coordinateSystem: "cartesian2d",
    clip: true,
    z: (selected ? 4 : strength === 1 ? 3 : 2) + index * STEP,
    data: points.slice(0, 1),
    itemStyle: { color: colour },
    renderItem: polygons([
      { points: normal, style: style(strength) },
      { points: faded, style: style(strength * FADED) },
    ]),
  };
}

/** Separate points without a line. */
function symbols(item: EuiCurveSeries, index: number, ctx: MarkContext): object {
  const colour = ctx.colour(item);
  const hollow = item.symbols === "hollow";
  return {
    ...ctx.axes,
    type: "line",
    id: idOf(ctx, item.id),
    name: ctx.name(item),
    clip: true,
    // Above the curves
    z: 7 + index * STEP,
    data: logPoints(item.points),
    showAllSymbol: true,
    symbol: "circle",
    symbolSize: item.id === ctx.selected ? 11 : 8,
    color: colour,
    itemStyle: {
      color: hollow ? ctx.theme.background : colour,
      borderColor: colour,
      borderWidth: 1.75,
      borderType: "solid",
      opacity: strengthOf(ctx, item),
    },
    lineStyle: { width: 0, opacity: 0 },
    emphasis: { disabled: true },
  };
}

function curve(item: EuiCurveSeries, index: number, panel: EuiLogLogPanel, ctx: MarkContext): object[] {
  if (item.symbols) return [symbols(item, index, ctx)];
  const { theme } = ctx;
  const reference = item.role === "reference";
  const colour = ctx.colour(item);
  const selected = item.id === ctx.selected;
  const strength = strengthOf(ctx, item);
  const points = logPoints(item.points);
  const [normal, faded] = item.fadeFrom ? splitCurve(points, lg(item.fadeFrom)) : [points, []];
  const width = selected ? 3.5 : reference ? 1.25 : 2.25;
  const z = (selected ? 6 : strength === 1 ? 5 : 2) + index * STEP;
  const base = { ...ctx.axes, type: "line", clip: true, z };
  const out: object[] = [];
  // Step 1: the area on one side of the curve
  if (item.fill) {
    out.push({
      ...ctx.axes,
      type: "custom",
      id: idOf(ctx, `${item.id}/fill`),
      silent: true,
      clip: true,
      z: 1,
      data: points.slice(0, 1),
      renderItem: polygons([
        {
          points: sideArea(points, item.fill, ctx.x, panel.y.range),
          style: sideStyle(colour, strength),
        },
      ]),
    });
  }
  // Step 2: an edge in the background colour, so that crossings read clearly
  if (!reference && strength === 1) {
    out.push({
      ...base,
      id: idOf(ctx, `${item.id}/edge`),
      z: z - STEP / 2,
      data: normal,
      silent: true,
      symbol: "none",
      lineStyle: { color: withAlpha(theme.background, 0.85), width: width + 3, type: "solid", join: "round" },
      emphasis: { disabled: true },
    });
  }
  // Step 3: the curve, and its faint part. The point where it is cut is not a point of the curve.
  const own = new Set(points.map((point) => point[0]));
  const line = (id: string, part: EuiPoint[], opacity: number) => ({
    ...base,
    id: idOf(ctx, id),
    name: ctx.name(item),
    data: item.showPoints ? part.map((point) => (own.has(point[0]) ? point : { value: point, symbolSize: 0 })) : part,
    showSymbol: !!item.showPoints,
    showAllSymbol: true,
    symbol: item.showPoints ? "circle" : "none",
    symbolSize: 6,
    color: colour,
    itemStyle: { color: theme.background, borderColor: colour, borderWidth: 1.5, borderType: "solid", opacity },
    lineStyle: { color: colour, opacity, width, type: DASHES[item.role ?? "curve"], join: "round" },
    emphasis: ctx.emphasis ? { focus: "none", lineStyle: { width: 3.5 } } : { disabled: true },
  });
  out.push(line(item.id, normal, strength));
  if (faded.length > 1) out.push(line(`${item.id}/faded`, faded, strength * FADED));
  return out;
}

/** Limit over a part of the x axis. Its name is a badge on the y axis (`badges`). */
function level(item: EuiLevelLine, ctx: MarkContext): object {
  const strength = strengthOf(ctx, item);
  const colour = ctx.colour(item);
  return {
    ...ctx.axes,
    type: "custom",
    id: idOf(ctx, item.id),
    name: ctx.name(item),
    clip: true,
    silent: true,
    z: 4,
    data: [[lg(item.from), lg(item.value)]],
    itemStyle: { color: colour },
    renderItem: ((params, api) => {
      const area = params.coordSys as unknown as { y: number };
      const [x0, y0] = api.coord([lg(item.from), lg(item.value)]) as [number, number];
      const x1 = api.coord([lg(item.to), lg(item.value)])[0]!;
      const children: object[] = [
        {
          type: "line",
          shape: { x1: x0, y1: y0, x2: x1, y2: y0 },
          style: { stroke: withAlpha(colour, 0.75 * strength), lineWidth: 1.5 },
        },
      ];
      if (item.fill) {
        children.unshift({
          type: "rect",
          shape: { x: x0, y: area.y, width: Math.max(0, x1 - x0), height: Math.max(0, y0 - area.y) },
          style: sideStyle(colour, strength),
        });
      }
      return { type: "group", children };
    }) as CustomSeriesRenderItem,
  };
}

/** Marker lines are thin and translucent, below the curves; the label shows under the pointer. */
function marker(item: EuiMarker, ctx: MarkContext): object {
  const { theme } = ctx;
  const colour = theme.roles[item.role];
  return {
    ...ctx.axes,
    type: "line",
    id: idOf(ctx, item.id),
    name: ctx.name(item),
    data: [],
    symbol: "none",
    color: colour,
    z: 2,
    markLine: {
      z: 2,
      silent: false,
      symbol: "none",
      animation: false,
      label: { show: false },
      emphasis: {
        label: {
          show: true,
          color: theme.text,
          fontFamily: theme.fontFamily,
          fontSize: theme.fontSize,
          formatter: item.label,
          position: item.axis === "x" ? "insideEndTop" : "insideStartTop",
        },
        lineStyle: { opacity: 1 },
      },
      lineStyle: { color: colour, type: [5, 3], width: 1, opacity: 0.75 },
      data: [item.axis === "x" ? { xAxis: lg(item.value) } : { yAxis: lg(item.value) }],
    },
  };
}

/**
 * Places badges of `sizes` near their `centres` between `low` and `high`
 * without an overlap. Returns the start of each, or null for those that find no
 * room: the later ones of the list go first.
 */
export function placeBadges(centres: number[], sizes: number[], low: number, high: number, gap = 3): (number | null)[] {
  const out: (number | null)[] = centres.map(() => null);
  // Step 1: keep as many as there is room for
  let kept = centres.map((_centre, index) => index).filter((index) => sizes[index]! <= high - low);
  const total = () => kept.reduce((sum, index) => sum + sizes[index]! + gap, -gap);
  while (kept.length && total() > high - low) kept = kept.slice(0, -1);
  // Step 2: from low to high, each after the one before it
  kept.sort((a, b) => centres[a]! - centres[b]!);
  let next = low;
  for (const index of kept) {
    out[index] = Math.max(next, centres[index]! - sizes[index]! / 2);
    next = out[index]! + sizes[index]! + gap;
  }
  // Step 3: back from the high end where the last ones stand out
  let end = high;
  for (const index of kept.reverse()) {
    out[index] = Math.min(out[index]!, end - sizes[index]!);
    end = out[index]! - gap;
  }
  return out;
}

/** Width of a badge in pixels (estimated: the option is built without a canvas). */
export function badgeWidth(text: string, theme: EuiChartTheme): number {
  return Math.ceil(text.length * theme.fontSize * 0.62) + 8;
}

/** Left margin with room for the badges of the y axis next to its name. */
export function badgeMargin(panels: EuiLogLogPanel[], theme: EuiChartTheme, smallest: number): number {
  const texts = panels.flatMap((panel) =>
    [...panel.markers.filter((item) => item.axis === "y"), ...(panel.levels ?? [])].map((item) => item.badge ?? ""),
  );
  const widest = Math.max(0, ...texts.map((text) => (text ? badgeWidth(text, theme) : 0)));
  return Math.max(smallest, widest ? widest + theme.fontSize + 16 : 0);
}

interface Badge {
  axis: "x" | "y";
  value: number;
  text: string;
  colour: string;
  /** Start of a line that does not reach its axis: a faint line joins them. */
  from?: number;
}

/**
 * Badges of the marker and level lines on the axis they belong to: under the
 * x axis, left of the y axis. Those of dimmed lines are left out.
 */
export function badges(panel: Pick<EuiLogLogPanel, "markers" | "levels">, ctx: MarkContext): object[] {
  const shown = isShown(ctx);
  const items: Badge[] = [
    ...panel.markers
      .filter((item) => item.badge && item.value > 0 && shown(item))
      .map(({ axis, value, badge, role }) => ({ axis, value, text: badge!, colour: ctx.theme.roles[role] })),
    ...(panel.levels ?? [])
      .filter((item) => item.badge && item.value > 0 && shown(item) && strengthOf(ctx, item) === 1)
      .map((item) => ({
        axis: "y" as const,
        value: item.value,
        text: item.badge!,
        colour: ctx.colour(item),
        from: item.from,
      })),
  ];
  if (!items.length) return [];
  const { theme } = ctx;
  const height = theme.fontSize + 6;
  return [
    {
      ...ctx.axes,
      type: "custom",
      id: idOf(ctx, "__eui_badges"),
      silent: true,
      clip: false,
      z: 7,
      data: [[lg(ctx.x[0]), 0]],
      renderItem: ((params, api) => {
        const area = params.coordSys as unknown as { x: number; y: number; width: number; height: number };
        const [right, bottom] = [area.x + area.width, area.y + area.height];
        const children: object[] = [];
        for (const axis of ["x", "y"] as const) {
          // Only the lines inside the zoomed window have a badge
          const inside = items
            .filter((item) => item.axis === axis)
            .map((item) => ({ item, at: api.coord([lg(item.value), lg(item.value)])[axis === "x" ? 0 : 1]! }))
            .filter(({ at }) =>
              axis === "x" ? at >= area.x - 1 && at <= right + 1 : at >= area.y - 1 && at <= bottom + 1,
            );
          const sizes = inside.map(({ item }) => (axis === "x" ? badgeWidth(item.text, theme) : height));
          const starts =
            axis === "x"
              ? placeBadges(
                  inside.map(({ at }) => at),
                  sizes,
                  0,
                  api.getWidth(),
                )
              : placeBadges(
                  inside.map(({ at }) => at),
                  sizes,
                  // Not into the plot area above
                  area.y - height / 2,
                  bottom,
                );
          inside.forEach(({ item, at }, index) => {
            const start = starts[index];
            if (start === null || start === undefined) return;
            const width = badgeWidth(item.text, theme);
            const { colour } = item;
            if (item.from !== undefined) {
              const start = Math.min(right, api.coord([lg(item.from), 0])[0]!);
              if (start > area.x)
                children.push({
                  type: "line",
                  shape: { x1: area.x, y1: at, x2: start, y2: at },
                  style: { stroke: withAlpha(colour, 0.35), lineWidth: 1 },
                });
            }
            const [x, y] = axis === "x" ? [start, bottom + 5] : [area.x - 5 - width, start];
            children.push(
              // From the line to its badge, which may have moved aside
              {
                type: "line",
                shape:
                  axis === "x"
                    ? { x1: at, y1: bottom, x2: x + width / 2, y2: y }
                    : { x1: area.x, y1: at, x2: x + width, y2: y + height / 2 },
                style: { stroke: colour, lineWidth: 1 },
              },
              {
                type: "rect",
                shape: { x, y, width, height, r: 3 },
                style: { fill: theme.panel, stroke: colour, lineWidth: 1 },
              },
              {
                type: "text",
                style: {
                  text: item.text,
                  x: x + width / 2,
                  y: y + height / 2,
                  align: "center",
                  verticalAlign: "middle",
                  fill: theme.text,
                  font: chartFont(theme),
                },
              },
            );
          });
        }
        return { type: "group", children };
      }) as CustomSeriesRenderItem,
    },
  ];
}

/** Every mark of one plot area, except the badges. Hidden items leave an empty series for their legend entry. */
export function panelSeries(panel: EuiLogLogPanel, ctx: MarkContext): object[] {
  const shown = isShown(ctx);
  const placeholder = (item: Item) => ({
    ...ctx.axes,
    type: "line",
    id: idOf(ctx, item.id),
    name: ctx.name(item),
    data: [],
    color: ctx.colour(item),
  });
  return [
    ...(ctx.minorGrid ? [minorGrid(panel, ctx)] : []),
    ...regions(panel, ctx),
    ...panel.bands.map((item, index) => (shown(item) ? band(item, index, ctx) : placeholder(item))),
    ...panel.series.flatMap((item, index) => (shown(item) ? curve(item, index, panel, ctx) : [placeholder(item)])),
    ...(panel.levels ?? []).map((item) => (shown(item) ? level(item, ctx) : placeholder(item))),
    ...panel.markers.map((item) =>
      shown(item) ? marker(item, ctx) : { ...placeholder(item), color: ctx.theme.roles[item.role] },
    ),
  ];
}
