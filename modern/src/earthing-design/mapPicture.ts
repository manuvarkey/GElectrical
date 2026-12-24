// SPDX-License-Identifier: GPL-3.0-or-later
// A voltage map with its colours in the theme that is shown.
import { bandColors, decodeValues, rgbText, type Rgb } from "./plan";
import type { MapBand, VoltageMap } from "./types";

export interface MapPicture {
  map: VoltageMap;
  values: Float32Array;
  bands: (MapBand & { color: string })[];
}

/** Colour of a design token as red, green and blue. */
function tokenColor(context: CanvasRenderingContext2D, host: Element, token: string): Rgb {
  context.fillStyle = getComputedStyle(host).getPropertyValue(token).trim();
  context.fillRect(0, 0, 1, 1);
  const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
  return [r!, g!, b!];
}

/** Null for a map without values, and where the browser has no canvas to read the colours (unit tests). */
export function mapPicture(map: VoltageMap, host: Element): MapPicture | null {
  const context = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  if (!context || map.max === null) return null;
  const colors = bandColors(
    map.bands,
    tokenColor(context, host, "--eui-chart-1"),
    tokenColor(context, host, "--eui-danger"),
    tokenColor(context, host, "--eui-schematic-background"),
  );
  return {
    map,
    values: decodeValues(map),
    bands: map.bands.map((band, index) => ({ ...band, color: rgbText(colors[index]!) })),
  };
}
