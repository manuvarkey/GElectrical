// SPDX-License-Identifier: MIT
// Display formatting of axis and tooltip values (no engineering logic).

const PREFIXES: [number, string][] = [
  [1e9, "G"],
  [1e6, "M"],
  [1e3, "k"],
];

function trim(value: number, digits: number): string {
  return String(Number(value.toPrecision(digits)));
}

/**
 * Formats with an SI prefix from k upwards: 1 → "1", 1500 → "1.5 k",
 * 100000 → "100 k", 0.01 → "0.01". With `unit`, the unit follows the prefix
 * ("1.5 kA"). Small values keep plain decimals, as engineering plots read them.
 */
export function formatEngineering(value: number, unit = "", digits = 4): string {
  if (!Number.isFinite(value)) return "";
  const magnitude = Math.abs(value);
  for (const [scale, prefix] of PREFIXES) {
    if (magnitude >= scale) {
      return `${trim(value / scale, digits)} ${prefix}${unit}`;
    }
  }
  const text = magnitude !== 0 && magnitude < 1e-4 ? value.toExponential(digits - 1) : trim(value, digits);
  return unit ? `${text} ${unit}` : text;
}

/** Axis caption "Label (unit)" or "Label". */
export function axisCaption(label: string, unit: string): string {
  return unit ? `${label} (${unit})` : label;
}

/** True when `value` is an integer power of ten (decade tick). */
export function isDecade(value: number): boolean {
  if (!(value > 0)) return false;
  const exponent = Math.log10(value);
  return Math.abs(exponent - Math.round(exponent)) < 1e-9;
}
