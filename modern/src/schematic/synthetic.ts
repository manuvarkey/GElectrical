// SPDX-License-Identifier: GPL-3.0-or-later
// Synthetic sheet for the M7 performance criterion: N elements and 2N wire
// segments built from real catalogue symbols (labels included).
import { StubBackend, elementTransform } from "./stubBackend";
import type { Catalog, Point, SceneElement, SheetScene } from "./types";

const SKIPPED = new Set(["element_reference_box", "element_display_text", "element_display_node"]);

export function syntheticSheet(catalog: Catalog, count = 1000, columns = 40): SheetScene {
  const types = catalog.types.filter((t) => !SKIPPED.has(t.code) && t.ports.length >= 1);
  const placer = new StubBackend([], catalog);
  const spacingX = 160;
  const spacingY = 224;
  const rows = Math.ceil(count / columns);
  const elements: SceneElement[] = [];
  for (let i = 0; i < count; i++) {
    const type = types[i % types.length];
    if (!type) break;
    const at: Point = [64 + (i % columns) * spacingX, 64 + Math.floor(i / columns) * spacingY];
    elements.push(placer.placeSymbol(type.code, at, "vertical", 0, `syn${i}`));
  }
  // One wire of two segments from the last port of every element
  const wires: SceneElement[] = elements.map((element, i) => {
    const start = element.ports[element.ports.length - 1] ?? [element.x, element.y];
    const points: Point[] = [start, [start[0], start[1] + 32], [start[0] + 64, start[1] + 32]];
    const x = Math.min(...points.map((p) => p[0]));
    const y = Math.min(...points.map((p) => p[1]));
    const local = points.map(([px, py]) => [px - x, py - y]);
    return {
      id: `synw${i}`,
      code: "element_wire",
      x,
      y,
      orientation: "vertical",
      transform: elementTransform(x, y, "vertical"),
      ports: [points[0] ?? start, points[2] ?? start],
      bbox: [x, y, 64, 32],
      points,
      layers: [
        {
          kind: "schem",
          tone: "normal",
          items: local.slice(1).map((p, k) => ({
            d: `M ${local[k]?.join(" ")} L ${p.join(" ")}`,
            fill: false,
            dash: [],
            width: "normal" as const,
          })),
        },
        { kind: "text", tone: "normal", lines: [] },
      ],
    };
  });
  return {
    version: 1,
    id: "synthetic",
    name: `Synthetic ${count} elements`,
    width: 128 + columns * spacingX,
    height: 128 + rows * spacingY,
    grid: catalog.grid,
    frame: [],
    elements: [...elements, ...wires],
    junctions: [],
  };
}
