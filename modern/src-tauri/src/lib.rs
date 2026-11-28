// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 Manu Varkey
//
// Tauri shell (milestone M5 proof of concept): starts the Python backend
// sidecar at start-up (warm imports while the window loads), forwards
// requests from the window and backend events back to it, and stops the
// backend when the application exits.

mod lifecycle;
mod sidecar;

use std::time::{Duration, Instant};

use serde_json::Value;
use tauri::{AppHandle, Manager, RunEvent, State};

use sidecar::{Sidecar, Status};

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
    let app = tauri::Builder::default()
        .manage(Sidecar::new(started))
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
