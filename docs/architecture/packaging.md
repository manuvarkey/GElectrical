# Packaging and distribution

Status: **proposed architecture; decisions accepted 2026-11-26** (PyInstaller
onedir, Python 3.14, WeasyPrint executable on Windows); M5 records measurements.
Navigation: [index](../README.md) · [backend](backend.md) ·
[ADR 0010](../decisions/0010-python-environment-and-sidecar.md) ·
[ADR 0015](../decisions/0015-python-and-pandapower-versions.md) ·
[ADR 0016](../decisions/0016-weasyprint-windows-executable.md).

## 1. Current distribution

| Channel | Mechanism | Files |
| --- | --- | --- |
| Windows | PyInstaller bundle + NSIS installer | `pyinstaller_spec.spec`, `installer.nsi` |
| Flatpak | GNOME 46 runtime; builds GEOS and Python deps | `com.kavilgroup.gelectrical.json`, `build_flatpak.sh` |
| Snap | core22 | `snapcraft.yaml`, `snap/` |
| Python package | `setup.py`, `MANIFEST.in` | legacy |
| Development | pixi (conda-forge; pandapower and WeasyPrint from PyPI), Python 3.14 | `pixi.toml`, `pixi.lock` |

`requirements.txt` and `setup.py` pin pandapower 3.5.6 and WeasyPrint 70.0 like
`pixi.lock` (M1b, defect D11). The Flatpak manifest still builds pandapower
2.14.9 and WeasyPrint 62.3 on GNOME 46 (Python 3.11), and Snap (core22,
Python 3.10) cannot install the new pins; both need updating before their next
release.

## 2. Target shape

```mermaid
flowchart LR
    Inst[Installer / package] --> Shell[Tauri executable<br/>Rust + WebView]
    Inst --> Side[Python backend sidecar<br/>engine + services + MCP]
    Inst --> Data[Databases, templates, symbols, skills, fonts]
    Inst --> WP[Windows only: WeasyPrint onedir executable]
    Side -- report HTML to PDF --> WP
    Shell -- spawn, stdin/stdout JSON Lines --> Side
```

- Tauri 2 produces NSIS (Windows), `.deb` and AppImage (Linux) and `.dmg`/`.app`
  (macOS). The WebView is the operating system's (WebView2 on Windows,
  WebKitGTK on Linux, WKWebView on macOS).
- The Python backend ships as a self-contained sidecar. Users never install
  Python.
- Data files (databases, report templates, symbols, skills, schematic font) ship
  inside the sidecar or as Tauri resources; the manifest lists every new data
  directory (successor of the current `pyinstaller_spec.spec`/`MANIFEST.in` rule).

## 3. Sidecar options

| Option | Description | Pros | Cons |
| --- | --- | --- | --- |
| A. PyInstaller `--onefile` (GEstimator) | Single executable registered as Tauri `externalBin` | Simple Tauri integration; proven in GEstimator | Extracts the full scientific stack to a temp folder on **every start** (hundreds of MB) — slow cold start |
| B. PyInstaller `--onedir` | Folder shipped as Tauri resources; Rust spawns `<resources>/backend/gelectrical-backend` | No extraction; fast start; PyInstaller hooks exist for NumPy/SciPy/pandas/Numba/Shapely | Must collect WeasyPrint's Pango/HarfBuzz/fontconfig libraries and pandapower data files; per-platform hook maintenance |
| C. Packed conda environment | Relocatable environment from the pixi lock (pixi-pack or conda-pack, to evaluate) shipped as resources; Rust runs `python -m modern.backend` | Same binaries as development; native libraries included; no freezing surprises | Largest size; relocation and signing checks; must strip unused packages |

Decision (ADR 0010, accepted): **B**, PyInstaller onedir built from the pixi
environment on Python 3.14 (PyInstaller from conda-forge). **C** is the
fallback if B needs extensive hooks. A is measured only as a comparison point.
M5 records installer size, unpacked size, cold start, warm start and robustness
on clean machines.

## 4. Native and runtime dependencies

| Dependency | Concern | Plan |
| --- | --- | --- |
| Python 3.14 | Newest version supported by both Numba and pandapower (ADR 0015) | conda-forge interpreter from the pixi lock |
| NumPy, SciPy, pandas, NetworkX, Shapely (GEOS) | Size; DLL collection | Standard hooks; verify Shapely GEOS DLLs on Windows |
| Numba + llvmlite | JIT compile on first power flow; cache directory | Set `NUMBA_CACHE_DIR` to the user cache directory; warm up in background after start; measure first-analysis latency |
| pandapower | Latest release (3.5.x) is on PyPI only; data files, optional dependencies | Locked through pixi `[pypi-dependencies]`; include package data; verify `pp.diagnostic`, SC, time series in packaged build |
| WeasyPrint | cffi loads Pango, HarfBuzz, fontconfig, GLib at runtime | **Windows:** official `weasyprint-windows-onedir` executable as a Tauri resource, not bundled in the sidecar (ADR 0016). **Linux/macOS/Flatpak:** Python package with conda-forge or runtime libraries and a fontconfig configuration for bundled fonts. Same pinned version on all platforms |
| Pycairo / cairo | Drawing PDF | Bundle cairo, freetype, fontconfig |
| PangoCairo (`gi`) | Only if chosen for headless text metrics | Avoid if the M2 metrics decision allows; otherwise bundle `gi` typelibs |
| Matplotlib | Report graphs (Agg) | Exclude GUI backends and Tk |
| MCP SDK | `mcp`, `uvicorn`, `starlette`, `pydantic` (compiled core), `anyio`, `httpx` | Available on conda-forge; measure size |
| Fonts | Schematic font (osifont), report font (Iosevka) | Bundled in `gelectrical/fonts/` with their licences (osifont GPL-3.0 with font exception; Iosevka SIL OFL 1.1, subset) and registered per process (ADR 0026) |

Exclude GTK, PyGObject GUI typelibs, Tk and test packages from the sidecar.

## 5. Process lifecycle

- Rust starts the sidecar lazily on first request (GEstimator pattern) or at
  startup to warm imports; the choice is measured in M5.
- The sidecar exits when stdin closes (parent gone), on `shutdown`, or when the
  Rust side kills it. On Windows the child is assigned to a job object so it
  dies with the parent; on Linux `PR_SET_PDEATHSIG` (or a stdin watchdog) does
  the same.
- Transport failure marks the backend disconnected; the UI offers reconnect and
  recovery of autosaved work.
- Development mode runs `pixi run python -m modern.backend` instead of the
  frozen sidecar (GEstimator uses `.venv`; GElectrical uses the pixi
  environment).

## 6. Startup performance targets (to confirm in M5)

| Measure | Target |
| --- | --- |
| Window visible | < 1 s |
| Backend ready for open/save | < 3 s cold, < 1.5 s warm |
| First analysis on `sample.gepro` | < 10 s cold (including Numba JIT), < 3 s warm |
| Installer size | Recorded; compare with the current 128 MB Flatpak bundle |

Heavy imports (pandapower, Matplotlib, WeasyPrint) load lazily on first use.

## 7. Channels

| Channel | Plan | Notes |
| --- | --- | --- |
| Windows | Tauri NSIS, per-user or per-machine (`installMode: both`) | Code signing optional (certificate cost); WebView2 bootstrapper |
| Linux `.deb`/AppImage | Built on Ubuntu 22.04 for glibc compatibility (GEstimator) | `.gepro` MIME type and desktop file |
| Flatpak (Flathub) | Build Tauri and the backend from source offline on the GNOME runtime (GEstimator `packaging/flathub/` pattern); Python dependencies from source/wheels | WebKitGTK from the runtime; dialog portal feature |
| Snap | Repackage the release `.deb` (GEstimator) | core22 or later |
| macOS | Unsigned CI builds first (conda-forge osx-64/osx-arm64, Tauri `.dmg`) | Decided 2026-11-26. Signing and notarization (paid Apple developer account) decided later; unsigned builds show Gatekeeper prompts. WeasyPrint uses the Python package |

Keep pixi as the reproducible development and build environment
([ADR 0010](../decisions/0010-python-environment-and-sidecar.md)). Node.js and Rust
come from their standard toolchains; npm `package-lock.json` and Cargo
`Cargo.lock` are committed.

## 8. CI/CD (GitHub Actions)

- **Quality** (pull requests): pixi install, pytest (engine, services, MCP,
  regression), legacy smoke test under `xvfb-run` while GTK exists, npm ci,
  type-check, Vitest, Storybook test run, Playwright against the real backend.
- **Release** (tags/manual): per-OS matrix builds the sidecar on the target OS
  (no cross-compilation), then Tauri bundles; uploads artefacts; Snap and
  Flatpak jobs follow GEstimator's release workflow.
- Packaged-app checks run on clean VMs/runners: start, open sample, run
  analysis, export report and drawing, close without orphan processes.

## 9. Proof of concept scope (M5)

*Implemented 2026-11-28; Linux verified and measured 2026-11-29, Windows
pending: see section 10.*

1. Minimal backend entry (`python -m modern.backend`) that opens a sample
   project headlessly, runs the full analysis and exports report and drawing.
2. Freeze with option B (and C if needed) on Linux and Windows from the pixi
   environment; on Windows, generate the report through the WeasyPrint onedir
   executable and compare it with the Linux report.
3. Minimal Tauri shell that spawns the sidecar, sends requests, shows progress
   and kills the child on exit.
4. Measure section 6 targets, sizes and orphan-process behaviour; record in the
   validation log and ADR 0010.

## 10. M5 implementation (current)

Decisions: [ADR 0020](../decisions/0020-sidecar-shell-and-lifecycle.md).

| Piece | File | Notes |
| --- | --- | --- |
| Sidecar entry | `modern/sidecar/entry.py` | Sets `MPLBACKEND=Agg`, `MPLCONFIGDIR` (persistent font cache; PyInstaller's hook would use a new temporary folder each start) and `NUMBA_CACHE_DIR` (user cache), then runs `modern.backend`; `--check-imports` prints dependency versions as JSON |
| PyInstaller spec | `modern/sidecar/gelectrical-backend.spec` | Onedir `gelectrical-backend`; engine data (`database/`, `templates/`, `icons/`), pandapower data and submodules; Matplotlib back ends `Agg`, `svg` (report graphs), `pdf`; excludes GTK, Tk, Qt, tests; pandapower collected as source as well (`pyz+py`; pandapower itself compiles with `cache=False`, so this is not needed for Numba on Linux); WeasyPrint excluded on Windows |
| Build driver | `modern/bundle_backend.py` (`pixi run -e bundle bundle-backend`) | Builds into `build/sidecar/`, installs `modern/src-tauri/resources/backend/` (shared-library links kept: 527 MB on Linux; the Tauri bundler copies them as files, 1010 MB installed), runs `--check-imports`, writes `resources/sidecar-manifest.json` (sizes, largest folders, versions). Windows: `--weasyprint-dir` copies the official onedir release to `resources/weasyprint/` and checks its version against the Python package |
| Report PDF adapter | `gelectrical/reports/pdf.py` | Python package (default, D10 fetcher) or executable (`GELECTRICAL_WEASYPRINT`) |
| Tauri shell | `modern/src-tauri/` | `sidecar.rs` (launch, JSON Lines routing, events), `lifecycle.rs` (spawner thread + `PR_SET_PDEATHSIG`, Windows job object), `lib.rs` (commands, start at start-up, stop on exit; since M9 the dialog, opener and single-instance plugins and the `.gepro` open queue, ADR 0021). The window is the Vue app (`frontendDist: ../dist`, dev URL `http://127.0.0.1:1420`) |
| PoC window | `modern/public/sidecar-poc/` (M5: `modern/src-tauri/poc/`) | Static page: open, analyse, export report and drawing, restart, progress and timings; `GELECTRICAL_POC_AUTORUN=1` redirects the app window to it for unattended runs (M9, ADR 0021) |
| Bundle configuration | `tauri.bundle.conf.json`, `tauri.bundle.windows.conf.json` | Resources `backend/`, (`weasyprint/`), `sidecar-manifest.json`, `samples/sample.gepro`; `npm run tauri:build` / `tauri:build:windows` |
| Smoke and timings | `tools/sidecar_smoke.py` (standard library only) | Ready, open, first and second analysis, report, drawing, shutdown per start; killed-parent check |
| CI | `.github/workflows/sidecar.yml` | Ubuntu 22.04 and Windows: build sidecar, smoke (3 starts, fresh Numba cache), bundle, install `.deb`/NSIS, autorun, orphan check, sizes; artefacts `sidecar-measurements-*` |

Resource layout inside the installed application:

```
<resources>/backend/gelectrical-backend[.exe]   + _internal/
<resources>/weasyprint/weasyprint.exe            (Windows only)
<resources>/samples/sample.gepro                 (PoC)
<resources>/sidecar-manifest.json
```

Linux measurements (2026-11-29): window 0.7–0.9 s, backend ready 1.4 s
warm and 5.9 s on the first start (font cache), first analysis 3.0–3.5 s,
`.deb` 371 MiB; full table in ADR 0010.

AppImage is not built in M5: in the first CI run (Ubuntu 22.04) Tauri's
`linuxdeploy` step failed on the AppImage with the onedir resources (not
investigated); the `.deb` from the same run was built. AppImage moves to
M14 together with the installed-size work.

Not yet covered: macOS, code signing, Flatpak and Snap (M14). The bundled
fonts (ADR 0026) and the MCP SDK (M13) are in the sidecar spec; their
behaviour in installed packages on Windows is not yet checked.
