# 0031. Report definition, report settings dialog and settings refresh

- Status: Accepted (owner, 2026-12-08). The report settings dialog is replaced by the Report tab
  ([ADR 0083](0083-report-tab-and-separate-exports.md))
- Date: 2026-12-05 (revised the same day after the owner's review: logo in
  the project settings, report form on the *Reports* page, MCP page in the
  program settings, ribbon changes)
- Related: [ADR 0016](0016-weasyprint-windows-executable.md),
  [ADR 0024](0024-analysis-results-reports.md),
  [ADR 0028](0028-report-graphs-plain-svg.md),
  [project format §5](../architecture/project-format.md#5-additive-keys-current-since-m4),
  GEstimator report module (`modern/backend/reporting/` at `505d7df`),
  Open Planner Studio settings dialog (`src/components/settings/`)

## Context

The project report was one Jinja2 template and one 330-line function in
`gelectrical/reports/export.py`. Its content was fixed: cover, contents,
elements, bill of quantities, load profiles and analysis, with four
on/off switches on the project settings page *Reports*. GEstimator has
since grown a report module with a validated, versioned report definition,
a cover with logo and issue fields, running footers with page counts,
page-numbered contents, landscape pages for wide tables, notes and sign-off
sections, and a report workspace with a live preview.

The project and program settings dialogs were a tab strip over a property
list. Open Planner Studio's settings dialog shows a better pattern: a page
rail, a search across pages, a "changed" filter, changed markers with
reset to default and picture cards for visual choices.

Selecting an option in a dropdown still animated: Quasar fades option
colours (0.3 s), turns the arrow (0.28 s) and fades the outline (0.36 s).

## Decision

### Report

1. **Report package.** Report code moves into
   `gelectrical/reports/document/` (headless): `specification.py`
   (definition and validation), `datasets.py` and `boq.py` (section data,
   moved unchanged from `export_pdf_report`), `render.py` (section views, Jinja2,
   stylesheet, preview) and `publish.py` (writes HTML, CSS and PDF into a
   scratch folder and replaces the report files only after the PDF
   rendered). `reports/export.py` keeps its public functions and delegates.
   Templates are split into `templates/report.html` and partials in
   `templates/report/`.
2. **Report definition.** Version 1: report title, reference, revision,
   issue date, paper (A4, A3, Letter) and up to 20 ordered sections. Kinds:
   the four original sections (one each, ids equal to their kind) and
   repeatable notes and sign-off sections (plain text; sign-off with up to
   four signatures). Each section has a title (empty: the original title),
   enabled state and page orientation (empty: the kind's default; the bill
   of quantities stays landscape). Unknown fields, versions and kinds are
   rejected. Nothing is evaluated as a template or code; user text is
   escaped in HTML and quoted in CSS.
3. **Storage.** An optional `proj_report` key in `document.json` (additive,
   no version bump, project format §5). It is written only when the
   definition differs from the defaults, so files that never used report
   settings do not change. An unreadable value (a newer version) is kept
   as stored until replaced and gives a warning.
4. **One owner per value.** The enabled state of the four original sections
   and the graphs option stay in the *Reports* page fields (older versions
   read them); `proj_report` does not store them. `report.set_definition`
   writes the definition and those fields in one transaction and one undo
   entry ("Update report settings").
5. **Report settings are not engineering state.** A revision step that only
   changes the definition or the *Reports* fields keeps current analysis
   results current (`Session._carry_results`). The report export takes the
   definition and *Reports* fields of the live document; the tables still
   come from the analysis copy.
6. **Default output text is unchanged.** With the default definition the
   report text equals `tests/baseline/*/report.txt` (the cover keeps its
   lines; the footer and page numbers come from the stylesheet). New cover
   fields, notes and sign-off appear only when set. The layout changes:
   running header with the section heading and program version, footer with
   project, reference and revision and "Page n of N", contents with dot
   leaders and page numbers, the organisation block at the foot of the cover,
   repeated table headers.
7. **Services and dialog.** `report.definition`, `report.set_definition` and
   `report.preview` (self-contained HTML with a restrictive content
   security policy, shown in a sandboxed iframe; it previews the dialog's
   section toggles and graphs option before Apply and, without analysis
   results, shows the analysis options and a placeholder). The *Report settings*
   dialog (ribbon *Analysis › Export*, application menu, link on the
   *Reports* page) edits the cover, paper and sections and refreshes
   the preview while typing. No MCP tool is added.
8. **Logo in the project settings.** The logo is the project field
   `drawing_field_logo` (Information page, new field type `image`: a `data:`
   URL checked by `gelectrical/core/logo.py`, adapted from GEstimator; the
   check runs on every write and again when the report renders). The
   program *Defaults* page has the same field, copied into new projects and
   offered as the default (reset button) in the project settings. The
   report definition has no logo; the report form only shows the project's.
   The new field is a structural addition with no engineering value: the
   regression baseline was updated for it with owner approval on 2026-12-06
   (only `model.json` and `d8.json` of each project gain the field and its
   `added` entry; results, rasters and report text unchanged; validation
   log, 2026-12-05 entry).
9. **Reports page.** The project settings *Reports* page shows the report
   form of the report settings dialog (`ReportForm`) without the preview, in
   place of the four switches it owns. Apply sends the page values and the
   definition in one `project.set_settings` command (`report` parameter,
   label "Update project settings", one undo entry).
10. **Layout.** 20 mm page margins on every side; every report table spans
    the text width; the cover logo is left-aligned.

### Settings dialogs

11. EngineeringUI gets `EuiSettingsLayout` (page rail with changed counts,
   search across pages, "Changed" filter, Ctrl+F) and `EuiChoiceCards`
   (picture cards, radio group). `EuiPropertyInspector` gets `defaults`:
   changed fields are marked and have a reset button. These are written
   for EngineeringUI after the Open Planner Studio pattern; no code is
   copied.
12. `project.settings` and `settings.get` return `defaults` per page (a new
   project with the program *Defaults*; fresh program settings). The
   project settings show a live title-block preview on *Information*; the
   program settings show the theme as picture cards.

13. The program settings get an **MCP server** page (`McpPanel`, card
    layout: state with start/stop, server and access cards, connection,
    skills). The separate MCP dialog is removed; *MCP settings* in the
    Assistant tab opens this page. MCP settings apply with Apply
    (`mcp.configure`), actions (start, stop, new token, copy, skills) at once.

### Ribbon and menu

14. A **Settings** ribbon tab holds project settings, load profiles, program
    settings, documentation, keyboard shortcuts and About. *Drawing PDF*
    and *Print* move to an *Output* group on Home. The **Assistant** tab
    shows the MCP server state (an `EuiRibbon` status item: a tinted
    read-out panel with a tone dot and detail lines, styled so that it does
    not read as a button), start/stop,
    MCP settings, copy configuration, the skill set (an `EuiRibbon` choice
    command with a menu), reload skills and the skills folder. The
    application menu no longer lists report and MCP settings.
    In the title bar the theme toggle stands apart from the joined group of
    the three panel toggles.

### Dropdowns

15. The Quasar bridge turns off the transitions and animations of options,
    the dropdown arrow, field outlines and labels; menus already opened
    without transition.

### Corrections

16. **Corrections (2026-12-06).** The inspector button of a load profile
    field opens the load profile editor on that profile (*Edit load
    profile*, in place of *Display graph*; the inline preview stays; curve
    fields keep *Display graph*). Web links go through one helper that shows
    a notice when the shell refuses or fails to open them; the opener scope
    now also allows the bare documentation address (the missing trailing
    slash made *Documentation* do nothing in the desktop app), the website,
    issues, licence and author mail address. The About dialog brings back
    the legacy dialog's logo, description, website, author and licence and
    adds tabs for credits, component versions (`runtime.info`
    `components`, read from package metadata) and the licence.
17. **Corrections (2026-12-06, second pass).** The Assistant tab is the
    last ribbon tab; its groups are *MCP server* (start/stop left of the
    status, access toggle), *Connection* (*Connect* dialog, MCP settings),
    *Skills* and *Review*; *Copy configuration* gave way to *Connect*.
    Large ribbon buttons share one width (68 px; only a caption that cannot
    fit widens its button); the help and About captions are *User manual*
    and *About*. The application version is 2.0.0, the next major version
    after the last GitHub release (v1.1.2). The About author entry names
    only the Central Public Works Department. Report table cells use
    `box-sizing: border-box`: WeasyPrint added cell padding and borders to
    percentage column widths, so fixed-layout tables overflowed the right
    margin by 25–53 px; every table now measures the text width exactly.
18. **Corrections (2026-12-06, third pass).** Small ribbon buttons share
    one width too (112 px minimum). The coordination view's curve choice is
    a Quasar select like the inspector's selection fields; its caption is
    for assistive technology only, since the chosen curve names itself.
    It stays at the top of the side pane while only the curve's fields and
    parameters scroll, and lines up with the field column.
    Quasar menus keep room for their scroll bar (`scrollbar-gutter:
    stable`). The load profile list uses the rows of the library trees, and
    *From library…* opens a library dialog with search, the category tree
    of the database dialog (`CategoryTree`, shared with it) and a preview.

## Alternatives considered

- **Store the whole definition, including enabled state, in `proj_report`.**
  Two owners for the same switches (the *Reports* fields stay, older
  versions and MCP `project.set_settings` write them); rejected.
- **Store the definition in project fields** (JSON in a string field).
  Field codes are permanent and the field view would show raw JSON;
  rejected.
- **User-editable Jinja templates** (GEstimator facing pages). Needs a
  sandbox, size limits and template import; deferred.
- **Re-run the analysis after report changes.** Report settings do not
  change results; making the results stale would force a re-run before
  every export; rejected.

## Consequences

- Report settings are a project edit (undo, unsaved marker) but do not
  invalidate results.
- Old files open unchanged; files saved with report settings open in older
  versions with the original report (the key is ignored).
- New report sections and layouts get a template partial and a branch in
  `render.build_sections`; data code stays in `datasets.py`.
- Owner review is needed for the layout changes of the default report
  (text unchanged, appearance changed) and for this ADR.

## Verification

- `tests/engine/test_report_definition.py`: validation, storage round trip,
  undo, enabled-state ownership, escaping, ordering.
- `tests/services/test_report_settings.py`: services, one undo entry,
  results stay current across report-only edits and undo, preview.
- Report text baseline (`tests/services/test_analysis_reports.py`)
  unchanged.
- EngineeringUI Vitest and Storybook story tests for the new components
  (image fields, ribbon choice and status items).
- `tests/services/test_report_settings.py`: project settings with a report
  in one entry, logo checks.
- Regression baseline: `tests/baseline/*/model.json` and `d8.json` updated
  for `drawing_field_logo` only (owner approval 2026-12-06).
