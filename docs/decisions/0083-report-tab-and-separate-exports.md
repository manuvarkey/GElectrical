# 0083. Report tab and separate exports

- Status: Accepted (owner agreed the design, 2026-12-24), built 2026-12-24. Point 2 (settings stored
  while editing) was chosen while building and is for the owner to review
- Date: 2026-12-24
- Related: [ADR 0024](0024-analysis-results-reports.md) (decision 3 replaced),
  [ADR 0031](0031-report-definition-and-settings-refresh.md) (report settings dialog replaced),
  [ADR 0070](0070-report-content-model-sections-and-typed-rule-results.md) (preview as a job)

## Context

The report was in three places: a settings dialog with a preview, export commands on the
*Analysis* tab, and an export option of the analysis run. The option wrote seven files at each
run, wanted or not. One command wrote the report as PDF and HTML together. GEstimator has one
report view with the settings beside the preview.

## Decision

1. **Report tab.** The ribbon tab *Report* shows the report preview in place of the drawing and
   the report settings beside it. The preview and the sections are those of the dialog, which
   is removed.
2. **Settings are stored while editing**, after a pause of half a second, as in GEstimator. Each
   is one undo entry *Update report settings*. So the preview, the project and an export always
   have the same settings. An edit still pending is stored before a command that uses it (save,
   undo, export, analysis, close). If Python refuses it, that command does not run and the panel
   shows why. Settings that this version cannot read are changed only after *Replace these
   settings*.
3. **Results out of date.** The last preview stays under a banner with *Run analysis*. No new
   preview is made until then, as it would have no results. The exports that need results are
   disabled; the drawing PDF and print are not, as before.
4. **One command for each output**, each a button of the tab. *Export report* (PDF) comes first,
   in the accent colour. New methods: `export.report_pdf`, `export.report_html` (one file, its
   stylesheet inside) and `export.all` (the files the run wrote). *Drawing PDF* and *Print* stay
   on the *Home* tab too. The tab has no *Run analysis* and *Cancel*: these are on the
   *Analysis* tab, and the banner offers the run when it is needed.
5. **The analysis run writes no files.** `analysis.start` has no `export_folder` and no `export`
   setting. The project field `export_results` stays, unused, so that old files load.
   *Later (2027-01-02): the field is removed; loading drops it from old files.*
6. `export.report` (folder with HTML, CSS and PDF) stays for the MCP tool `export`.
7. **EngineeringUI:** a ribbon command can be `primary`, filled with the accent colour.

## Alternatives considered

- *Apply button in the panel.* The preview would show settings that the export does not use.
- *A preview without results while they are out of date.* It would replace the pages the user
  is reading by placeholders.
- *An Export menu* (the first version): the tab is only for the report and has room for buttons.

## Consequences

- A change of the report settings makes more undo entries than the dialog did.
- While results are out of date, a change of the settings shows only after the next analysis.
- Scripts that call `analysis.start` with `export_folder` must call `export.all` after the run.

## Verification

See the [validation log](../migration/validation.md), entry of 2026-12-24 on the Report tab.
