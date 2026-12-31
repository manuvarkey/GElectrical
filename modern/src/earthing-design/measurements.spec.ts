// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { measurementChart } from "./measurements";
import type { SoilMeasurements } from "./types";

const reading = (use: boolean, spacing: number, resistivity: number) => ({
  use,
  spacing,
  resistivity,
  resistance: 1,
  difference: null,
});

describe("chart of the soil measurements", () => {
  it("shows the readings that are off as hollow points", () => {
    const chart = measurementChart({
      readings: [reading(true, 1, 100), reading(false, 2, 150)],
      curve: [
        [1, 100],
        [2, 120],
      ],
      ranges: { spacing: [0.5, 4], resistivity: [80, 200] },
    } as unknown as SoilMeasurements)!;
    expect(chart.series.map((item) => [item.id, item.symbols, item.points.length])).toEqual([
      ["curve", undefined, 2],
      ["used", "filled", 1],
      ["off", "hollow", 1],
    ]);
    expect(chart.x.range).toEqual([0.5, 4]);
  });

  it("is empty without readings, and has no curve without a result", () => {
    expect(measurementChart({ readings: [], curve: [], ranges: null } as unknown as SoilMeasurements)).toBeNull();
    const found = {
      readings: [reading(true, 1, 100)],
      curve: [],
      ranges: { spacing: [0.5, 4], resistivity: [80, 200] },
    };
    expect(measurementChart(found as unknown as SoilMeasurements)!.series.map((item) => item.id)).toEqual(["used"]);
  });
});
