// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { formatResult, formatValue, tooltipText } from "./format";

describe("result formatting", () => {
  it("rounds numbers to the field's decimals", () => {
    expect(formatValue(0.123456, 3)).toBe("0.123");
    expect(formatValue(23.4, 6)).toBe("23.4");
    expect(formatValue(1e-7, 3)).toBe("0");
    expect(formatValue(Number.NaN, 2)).toBe("–");
    expect(formatValue(null, 2)).toBe("–");
  });

  it("adds units and shows the summary text of time-series results", () => {
    expect(formatResult({ code: "p", caption: "P", unit: "MW", type: "float", value: 0.09412, decimal: 4 })).toBe(
      "0.0941 MW",
    );
    const graph = {
      code: "p",
      caption: "P",
      unit: "MW",
      type: "graph",
      value: ["[0.04 | μ: 0.07 | 0.09]", []],
      decimal: 4,
    };
    expect(formatResult(graph)).toBe("[0.04 | μ: 0.07 | 0.09] MW");
    expect(formatResult({ code: "v", caption: "V", unit: "kV", type: "float", value: null, decimal: 3 })).toBe("–");
  });
});

describe("palette tooltips", () => {
  it("drops the bold heading and markup", () => {
    expect(tooltipText("<b>Bus</b>\n\nBusses are <b>nodes</b> &amp; more.\n")).toBe("Busses are nodes & more.");
    expect(tooltipText("Plain text")).toBe("Plain text");
    expect(tooltipText("")).toBe("");
  });
});
