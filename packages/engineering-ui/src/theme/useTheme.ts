// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Manu Varkey
// Adapted from GEstimator modern/src/appearance.ts at e4e4fb295899feda5253ba216613c70c1f256d4e
//
// Theme registration: the only global state EngineeringUI holds. Persisting the
// preference is the host's job (program settings), so nothing is stored here.

import { readonly, ref, watch, type Ref } from "vue";

export type EuiThemePreference = "light" | "dark" | "system";
export type EuiResolvedTheme = "light" | "dark";

/**
 * Visual style of the window, independent of light or dark: "default" is the
 * EngineeringUI look (warm amber); the others follow a desktop's look so the
 * application fits in with it (GNOME Adwaita, KDE Breeze, Windows Fluent).
 * Styles change the window chrome only (surfaces, accent, hover, radii);
 * schematic and chart colours carry engineering meaning and stay the same.
 */
export type EuiThemeStyle = "default" | "adwaita" | "breeze" | "fluent";
/** A style, or "desktop": the style that matches the user's desktop. */
export type EuiThemeStylePreference = EuiThemeStyle | "desktop";

/** All styles, in the order a style choice lists them. */
export const EUI_THEME_STYLES: readonly EuiThemeStyle[] = ["default", "adwaita", "breeze", "fluent"];

/** Accepts a known style preference; anything else means "desktop". */
export function normalizeThemeStyle(value: unknown): EuiThemeStylePreference {
  return value === "desktop" || EUI_THEME_STYLES.includes(value as EuiThemeStyle)
    ? (value as EuiThemeStylePreference)
    : "desktop";
}

/**
 * Best guess of the desktop's style from the browser's platform string:
 * Windows gets Fluent, Linux gets Adwaita (GNOME is the most common desktop;
 * a host that can tell KDE apart passes the real answer to `setDesktopStyle`)
 * and anything else (macOS) keeps the default style.
 */
export function guessDesktopStyle(): EuiThemeStyle {
  if (typeof navigator === "undefined") return "default";
  const nav = navigator as Navigator & { userAgentData?: { platform?: string } };
  const platform = `${nav.userAgentData?.platform ?? ""} ${nav.userAgent ?? ""}`.toLowerCase();
  if (platform.includes("windows")) return "fluent";
  if (platform.includes("linux") || platform.includes("x11")) return "adwaita";
  return "default";
}

export interface EuiFontSettings {
  /** Interface font family; empty uses the platform font. */
  family?: string;
  /** Interface font size in px (10–30); null or undefined uses 13 px. */
  size?: number | null;
  /** Table font family; empty follows the interface font. */
  tableFamily?: string;
  /** Table font size in px (10–30); null or undefined follows the interface size. */
  tableSize?: number | null;
  /** Chart font family; empty follows the interface font. */
  chartFamily?: string;
  /** Chart font size in px (6–30); null or undefined is one size below the interface font. */
  chartSize?: number | null;
}

export interface EuiThemeController {
  preference: Readonly<Ref<EuiThemePreference>>;
  resolved: Readonly<Ref<EuiResolvedTheme>>;
  setPreference(value: EuiThemePreference): void;
  /** Switch between light and dark (leaves "system"). */
  toggle(): void;
  setFonts(fonts: EuiFontSettings): void;
  /** Counts `setFonts` calls (components that read font tokens watch it). */
  fontsVersion: Readonly<Ref<number>>;
  /** Chosen style, or "desktop" to follow the desktop. */
  stylePreference: Readonly<Ref<EuiThemeStylePreference>>;
  /** Style in use (`data-theme-style` on the root element). */
  style: Readonly<Ref<EuiThemeStyle>>;
  /** Style that "desktop" stands for (a guess until the host sets it). */
  desktopStyle: Readonly<Ref<EuiThemeStyle>>;
  setStyle(value: EuiThemeStylePreference): void;
  /** The host's answer for the desktop's style (for example from the shell). */
  setDesktopStyle(value: EuiThemeStyle): void;
}

const preference = ref<EuiThemePreference>("system");
const resolved = ref<EuiResolvedTheme>("light");
const fontsVersion = ref(0);
const stylePreference = ref<EuiThemeStylePreference>("default");
const desktopStyle = ref<EuiThemeStyle>(guessDesktopStyle());
const style = ref<EuiThemeStyle>("default");
let root: HTMLElement | undefined;
let media: MediaQueryList | undefined;
let started = false;

function systemTheme(): EuiResolvedTheme {
  return media?.matches ? "dark" : "light";
}

function apply() {
  resolved.value = preference.value === "system" ? systemTheme() : preference.value;
  style.value = stylePreference.value === "desktop" ? desktopStyle.value : stylePreference.value;
  if (root) {
    root.dataset.theme = resolved.value;
    root.dataset.themeStyle = style.value;
  }
}

function start(target?: HTMLElement) {
  if (target) root = target;
  if (started || typeof document === "undefined") return;
  started = true;
  root ??= document.documentElement;
  media = typeof matchMedia === "function" ? matchMedia("(prefers-color-scheme: dark)") : undefined;
  media?.addEventListener("change", apply);
  watch([preference, stylePreference, desktopStyle], apply, { immediate: true });
}

/** Accepts only control-character-free names up to 120 characters. */
export function normalizeFontFamily(name: unknown): string {
  return typeof name === "string" && !/\p{Cc}/u.test(name) ? name.trim().slice(0, 120) : "";
}

/** Accepts finite sizes from 10 to 30 px; anything else means "default". */
export function normalizeFontSize(px: unknown): number | null {
  return typeof px === "number" && Number.isFinite(px) && px >= 10 && px <= 30 ? px : null;
}

const GENERIC_FAMILIES = new Set(["serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"]);

function setFonts(fonts: EuiFontSettings) {
  if (!root) return;
  const style = root.style;
  const family = normalizeFontFamily(fonts.family);
  const size = normalizeFontSize(fonts.size);
  const tableFamily = normalizeFontFamily(fonts.tableFamily);
  const tableSize = normalizeFontSize(fonts.tableSize);
  // Empty values fall back to the defaults in tokens.css.
  style.setProperty("--eui-font-family", family ? `${JSON.stringify(family)}, system-ui, sans-serif` : "");
  style.setProperty("--eui-font-size", size ? `${size}px` : "");
  style.setProperty(
    "--eui-table-font-family",
    tableFamily ? `${JSON.stringify(tableFamily)}, var(--eui-font-family)` : "",
  );
  style.setProperty("--eui-table-font-size", tableSize ? `${tableSize}px` : "");
  const chartFamily = normalizeFontFamily(fonts.chartFamily);
  const chartSize =
    typeof fonts.chartSize === "number" && fonts.chartSize >= 6 && fonts.chartSize <= 30 ? fonts.chartSize : null;
  // Generic families (monospace, sans-serif...) must stay unquoted
  const chartFont = GENERIC_FAMILIES.has(chartFamily.toLowerCase())
    ? chartFamily.toLowerCase()
    : `'${chartFamily.replace(/['"\\]/g, "")}', sans-serif`;
  style.setProperty("--eui-chart-font-family", chartFamily ? chartFont : "");
  style.setProperty("--eui-chart-font-size", chartSize ? `${chartSize}px` : "");
  fontsVersion.value += 1;
}

const controller: EuiThemeController = {
  preference: readonly(preference),
  resolved: readonly(resolved),
  setPreference(value) {
    preference.value = value;
  },
  toggle() {
    preference.value = resolved.value === "dark" ? "light" : "dark";
  },
  setFonts,
  fontsVersion: readonly(fontsVersion),
  stylePreference: readonly(stylePreference),
  style: readonly(style),
  desktopStyle: readonly(desktopStyle),
  setStyle(value) {
    stylePreference.value = normalizeThemeStyle(value);
  },
  setDesktopStyle(value) {
    if (EUI_THEME_STYLES.includes(value)) desktopStyle.value = value;
  },
};

/**
 * Registers the theme on `root` (default: `document.documentElement`) and
 * returns the shared controller. Safe to call from any component.
 */
export function useTheme(
  options: { root?: HTMLElement; initial?: EuiThemePreference; initialStyle?: EuiThemeStylePreference } = {},
): EuiThemeController {
  if (options.initial && !started) preference.value = options.initial;
  if (options.initialStyle && !started) stylePreference.value = normalizeThemeStyle(options.initialStyle);
  start(options.root);
  return controller;
}

/**
 * Keeps Quasar's Dark plugin in step with the resolved theme. Pass Quasar's
 * `Dark` object; EngineeringUI does not import Quasar in this subpath.
 */
export function bindQuasarDark(dark: { set(value: boolean): void }): () => void {
  useTheme();
  return watch(resolved, (theme) => dark.set(theme === "dark"), { immediate: true });
}
