// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 Manu Varkey
//
// Tauri shell: starts the Python backend sidecar at start-up (warm imports
// while the window loads; M5), forwards requests from the window and backend
// events back to it, and stops the backend when the application exits. The
// window is the Vue application (M9). Project files given on the command
// line, by the file manager or to a second instance are queued and opened by
// the window (feature A03); Rust never reads them.

mod lifecycle;
mod sidecar;

use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde_json::Value;
use tauri::{AppHandle, Emitter, Manager, RunEvent, State};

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

#[tauri::command]
fn poc_paths(app: AppHandle) -> Value {
    sidecar::poc_paths(&app)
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
        .setup(|app| {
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
            poc_paths,
            poc_autorun,
            poc_finish
        ])
        .build(tauri::generate_context!())
        .expect("error while building the GElectrical shell");
    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            handle.state::<Sidecar>().stop(Duration::from_secs(3));
        }
    });
}
