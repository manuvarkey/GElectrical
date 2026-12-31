// SPDX-License-Identifier: MIT
import type { EuiDrawingData } from "../../src/drawing/drawingData";

const box = (x: number, y: number, width: number, height: number) => ({
  d: `M ${x} ${y} h ${width} v ${height} h ${-width} Z`,
  fill: true,
});

/** Section through a tank with two liquids and three probes. */
export const section: EuiDrawingData = {
  x: 0,
  y: 0,
  width: 300,
  height: 150,
  description: "Section through a tank: water down to 2.5 m, brine below. 1 of 3 probes reaches the brine.",
  layers: [
    { kind: "schem", tone: "area-1", items: [box(0, 20, 300, 70)] },
    { kind: "schem", tone: "area-2", items: [box(0, 90, 300, 60)] },
    {
      kind: "schem",
      tone: "normal",
      items: [
        { d: "M 0 20 L 300 20", fill: false, width: "thick" },
        { d: "M 0 90 L 300 90", fill: false, width: "thin", dash: [4, 3] },
      ],
    },
    { kind: "schem", tone: "series-1", items: [{ d: "M 120 20 L 120 60", fill: false, width: "thick" }] },
    { kind: "schem", tone: "series-2", items: [{ d: "M 160 20 L 160 120", fill: false, width: "thick" }] },
    { kind: "schem", tone: "warning", items: [{ d: "M 200 20 L 200 80", fill: false, width: "thick" }] },
    {
      kind: "text",
      tone: "normal",
      lines: [
        { text: "Water", x: 6, y: 58, size: 10 },
        { text: "Brine", x: 6, y: 123, size: 10, bold: true },
        { text: "2.5 m", x: 262, y: 85, size: 10, width: 28 },
      ],
    },
    { kind: "schem", tone: "inactive", items: [{ d: "M 230 20 L 230 50", fill: false }] },
  ],
};
