// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Manu Varkey
//
// Value of font fields: "<family> <size>", for example "osifont 7". The
// family may be empty (host default font): "10" or "".

export interface EuiFontValue {
  family: string;
  size: number | null;
}

/** The last word is the size when it is a number. */
export function parseFontValue(text: string): EuiFontValue {
  const words = text.trim().split(/\s+/).filter(Boolean);
  const last = words[words.length - 1];
  if (last !== undefined && /^\d+(\.\d+)?$/.test(last)) {
    return { family: words.slice(0, -1).join(" "), size: Number(last) };
  }
  return { family: words.join(" "), size: null };
}

export function formatFontValue(value: EuiFontValue): string {
  return (value.size ? `${value.family} ${value.size}` : value.family).trim();
}
