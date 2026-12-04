# 0027. Distribution of the Tauri application

- Status: Proposed (M14, 2026-12-01; owner approval pending for the version
  number and the Flatpak backend source and permissions; dropping the splash
  screen approved 2026-12-04)
- Date: 2026-12-01
- Related: [packaging](../architecture/packaging.md),
  [ADR 0010](0010-python-environment-and-sidecar.md),
  [ADR 0016](0016-weasyprint-windows-executable.md),
  [ADR 0020](0020-sidecar-shell-and-lifecycle.md),
  [feature inventory](../migration/feature-inventory.md) (A03, A20, G01–G05)

## Context

M14 ships the Tauri application through the existing channels: Windows
installer, Linux `.deb` and AppImage, Flatpak (Flathub) and Snap, with macOS
as an option. M5 proved the PyInstaller onedir sidecar and built `.deb` and
NSIS in CI; AppImage, file association, Flatpak, Snap and a release workflow
were left to M14. GEstimator went through the same migration and its
packaging (`packaging/`, `release.yml`) is the reference.

The packaged application also could not open the user library folder or the
MCP skills folder: the opener plugin's path scope only allowed the print
folder.

## Decision

1. **Version 2.0.0.** The Tauri application is GElectrical 2.0.0 (legacy GTK
   releases ended at 1.1.2). `tauri.conf.json` and `snapcraft.yaml` carry the
   version; the release workflow checks them against the tag.
2. **One release workflow** (`.github/workflows/release.yml`), on `v*` tags
   or on demand: per OS the pixi `bundle` environment builds the sidecar,
   the sidecar smoke test runs, then Tauri bundles it (Ubuntu 22.04: `.deb`
   and AppImage; Windows: NSIS with the WeasyPrint executable; macOS 14:
   unsigned `.app`/`.dmg`, allowed to fail until checked). The Linux job
   installs the `.deb`, checks the MIME and desktop files and runs the
   unattended autorun with an orphan-process check. Snap and Flatpak jobs
   follow; tagged runs create a **draft** GitHub release. The `sidecar`
   workflow stays the pull-request check.
3. **File association and desktop integration.** `bundle.fileAssociations`
   registers `.gepro` as `application/x-gelectrical-project` (subclass of
   `application/zip`) in every bundle. `packaging/linux/` holds the desktop
   file and the `.deb` desktop template (`%F`), the shared-mime-info XML, the
   AppStream metainfo and the scalable icon. macOS file-open events
   (`RunEvent::Opened`) join the existing open queue.
4. **Snap repackages the `.deb`** (`snapcraft.yaml` at the root, core22,
   gnome extension, no staged WebKit), like GEstimator. The legacy GTK snap
   moves to `packaging/legacy/` until M15. Plugs: home, removable media,
   network and network-bind (local MCP listener).
5. **Flatpak builds the shell from source and installs the sidecar archive.**
   `packaging/flathub/com.kavilgroup.gelectrical.json` (GNOME 51) builds the
   Vue app and the Tauri binary offline from `node-sources.json` and
   `cargo-sources.json` (`generate-sources.py`), with the dialog plugin on
   the XDG portal (`flatpak-portal` feature), and installs the release's
   `gelectrical-backend-<version>-linux-x86_64.tar.gz` into
   `/app/lib/GElectrical/backend` (the Tauri resource directory), x86_64
   only. Building the scientific Python stack (NumPy, SciPy, Numba,
   pandapower, Shapely, WeasyPrint) from source on the runtime would be a
   second, untested Python environment; the archive is the same sidecar as
   the other Linux packages. Permissions: Wayland/X11, DRI, IPC and network
   (MCP listener); files through the portals, no `--filesystem` (the legacy
   manifest used `--filesystem=host`). Flathub may ask for the backend to be
   built from source; that is the fallback (GEstimator's runtime-Python
   approach).
6. **Opening folders and outputs.** The opener plugin's path permission is
   removed. A shell command, `open_local`, opens an existing folder or an
   existing file with an output extension (PDF, HTML, JSON, CSV, XLSX, ODS,
   SVG, PNG, TXT, log, Markdown) with the system; it never opens programs or
   scripts. This covers the user library, the skills folder, the print
   folder and exported reports wherever they were saved.
7. **No splash screen (A20 dropped, approved 2026-12-04).** The window shows in under
   1 s and the backend starts while it loads (ADR 0020), so a splash screen
   adds nothing.
8. **Signing.** Windows and macOS builds stay unsigned (certificate and
   Apple developer account costs); SmartScreen and Gatekeeper prompts are
   expected and documented in the user manual.

## Consequences

- Release steps: bump the version in `tauri.conf.json`, `snapcraft.yaml`,
  `modern/src-tauri/Cargo.toml` and the metainfo `<releases>`, tag, then
  review the draft release. For Flathub, update the archive URL and sha256
  and the git tag in the manifest and regenerate the source lists when the
  lock files change.
- Clean-machine checks per channel (start, open a sample by double-click,
  analysis, report, drawing, close without orphan processes) are recorded in
  the validation log before a release.
- The installer size and start-time targets of
  [packaging §6](../architecture/packaging.md#6-startup-performance-targets-to-confirm-in-m5)
  still need the owner's agreement.
