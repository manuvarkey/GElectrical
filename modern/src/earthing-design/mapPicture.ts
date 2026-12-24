// SPDX-License-Identifier: GPL-3.0-or-later
// Voltage map as an image in the drawing units of the plan.
import { bandColors, decodeValues, mapPixels, rgbText, toWorld, type Rgb } from "./plan";
import type { MapBand, VoltageMap } from "./types";

export interface MapPicture {
  map: VoltageMap;
  values: Float32Array;
  bands: (MapBand & { color: string })[];
  url: string;
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Largest number of pixels of the image. */
const MAX_PIXELS = 900_000;

/** Colour of a design token as red, green and blue. */
function tokenColor(context: CanvasRenderingContext2D, host: Element, token: string): Rgb {
  context.fillStyle = getComputedStyle(host).getPropertyValue(token).trim();
  context.fillRect(0, 0, 1, 1);
  const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
  return [r!, g!, b!];
}

/** Draws a map in the colours of the theme of `host`; null where the browser has no canvas (unit tests). */
export function mapPicture(map: VoltageMap, host: Element): MapPicture | null {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context || map.max === null) return null;
  const hue = tokenColor(context, host, "--eui-chart-1");
  const danger = tokenColor(context, host, "--eui-danger");
  const background = tokenColor(context, host, "--eui-schematic-background");
  const values = decodeValues(map);
  const { bands } = map;
  const colors = bandColors(bands, hue, danger, background);
  const zoom = Math.max(1, Math.min(6, Math.floor(Math.sqrt(MAX_PIXELS / (map.nx * map.ny)))));
  const pixels = mapPixels(map, values, bands, colors, zoom);
  canvas.width = pixels.width;
  canvas.height = pixels.height;
  context.putImageData(new ImageData(pixels.data, pixels.width, pixels.height), 0, 0);
  // Each value is the middle of its square, so the image reaches half a step beyond the outer points
  const half = map.spacing / 2;
  const corner = toWorld([map.x0 - half, map.y0 + (map.ny - 1) * map.spacing + half]);
  return {
    map,
    values,
    bands: bands.map((band, index) => ({ ...band, color: rgbText(colors[index]!) })),
    url: canvas.toDataURL(),
    x: corner.x,
    y: corner.y,
    width: map.nx * map.spacing * 1000,
    height: map.ny * map.spacing * 1000,
  };
}
