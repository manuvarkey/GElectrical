// SPDX-License-Identifier: GPL-3.0-or-later
// Milestone M5 proof of concept page. Talks to the backend only through the
// shell commands (backend_request, backend_status, backend_restart) and the
// `backend-event` / `backend-exited` events. No engineering logic here.

const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;

const $ = (id) => document.getElementById(id);
const buttons = ["run-all", "open", "analyse", "report", "drawing", "restart"].map($);
const waiting = new Map(); // job id -> resolve(job_finished event)
const finished = new Map(); // job id -> job_finished event that arrived first
const results = []; // {step, seconds, detail} for the autorun report
let drawingPath = "";

function log(text) {
  const item = document.createElement("li");
  item.textContent = `${new Date().toLocaleTimeString()}  ${text}`;
  $("log").append(item);
  item.scrollIntoView({ block: "nearest" });
}

function timing(step, seconds, detail = "") {
  const row = document.createElement("tr");
  for (const value of [step, seconds.toFixed(2), detail]) {
    const cell = document.createElement("td");
    cell.textContent = value;
    row.append(cell);
  }
  $("timings").append(row);
  results.push({ step, seconds: Number(seconds.toFixed(3)), detail });
}

function busy(flag) {
  for (const button of buttons) button.disabled = flag;
}

function describe(error) {
  if (error && typeof error === "object") return `${error.code}: ${error.message}`;
  return String(error);
}

async function request(method, params) {
  return invoke("backend_request", { method, params });
}

function waitJob(job) {
  if (finished.has(job)) return Promise.resolve(finished.get(job));
  return new Promise((resolve) => waiting.set(job, resolve));
}

async function runJob(method, params) {
  const started = await request(method, params);
  const event = await waitJob(started.job);
  if (event.status !== "finished") {
    throw event.error ?? { code: "JOB_ERROR", message: event.status };
  }
  return event;
}

async function timed(step, action, detail) {
  const start = performance.now();
  const value = await action();
  const seconds = (performance.now() - start) / 1000;
  timing(step, seconds, typeof detail === "function" ? detail(value) : (detail ?? ""));
  log(`${step}: ${seconds.toFixed(2)} s`);
  return value;
}

const steps = {
  open: () => timed("Open project", () => request("project.open", { path: $("project").value })),
  analyse: () =>
    timed(
      "Analysis (diagnostics, power flow, short circuit, rules check)",
      () => runJob("analysis.start", { rules_check: true }),
      (event) => `revision ${event.revision}`,
    ),
  report: () =>
    timed(
      "Export report (HTML + PDF)",
      () => runJob("export.report", { folder: $("output").value }),
      $("output").value,
    ),
  drawing: () =>
    timed(
      "Export drawing PDF",
      () => runJob("export.drawing_pdf", { path: drawingPath, with_results: true }),
      drawingPath,
    ),
};

async function guarded(action) {
  busy(true);
  try {
    await action();
    return true;
  } catch (error) {
    log(`Failed: ${describe(error)}`);
    results.push({ step: "error", detail: describe(error) });
    return false;
  } finally {
    busy(false);
    $("progress-label").textContent = "Idle";
    await refreshStatus();
  }
}

async function refreshStatus() {
  const status = await invoke("backend_status");
  const parts = [status.running ? `Backend running (pid ${status.pid}, ${status.launch.mode})` : "Backend stopped"];
  if (status.ready_ms != null) parts.push(`first response after ${(status.ready_ms / 1000).toFixed(2)} s`);
  if (status.last_exit) parts.push(`last exit: ${status.last_exit}`);
  $("status").textContent = parts.join(" · ");
  return status;
}

await listen("backend-event", ({ payload }) => {
  if (payload.event === "progress") {
    $("progress").value = payload.fraction ?? 0;
    $("progress-label").textContent = `${payload.kind ?? "job"}: ${payload.stage ?? ""}`;
  } else if (payload.event === "job_finished") {
    $("progress").value = payload.status === "finished" ? 1 : 0;
    const resolve = waiting.get(payload.job);
    if (resolve) {
      waiting.delete(payload.job);
      resolve(payload);
    } else {
      finished.set(payload.job, payload);
    }
  } else if (payload.event === "changed") {
    log(`changed: revision ${payload.revision}`);
  }
});

await listen("backend-exited", ({ payload }) => {
  log(`Backend exited (${payload.status}). ${payload.stderr.slice(-3).join(" | ")}`);
  for (const resolve of waiting.values())
    resolve({ status: "failed", error: { code: "BACKEND_ERROR", message: "Backend exited" } });
  waiting.clear();
  refreshStatus();
});

$("open").addEventListener("click", () => guarded(steps.open));
$("analyse").addEventListener("click", () => guarded(steps.analyse));
$("report").addEventListener("click", () => guarded(steps.report));
$("drawing").addEventListener("click", () => guarded(steps.drawing));
async function runAll() {
  for (const step of ["open", "analyse", "analyse", "report", "drawing"]) await steps[step]();
  log("Run all finished");
}

$("run-all").addEventListener("click", () => guarded(runAll));
$("restart").addEventListener("click", () =>
  guarded(async () => {
    await timed("Restart backend", () => invoke("backend_restart"));
    await timed("First response (session.list)", () => request("session.list"));
  }),
);

const paths = await invoke("poc_paths");
$("project").value = paths.sample ?? "";
$("output").value = paths.output;
drawingPath = paths.drawing;
const status = await refreshStatus();
timing("Window script running (since shell start)", status.shell_uptime_ms / 1000);
const ready = await guarded(() => timed("First response (session.list)", () => request("session.list")));
if (await invoke("poc_autorun")) {
  const ok = ready && (await guarded(runAll));
  const final = await refreshStatus();
  await invoke("poc_finish", { report: { ok, steps: results, status: final } });
}
