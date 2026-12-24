// SPDX-License-Identifier: MIT
// Chart components (Apache ECharts, optional peer dependency). Hosts that never
// import this subpath never load ECharts.
export { default as EuiChart } from "./EuiChart.vue";
export type { EuiChartClick, EuiChartProps } from "./EuiChart.vue";
export { default as EuiLogLogPlot } from "./EuiLogLogPlot.vue";
export type { EuiLogLogPlotProps } from "./EuiLogLogPlot.vue";
export { default as EuiStackedLogPlot } from "./EuiStackedLogPlot.vue";
export type { EuiStackedLogPlotProps } from "./EuiStackedLogPlot.vue";
export { buildStackedOption, stackedMinHeight, stackedReadout, type EuiStackedOptions } from "./stackedOption";
export { default as EuiCurveEditor } from "./EuiCurveEditor.vue";
export type { EuiCurveEditorProps } from "./EuiCurveEditor.vue";
export { default as EuiSeriesChart } from "./EuiSeriesChart.vue";
export type { EuiSeriesChartProps } from "./EuiSeriesChart.vue";
export { renderSvg, type EuiChartOption, type EuiChartRenderer } from "./echarts";
export { buildLogLogOption, decadeSpan, logLogReadout, minorGridValues, type EuiLogLogOptions } from "./logLogOption";
export { rangeAt, valueAt } from "./pick";
export {
  buildCurveEditorOption,
  buildSeriesOption,
  seriesReadout,
  type EuiCurveEditorOptions,
  type EuiSeriesChartOptions,
} from "./linearOption";
export {
  insertPoint,
  movePoint,
  nextFreeX,
  removePoint,
  snapPoint,
  snapValue,
  type EuiCurveMode,
  type EuiEditConstraints,
} from "./editing";
export { axisCaption, formatEngineering, isDecade } from "./format";
export { FALLBACK_CHART_THEME, readChartTheme, withAlpha } from "./theme";
export { useChartTheme } from "./useChartTheme";
export { legendPositionAt, useLegendDrag } from "./useLegendDrag";
export { useBoxZoom } from "./useBoxZoom";
export { onLegendToggle, withHidden } from "./useLegendToggle";
export { handleZoomKey, panBy, resetZoom, wheelNavigate, zoomBy, zoomToBox, type EuiZoomAxis } from "./zoom";
export type * from "./types";
