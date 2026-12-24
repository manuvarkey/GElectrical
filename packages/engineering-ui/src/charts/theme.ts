// SPDX-License-Identifier: MIT
// Chart colours come from the EngineeringUI tokens (theme/tokens.css); the
// fallback equals the light theme for server-side rendering and tests.

import type { EuiChartTheme } from "./types";

export const FALLBACK_CHART_THEME: EuiChartTheme = {
  text: "#2a2a31",
  textMuted: "#5f5f65",
  axis: "#5f5f65",
  grid: "#e4e4e7",
  gridMinor: "#f1f1f3",
  background: "#ffffff",
  panel: "#ffffff",
  border: "#c9c9cf",
  accent: "#d97706",
  focus: "#b45309",
  palette: [
    "#2563eb",
    "#d97706",
    "#16a34a",
    "#7c3aed",
    "#db2777",
    "#0891b2",
    "#65a30d",
    "#9f1239",
    "#475569",
    "#c026d3",
    "#78350f",
    "#0f766e",
  ],
  roles: { limit: "#b91c1c", "fault-max": "#7c2d12", "fault-min": "#0f766e" },
  tones: { ok: "#166534", bad: "#b91c1c", unknown: "#854d0e", neutral: "#5f5f65", none: "#8b8b92" },
  fontFamily: "system-ui, sans-serif",
  fontSize: 12,
};

/** Reads the chart tokens that apply to `element`. */
export function readChartTheme(element?: Element | null): EuiChartTheme {
  if (!element || typeof getComputedStyle !== "function") return FALLBACK_CHART_THEME;
  const style = getComputedStyle(element);
  const read = (name: string, fallback: string) => style.getPropertyValue(name).trim() || fallback;
  const f = FALLBACK_CHART_THEME;
  const fontSize = Number.parseFloat(read("--eui-font-size", "13px"));
  // Chart font (host setting) or one size below the interface font
  const chartSize = Number.parseFloat(read("--eui-chart-font-size", ""));
  return {
    text: read("--eui-text", f.text),
    textMuted: read("--eui-text-muted", f.textMuted),
    axis: read("--eui-chart-axis", f.axis),
    grid: read("--eui-chart-grid", f.grid),
    gridMinor: read("--eui-chart-grid-minor", f.gridMinor),
    background: read("--eui-workspace", f.background),
    panel: read("--eui-raised", f.panel),
    border: read("--eui-border", f.border),
    accent: read("--eui-accent-fill", f.accent),
    focus: read("--eui-focus-ring", f.focus),
    palette: f.palette.map((colour, index) => read(`--eui-chart-${index + 1}`, colour)),
    roles: {
      limit: read("--eui-chart-limit", f.roles.limit),
      "fault-max": read("--eui-chart-fault-max", f.roles["fault-max"]),
      "fault-min": read("--eui-chart-fault-min", f.roles["fault-min"]),
    },
    tones: {
      ok: read("--eui-success", f.tones.ok),
      bad: read("--eui-danger", f.tones.bad),
      unknown: read("--eui-warning", f.tones.unknown),
      neutral: read("--eui-text-muted", f.tones.neutral),
      none: read("--eui-chart-axis", f.tones.none),
    },
    // Single quotes: ECharts writes the family unescaped into SVG style attributes
    fontFamily: (read("--eui-chart-font-family", "") || read("--eui-font-family", f.fontFamily)).replace(/"/g, "'"),
    fontSize: Number.isFinite(chartSize)
      ? chartSize
      : Number.isFinite(fontSize)
        ? Math.max(10, fontSize - 1)
        : f.fontSize,
  };
}

/** Theme of exported charts: light colours with the font of `theme`. */
export function exportChartTheme(theme: EuiChartTheme): EuiChartTheme {
  return { ...FALLBACK_CHART_THEME, fontFamily: theme.fontFamily, fontSize: theme.fontSize };
}

/** `#rrggbb` with an alpha channel (other colour forms are returned unchanged). */
export function withAlpha(colour: string, alpha: number): string {
  if (!/^#[0-9a-f]{6}$/i.test(colour)) return colour;
  const channel = Math.round(Math.min(1, Math.max(0, alpha)) * 255)
    .toString(16)
    .padStart(2, "0");
  return `${colour}${channel}`;
}
