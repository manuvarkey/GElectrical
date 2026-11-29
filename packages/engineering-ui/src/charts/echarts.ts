// SPDX-License-Identifier: MIT
// Tree-shaken ECharts registration: only the charts, components and renderers
// the EngineeringUI chart components use.

import { init, use, type ComposeOption, type ECharts } from "echarts/core";
import { CustomChart, LineChart, type CustomSeriesOption, type LineSeriesOption } from "echarts/charts";
import {
  AriaComponent,
  DataZoomComponent,
  GraphicComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TitleComponent,
  TooltipComponent,
  type DataZoomComponentOption,
  type GraphicComponentOption,
  type GridComponentOption,
  type LegendComponentOption,
  type MarkLineComponentOption,
  type TitleComponentOption,
  type TooltipComponentOption,
} from "echarts/components";
import { CanvasRenderer, SVGRenderer } from "echarts/renderers";

use([
  AriaComponent,
  CustomChart,
  DataZoomComponent,
  GraphicComponent,
  GridComponent,
  LegendComponent,
  LineChart,
  MarkLineComponent,
  TitleComponent,
  TooltipComponent,
  CanvasRenderer,
  SVGRenderer,
]);

export type EuiChartOption = ComposeOption<
  | CustomSeriesOption
  | LineSeriesOption
  | DataZoomComponentOption
  | GraphicComponentOption
  | GridComponentOption
  | LegendComponentOption
  | MarkLineComponentOption
  | TitleComponentOption
  | TooltipComponentOption
>;

export type EuiChartRenderer = "canvas" | "svg";
export type { ECharts };
export { init };

/**
 * Renders `option` to an SVG document without a DOM (server-side rendering
 * mode of ECharts). Used for vector export and in tests.
 */
export function renderSvg(option: EuiChartOption, width: number, height: number): string {
  const chart = init(null as unknown as HTMLElement, undefined, { renderer: "svg", ssr: true, width, height });
  try {
    chart.setOption({ ...option, animation: false });
    return chart.renderToSVGString();
  } finally {
    chart.dispose();
  }
}
