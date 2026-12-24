// SPDX-License-Identifier: MIT
// The marks of a log-log plot area, shared by the single and the stacked plot:
// tinted ranges, bands, curves, level lines, marker lines and their badges on
// the axes. Everything is drawn by ECharts, so exports show it too.

import type { CustomSeriesRenderItem } from "echarts/types/dist/option";
import { lg, logPoints, minorGridValues } from "./logScale";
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
        ...minorGridValues(ctx.x).map((value) => ({ xAxis: lg(value) })),
        ...(crowded ? [] : minorGridValues(panel.y.range).map((value) => ({ yAxis: lg(value) }))),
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

function band(item: EuiBand, ctx: MarkContext): object {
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
    z: selected ? 4 : strength === 1 ? 3 : 2,
    data: points.slice(0, 1),
    itemStyle: { color: colour },
    renderItem: polygons([
      { points: normal, style: style(strength) },
      { points: faded, style: style(strength * FADED) },
    ]),
  };
}

function curve(item: EuiCurveSeries, panel: EuiLogLogPanel, ctx: MarkContext): object[] {
  const { theme } = ctx;
  const reference = item.role === "reference";
  const colour = ctx.colour(item);
  const selected = item.id === ctx.selected;
  const strength = strengthOf(ctx, item);
  const points = logPoints(item.points);
  const [normal, faded] = item.fadeFrom ? splitCurve(points, lg(item.fadeFrom)) : [points, []];
  const width = selected ? 3.5 : reference ? 1.25 : 2.25;
  const base = { ...ctx.axes, type: "line", clip: true, z: selected ? 6 : strength === 1 ? 5 : 2 };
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

/** Limit over a part of the x axis. Its name is drawn by `levelNames`. */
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

/**
 * Names of the level lines, at the right end of each. Names that would overlap
 * move left along their line; those that find no room, and those of dimmed
 * lines, are left out (the read-out has them all).
 */
function levelNames(items: EuiLevelLine[], ctx: MarkContext): object[] {
  const shown = items.filter((item) => strengthOf(ctx, item) === 1);
  if (!shown.length) return [];
  const { theme } = ctx;
  return [
    {
      ...ctx.axes,
      type: "custom",
      id: idOf(ctx, "__eui_level_names"),
      silent: true,
      clip: true,
      z: 7,
      data: [[lg(ctx.x[0]), 0]],
      renderItem: ((params, api) => {
        const area = params.coordSys as unknown as { x: number; y: number; width: number };
        const height = theme.fontSize + 2;
        const placed: { left: number; right: number; top: number }[] = [];
        const children: object[] = [];
        for (const item of shown) {
          const [x0, y0] = api.coord([lg(item.from), lg(item.value)]) as [number, number];
          const x1 = api.coord([lg(item.to), lg(item.value)])[0]!;
          // Under the line where there is no room above it
          const top = y0 - height - 2 > area.y ? y0 - height - 2 : y0 + 3;
          const width = item.label.length * theme.fontSize * 0.62;
          let right = Math.min(x1, area.x + area.width) - 4;
          const blocker = () =>
            placed.find((p) => Math.abs(p.top - top) < height && p.left < right + 8 && p.right > right - width - 8);
          for (let other = blocker(); other; other = blocker()) right = other.left - 9;
          // A name may be longer than its line, but one that has moved must stay on it
          const moved = right < Math.min(x1, area.x + area.width) - 4;
          if (right - width < (moved ? Math.max(x0, area.x) : area.x)) continue;
          placed.push({ left: right - width, right, top });
          children.push({
            type: "text",
            style: {
              text: item.label,
              x: right,
              y: top,
              align: "right",
              verticalAlign: "top",
              fill: theme.text,
              font: chartFont(theme),
            },
          });
        }
        return { type: "group", children };
      }) as CustomSeriesRenderItem,
    },
  ];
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

/** Badges of the marker lines on the axis they belong to: under the x axis, left of the y axis. */
export function badges(markers: EuiMarker[], ctx: MarkContext, id = "__eui_badges"): object[] {
  const items = markers.filter((item) => item.badge && item.value > 0 && isShown(ctx)(item));
  if (!items.length) return [];
  const { theme } = ctx;
  const height = theme.fontSize + 6;
  const widthOf = (text: string) => Math.ceil(text.length * theme.fontSize * 0.62) + 8;
  return [
    {
      ...ctx.axes,
      type: "custom",
      id: idOf(ctx, id),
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
          const shown = items
            .filter((item) => item.axis === axis)
            .map((item) => ({ item, at: api.coord([lg(item.value), lg(item.value)])[axis === "x" ? 0 : 1]! }))
            .filter(({ at }) =>
              axis === "x" ? at >= area.x - 1 && at <= right + 1 : at >= area.y - 1 && at <= bottom + 1,
            );
          const sizes = shown.map(({ item }) => (axis === "x" ? widthOf(item.badge!) : height));
          const starts =
            axis === "x"
              ? placeBadges(
                  shown.map(({ at }) => at),
                  sizes,
                  0,
                  api.getWidth(),
                )
              : placeBadges(
                  shown.map(({ at }) => at),
                  sizes,
                  0,
                  bottom,
                );
          shown.forEach(({ item, at }, index) => {
            const start = starts[index];
            if (start === null || start === undefined) return;
            const width = widthOf(item.badge!);
            const colour = theme.roles[item.role];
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
                  text: item.badge!,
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
    ...panel.bands.map((item) => (shown(item) ? band(item, ctx) : placeholder(item))),
    ...panel.series.flatMap((item) => (shown(item) ? curve(item, panel, ctx) : [placeholder(item)])),
    ...(panel.levels ?? []).map((item) => (shown(item) ? level(item, ctx) : placeholder(item))),
    ...levelNames((panel.levels ?? []).filter(shown), ctx),
    ...panel.markers.map((item) =>
      shown(item) ? marker(item, ctx) : { ...placeholder(item), color: ctx.theme.roles[item.role] },
    ),
  ];
}
