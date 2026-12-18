// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 Manu Varkey
//
// Tauri shell: starts the Python backend sidecar at start-up (warm imports
// while the window loads; M5), forwards requests from the window and backend
// events back to it, and stops the backend when the application exits. The
// window is the Vue application (M9). Project files given on the command
// line, by the file manager or to a second instance are queued and opened by
// the window (feature A03); Rust never reads them. Folders and output files
// named by the backend open with the system (`open_local`, M14). On Linux
// the desktop interface font comes from the GTK settings (`desktop_font`).

mod lifecycle;
mod sidecar;

use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde_json::Value;
use tauri::{AppHandle, Emitter, Manager, RunEvent, State};
use tauri_plugin_opener::OpenerExt;

use sidecar::{Sidecar, Status};

/// Project files waiting for the window (command line of the first instance).
#[derive(Default)]
struct OpenQueue(Mutex<Vec<String>>);

/// `.gepro` paths among command-line arguments, made absolute against `cwd`.
fn project_args<I: IntoIterator<Item = String>>(args: I, cwd: &Path) -> Vec<String> {
    args.into_iter()
        .skip(1)
        .filter(|arg| !arg.starts_with('-') && arg.to_lowercase().ends_with(".gepro"))
        .map(|arg| {
            let path = PathBuf::from(&arg);
            let path = if path.is_absolute() { path } else { cwd.join(path) };
            path.display().to_string()
        })
        .collect()
}

/// Desktop interface font (`{"family", "size"}`, size as CSS text such as
/// `11pt`); null values where the platform gives none (Windows reads it in
/// the backend, other platforms use the CSS `menu` font).
struct DesktopFont(Mutex<Value>);

#[tauri::command]
fn desktop_font(font: State<'_, DesktopFont>) -> Value {
    font.0.lock().unwrap().clone()
}

/// GTK interface font (adapted from GEstimator modern/src-tauri/src/main.rs
/// at d2b57e82).
#[cfg(target_os = "linux")]
fn gtk_font(settings: &gtk::Settings) -> Value {
    use gtk::prelude::*;
    let name = settings.gtk_font_name().unwrap_or_else(|| "Sans 11".into());
    let font = gtk::pango::FontDescription::from_string(&name);
    let size = f64::from(font.size()) / f64::from(gtk::pango::SCALE);
    let unit = if font.is_size_absolute() { "px" } else { "pt" };
    serde_json::json!({
        "family": font.family().map(|family| family.to_string()),
        "size": (size > 0.0).then(|| format!("{size}{unit}")),
    })
}

/// Reads the desktop font and follows changes (`desktop-font` event).
fn watch_desktop_font(_app: &AppHandle) {
    #[cfg(target_os = "linux")]
    if let Some(settings) = gtk::Settings::default() {
        use gtk::prelude::*;
        *_app.state::<DesktopFont>().0.lock().unwrap() = gtk_font(&settings);
        let handle = _app.clone();
        settings.connect_gtk_font_name_notify(move |settings| {
            let font = gtk_font(settings);
            *handle.state::<DesktopFont>().0.lock().unwrap() = font.clone();
            let _ = handle.emit("desktop-font", font);
        });
    }
}

/// Files queued before the window was ready (drained once).
#[tauri::command]
fn pending_open_files(queue: State<'_, OpenQueue>) -> Vec<String> {
    std::mem::take(&mut *queue.0.lock().unwrap())
}

/// One backend request (`{"method", "params", "session"}`); resolves with
/// the result or rejects with the protocol error object.
#[tauri::command]
async fn backend_request(
    app: AppHandle,
    sidecar: State<'_, Sidecar>,
    method: String,
    params: Option<Value>,
    session: Option<String>,
) -> Result<Value, Value> {
    sidecar.request(&app, method, params, session).await
}

#[tauri::command]
fn backend_status(sidecar: State<'_, Sidecar>) -> Status {
    sidecar.status()
}

#[tauri::command]
fn backend_restart(app: AppHandle, sidecar: State<'_, Sidecar>) -> Result<Status, String> {
    sidecar.stop(Duration::from_secs(3));
    sidecar.ensure_started(&app)?;
    Ok(sidecar.status())
}

/// Extensions of files `open_local` hands to the system: the outputs of the
/// application (reports, drawings, exports, logs), never programs or scripts.
const OPENABLE_EXTENSIONS: &[&str] = &[
    "pdf", "html", "htm", "json", "csv", "xlsx", "ods", "svg", "png", "txt", "log", "md",
];

/// Whether `path` may be opened with the system: an existing folder, or an
/// existing file with an output extension.
fn openable(path: &Path) -> Result<PathBuf, String> {
    let path = path
        .canonicalize()
        .map_err(|error| format!("{}: {error}", path.display()))?;
    if path.is_dir() {
        return Ok(path);
    }
    let extension = path
        .extension()
        .and_then(|e| e.to_str())
        .map(str::to_lowercase)
        .unwrap_or_default();
    if path.is_file() && OPENABLE_EXTENSIONS.contains(&extension.as_str()) {
        Ok(path)
    } else {
        Err(format!("{} is not a folder or an output file", path.display()))
    }
}

/// Open a folder (user library, skills, export folder) in the file manager
/// or an output file (report, drawing, print PDF) with its default
/// application. Replaces the opener plugin's path scope, which could not
/// name the user's folders and export locations.
#[tauri::command]
fn open_local(app: AppHandle, path: String) -> Result<(), String> {
    let path = openable(Path::new(&path))?;
    app.opener()
        .open_path(path.display().to_string(), None::<&str>)
        .map_err(|error| error.to_string())
}

#[tauri::command]
fn poc_paths(app: AppHandle) -> Value {
    sidecar::poc_paths(&app)
}

/// Theme style that matches the user's desktop, for the "Match the desktop"
/// style choice: "fluent" on Windows; on Linux "breeze" under KDE Plasma and
/// "adwaita" otherwise (GNOME and most GTK desktops); "default" elsewhere.
/// The page cannot see the desktop session, so the shell reads it here.
#[tauri::command]
fn desktop_style() -> &'static str {
    if cfg!(target_os = "windows") {
        return "fluent";
    }
    if cfg!(target_os = "linux") {
        // XDG_CURRENT_DESKTOP is a colon-separated list such as "KDE" or
        // "ubuntu:GNOME"; KDE_FULL_SESSION is set by older Plasma sessions.
        let desktop = std::env::var("XDG_CURRENT_DESKTOP").unwrap_or_default().to_uppercase();
        let kde = desktop.split(':').any(|name| name == "KDE")
            || std::env::var("KDE_FULL_SESSION").is_ok_and(|value| value == "true");
        return if kde { "breeze" } else { "adwaita" };
    }
    "default"
}

/// Unattended run for packaged-app checks: GELECTRICAL_POC_AUTORUN=1 makes
/// the page run every step, report through `poc_finish` and exit.
#[tauri::command]
fn poc_autorun() -> bool {
    std::env::var("GELECTRICAL_POC_AUTORUN").is_ok_and(|value| value == "1")
}

/// Print the autorun report (one JSON line on stdout) and exit with 0 when
/// every step passed.
#[tauri::command]
fn poc_finish(app: AppHandle, report: Value) {
    let ok = report.get("ok").and_then(Value::as_bool).unwrap_or(false);
    println!("{report}");
    app.exit(if ok { 0 } else { 1 });
}

/// The window starts hidden and undecorated: the web page draws the title
/// bar and shows the window once its first layout is done (no blank
/// window at start-up). It is shown anyway after a while in case the page
/// never does (a failed load).
fn window_setup(window: &tauri::WebviewWindow) {
    #[cfg(target_os = "linux")]
    {
        use gtk::prelude::*;
        // Undecorated GTK windows get no compositor shadow or resize border.
        // Keep client-side decorations with an empty, hidden titlebar widget
        // instead: GTK draws the shadow while the web title bar stays the only
        // title bar. Must run before the window is first shown. A shown
        // titlebar widget would take at least 1 px above the webview (adapted
        // from GEstimator modern/src-tauri/src/main.rs at b658e6d4).
        if let Ok(gtk_window) = window.gtk_window() {
            let titlebar = gtk::Box::new(gtk::Orientation::Horizontal, 0);
            titlebar.set_no_show_all(true);
            gtk_window.set_titlebar(Some(&titlebar));
            gtk_window.set_decorated(true);
        }
    }
    let window = window.clone();
    std::thread::spawn(move || {
        std::thread::sleep(Duration::from_secs(10));
        if !window.is_visible().unwrap_or(true) {
            let _ = window.show();
        }
    });
}

pub fn run() {
    let started = Instant::now();
    let cwd = std::env::current_dir().unwrap_or_default();
    let initial = project_args(std::env::args(), &cwd);
    let app = tauri::Builder::default()
        // First: a second launch hands its files to this instance and exits
        .plugin(tauri_plugin_single_instance::init(|app, args, cwd| {
            let files = project_args(args, Path::new(&cwd));
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.show();
                let _ = window.set_focus();
            }
            if !files.is_empty() {
                let _ = app.emit("open-files", files);
            }
        }))
        .plugin(tauri_plugin_clipboard_manager::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Sidecar::new(started))
        .manage(OpenQueue(Mutex::new(initial)))
        .manage(DesktopFont(Mutex::new(
            serde_json::json!({"family": null, "size": null}),
        )))
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                window_setup(&window);
            }
            watch_desktop_font(app.handle());
            let handle = app.handle().clone();
            if let Err(error) = app.state::<Sidecar>().ensure_started(&handle) {
                // Reported to the window through backend_status/requests
                eprintln!("[sidecar] {error}");
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            backend_request,
            backend_status,
            backend_restart,
            pending_open_files,
            open_local,
            desktop_font,
            desktop_style,
            poc_paths,
            poc_autorun,
            poc_finish
        ])
        .build(tauri::generate_context!())
        .expect("error while building the GElectrical shell");
    app.run(|handle, event| match event {
        RunEvent::Exit => {
            handle.state::<Sidecar>().stop(Duration::from_secs(3));
        }
        // macOS delivers files opened from Finder as events, not arguments
        #[cfg(target_os = "macos")]
        RunEvent::Opened { urls } => {
            let files: Vec<String> = urls
                .iter()
                .filter_map(|url| url.to_file_path().ok())
                .map(|path| path.display().to_string())
                .filter(|path| path.to_lowercase().ends_with(".gepro"))
                .collect();
            if !files.is_empty() {
                if handle.get_webview_window("main").is_some() {
                    let _ = handle.emit("open-files", files.clone());
                }
                handle.state::<OpenQueue>().0.lock().unwrap().extend(files);
            }
        }
        _ => {}
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn opens_folders_and_output_files_only() {
        let dir = std::env::temp_dir().join(format!("gelectrical-open-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        for name in ["report.PDF", "drawing.svg", "tool.sh", "setup.exe", "noext"] {
            std::fs::write(dir.join(name), b"x").unwrap();
        }
        assert!(openable(&dir).is_ok());
        assert!(openable(&dir.join("report.PDF")).is_ok());
        assert!(openable(&dir.join("drawing.svg")).is_ok());
        for name in ["tool.sh", "setup.exe", "noext", "missing.pdf"] {
            assert!(openable(&dir.join(name)).is_err(), "{name}");
        }
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn backend_messages_keep_key_order() {
        // Project settings pages arrive as a JSON object; the shell parses
        // each backend line into a Value, so serde_json needs the
        // preserve_order feature to keep the page order of the backend
        let line = r#"{"result":{"Information":{},"Simulation":{},"Earthing":{},"Rules Check":{},"Report":{}}}"#;
        let message: serde_json::Value = serde_json::from_str(line).unwrap();
        let pages: Vec<&str> = message["result"].as_object().unwrap().keys().map(String::as_str).collect();
        assert_eq!(pages, ["Information", "Simulation", "Earthing", "Rules Check", "Report"]);
        assert_eq!(serde_json::to_string(&message).unwrap(), line);
    }
}
