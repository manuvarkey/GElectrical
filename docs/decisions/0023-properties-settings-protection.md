# 0023. Properties, settings, databases, load profiles and protection

- Status: Accepted (owner, 2026-12-08; implemented in M11, 2026-11-30)
- Date: 2026-11-30
- Related: [frontend](../architecture/frontend.md),
  [graphing](../architecture/graphing.md),
  [backend protocol](../architecture/backend-protocol.md),
  [EngineeringUI](../architecture/engineering-ui.md),
  [ADR 0006](0006-charts.md), [ADR 0019](0019-service-layer-implementation.md),
  [ADR 0022](0022-schematic-editing.md)

## Context

Milestone M11 completes the property and data editors of the desktop app:
feature rows A10–A13, C01–C04, C07–C10, D01–D07, E13 and E14 of the
[feature inventory](../migration/feature-inventory.md). After M10 the
inspector edited plain fields of one element. Still missing were the graph
and data fields (load profiles, protection and damage curves), several
selected elements, databases, the project and program settings dialogs,
the load profile editor and the protection coordination view. Most backend
methods existed from M4 (`library.*`, `loadprofiles.*`,
`protection.curves`, `protection.set_parameters`, `project.settings`,
`settings.*`). The coordination data set existed in the engine from M8
(`gelectrical/model/coordination.py`).

## Decision

1. **One schema-driven inspector.** The EngineeringUI property inspector
   renders every field type from the backend `FieldSchema`. Additions to
   the component (MIT, no application terms): value/caption selection
   entries (`EuiFieldOption`), `path` fields with an *Open* action,
   `click_to_edit_message`, and a `field-after` slot for host content under
   a field. Font fields are typed text such as `osifont 7` (the legacy app
   had a font chooser button). Python strips Pango markup from tooltips and
   messages (`dto.plain_text`), so the frontend shows plain text only.
2. **Graph and data fields.** With the program setting *Show graphs in
   field view* the inspector draws a load profile field as a step chart and
   a curve field as a log-log plot under the field. Charts load on first use
   (async components), so ECharts stays out of the start bundle. A curve
   field's *Edit…* opens a dialog with the plot, its parameters and *Load
   from file* (new query `protection.curve_field`, new command
   `protection.load_curve_file`).
3. **A load profile is chosen while its field is read-only.** The legacy
   field view let users pick a load profile although the field is marked
   inactive. `validate_field_value` and the DTO keep that: a `graph` field
   with a selection list is editable and accepts only a profile key (D02).
4. **Several selected elements.** The new query `drawing.selection` returns
   the first element's field schemas and values and the fields whose values
   differ, as the legacy view built them; edits go to `drawing.set_fields`
   (legacy multiple setter and label). Differences: differing values show as
   a *Multiple values* placeholder, not as a click-to-edit message; curve
   and path fields are not offered for several elements.
   `library.apply` takes optional `uids` to load database values into all
   of them in one entry, as the legacy database view did through the
   multiple-selection field view.
5. **Dialogs commit like the legacy dialogs.** Project settings, program
   settings, the load profile editor and the curve parameter dialog collect
   changes and send one command on *Apply* (one undo entry, or none for
   program settings). Python validates all values first; a rejected value
   changes nothing and every typed value stays with the backend message.
   The coordination view commits each field or parameter change at once,
   as the legacy view did, and redraws from Python after each revision.
6. **Coordination from the engine data set.** `protection.coordination`
   returns the line and ground graphs of `coordination.project_dataset`
   (items with role, element uid, curve and the legacy graph model) and one
   tab per curve model with the element's curve fields and the model's
   parameters. The frontend maps the graph models to the EngineeringUI
   presentation types with the M8 fixture mapping (`modern/src/charts.ts`)
   and computes nothing. The view opens on the drawing selection (display
   node elements give the fault markers). `protection.set_parameters`
   applies parameter default values (`alter_values_dict`) like the legacy
   field view, and takes `source: "properties"` for the legacy field label
   of the properties dialog.
7. **Settings spreadsheet.** `protection.export_settings` writes the legacy
   table (`reports.tables.params_to_table`, pandas, openpyxl) to an `.xlsx`
   path from the save dialog. It changes no document state, so it is a
   query, not a job; `written` is false when there is nothing to save.
8. **Curve files are data.** `protection.load_curve_file` reads at most
   5 MB of JSON, checks it with `validate_protection_data_struct` and stores
   it through the undoable setter only for editable curve fields. Curve
   expressions keep going through the safe evaluator (ADR 0011).
9. **Program settings and theme.** The settings dialog shows the legacy
   pages from Python. The theme choice (system, light, dark) replaces the
   *Enable dark theme* check box: *Dark* stores the legacy setting
   `dark_mode`, which selects the dark theme at start-up, and the theme
   applies at once (no restart). The drawing, report and report graph fonts
   apply to the process-wide style as in the legacy app; the drawing font
   also sets the CSS font of the SVG schematic. ECharts uses the theme font,
   so the graph font setting has no effect in the new app. Unavailable fonts
   are found with Matplotlib's font list (headless, all platforms), fall
   back to `monospace` with a warning at start-up and in the dialog, and the
   stored values are kept (A12). Settings stores made for tests leave the
   style untouched.
10. **User library folder.** The *Paths* page shows the user library
    folder; *Open* copies the path to the clipboard and opens it (legacy
    path field behaviour, C10). Library files there replace bundled files of
    the same name (`paths.open_library`, also for `load_profiles.csv`). *Changed by
    [ADR 0084](0084-equipment-library-sources-harmonics-and-user-items.md)
    D6: they add to the bundled items.*
11. **Number input keeps a full selection.** EngineeringUI's number input
    swaps the formatted text for the raw value on focus. When the whole
    text was selected (Tab into the field, select all), it stays selected
    after the swap, so typing replaces the value instead of appending to it.

## Consequences

- New backend methods: `drawing.selection`, `protection.coordination`,
  `protection.curve_field`, `protection.export_settings`,
  `protection.load_curve_file`, `loadprofiles.library`; additive parameters
  `library.apply(uids)` and `protection.set_parameters(source)`; additive
  DTO keys `FieldSchema.graph_options` and `settings.get` `library_dir`,
  `font_warnings`, `drawing_font`. Method table and schemas regenerated.
- No engine module changed; engineering results are unchanged.
- Evidence: `tests/services/test_properties.py` (field behaviour of every
  element type against the legacy field view path, coordination equal to
  the engine data set, spreadsheet, curve files, settings and fonts),
  `tests/services/test_undo_labels.py` (four new legacy label cases) and
  `modern/e2e/properties.spec.ts` (five workflows).
- Selection list images (legacy combo box tooltips) are not shown yet; C01
  stays *In progress* for that.
