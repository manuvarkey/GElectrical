// SPDX-License-Identifier: GPL-3.0-or-later
import { describe, expect, it } from "vitest";
import { formatResult, formatValue, parseNote, resultSummary, tooltipText } from "./format";
import type { ResultField } from "./services/types";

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

describe("resultSummary", () => {
  const graph = (text: string) =>
    ({ code: "p", caption: "P", type: "graph", unit: "MW", decimal: 4, value: [text, []] }) as unknown as ResultField;
  it("reads min, mean and max of one or several series", () => {
    expect(resultSummary(graph("[0.04 | μ: 0.07 | 0.09]"))).toEqual([
      { label: "", min: "0.04", mean: "0.07", max: "0.09" },
    ]);
    expect(resultSummary(graph("Pa: [1 | μ: 2 | 3]\nPb: [4 | μ: 5 | 6]"))?.map((row) => row.label)).toEqual([
      "Pa",
      "Pb",
    ]);
  });
  it("is null for other text and results", () => {
    expect(resultSummary(graph("no summary"))).toBeNull();
    expect(resultSummary({ code: "v", caption: "V", type: "float", value: 1 } as unknown as ResultField)).toBeNull();
  });
});

describe("parseNote", () => {
  it("splits a note into its title, text and list items", () => {
    expect(parseNote("Unbalanced: check by hand.\n- Wards: left out.\n- Taps stay.")).toEqual({
      title: "Unbalanced",
      text: ["Check by hand."],
      items: ["Wards: left out.", "Taps stay."],
    });
    expect(parseNote("No title here.")).toEqual({ title: "", text: ["No title here."], items: [] });
  });
});
