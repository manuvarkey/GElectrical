# Feature inventory and parity checklist

Status: **current implementation inventory** plus migration tracking.
Navigation: [migration index](README.md) · [audit](existing-application-audit.md)
· [implementation plan](implementation-plan.md) · [documentation index](../README.md).

Every user-visible feature of the GTK application is listed here. The modern
application reaches parity only when every row is either **Done** (verified in
the modern app, with evidence linked from the validation log) or **Dropped**
(explicitly approved by the repository owner, with a reason). Nothing is removed
silently.

M15 (2026-12-04, [ADR 0030](../decisions/0030-gtk-retirement.md)): the GTK
application was retired by owner decision with the rows still In progress
below (packaged-app checks A02, A03, A06, A07 and the M14 rows G01–G08)
moved after M15. "Current behaviour / location" names the legacy code, now
on the `archive/gtk` branch.

Columns: **ID** (stable, cite in commits/tests), **Feature**, **Current
behaviour/location**, **Target milestone** ([plan](implementation-plan.md)),
**Status** (`Not started`, `In progress`, `Done`, `Dropped`, `Changed`).
Update status only with evidence.

## A. Application and project management

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| A01 | New project | App action `new`; opens a new window with default settings | M9 | Done (M9: rail *+* and `Ctrl+N` create a document session; Vitest and workflows) |
| A02 | Open project | Popover with recent projects, *Other Projects...* file chooser; confirms discard of unsaved changes | M9 | Done (M9: *Open* shows recent projects and *Other projects…*; browser workflow verified; native file dialog checked by the owner in the installed Windows build, 2026-12-04) |
| A03 | Open from command line / file manager / drag-and-drop | `do_open`, `do_command_line`, `drag_data_received` on window | M9 | In progress (M9: command-line `.gepro` files and the second-instance hand-over verified in the packaged Linux build and, through "Open with", in the packaged Windows build; drag-and-drop implemented, not yet checked; file association added in M14 (`.gepro` in every bundle, macOS Finder events); double-click opening checked by the owner in the installed Windows build, 2026-12-04; drag-and-drop and the clean-machine check pending) |
| A04 | Recent projects list | Stored in program settings; shown in open popover | M9 | Done (M9: `recent.json` in the user data directory, `recent.list`/`recent.remove`; service tests and workflows) |
| A05 | Save (`Ctrl+S`) | Writes `.gepro` ZIP in place; first save prompts for path | M9 | Done (M9: `Ctrl+S` saves in place, atomic with `.bak`; first save goes to *Save as*; workflows) |
| A06 | Save As | File chooser with overwrite confirmation, `.gepro` extension enforced | M9 | Done (M9: *Save as* adds `.gepro`; browser workflows verified; native save dialog with its overwrite confirmation checked by the owner in the installed Windows build, 2026-12-04) |
| A07 | Unsaved-change guard on open/new/exit | Yes/No dialog when `stack.haschanged()` | M9 | Done (M9: Save/Discard/Cancel guard on closing a document, verified in workflows; window close guard checked by the owner in the installed Windows build, 2026-12-04) |
| A08 | Window title shows project file | `set_title` | M9 | Done (M9: file name and `*` when unsaved; workflows) |
| A09 | Multiple windows | One `MainWindow` per *New* action | M9 | Changed (approved 2026-11-30; document rail, one backend session per project; implemented in M9, ADR 0021) |
| A10 | Project settings dialog | Pages Information, Simulation, Reports, Rules Check (`FieldViewDialog`), undoable | M11 | Done (M11: *Home › Project settings*, four pages from `project.settings`, all changes applied in one `project.set_settings` entry `Update project settings`; rejected values keep the dialog open; `modern/e2e/properties.spec.ts`, `tests/services/test_properties.py`) |
| A11 | Program settings dialog | Defaults (title block fields), Interface (dark theme, advanced mode, show graphs, drawing/graph/report fonts), Paths (user library) | M11 | Changed (approved 2026-11-30 with the owner's font decision; M11: legacy pages from `settings.get`/`settings.set`; *Enable dark theme* is a system/light/dark choice applied at once, *Dark* stores `dark_mode`; owner-review branch: font fields choose a family from the installed fonts and the bundled osifont and Iosevka, with the size apart; osifont is the drawing default and Iosevka the report default, both bundled (`gelectrical/fonts/`); the graph font does not affect ECharts; ADR 0023, ADR 0026; `modern/e2e/properties.spec.ts`); M14 branch: new *Interface Font* setting (`interface_font`, empty by default: the system font), offered as *System font* first in the same font list, size in points; applied to the window through the EngineeringUI theme; approved 2026-12-04 with the system font as default: while empty the window follows the desktop font and size, as GEstimator does (GTK font from the shell on Linux, Windows message font from `settings.get` `desktop_font`, CSS `menu` font in other shell WebViews; `modern/src/desktopFont.ts`)) |
| A12 | Bad font settings warning | `check_for_bad_font_settings` warns about unavailable fonts | M11 | Done (M11: unavailable fonts found with Matplotlib's font list fall back to `monospace` with a start-up warning and a note in the settings dialog; stored values kept; `tests/services/test_properties.py`) |
| A13 | Dark theme | Program setting; adjusts drawing colours; restart required | M6 | Changed (approved 2026-11-30; M11: theme choice in the settings dialog, applied without restart; `dark_mode` selects the dark theme at start-up; `modern/e2e/properties.spec.ts`) |
| A14 | Advanced mode | Hides `ADVANCED_ELEMENTS` from palette unless enabled | M10 | Done (M10: the palette shows advanced elements with the program setting *Interface → advanced mode*, which its check box changes; `modern/e2e/editing.spec.ts`) |
| A15 | Help | Opens online documentation | M9 | Done (M9: *Help → Documentation* and `F1` open the online documentation; workflows) |
| A16 | Keyboard shortcuts window | `shortcuts-overlay.ui` | M10 | Done (M10: *Help → Shortcuts* and `Ctrl+?`; legacy entries plus the new keys; `modern/e2e/editing.spec.ts`) |
| A17 | About dialog | `aboutdialog.glade` | M9 | Done (M9: *Help → About*; workflows) |
| A18 | Status/info bar messages | Info/warning/error infobar with timeout | M6 | Changed (approved 2026-12-04: EngineeringUI notification stack instead of one infobar; info, success and warning notices hide after 10 s like the legacy `MESSAGE_TIMEOUT`, errors stay until dismissed. Legacy messages carried over: project opened, saved, exports, undo/redo step, results cleared, renumbered, references linked, job results. Not carried over: "Nothing to undo/redo" (the commands are disabled then), the zoom-limit warnings (zoom is continuous and clamped, the scale shows in the status bar) and the rules-check prerequisite warnings (the job reports its own error). `modern/src/App.spec.ts`, `modern/e2e/analysis.spec.ts`, `modern/e2e/workflows.spec.ts`) |
| A19 | Progress display for long operations | `ProgressRevealer` with messages and fraction | M9 | Done (M9: job stage and percentage in the status bar with a busy indicator; cancel between stages) |
| A20 | Splash screen | `SplashScreen` at startup | M14 | Dropped (approved 2026-12-04, ADR 0027: the window shows in under 1 s and the backend starts while it loads) |
| A21 | Show/hide left and right panes | Header bar toggles | M6 | Done (*View → Panels*: *Elements* (elements and sheets panel), *Inspector* and *Messages* toggle buttons with their pressed state; `modern/src/App.spec.ts`) |
| A22 | Logging to user log directory | `gelectrical_launcher.py` | M4 | Done (M4: backend logs to stderr and a rotating `gelectrical-backend.log`, 2 MB × 4; M9: the shell passes `--log-file` in the Tauri app log directory, `~/.local/share/com.kavilgroup.gelectrical/logs/` on Linux; checked 2026-12-04 in the desktop log of a project opened from the app) |

## B. Schematic capture

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| B01 | Component palette | Grouped list of registered elements with icons, tooltips and search filter | M10 | Done (M10: element palette from `catalog.element_types` with the legacy icons (`catalog.icons`), groups, tooltips and search; `modern/e2e/editing.spec.ts`) |
| B02 | Insert element | Floating model follows pointer; grid snap; click to place | M10 | Done (M10: floating model from `drawing.floating_scene` follows the snapped pointer; click inserts, Shift+click places another; `modern/e2e/editing.spec.ts`) |
| B03 | Insert-time properties | Left pane switches to insert view with fields marked `status_floating` | M10 | Done (M10: the `floating` fields of the element being placed are edited in the inspector instead of the left pane; the preview and the insert use them; `modern/e2e/editing.spec.ts`; since ADR 0067 in the panel over the drawing) |
| B04 | Rotate while inserting (`R`) | Toggles vertical/horizontal orientation | M10 | Done (M10: `R` while placing a single element; `modern/e2e/editing.spec.ts`) |
| B05 | Cycle attachment port while inserting (`C`) | Changes which port follows the pointer | M10 | Done (M10: `C` while placing; `modern/e2e/editing.spec.ts`) |
| B06 | Draw wire (`Ctrl+W` or click on a port) | Click points on grid; double/middle click or ending on a port finishes; right click/Escape cancels | M10 | Done (M10: ribbon *Wire*/`Ctrl+W` or a click on a port; grid points; finish on a port, double/middle click or Enter; right click/Escape cancels; `modern/e2e/editing.spec.ts`) |
| B07 | Wire junctions and branches | Coincident ports join nodes; T-connections by ending a wire on another wire's port or busbar port | M10 | Done (M10: coincident ports join; T-connection on a port; junction dots from the backend scene; connectivity replayed against the legacy engine, `tests/services/test_schematic_replay.py`) |
| B08 | Select (click), toggle with Shift, box select | `update_select`, `MODE_SELECTION` | M10 | Changed (approved 2026-11-30; M10: click selects the topmost element and an assembly by its frame (legacy toggled every element under the point); Shift/Ctrl+click toggles; box selection by drag or by the legacy two clicks, touching elements; ADR 0022; `modern/e2e/editing.spec.ts`) |
| B09 | Select all (`Ctrl+A`), deselect (`Escape`) | Drawing view key handler | M10 | Done (M10: `Ctrl+A`, `Escape`; `modern/e2e/editing.spec.ts`) |
| B10 | Move element by drag | GTK drag on drawing area moves **one** element (not assemblies): it is deleted and re-inserted as a floating model at the end of the element list; attached wires are not moved | M10 | Changed (approved 2026-11-30; M10: dragging moves the dragged element in place by grid steps, one undo entry `Move element(s)`; an assembly moves with its children; owner decisions Q6 and ADR 0019; `modern/e2e/editing.spec.ts`; ADR 0067: the drag picks the element up and a click drops it) |
| B11 | Delete (`Delete`) | Undoable `delete_rows` | M10 | Done (M10: `Delete` and the ribbon; one entry with the legacy label; `modern/e2e/editing.spec.ts`) |
| B12 | Cut / copy / paste (`Ctrl+X/C/V`) | Versioned JSON element payload via clipboard (M3, D2; pickle before); paste becomes a floating model | M10 | Changed (approved 2026-11-30; versioned JSON payload since M3 instead of pickle; M10: OS clipboard through the Tauri clipboard plugin or the browser clipboard, paste becomes a floating model with R/C; invalid text refused by Python; `modern/e2e/editing.spec.ts`) |
| B13 | Group into assembly (`Ctrl+G`) | `add_assembly_from_selection`; assembly box moves/selects children | M10 | Done (M10: `Ctrl+G` groups (an assembly in the selection is extended), *Ungroup* removes the assembly; `modern/e2e/editing.spec.ts`) |
| B14 | Busbar with multiple ports and adjustable width | `BusBar.set_model_from_param` recomputes ports | M10 | Done (M10: `n_top`/`n_btm`/`width` as insert-time or inspector fields; Python recomputes the ports; `modern/e2e/editing.spec.ts`) |
| B15 | Cross-reference elements and linking | `element_reference(_box)`; *Link* dialog selects targets on other sheets; sheet numbers auto-filled (`reg_refs_sheets`) | M10 | Changed (approved 2026-11-30 with the drawing; M10: Python sets reference and sheet numbers; owner-review branch: the *Link* dialog lists the cross-reference elements by sheet next to the drawing of the sheet in view, where targets are picked too; ADR 0026; `modern/e2e/editing.spec.ts`) |
| B16 | Renumber references | Dialog: all / new only / selected only | M10 | Done (M10: *Renumber* dialog with the three legacy modes; `modern/e2e/editing.spec.ts`) |
| B17 | Text display element | Multiline notes with optional fill/border | M10 | Done (M10: text element from the palette; text, fill and border as insert-time or inspector fields; `modern/e2e/editing.spec.ts`) |
| B18 | Multiple sheets | Notebook tabs: new sheet (`Ctrl+N`, copies sheet fields), delete sheet, reorder by drag; undoable | M10 | Changed (approved 2026-11-30; M10: new sheet `Ctrl+Shift+N` (legacy `Ctrl+N`, now *New project*), copies the active sheet's fields; delete (not sheet 1); reorder by drag or move buttons in the *Sheets* panel; all undoable; `modern/e2e/editing.spec.ts`) |
| B19 | Sheet properties and title block | Page size (paper sizes), title, drawing number, sheet no., type, status, revision, date; project-wide title fields | M10 | Done (M10: sheet fields and title block in the inspector; M11: project-wide title fields in the project settings dialog shown in every title block; `modern/e2e/editing.spec.ts`, `tests/services/test_properties.py`) |
| B20 | Drawing border/template | `Template` element per sheet | M10 | Done (M9 display; M10: the frame follows sheet field edits; `modern/e2e/editing.spec.ts`) |
| B21 | Zoom in/out (`Ctrl++`/`Ctrl+-`, `Ctrl`+scroll), zoom label | Scale 0.4–2.6 in 0.2 steps; scroll position kept per sheet | M10 | Done (M10: legacy 0.2 steps within 0.4–2.6 for `Ctrl++`/`Ctrl+-`, the ribbon and `Ctrl`+wheel; plain wheel scrolls; the view is kept per sheet while the app runs; zoom label in the status bar; `modern/e2e/editing.spec.ts`) |
| B22 | Grid display and snapping | `GRID_WIDTH = 16` drawing units | M10 | Done (M9 display; M10: snapping to the 16-unit grid and to ports, same rules as the backend; `modern/e2e/editing.spec.ts`) |
| B23 | Dynamic element labels | Text model shows field values (ref, rating, length, ...) | M10 | Done (M10: labels laid out by Python update after field edits; `modern/e2e/editing.spec.ts`) |
| B24 | Out-of-service rendering | Inactive colour for elements with `in_service = False` | M10 | Done (M10: inactive tone from `symbol_active` in the scene; `modern/e2e/editing.spec.ts`) |
| B25 | Undo / redo (`Ctrl+Z`, `Ctrl+Shift+Z`) | Header bar buttons with action descriptions | M10 | Done (M10: ribbon, `Ctrl+Z`/`Ctrl+Shift+Z`; the buttons' tooltips show the legacy action labels; `modern/e2e/editing.spec.ts`) |
| B26 | Selection highlighting by messages | Selecting a message selects related elements/ports (warning colour) | M12 | Done (M12: message targets, elements at message nodes and node markers selected in the schematic warning colour; ADR 0024) |

## C. Properties, results and databases

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| C01 | Properties pane | Field editor: str, float, int, multiline, bool, selection lists with images, font, path, graph, data, heading; units; tooltips; validation with arithmetic entry | M11 | Done (M11: every field type in the schema-driven inspector, units, tooltips as plain text, arithmetic entry validated by Python, graph/data/path fields; owner-review branch: selection lists show their images (`catalog.images`), font fields a family list and size; `tests/services/test_properties.py` checks every element type, `tests/services/test_fonts_images.py`, `modern/e2e/properties.spec.ts`) |
| C02 | Multi-selection editing | Same-type elements; mismatched values shown as `<multiple values>` | M11 | Changed (approved 2026-11-30; M11: `drawing.selection` gives the common fields of elements of one type; differing values show a *Multiple values* placeholder instead of the legacy click-to-edit message; curve and path fields only for one element; legacy multiple label; `modern/e2e/properties.spec.ts`) |
| C03 | Derived field updates | Selection lists, enabled states and calculated values update on change | M11 | Done (M11: the inspector reloads `drawing.element` after each revision; selection lists, enabled states and values equal the legacy field view path for every element type, `tests/services/test_properties.py`) |
| C04 | Click-to-edit messages | `click_to_edit_message` confirmation before editing | M11 | Changed (approved 2026-11-30; M11: EngineeringUI shows a field's `click_to_edit_message` until clicked; no element defines one, the legacy use for multiple values is the C02 placeholder; ADR 0023) |
| C05 | Results pane | Read-only `res_fields` of selected element, including result graphs | M12 | Done (M9 result fields; M12 time-series result graphs under their summary text, program setting *Show graphs in field view*) |
| C06 | Messages pane | Diagnostics and rules-check messages with selection callback | M12 | Done (M9 list; M12 selection callback with the legacy targets, B26) |
| C07 | Load values from database | Searchable tree dialog per element `database_path`; Enter/double click applies; undoable | M11 | Done (M11: *Load from database…* in the inspector, searchable list by category with item values, Enter or double click applies through `library.apply` (`Update data from database`), also to several selected elements; `modern/e2e/properties.spec.ts`) |
| C08 | User library directory | Adds to the bundled database files of the same name | M11 | Done (M11: user library folder on the settings *Paths* page; items there add to the bundled ones, and the same category and name replaces the bundled item (ADR 0088, before that the whole file was replaced), also `load_profiles.csv`; `tests/services/test_properties.py`) |
| C09 | Graph fields in properties | Inline graph preview for `graph`/`data` fields (setting *show graphs*), open editor dialog | M11 | Done (M11: inline step chart of the chosen load profile and log-log plot of curve fields when *Show graphs in field view* is on; curve dialog with plot and parameters; `modern/e2e/properties.spec.ts`) |
| C10 | Path fields | Activating a read-only path field copies the path to the clipboard and opens the file | M11 | Done (M11: activating a path field copies the path to the clipboard and opens it with the system opener; only the settings *User Library* field uses it) |

## D. Load profiles and protection

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| D01 | Load profile editor | Add, delete, edit, rename profiles; 24 hourly diversity values; click to edit points; import from `load_profiles.csv`; undoable as one change | M11 | Done (M11: *Home › Load profiles*: add (copy of the current), delete, rename, edit points with the curve editor, add from the library (`loadprofiles.library`); one `loadprofiles.set` entry `Update load profiles` on Apply; `modern/e2e/properties.spec.ts`) |
| D02 | Load profile selection on loads/sgens | `load_profile` field selection list | M11 | Done (M11: `load_profile` selection lists the project's profiles by title and is editable while the field is inactive, as in the legacy view; legacy label; `modern/e2e/properties.spec.ts`, `tests/services/test_undo_labels.py`) |
| D03 | Protection coordination view | Select protection/damage elements and nodes, open dialog; line/ground mode | M11 | Done (M11: *Analysis › Coordinate* opens the coordination view for the drawing selection; line/ground choice; `protection.coordination`; `modern/e2e/properties.spec.ts`) |
| D04 | Coordination plot | Log-log time-current plot: device bands (hatched), cable/transformer/motor damage and starting curves, max disconnection time, node fault currents | M11 | Done (M11: ECharts log-log plot of the engine data set, equal to the legacy dialog data on two projects (`tests/services/test_properties.py`); hatched bands, damage and starting curves, disconnection time, node fault markers) |
| D05 | Edit protection parameters in coordination view | Per-element parameter fields, live curve update | M11 | Done (M11: per-curve element fields (`drawing.set_fields`) and parameters (`protection.set_parameters`, legacy label, parameter defaults applied); the plot redraws after each change; `modern/e2e/properties.spec.ts`) |
| D06 | Export protection settings to spreadsheet | `export_settings_spreadsheet` (openpyxl) | M11 | Done (M11: *Export settings…* writes the legacy table to `.xlsx` (`protection.export_settings`); nothing to save reported; `modern/e2e/properties.spec.ts`, `tests/services/test_properties.py`) |
| D07 | Protection/damage curve editor for elements | `pcurve_l`, `pcurve_g`, `dcurve` fields via database and graph views | M11 | Done (M11: curve field dialog with plot, parameters applied as one legacy field entry, *Load from file* through `protection.load_curve_file` (checked JSON); database values through C07; `modern/e2e/properties.spec.ts`) |

## E. Analysis

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| E01 | Analysis settings dialog | Diagnostics, asymmetric PF, PF on/off, method, SC symmetric, SC line-ground, export results and folder | M12 | Done (M12: dialog on F5 with the legacy notes; Run stores the values, legacy undo label) |
| E02 | Diagnostics | `pp.diagnostic`; critical errors abort the run | M12 | Done (M9 run and messages; M12 dialog switch; a stopped run exports nothing) |
| E03 | Power flow | Balanced and 3-phase (`runpp_3ph`) with tap control | M12 | Done (results equal the baseline through the services and in the workflows) |
| E04 | Power flow with diversity | Busbar DF via compensating sgens | M12 | Done (dialog method; report and drawing parity on projects whose file mode uses it) |
| E05 | Time-series power flow | 24 h from load profiles; aggregated results and graphs | M12 | Done (M12 result graphs, C05) |
| E06 | Symmetric short circuit (IEC 60909, max/min) | `sc.calc_sc` 3ph | M12 | Done |
| E07 | Line-to-ground short circuit (max/min) | `sc.calc_sc` 1ph with earthing resistances | M12 | Done |
| E08 | Display short-circuit impedances | Simulation setting | M12 | Done (project settings, M11; impedance results follow the setting, service test) |
| E09 | Node display elements with results | Overlay node markers on drawings; results per node | M12 | Changed (approved 2026-11-26: results overlay, not document elements; M9) |
| E10 | Clear results | Removes node elements and results (undoable) | M12 | Changed (approved 2026-11-30: *Clear results* stays to clear the node markers from the drawing; M12: removes results and the overlay; not an undo entry because results are no longer document state, follows E09) |
| E11 | Electrical rules check | Requires PF + both SC runs; 15 rules; messages pane | M12 | Done (own command again, legacy behaviour; messages equal the baseline through the services) |
| E12 | Mixed earthing systems (TN-S/TN-C/TT/IT) | Element fields and `gnode_res_mapping` | M12 | Done (engine unchanged; `cov_advanced` TT and IT-like buses in the baseline through the services) |
| E13 | Custom-geometry line parameters | `LTCableCustom.calculate_parameters` | M11 | Done (M11: recalculated by the element on each field change through `drawing.set_fields`; values equal the legacy element, `tests/services/test_properties.py`) |
| E14 | IEC cable parameters and derating | `LTCableIEC` | M11 | Done (M11: as E13 for `LTCableIEC`; `tests/services/test_properties.py`) |

## F. Output

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| F01 | Export drawing PDF | All sheets, vector, PDF metadata | M12 | Done (sheets of the exported copy equal the baseline rasters; one page per sheet) |
| F02 | Print drawings | `Gtk.PrintOperation` with page selection | M12 | Changed (approved 2026-11-26: print via generated PDF and OS viewer; M12 *Print*, Ctrl+P) |
| F03 | Project report (HTML + PDF) | Jinja2 + WeasyPrint; sections controlled by *Reports* settings | M12 | Done (report text equals the baseline on every project with a report) |
| F04 | Report graphs | Matplotlib SVG images | M12 | Done (report text parity includes the graph images); 2026-12-01: written as plain SVG by `GraphImage` itself, Matplotlib no longer used (ADR 0028) |
| F05 | Bill of quantities in report | Aggregated element quantities | M12 | Done (report text parity) |
| F06 | Analysis export folder | pandapower HTML, element graph HTML, pandapower JSON, report, drawing | M12 | Done (written by a completed run with export on; legacy file set; ADR 0067 adds `earth_network.html` and a new `network.html`; ADR 0068 replaces the element graph by a connection check in both); 2026-12-24: no longer part of the run, written by *Report › Export all* (ADR 0083) |
| F07 | pandapower JSON export | `pp.to_json` | M12 | Done (M9 export command; F06 folder) |

## G. Platform and distribution

| ID | Feature | Current behaviour / location | Target | Status |
| --- | --- | --- | --- | --- |
| G01 | Windows installer | NSIS + PyInstaller | M14 | In progress (Tauri NSIS with the sidecar and WeasyPrint built by `release.yml`; unsigned; first local build 2026-12-04: 215 MiB installer, release-layout autorun passed; install, double-click opening and uninstall checked by the owner; clean-machine check pending; ADR 0027) |
| G02 | Flatpak (Flathub) | GNOME runtime manifest | M14 | In progress (`packaging/flathub/`: GNOME 51, shell from source, release sidecar archive, portals; Flathub submission and approval of the binary sidecar pending; ADR 0027) |
| G03 | Snap | core22 | M14 | In progress (`snapcraft.yaml` repackages the `.deb`; legacy snap in `packaging/legacy/`; store upload and clean-machine check pending; ADR 0027) |
| G04 | `.gepro` file association and MIME type | Desktop file, appdata | M14 | Done (`bundle.fileAssociations`, `application/x-gelectrical-project`, `packaging/linux/` desktop, MIME and metainfo files in the `.deb`, AppImage, Snap and Flatpak; checked in the built `.deb`; ADR 0027) |
| G05 | osifont for schematics | Recommended user install | M14 | Changed (approved 2026-11-26: bundle osifont, GPL-3.0 with font exception; done on the owner-review branch: `gelectrical/fonts/osifont.ttf` registered at start-up and used by the frontend; ADR 0026) |
| G06 | Linux `.deb` and AppImage | None (new channels) | M14 | In progress (Ubuntu 22.04 builds in `release.yml`; AppImage repacked with the sidecar by `modern/bundle_appimage.py`; local AppImage autorun passed; clean-machine checks pending; ADR 0027) |
| G07 | macOS application | None | M14 (optional) | In progress (unsigned `.app`/`.dmg` job in `release.yml`, allowed to fail; never built or run yet) |
| G08 | Release workflow | Manual builds | M14 | In progress (`.github/workflows/release.yml`: tag check, per-OS bundles, Snap, Flatpak, draft release; not yet run on GitHub) |

## Parity acceptance

A row moves to **Done** when:

1. The modern UI exposes the behaviour, including keyboard access.
2. Engineering outcomes match the [regression baseline](regression-baseline.md)
   within the stated tolerances.
3. A test exists at the appropriate level ([testing guide](../testing.md)).
4. The validation log records the evidence (date, commit, check).

`Changed` rows need an approved decision record in [decisions](../decisions/).
