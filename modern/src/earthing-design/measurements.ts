// SPDX-License-Identifier: GPL-3.0-or-later
// Chart of the soil measurements: measured resistivity against the spacing of
// the pins, with the curve of the soil found. All values come from Python
// (gelectrical/design/earthing/measurements.py).
import type { EuiCurveSeries, EuiLogLogData, EuiPoint } from "@kavilgroup/engineering-ui/charts";
import type { SoilMeasurements } from "./types";

/** Null without readings. */
export function measurementChart(found: SoilMeasurements): EuiLogLogData | null {
  if (!found.ranges) return null;
  const points = (use: boolean) =>
    found.readings.filter((item) => item.use === use).map((item): EuiPoint => [item.spacing, item.resistivity]);
  const series: EuiCurveSeries[] = [
    { id: "curve", label: "Curve of the soil found", points: found.curve },
    { id: "used", label: "Readings used", symbols: "filled", points: points(true) },
    { id: "off", label: "Readings not used", symbols: "hollow", role: "reference", points: points(false) },
  ];
  return {
    x: { label: "Spacing", unit: "m", range: found.ranges.spacing, fineLabels: true },
    y: { label: "Resistivity", unit: "Ω·m", range: found.ranges.resistivity, fineLabels: true },
    bands: [],
    markers: [],
    series: series.filter((item) => item.points.length),
  };
}
