# 0026. Bundled fonts and font chooser, link dialog drawing, selection list images

- Status: Accepted (owner decisions of 2026-11-30)
- Date: 2026-11-30
- Related: [feature inventory](../migration/feature-inventory.md) (A11, B15,
  C01, E10, G05), [packaging](../architecture/packaging.md),
  [ADR 0022](0022-schematic-editing.md), [ADR 0023](0023-properties-settings-protection.md),
  [ADR 0013](0013-licensing.md)

## Context

The owner reviewed the feature rows marked *Changed* after M13. Rows A09,
A13, B08, B10, B12, B18, C02 and C04 were approved as implemented, and E10
was approved because *Clear results* is needed to clear the node markers from
the drawing. Four rows needed work:

- A11: fonts were typed text. Decision: choose the font from the system font
  list with a size, together with embedded fonts; embed Iosevka (report
  default) and osifont (drawing default).
- B15: the link dialog only listed the cross references. Decision: show the
  drawing as well, so users can identify the targets.
- C01: selection list images were not shown. Decision: implement them.

## Decision

1. **Bundled fonts in `gelectrical/fonts/`.** osifont (`osifont.ttf` of the
   upstream repository at `2e9aa86`, GPL-3.0 with the font exception,
   unmodified) and Iosevka 32.5.0 Regular and Bold (SIL OFL 1.1, no Reserved
   Font Name), subset with fontTools to Latin, Greek and technical symbols
   (about 300 KB each instead of about 9 MB). Provenance and licences are in
   `gelectrical/fonts/README.md`.
2. **Registration instead of installation.** `gelectrical/core/fonts.py`
   registers the files for the process: `FcConfigAppFontAddDir` on the
   fontconfig library Cairo uses, `AddFontResourceExW` (private) on Windows,
   and Matplotlib's `fontManager.addfont`. The backend runtime registers them
   before any text is measured; the legacy launcher does too. *Amended
   2026-12-01 (backend start time, [packaging §6](../architecture/packaging.md#6-startup-performance-targets-to-confirm-in-m5)):*
   the backend registers fontconfig and GDI at start-up and Matplotlib on
   first use (`GraphImage`, the font lists, the background warm-up), so that
   start-up does not import Matplotlib; the settings font check looks up
   Matplotlib's list only when a configured family is neither generic nor
   bundled. Registration
   must happen before a family is first used (Cairo caches the resolved
   face). WeasyPrint creates its own fontconfig set-up, so the report
   stylesheet starts with `@font-face` rules pointing at the bundled files,
   which the restricted report URL fetcher allows. The frontend declares the
   same files with `@font-face` (bundled by Vite), so the drawing in the
   window uses osifont even where it is not installed.
3. **Defaults.** Drawing font osifont (unchanged), report and report graph
   fonts Iosevka (were `monospace`). Stored user settings are kept; only new
   settings get the new defaults.
4. **Font chooser.** `settings.get` adds `font_families` (Matplotlib's list
   of installed families, the bundled ones included) and `bundled_fonts`.
   EngineeringUI's inspector renders `font` fields as a filterable family
   list (any typed family accepted) and a size when the host passes
   `font-families`; the value stays the legacy text `"<family> <size>"`.
5. **Link dialog with the drawing (B15).** The dialog lists the targets by
   sheet next to a read-only drawing of the sheet in view (`SheetPreview.vue`,
   the scene from `drawing.scene`). Targets are marked on the drawing and
   toggle with a click, Enter or Space; the element being linked is marked in
   the warning colour on its sheet. Python still sets the references.
6. **Selection list images (C01).** `catalog.images` returns the SVG text of
   the images named in `selection_images` (files of `gelectrical/icons/`
   only). The app loads them as data URLs on first use; the inspector shows
   them in the list and next to the chosen value when the host passes
   `images`.

## Alternatives considered

- *Install the fonts per user*: needs write access outside the application
  and leaves fonts behind after uninstalling.
- *Full Iosevka files*: about 18 MB for glyphs a report never uses.
- *A font list from fontconfig through ctypes*: Matplotlib's list is already
  loaded for the font check and works the same on every platform.

## Consequences

- The packaged backend, the legacy PyInstaller spec and `MANIFEST.in`
  include `gelectrical/fonts/`.
- Drawing text metrics on machines without osifont installed now come from
  the real osifont instead of a fallback face (G05, approved 2026-11-26).
  The regression baselines were captured on a machine with osifont
  installed, so they are unchanged.
- Report PDFs embed Iosevka subsets.

## Verification

`tests/engine/test_fonts.py` (files, licences, defaults, `@font-face` rules,
registration in an isolated fontconfig set-up resolves both families for
Cairo and Matplotlib), `tests/services/test_fonts_images.py` (font list,
images for every field that names one, report PDF embeds Iosevka),
EngineeringUI inspector tests and stories, `modern/e2e/properties.spec.ts`
(font chooser, images) and `modern/e2e/editing.spec.ts` (link target picked
on the drawing).
