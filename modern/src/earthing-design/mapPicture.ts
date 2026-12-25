// SPDX-License-Identifier: GPL-3.0-or-later
// A voltage map with its colours in the theme that is shown.
import { bandColors, decodeValues, rgbText, type Rgb } from "./plan";
import type { Band, MapBand, VoltageMap } from "./types";

export interface MapPicture {
  map: VoltageMap;
  values: Float32Array;
  bands: ColoredBand<MapBand>[];
}

/** Colour of a design token as red, green and blue. */
function tokenColor(context: CanvasRenderingContext2D, host: Element, token: string): Rgb {
  context.fillStyle = getComputedStyle(host).getPropertyValue(token).trim();
  context.fillRect(0, 0, 1, 1);
  const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
  return [r!, g!, b!];
}

export type ColoredBand<T extends Band = Band> = T & { color: string };

/** Bands with their colours in the theme of `host`; null where the browser has no canvas to read them (unit tests). */
export function coloredBands<T extends Band>(bands: readonly T[], host: Element): ColoredBand<T>[] | null {
  const context = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  if (!context) return null;
  const colors = bandColors(
    bands,
    tokenColor(context, host, "--eui-chart-1"),
    tokenColor(context, host, "--eui-danger"),
    tokenColor(context, host, "--eui-schematic-background"),
  );
  return bands.map((band, index) => ({ ...band, color: rgbText(colors[index]!) }));
}

/** Null for a map without values, and without colours. */
export function mapPicture(map: VoltageMap, host: Element): MapPicture | null {
  const bands = map.max === null ? null : coloredBands(map.bands, host);
  return bands && { map, values: decodeValues(map), bands };
}
