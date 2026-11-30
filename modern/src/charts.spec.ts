// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { isResultGraph, resultGraphAxes } from "./charts";

describe("result graphs (C05)", () => {
  it("recognises time-series graph results", () => {
    const value = ["[1 | μ: 2 | 3]", [{ mode: 1, title: "P", xval: [0, 1], yval: [1, 3] }]];
    expect(isResultGraph({ type: "graph", value })).toBe(true);
    expect(isResultGraph({ type: "float", value: 1 })).toBe(false);
    expect(isResultGraph({ type: "graph", value: "text" })).toBe(false);
  });

  it("takes labels and limits from the graph options", () => {
    const axes = resultGraphAxes({
      x_limits: [0, 23, 1],
      y_limits: [0.9, 1.1, 0.1],
      x_label: "Time (Hr)",
      y_label: "Voltage (pu)",
    });
    expect(axes.x).toEqual({ label: "Time (Hr)", unit: "", range: [0, 23] });
    expect(axes.y).toEqual({ label: "Voltage (pu)", unit: "", range: [0.9, 1.1] });
  });
});
