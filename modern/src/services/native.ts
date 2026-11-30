// SPDX-License-Identifier: GPL-3.0-or-later
// Native integration (frontend.md §7): file dialogs return paths and Python
// opens, saves and exports the files. In the desktop app this uses the Tauri
// dialog and opener plugins and window events; in a browser (dev bridge,
// Playwright) paths are typed into an in-app path prompt.
import { inTauri } from "./transport";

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

/** Opens a file (for example an exported PDF) with the system viewer. */
export async function openPath(path: string): Promise<void> {
  if (!inTauri()) return;
  const { openPath: open } = await import("@tauri-apps/plugin-opener");
  await open(path);
}

export async function setWindowTitle(title: string): Promise<void> {
  document.title = title;
  if (!inTauri()) return;
  const { getCurrentWindow } = await import("@tauri-apps/api/window");
  await getCurrentWindow().setTitle(title);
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

/** True when the page runs in the desktop shell. */
export const isDesktop = inTauri;
