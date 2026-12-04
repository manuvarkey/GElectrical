# 0030. Retire the legacy GTK application (M15)

- Status: Accepted (owner, 2026-12-04)
- Date: 2026-12-04
- Supersedes: [ADR 0014](0014-legacy-gtk-location.md) (legacy GTK location)
- Related: [implementation plan M15](../migration/implementation-plan.md#m15--parity-sign-off-and-gtk-retirement),
  [regression baseline](../migration/regression-baseline.md),
  [ADR 0018](0018-headless-engine-split.md),
  [ADR 0027](0027-distribution.md),
  [ADR 0028](0028-report-graphs-plain-svg.md)

## Context

M9–M13 rebuilt every legacy feature on the Tauri application. By
2026-12-04 the feature inventory had no open application rows except
checks that need a packaged build (A02, A03, A06, A07), and M14 packaging
rows (G01–G08) that the owner deferred until the application stabilises.
The GTK code (`gelectrical/gtk/`, `gelectrical/misc.py`,
`gelectrical_launcher.py`) was still kept on `master` for three reasons:
the regression baseline captured through the GTK `MainWindow`, two tests
compared the engine with GTK views, and the legacy packages (PyInstaller,
NSIS, the old Flatpak manifest and the Snap) built it.

## Decision

Owner decisions of 2026-12-04:

1. **Retire GTK now.** The packaged-app checks (A02, A03, A06, A07) and
   the M14 rows stay open and move after M15; they test the Tauri
   application only, so they do not need the GTK code.
2. **Headless capture guards the engine.** The regression baseline is
   captured with the headless engine only (`tools/baseline/capture.py`,
   formerly `--headless`). Before the removal, the GTK capture and the
   headless capture were both compared with `tests/baseline/` on the same
   commit and both passed (validation log, M15 entry). The baseline JSON is
   unchanged. Drawings keep the tolerance the owner set in M2 for Cairo
   text (1 % of pixels; validation log M2 entry); every other tolerance is
   unchanged.
3. **The user manual is rewritten in a separate pass**, after this one.

Removed from `master` (kept on the `archive/gtk` branch, created at
`c888be5`, the last commit with the GTK application):

- `gelectrical/gtk/` (windows, views, Glade files, PangoCairo text
  backend), `gelectrical/misc.py`, `gelectrical_launcher.py`.
- GTK-only tests and tools: `tests/test_coordination_legacy.py`,
  `tests/test_symbols_extents.py` (Pango against Cairo extents),
  `tools/smoke_test.py`, `tools/baseline/legacy.py`, the
  `GELECTRICAL_TEXT_BACKEND=pango` diagnostic capture.
- Legacy packaging: `pyinstaller_spec.spec`, `installer.nsi`, `setup.py`,
  `MANIFEST.in`, `requirements.txt`, the root Flatpak manifest
  `com.kavilgroup.gelectrical.json` with `build_flatpak.sh` and `app/`,
  and `packaging/legacy/`.
- The pixi `legacy` feature and environment (Matplotlib), the GTK packages
  `gtk3`, `pygobject` and `adwaita-icon-theme`, and the activation scripts
  (gdk-pixbuf loader, GSettings schemas). Pango stays (WeasyPrint);
  `librsvg` moves to the test feature (`rsvg-convert` renders symbol SVGs
  in `tests/engine/test_symbol_scene.py`).

## Consequences

- `master` has one application. Any engine change is checked by the
  headless baseline (`pixi run -e test test`), which needs no display.
- Engine modules may no longer reach a GTK fallback: the Cairo text backend
  is the only text backend.
- Old `.gepro` files stay loadable; element and field codes are unchanged.
- Restoring the GTK application means checking out `archive/gtk` with its
  own environment (`pixi.toml` and `pixi.lock` on that branch).
