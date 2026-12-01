// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 Manu Varkey
//
// Python backend sidecar: process lifecycle and JSON Lines transport
// (docs/architecture/backend-protocol.md, packaging section 5). Rust owns
// the process and the pipe; it never interprets engineering data. Requests
// carry ids so several may be outstanding; responses are routed back by id
// and events are forwarded to the window as `backend-event`.

use std::collections::{HashMap, VecDeque};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;
use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager};
use tokio::sync::oneshot;

use crate::lifecycle::Spawner;

const EXE_NAME: &str = if cfg!(windows) {
    "gelectrical-backend.exe"
} else {
    "gelectrical-backend"
};
const STDERR_TAIL: usize = 200;
const REQUEST_TIMEOUT: Duration = Duration::from_secs(600);

/// How the backend is started.
#[derive(Clone, Debug, Serialize)]
pub struct LaunchSpec {
    /// `override` (GELECTRICAL_BACKEND), `frozen` (bundled sidecar) or
    /// `development` (pixi environment of the source checkout)
    pub mode: &'static str,
    pub program: PathBuf,
    pub args: Vec<String>,
    pub cwd: Option<PathBuf>,
    pub weasyprint: Option<PathBuf>,
}

struct Running {
    child: Child,
    stdin: ChildStdin,
    pid: u32,
    started: Instant,
    spec: LaunchSpec,
}

#[derive(Default)]
struct Shared {
    running: Mutex<Option<Running>>,
    pending: Mutex<HashMap<String, oneshot::Sender<Value>>>,
    stderr_tail: Mutex<VecDeque<String>>,
    ready_ms: Mutex<Option<u128>>,
    last_exit: Mutex<Option<String>>,
}

pub struct Sidecar {
    shared: Arc<Shared>,
    spawner: Spawner,
    next_id: AtomicU64,
    app_started: Instant,
    #[cfg(windows)]
    job: Option<crate::lifecycle::KillOnClose>,
}

#[derive(Serialize)]
pub struct Status {
    running: bool,
    pid: Option<u32>,
    launch: Option<LaunchSpec>,
    uptime_ms: Option<u128>,
    ready_ms: Option<u128>,
    shell_uptime_ms: u128,
    last_exit: Option<String>,
    stderr_tail: Vec<String>,
}

impl Sidecar {
    pub fn new(app_started: Instant) -> Self {
        Sidecar {
            shared: Arc::new(Shared::default()),
            spawner: Spawner::new(),
            next_id: AtomicU64::new(0),
            app_started,
            #[cfg(windows)]
            job: crate::lifecycle::KillOnClose::new()
                .map_err(|error| eprintln!("[sidecar] job object unavailable: {error}"))
                .ok(),
        }
    }

    /// Start the backend unless it is running.
    pub fn ensure_started(&self, app: &AppHandle) -> Result<(), String> {
        let mut running = self.shared.running.lock().unwrap();
        if running.is_some() {
            return Ok(());
        }
        let spec = resolve_launch(app)?;
        let mut command = Command::new(&spec.program);
        command
            .args(&spec.args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        if let Some(cwd) = &spec.cwd {
            command.current_dir(cwd);
        }
        if spec.mode != "development" {
            // A frozen sidecar must not pick up a developer's Python setup,
            // nor the library path the AppImage and Snap launchers set for
            // the shell (the sidecar carries its own libraries)
            command
                .env_remove("PYTHONPATH")
                .env_remove("PYTHONHOME")
                .env_remove("LD_LIBRARY_PATH")
                .env_remove("LD_PRELOAD");
        }
        if let Some(weasyprint) = &spec.weasyprint {
            command.env("GELECTRICAL_WEASYPRINT", weasyprint);
        }
        if let Ok(cache) = app.path().app_cache_dir() {
            command.env("NUMBA_CACHE_DIR", cache.join("numba"));
        }
        let started = Instant::now();
        let mut child = self
            .spawner
            .spawn(command)
            .map_err(|error| format!("Backend could not be started ({}): {error}", spec.program.display()))?;
        #[cfg(windows)]
        if let Some(job) = &self.job {
            if let Err(error) = job.assign(&child) {
                eprintln!("[sidecar] backend not assigned to the job object: {error}");
            }
        }
        let pid = child.id();
        let stdin = child.stdin.take().ok_or("backend stdin unavailable")?;
        let stdout = child.stdout.take().ok_or("backend stdout unavailable")?;
        let stderr = child.stderr.take().ok_or("backend stderr unavailable")?;
        *self.shared.ready_ms.lock().unwrap() = None;
        self.shared.stderr_tail.lock().unwrap().clear();
        eprintln!("[sidecar] started {} backend, pid {pid}", spec.mode);

        let shared = self.shared.clone();
        let handle = app.clone();
        thread::Builder::new()
            .name("backend-stdout".into())
            .spawn(move || read_stdout(stdout, shared, handle, pid, started))
            .map_err(|error| error.to_string())?;
        let shared = self.shared.clone();
        thread::Builder::new()
            .name("backend-stderr".into())
            .spawn(move || read_stderr(stderr, shared))
            .map_err(|error| error.to_string())?;
        *running = Some(Running {
            child,
            stdin,
            pid,
            started,
            spec,
        });
        Ok(())
    }

    /// Send one request; resolves with `result` or rejects with `error`.
    pub async fn request(
        &self,
        app: &AppHandle,
        method: String,
        params: Option<Value>,
        session: Option<String>,
    ) -> Result<Value, Value> {
        self.ensure_started(app).map_err(transport_error)?;
        let id = format!("t-{}", self.next_id.fetch_add(1, Ordering::Relaxed) + 1);
        let mut message = json!({ "id": id, "method": method });
        if let Some(params) = params {
            message["params"] = params;
        }
        if let Some(session) = session {
            message["session"] = Value::String(session);
        }
        let (sender, receiver) = oneshot::channel();
        self.shared.pending.lock().unwrap().insert(id.clone(), sender);
        if let Err(error) = self.write_line(&message) {
            self.shared.pending.lock().unwrap().remove(&id);
            return Err(transport_error(error));
        }
        let reply = match tokio::time::timeout(REQUEST_TIMEOUT, receiver).await {
            Ok(Ok(reply)) => reply,
            Ok(Err(_)) => return Err(transport_error("Backend stopped before answering".into())),
            Err(_) => {
                self.shared.pending.lock().unwrap().remove(&id);
                return Err(transport_error("Backend did not answer in time".into()));
            }
        };
        match (reply.get("result"), reply.get("error")) {
            (_, Some(error)) => Err(error.clone()),
            (Some(result), None) => Ok(result.clone()),
            _ => Err(transport_error("Malformed backend response".into())),
        }
    }

    fn write_line(&self, message: &Value) -> Result<(), String> {
        let mut running = self.shared.running.lock().unwrap();
        let running = running.as_mut().ok_or("Backend is not running")?;
        let mut line = serde_json::to_string(message).map_err(|error| error.to_string())?;
        line.push('\n');
        running
            .stdin
            .write_all(line.as_bytes())
            .and_then(|_| running.stdin.flush())
            .map_err(|error| format!("Backend pipe closed: {error}"))
    }

    pub fn status(&self) -> Status {
        let running = self.shared.running.lock().unwrap();
        Status {
            running: running.is_some(),
            pid: running.as_ref().map(|r| r.pid),
            launch: running.as_ref().map(|r| r.spec.clone()),
            uptime_ms: running.as_ref().map(|r| r.started.elapsed().as_millis()),
            ready_ms: *self.shared.ready_ms.lock().unwrap(),
            shell_uptime_ms: self.app_started.elapsed().as_millis(),
            last_exit: self.shared.last_exit.lock().unwrap().clone(),
            stderr_tail: self.shared.stderr_tail.lock().unwrap().iter().cloned().collect(),
        }
    }

    /// Ask the backend to exit, then close its input; kill it after `grace`.
    pub fn stop(&self, grace: Duration) {
        let taken = self.shared.running.lock().unwrap().take();
        let Some(mut running) = taken else { return };
        let _ = running
            .stdin
            .write_all(b"{\"id\": \"shell-shutdown\", \"method\": \"shutdown\"}\n")
            .and_then(|_| running.stdin.flush());
        drop(running.stdin);
        let deadline = Instant::now() + grace;
        while Instant::now() < deadline {
            if let Ok(Some(_)) = running.child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        eprintln!("[sidecar] backend {} did not exit; killing it", running.pid);
        let _ = running.child.kill();
        let _ = running.child.wait();
    }
}

fn transport_error(message: String) -> Value {
    json!({ "code": "BACKEND_ERROR", "message": message })
}

fn read_stdout(stdout: std::process::ChildStdout, shared: Arc<Shared>, app: AppHandle, pid: u32, started: Instant) {
    for line in BufReader::new(stdout).lines() {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let message: Value = match serde_json::from_str(&line) {
            Ok(message) => message,
            Err(error) => {
                eprintln!("[sidecar] invalid protocol line ({error}): {}", truncate(&line, 200));
                continue;
            }
        };
        if let Some(id) = message.get("id").and_then(Value::as_str) {
            {
                let mut ready = shared.ready_ms.lock().unwrap();
                if ready.is_none() {
                    *ready = Some(started.elapsed().as_millis());
                }
            }
            if let Some(sender) = shared.pending.lock().unwrap().remove(id) {
                let _ = sender.send(message);
            }
        } else if message.get("event").is_some() {
            let _ = app.emit("backend-event", message);
        } else if let Some(error) = message.get("error") {
            eprintln!("[sidecar] backend error without id: {error}");
        }
    }
    // End of output: the backend exited (or closed stdout)
    let exited = {
        let mut running = shared.running.lock().unwrap();
        match running.as_ref() {
            Some(current) if current.pid == pid => running.take(),
            _ => None, // stopped by the shell
        }
    };
    let status = exited.map(|mut current| {
        drop(current.stdin);
        let _ = current.child.kill(); // stdout closed but still running
        let code = current.child.wait().ok().and_then(|status| status.code());
        format!("exit code {code:?}")
    });
    for (_, sender) in shared.pending.lock().unwrap().drain() {
        let _ = sender.send(json!({ "error": { "code": "BACKEND_ERROR", "message": "Backend exited" } }));
    }
    if let Some(status) = status {
        eprintln!("[sidecar] backend {pid} exited unexpectedly: {status}");
        *shared.last_exit.lock().unwrap() = Some(status.clone());
        let tail: Vec<String> = shared
            .stderr_tail
            .lock()
            .unwrap()
            .iter()
            .rev()
            .take(20)
            .rev()
            .cloned()
            .collect();
        let _ = app.emit(
            "backend-exited",
            json!({ "pid": pid, "status": status, "stderr": tail }),
        );
    }
}

fn read_stderr(stderr: std::process::ChildStderr, shared: Arc<Shared>) {
    for line in BufReader::new(stderr).lines() {
        let Ok(line) = line else { break };
        eprintln!("[backend] {line}");
        let mut tail = shared.stderr_tail.lock().unwrap();
        if tail.len() == STDERR_TAIL {
            tail.pop_front();
        }
        tail.push_back(line);
    }
}

fn truncate(text: &str, limit: usize) -> &str {
    match text.char_indices().nth(limit) {
        Some((index, _)) => &text[..index],
        None => text,
    }
}

/// Source checkout root (development builds only).
fn repository_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join("..")
}

/// Bundled resource `relative` if present.
fn resource(app: &AppHandle, relative: &[&str]) -> Option<PathBuf> {
    let mut path = app.path().resource_dir().ok()?;
    for part in relative {
        path.push(part);
    }
    path.exists().then_some(path)
}

/// Launch order: GELECTRICAL_BACKEND (an executable), the bundled sidecar,
/// then (debug builds) the pixi environment of the source checkout.
fn resolve_launch(app: &AppHandle) -> Result<LaunchSpec, String> {
    let weasyprint = std::env::var_os("GELECTRICAL_WEASYPRINT")
        .map(PathBuf::from)
        .or_else(|| resource(app, &["weasyprint", "weasyprint.exe"]));
    let backend_args = vec!["--log-file".to_string(), log_file(app)];
    if let Some(program) = std::env::var_os("GELECTRICAL_BACKEND") {
        return Ok(LaunchSpec {
            mode: "override",
            program: PathBuf::from(program),
            args: backend_args,
            cwd: None,
            weasyprint,
        });
    }
    if let Some(program) = resource(app, &["backend", EXE_NAME]) {
        let cwd = program.parent().map(Path::to_path_buf);
        return Ok(LaunchSpec {
            mode: "frozen",
            program,
            args: backend_args,
            cwd,
            weasyprint,
        });
    }
    if cfg!(debug_assertions) {
        let root = repository_root();
        let mut args = vec![
            "run".to_string(),
            "--manifest-path".to_string(),
            root.join("pixi.toml").display().to_string(),
            "python".to_string(),
            "-m".to_string(),
            "modern.backend".to_string(),
        ];
        args.extend(backend_args);
        return Ok(LaunchSpec {
            mode: "development",
            program: PathBuf::from(if cfg!(windows) { "pixi.exe" } else { "pixi" }),
            args,
            cwd: Some(root),
            weasyprint,
        });
    }
    Err(format!(
        "Backend sidecar missing: resources/backend/{EXE_NAME} (run modern/bundle_backend.py before bundling)"
    ))
}

fn log_file(app: &AppHandle) -> String {
    app.path()
        .app_log_dir()
        .map(|dir| dir.join("gelectrical-backend.log"))
        .unwrap_or_else(|_| std::env::temp_dir().join("gelectrical-backend.log"))
        .display()
        .to_string()
}

/// Sample project and output folder for the proof-of-concept page.
pub fn poc_paths(app: &AppHandle) -> Value {
    let sample = resource(app, &["samples", "sample.gepro"]).or_else(|| {
        let path = repository_root().join("sample_files").join("sample.gepro");
        (cfg!(debug_assertions) && path.exists()).then_some(path)
    });
    let output = std::env::temp_dir().join("gelectrical-sidecar-poc");
    if let Err(error) = std::fs::create_dir_all(&output) {
        eprintln!("[sidecar] output folder {}: {error}", output.display());
    }
    json!({
        "sample": sample.map(|path| path.display().to_string()),
        "output": output.display().to_string(),
        "drawing": output.join("drawing.pdf").display().to_string(),
    })
}
