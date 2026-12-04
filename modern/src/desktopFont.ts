// SPDX-License-Identifier: GPL-3.0-or-later
// Desktop interface font (A11), adapted from GEstimator
// modern/src/appearance.ts at d2b57e82. While the interface font setting is
// empty the window follows the desktop: the shell's GTK font on Linux, the
// backend's Windows metrics, then the CSS `menu` font of the shell WebView
// (macOS). In a browser the EngineeringUI defaults stay (system-ui, 13 px).
import type { DesktopFont } from "./services/types";

/** CSS size text (`11pt`, `14.6667px`) in whole CSS pixels; null when unknown. */
export function cssPixels(size: string | null | undefined): number | null {
  const match = /^([\d.]+)\s*(px|pt)?$/.exec(size?.trim() ?? "");
  if (!match) return null;
  const value = Number(match[1]) * (match[2] === "pt" ? 4 / 3 : 1);
  return value > 0 ? Math.round(value) : null;
}

/** The CSS `menu` system font: the platform control font of the WebView. */
export function menuFont(): DesktopFont {
  if (typeof document === "undefined" || !document.body) return {};
  const probe = document.createElement("span");
  probe.style.cssText = "position:absolute;visibility:hidden;font:menu";
  if (!probe.style.font) return {};
  document.body.append(probe);
  const style = getComputedStyle(probe);
  probe.remove();
  const family = style.fontFamily
    .split(",")[0]!
    .trim()
    .replace(/^["']|["']$/g, "");
  return parseFloat(style.fontSize) > 0 ? { family, size: style.fontSize } : {};
}

const GENERIC = /^(system-ui|sans-serif|serif|monospace|-apple-system|ui-sans-serif)$/i;

/**
 * Family and size in CSS pixels from the sources in order (first value
 * wins); empty family and null size leave the EngineeringUI defaults.
 */
export function resolveDesktopFont(...sources: DesktopFont[]): { family: string; size: number | null } {
  const family = sources.map((font) => font.family?.trim()).find(Boolean) ?? "";
  const size = sources.map((font) => cssPixels(font.size)).find((px) => px !== null) ?? null;
  return { family: GENERIC.test(family) ? "" : family, size };
}
