// SPDX-License-Identifier: GPL-3.0-or-later
// Native integration (frontend.md §7): file dialogs return paths and Python
// opens, saves and exports the files. In the desktop app this uses the Tauri
// dialog and opener plugins and window events; in a browser (dev bridge,
// Playwright) paths are typed into an in-app path prompt.
import { inTauri } from "./transport";
import type { DesktopFont } from "./types";

export interface PathRequest {
  kind: "open" | "save" | "folder";
  title: string;
  /** Suggested path or file name. */
  defaultPath?: string;
  /** File extension without the dot (open and save). */
  extension?: string;
  filterName?: string;
}

type PathPrompt = (request: PathRequest) => Promise<string | null>;

let browserPrompt: PathPrompt | null = null;

/** Registers the in-app path prompt used outside Tauri. */
export function setPathPrompt(prompt: PathPrompt | null): void {
  browserPrompt = prompt;
}

export async function choosePath(request: PathRequest): Promise<string | null> {
  if (!inTauri()) return browserPrompt ? browserPrompt(request) : null;
  const dialog = await import("@tauri-apps/plugin-dialog");
  const filters = request.extension
    ? [{ name: request.filterName ?? request.extension.toUpperCase(), extensions: [request.extension] }]
    : undefined;
  if (request.kind === "save") {
    return dialog.save({ title: request.title, defaultPath: request.defaultPath, filters });
  }
  const chosen = await dialog.open({
    title: request.title,
    defaultPath: request.defaultPath,
    directory: request.kind === "folder",
    multiple: false,
    filters: request.kind === "open" ? filters : undefined,
  });
  return typeof chosen === "string" ? chosen : null;
}

export async function openUrl(url: string): Promise<void> {
  if (!inTauri()) {
    window.open(url, "_blank", "noopener");
    return;
  }
  const { openUrl: open } = await import("@tauri-apps/plugin-opener");
  await open(url);
}

/**
 * Opens a folder in the file manager or an output file (for example an
 * exported PDF) with the system viewer. The shell accepts existing folders
 * and output file types only (`open_local`).
 */
export async function openPath(path: string): Promise<void> {
  if (!inTauri()) return;
  const { invoke } = await import("@tauri-apps/api/core");
  await invoke("open_local", { path });
}

export async function setWindowTitle(title: string): Promise<void> {
  document.title = title;
  if (!inTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().setTitle(title);
}

/** Title bar buttons of the desktop window (client-side decorations). */
export async function windowAction(action: "minimize" | "maximize" | "close"): Promise<void> {
  if (!inTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  const appWindow = getCurrentWindow();
  if (action === "minimize") await appWindow.minimize();
  else if (action === "maximize") await appWindow.toggleMaximize();
  else await appWindow.close();
}

/** Window size in logical pixels and the maximised state. */
export interface WindowGeometry {
  size: [number, number];
  maximized: boolean;
}

/**
 * Sizes the hidden desktop window before it shows: the saved size, or 90 %
 * of the screen work area when there is none (both kept inside the screen),
 * centred; maximised again when it was closed maximised.
 */
export async function restoreWindow(saved: WindowGeometry | null): Promise<void> {
  if (!inTauri()) return;
  const { getCurrentWindow, currentMonitor, LogicalSize } = await import("@tauri-apps/api/window");
  const appWindow = getCurrentWindow();
  const monitor = await currentMonitor().catch(() => null);
  const scale = monitor?.scaleFactor || 1;
  const areaWidth = monitor ? monitor.workArea.size.width / scale : 0;
  const areaHeight = monitor ? monitor.workArea.size.height / scale : 0;
  let width = saved ? saved.size[0] : areaWidth ? areaWidth * 0.9 : 1400;
  let height = saved ? saved.size[1] : areaHeight ? areaHeight * 0.9 : 900;
  if (areaWidth && areaHeight) {
    width = Math.min(width, areaWidth);
    height = Math.min(height, areaHeight);
  }
  await appWindow.setSize(new LogicalSize(Math.max(800, Math.round(width)), Math.max(560, Math.round(height))));
  await appWindow.center();
  if (saved?.maximized) await appWindow.maximize();
}

/** Calls `save` with the window geometry after the user resizes or maximises it. */
export async function onWindowResized(save: (geometry: WindowGeometry) => void): Promise<void> {
  if (!inTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  const appWindow = getCurrentWindow();
  let timer: ReturnType<typeof setTimeout> | undefined;
  await appWindow.onResized(() => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const maximized = await appWindow.isMaximized();
      const scale = await appWindow.scaleFactor();
      const inner = await appWindow.innerSize();
      // A maximised window keeps the last normal size
      save({ size: [inner.width / scale, inner.height / scale], maximized });
    }, 400);
  });
}

/**
 * Shows the desktop window, which starts hidden so that it never appears
 * before the page has laid out (adapted from GEstimator App.vue at b658e6d4).
 */
export async function showWindow(): Promise<void> {
  // Reveal the page (index.html hides it until the theme is applied)
  document.documentElement.dataset.shown = "";
  if (!inTauri()) return;
  // Hidden windows may throttle animation frames: finish the first layout
  // explicitly instead of waiting for a frame.
  document.documentElement.getBoundingClientRect();
  await document.fonts?.ready;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().show();
}

/**
 * Calls `guard` when the user closes the window; the window closes only if
 * it resolves to true. Browser: a generic `beforeunload` warning while
 * `hasUnsaved` is true.
 */
export async function onCloseRequested(guard: () => Promise<boolean>, hasUnsaved: () => boolean): Promise<void> {
  if (!inTauri()) {
    window.addEventListener("beforeunload", (event) => {
      if (hasUnsaved()) event.preventDefault();
    });
    return;
  }
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  const appWindow = getCurrentWindow();
  await appWindow.onCloseRequested(async (event) => {
    event.preventDefault();
    if (await guard()) await appWindow.destroy();
  });
}

/**
 * Project files to open: paths from the command line or a second instance
 * (Rust `open-files` event and `pending_open_files`), and files dropped on
 * the window. Browser: none (dropped files carry no path).
 */
export async function onOpenFiles(handler: (paths: string[]) => void): Promise<void> {
  if (!inTauri()) return;
  const { invoke } = await import("@tauri-apps/api/core");
  const { listen } = await import("@tauri-apps/api/event");
  const { getCurrentWebview } = await import("@tauri-apps/api/webview");
  await listen<string[]>("open-files", (event) => handler(event.payload));
  await getCurrentWebview().onDragDropEvent((event) => {
    if (event.payload.type === "drop") handler(event.payload.paths.filter((path) => path.endsWith(".gepro")));
  });
  const pending = await invoke<string[]>("pending_open_files");
  if (pending.length) handler(pending);
}

/**
 * Desktop interface font from the shell (GTK settings on Linux), followed
 * through the `desktop-font` event; empty values elsewhere.
 */
export async function onDesktopFont(handler: (font: DesktopFont) => void): Promise<void> {
  if (!inTauri()) return;
  const { invoke } = await import("@tauri-apps/api/core");
  const { listen } = await import("@tauri-apps/api/event");
  await listen<DesktopFont>("desktop-font", (event) => handler(event.payload));
  handler(await invoke<DesktopFont>("desktop_font"));
}

/**
 * Theme style of the user's desktop from the shell (it can tell KDE from
 * GNOME on Linux); null in a browser, where EngineeringUI's platform guess
 * stands.
 */
export async function desktopStyle(): Promise<string | null> {
  if (!inTauri()) return null;
  const { invoke } = await import("@tauri-apps/api/core");
  return invoke<string>("desktop_style");
}

/** True when the page runs in the desktop shell. */
export const isDesktop = inTauri;

// Clipboard (B12): the text is the versioned JSON payload made and validated
// by Python (drawing.copy / drawing.paste); the frontend only moves it. In a
// browser without clipboard permission the last copied text stays in memory.
let memoryClipboard: string | null = null;

export async function writeClipboard(text: string): Promise<void> {
  memoryClipboard = text;
  try {
    if (inTauri()) {
      const { writeText } = await import("@tauri-apps/plugin-clipboard-manager");
      await writeText(text);
    } else {
      await navigator.clipboard?.writeText(text);
    }
  } catch {
    // The in-memory copy still serves paste within the app
  }
}

export async function readClipboard(): Promise<string | null> {
  try {
    if (inTauri()) {
      const { readText } = await import("@tauri-apps/plugin-clipboard-manager");
      return (await readText()) || memoryClipboard;
    }
    if (navigator.clipboard?.readText) return (await navigator.clipboard.readText()) || memoryClipboard;
  } catch {
    // Permission refused or no text: fall back to the last copy
  }
  return memoryClipboard;
}
