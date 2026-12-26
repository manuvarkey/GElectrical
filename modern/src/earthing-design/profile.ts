// SPDX-License-Identifier: GPL-3.0-or-later
// What the chart of the voltages along a line shows: the three voltages, the
// limits as reference lines, and the places of the electrodes (marks in the
// colour of their earth network) and of the outlines (shaded spans; a fence is
// a mark). The values come from Python (earthing_design.profile).
import type { EuiSeries, EuiXMark, EuiXSpan } from "@kavilgroup/engineering-ui/charts";
import { networkColor } from "./plan";
import type { LayoutDetail, OutlineStyle, VoltageProfile } from "./types";

export interface ProfileChart {
  series: EuiSeries[];
  marks: EuiXMark[];
  spans: EuiXSpan[];
  /** Length of the line (m) and the top of the voltage axis (V). */
  length: number;
  top: number;
}

/**
 * `resolve` turns a colour of the theme ("var(--name)") into one the chart can draw: the chart draws on a canvas,
 * which does not know the variables of the page.
 */
export function profileChart(
  result: VoltageProfile,
  layout: LayoutDetail,
  styles: readonly OutlineStyle[],
  networkName: string,
  resolve: (color: string) => string = (color) => color,
): ProfileChart {
  const length = result.distance[result.distance.length - 1] ?? 1;
  const along = (values: number[]) => result.distance.map((d, k): [number, number] => [d, values[k]!]);
  const level = (id: string, label: string, value: number | null): EuiSeries[] =>
    value === null
      ? []
      : [
          {
            id,
            label,
            role: "reference",
            points: [
              [0, value],
              [length, value],
            ],
          },
        ];
  const series: EuiSeries[] = [
    { id: "potential", label: "Surface potential", points: along(result.potential) },
    { id: "touch", label: `Touch voltage of ${networkName}`, points: along(result.touch) },
    { id: "step", label: "Step voltage", points: along(result.step) },
    ...level("touch-limit", "Limit of the touch voltage", result.limits.touch),
    ...level("step-limit", "Limit of the step voltage", result.limits.step),
  ];

  // The places of the electrodes and outlines, by their names
  const marks: EuiXMark[] = [];
  const spans: EuiXSpan[] = [];
  result.crossings.electrodes.forEach(({ uid, at }, index) => {
    const electrode = layout.electrodes.find((item) => item.uid === uid);
    if (electrode)
      marks.push({
        id: `e${index}`,
        label: electrode.title,
        value: at,
        color: resolve(networkColor(layout, electrode.network)),
      });
  });
  result.crossings.outlines.forEach(({ uid, from, to }, index) => {
    const outline = layout.outlines.find((item) => item.uid === uid);
    if (!outline) return;
    const label = outline.name || styles.find((style) => style.kind === outline.kind)?.name || outline.kind;
    if (from === to) marks.push({ id: `o${index}`, label, value: from });
    else spans.push({ id: `o${index}`, label, from, to });
  });

  const values = series.flatMap((item) => item.points.map((point) => point[1]));
  const top = 1.1 * Math.max(0, ...values) || 1;
  return { series, marks, spans, length, top };
}
