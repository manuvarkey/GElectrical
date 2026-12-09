# 0020. Sidecar launch, lifecycle and the M5 proof-of-concept shell

- Status: Accepted (owner, 2026-12-08; implemented in M5; Linux verified and
  measured 2026-11-29, Windows pending)
- Date: 2026-11-28
- Related: [packaging](../architecture/packaging.md),
  [backend protocol](../architecture/backend-protocol.md),
  [ADR 0003](0003-backend-transport.md), [ADR 0010](0010-python-environment-and-sidecar.md),
  [ADR 0016](0016-weasyprint-windows-executable.md)

## Context

Milestone M5 has to show that the Python backend ships inside a Tauri
application: frozen with PyInstaller onedir (ADR 0010), started and stopped
by Rust, never left running after the shell exits or crashes, and able to
produce the report on Windows through the WeasyPrint executable (ADR 0016).
Packaging section 5 left open whether the backend starts lazily or at
start-up, and how the child is tied to the parent on each OS.

## Decision

1. **Launch order** (`modern/src-tauri/src/sidecar.rs`): the executable named
   by `GELECTRICAL_BACKEND`; else the bundled sidecar
   `<resources>/backend/gelectrical-backend[.exe]`; else, in debug builds
   only, `pixi run --manifest-path <checkout>/pixi.toml python -m
   modern.backend` in the source checkout. A release build without the
   sidecar reports an error instead of guessing.
2. **Start at start-up.** The shell starts the backend in `setup()`, so its
   imports run while the window loads; requests after a crash restart it
   lazily. (Lazy-only start remains possible; the measurements decide.)
3. **No orphan backend.** Linux: `PR_SET_PDEATHSIG` (SIGTERM) set in the
   child before `exec`; because the kernel ties it to the spawning *thread*,
   every backend is spawned from one long-lived `backend-spawner` thread.
   Windows: the child joins a job object with `KILL_ON_JOB_CLOSE`, which
   also covers the WeasyPrint executable it starts. Everywhere: the backend
   exits at end of input, and the shell sends `shutdown`, closes stdin and
   kills the process after 3 s when the application exits.
4. **Transport in Rust stays generic.** The shell assigns request ids, routes
   responses back by id and forwards events to the window (`backend-event`,
   `backend-exited`). It never inspects engineering data. Window commands:
   `backend_request`, `backend_status`, `backend_restart`.
5. **Environment for the frozen sidecar**: `PYTHONPATH`/`PYTHONHOME` removed,
   `NUMBA_CACHE_DIR` in the application cache folder, `MPLCONFIGDIR` in the
   user cache folder (set by `modern/sidecar/entry.py`, replacing
   PyInstaller's per-start temporary folder), log file in the
   application log folder, `GELECTRICAL_WEASYPRINT` pointing to
   `<resources>/weasyprint/weasyprint.exe` when present (Windows).
6. **Report PDF adapter** `gelectrical/reports/pdf.py` (ADR 0016): the Python
   package with the D10 URL fetcher by default (unchanged behaviour), the
   executable when `GELECTRICAL_WEASYPRINT` is set
   (`weasyprint --encoding utf-8 --base-url <folder> --stylesheet report.css
   report.html report.pdf`, 300 s timeout, stderr logged).
7. **Proof-of-concept window**: a static page (`modern/src-tauri/poc/`;
   `modern/public/sidecar-poc/` since M9, ADR 0021,
   `withGlobalTauri`, no npm runtime dependency) with open, analyse and
   export buttons, progress and timings. `GELECTRICAL_POC_AUTORUN=1` runs
   every step, prints a JSON report and exits, for unattended
   packaged-app checks. M9 replaces the page with the Vue application.
8. **Bundle configuration split**: `tauri.conf.json` has no resources, so
   `tauri dev` works without a built sidecar; `tauri.bundle.conf.json`
   (Linux/macOS) and `tauri.bundle.windows.conf.json` (adds `weasyprint/`)
   are merged at bundle time (`npm run tauri:build[:windows]`). Bundle
   targets are `.deb` and NSIS; AppImage is left to M14 (`linuxdeploy`
   failed on the onedir resources in the first CI run). The main
   binary is `gelectrical` on every platform (`mainBinaryName`).

## Alternatives considered

- *Tauri `externalBin` / shell plugin sidecar* (GEstimator): built for single
  executables; the onedir folder is a resource directory instead (ADR 0010).
- *Lazy start on first request* (GEstimator): smaller idle cost but the first
  open waits for imports; kept as an option behind decision 2.
- *Process-group kill only*: does not cover a crashed shell on Linux.
- *Building the PoC inside the Vue shell*: would pull transport code into
  `modern/src` before M9 designs it.

## Consequences

- WeasyPrint on Windows is a separate process; its failures surface as
  `PdfRenderError` in the export job. The D10 URL restriction applies only to
  the Python back end; the executable relies on autoescaped HTML in a folder
  that contains only the report files (as ADR 0016 anticipated).
- The bundle needs the sidecar built first (`pixi run -e bundle
  bundle-backend`), so release CI builds the sidecar on each target OS.
- Development builds need `pixi` on `PATH`.

## Verification

- `tools/sidecar_smoke.py` against the frozen sidecar: open, analysis (twice),
  report and drawing export, shutdown, three starts, killed-parent check.
- Packaged app: install the `.deb` / NSIS installer, run with
  `GELECTRICAL_POC_AUTORUN=1`, no backend left afterwards
  (`.github/workflows/sidecar.yml`).
- Measurements recorded in the [validation log](../migration/validation.md)
  and ADR 0010.
