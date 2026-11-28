# 0010. pixi environment and PyInstaller onedir sidecar

- Status: Accepted (owner 2026-11-26); measurements recorded in M5
- Date: 2026-11-26
- Related: [packaging](../architecture/packaging.md)

## Context

The dev environment is pixi on conda-forge, which provides prebuilt GTK,
pandapower, WeasyPrint natives and the scientific stack on all platforms.
GEstimator uses a pip virtual environment and a PyInstaller `--onefile`
sidecar, which suits its small dependency set.

## Decision

- Keep pixi as the reproducible development and build environment. Add
  features/environments for tests and builds; the GTK dependencies move to a
  `legacy` feature after M2.
- Build the sidecar from the pixi environment with PyInstaller in `--onedir`
  mode, shipped as Tauri resources. Use a packed conda environment as the
  fallback if onedir needs extensive hooks. Do not use `--onefile` (per-start
  extraction of the scientific stack).

## Alternatives considered

- *pip venv + PyInstaller onefile (GEstimator)*: MinGW/Windows build issues for
  some dependencies (documented in AGENTS.md) and slow starts.
- *Embedded python-build-standalone + pip wheels*: viable, but WeasyPrint's
  native libraries are harder to supply than from conda-forge.

## Consequences

Python version and pandapower source are set by
[ADR 0015](0015-python-and-pandapower-versions.md); WeasyPrint on Windows by
[ADR 0016](0016-weasyprint-windows-executable.md).

Release CI installs pixi on each OS runner. Tauri `externalBin` is replaced by
a resource directory and a launcher path in Rust.

## Implementation (M5, 2026-11-28)

pixi `bundle` environment (PyInstaller from conda-forge, default solve
group); spec `modern/sidecar/gelectrical-backend.spec`; driver
`modern/bundle_backend.py`; resources and launch in
[ADR 0020](0020-sidecar-shell-and-lifecycle.md). Measurements below are
filled from local runs (Linux, 2026-11-29, development machine with glibc
2.43) and the `sidecar` workflow artefacts (Ubuntu 22.04, Windows).

| Measure | Linux | Windows |
| --- | --- | --- |
| Sidecar folder size | 527 MB, 2013 files (1010 MB with links dereferenced, as Tauri installs it) | 920 MB, 2423 files (CI runner) |
| Installer size (`.deb` / AppImage / NSIS) | `.deb` 371 MiB, installed 1.03 GB; AppImage not built (M14) | NSIS 218 MiB |
| Backend ready (cold / warm) | 5.9 s (first start, font cache built) / 1.4 s; Ubuntu 22.04 runner 2.1 / 2.0 s | 2.2 / 1.9–2.0 s (CI runner) |
| First analysis, `sample.gepro` (per process / second run) | 3.0–3.5 s / 1.5–1.7 s (Numba JIT every start; pandapower `cache=False`) | 4.5–5.1 s / 2.2–2.3 s (CI runner) |
| Report export (Python package / executable) | 3.2–3.7 s / n.a. | n.a. / 3.9 s |
| Orphan process after killed parent | none (immediate with `PR_SET_PDEATHSIG`; 0.5 s by end of input) | none by end of input (0.52 s); job object: pending |

Onedir was enough on Linux: the standard hooks plus the spec's hidden
imports, data and Matplotlib back ends; no fallback to a packed environment
needed. Two frozen-only issues were found and fixed: the Matplotlib `svg`
back end must be kept, and `MPLCONFIGDIR` must point to a persistent folder
(PyInstaller's run-time hook uses a new temporary folder per start, which
cost 4.7 s on every start). Details in the
[validation log](../migration/validation.md) M5 entry.

## Verification

M5 measurement table: installer and unpacked size, cold/warm start, first
analysis, packaged report export, orphan-process behaviour on Windows and Linux.
