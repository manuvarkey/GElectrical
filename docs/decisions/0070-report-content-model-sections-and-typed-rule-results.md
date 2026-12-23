# 0070. Report content model, section registry and typed rule results

- Status: Accepted (owner, 2026-12-23); built 2026-12-23 on
  `claude/determined-sagan-estw4i`; the update of `report.txt` in the regression
  baseline was approved by the owner and applied on 2026-12-23
- Date: 2026-12-23
- Related: [ADR 0031](0031-report-definition-and-settings-refresh.md),
  [ADR 0032](0032-report-font-boq-tables-and-number-format.md),
  [ADR 0057](0057-baseline-wording-split.md),
  [ADR 0061](0061-rule-ids-and-groups.md),
  [ADR 0062](0062-earth-fault-result-placement-and-categories.md),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md),
  [design services](../architecture/design-services.md),
  backlog C51, C64, Q04

## Context

The report follows the engine only when someone writes report code for each
new feature. Review of 2026-12-23, from the code and the baseline report text:

1. A new section needs changes in `KINDS` and the titles, the `if` chain of
   `render.build_sections`, a template, the TypeScript types and
   `ReportForm.vue`.
2. Tables are made in three ways: `TableData` (bill of quantities), pandas
   HTML (`fields_to_table`) and joined HTML strings (earthing systems,
   selectivity). Only the first can be written to anything but HTML.
3. One unknown key or section kind makes `read_stored` fall back to the
   defaults for the whole definition. Cover, notes and sign-off are then not
   printed, and are lost when the user changes the report settings.
4. The rules check is not in the report. `rules_check` works out a verdict
   for each rule and element, but `electrical_rules_check` returns only
   messages. The backend stores those, and `resultoverlay.rule_values` reads
   the rule ID back out of the text.
5. `report.preview` renders on the owner thread, so edits and MCP calls wait
   for it. It reads the same analysed project as an export on the job thread,
   and `ElementData` empties and refills `base_elements` of that project. An
   export could then see an incomplete element list (found by reading the
   code, not reproduced).
6. Raw values are printed (`True`, `None`, `nan %`, `6e-05 MW`,
   `1.0409 < -29.96 pu < deg`), and references sort as text (B1, B10, B2).

## Decision

### D1. Content model

A section returns blocks, never HTML. New module `reports/document/content.py`:

| Block | Content |
| --- | --- |
| `Heading` | Text, level, anchor; the contents list is made from these |
| `Text` | Plain paragraphs, normal or note |
| `Table` | Columns (title, unit, decimals, weight), rows of cells, optional total |
| `KeyValues` | Caption and cell pairs, with optional group headings |
| `Figure` | SVG made by the engine, caption, size |
| `Signatures` | Caption and name pairs |

- A cell holds the raw value, unit, decimals and an optional status (passed,
  failed, warning, not checked).
- One formatter (`formatting.py`) turns a cell into text: numbers, units,
  Yes/No, and missing values.
- One template per block. HTML and PDF are the first renderer. A spreadsheet
  renderer can be added later without touching a section.
- The Column and Table catalogue of ADR 0032 is kept and used for all tables.

### D2. Section registry

Each kind is one class in `reports/document/sections/`, registered once:

| Part | Meaning |
| --- | --- |
| `kind`, `label`, `default_title` | Permanent code and names |
| `repeatable`, `default_orientation`, `default_enabled` | Behaviour in the list |
| `options` | Typed options: key, type, default, choices, caption, tooltip |
| `needs` | What it reads: none, analysis results, rules check |
| `build(context, options)` | Returns blocks |

- `report.definition` returns the option descriptions and the form draws them.
  A section with ordinary options then needs no frontend change. The bill of
  quantities tables, notes and signatures keep their own editors.
- A future design service gets a section that turns its `DesignResult` into
  blocks.
- A section whose `needs` are not met prints one sentence saying what to run.
  It never prints an empty table, which would read as "nothing found".
  The *Analysis* section keeps its behaviour of ADR 0031.

### D3. Read-only context

`ReportContext` gives a section what it may read: project information,
elements, results, `AnalysisContext`, rule results, and the run (time, program
and pandapower version, analysis settings). Sections do not receive the
project, and rendering changes nothing in it. The element list is read, never
rebuilt; a preview without results builds a network model of its own.

### D4. Preview as a job

`report.preview` starts a job. The job thread runs one job at a time, so
analysis, rules check, export and preview never use the analysed project at
once. Without current results the job works on a copy made from the session
snapshot, as the drawing export does.

- A new preview request cancels the waiting one of the same document.
- During a long analysis the preview waits; the dialog says so.

### D5. Tolerant definition

*Replaced by [ADR 0071](0071-report-schedules-drawings-and-shared-overlay-layout.md) D1: the
definition is read strictly.*

- Reading a file: an unknown section or key is kept as stored, left out of the
  report, and named in a warning. The rest of the definition is used. Editing
  the report settings keeps the unknown parts.
- An invalid value of a known key falls back to its default, with a warning.
- Editing (`report.set_definition`): strict, as now.
- `schema_version` stays 1 for additions. A higher version is still unreadable
  as a whole and kept as stored.
- *As built* (`reports/document/reading.py`): of a table with columns from a
  newer version the known ones are used, and the stored list stays until the
  user changes the columns of that table. The same holds for signatures.
- This protects versions from this one on. Earlier versions still fall back
  to the defaults (point 3 of the context), which cannot be changed now. So a
  section kind is stored only when it differs from its default.

### D6. Typed rule results

`rules_check` returns a list of `RuleResult`:

| Field | Content |
| --- | --- |
| `rule_id`, `caption`, `clause`, `group` | From the `Rule` |
| `ekey` | Element |
| `status` | passed, failed, warning, not checked, program error |
| `reason` | Missing data, for not checked |

- The messages are made from this list and stay the same, text and order.
- The backend stores the list beside the messages. The overlay and the report
  read the list; reading rule IDs out of text ends.
- A program error is a status of its own, so it cannot be read as a result.
- The checked value, its limit and the margin are **not** in this step. The
  rules are expressions and do not name them. This needs a design of its own.

### D7. Rules check and summary sections

- **Rules check**: counts for each status; then failed, warnings, not checked
  and program errors, each with rule, clause, element and reason. Passed rules
  are one line each with the number of elements.
- The report never runs the rules check itself. Without one it prints "The
  rules check was not run for these results." An analysis started with the
  rules check runs it before the export, as now.
- Groups switched off in the project settings are named, so that a reader does
  not take them for passed.
- **Summary**: run details, connected load, worst voltage drop, highest
  loading, highest and lowest fault current with their places, and the counts
  of the rules check. Values are picked from the results, not calculated.

## Order of work

| Stage | Content | Report text |
| --- | --- | --- |
| 1 | D5; element list no longer rebuilt while rendering | Same |
| 2 | D1 to D3, existing sections moved | Same |
| 3 | D4 | Same |
| 4 | D6 | Same; messages same |
| 5 | D7, and the formatter rules for raw values and sorting | Changes |
| 6 | New tests, baseline update, documentation | - |

New and changed tests are written last (owner, 2026-12-23), as the interfaces
will move until stage 5. The **existing** regression baseline is still compared
after stage 2 and after stage 4. It needs no new tests and shows that nothing
moved before the new content comes on top. Until stage 5 the formatter
therefore prints values exactly as now.

## Alternatives considered

- **Add the rules check to the present structure:** quicker, but reads results
  out of message text and adds a fourth way of making tables.
- **A lock around rendering in place of a job:** stops the clash but still
  blocks the owner thread.
- **A deep copy of the results for each preview:** safe, but costs memory and
  time on large projects. One job thread gives the same safety.
- **User-editable templates or a report designer:** would make internal names
  permanent while the engine still grows. Not now; blocks and options can
  carry it later.
- **Plug-in packages for sections:** no need, all sections ship with the
  program.

## Consequences

- No calculated value changes. Existing files load unchanged.
- `report.preview` changes from an answer to a job, so its frontend caller
  changes. No MCP tool uses it.
- Stage 5 changes `report.txt` of the baseline. New rows, removed raw values and
  a new order of elements are more than wording (regression baseline §6), so
  the update needs owner approval.
- Stages 1 to 4 change internal structure only, but touch all report modules.
- C64, C51 and Q04 become sections or options on this base; they are not part
  of this ADR. The same holds for schedules, a grouped bill of quantities, and
  drawings in the report.

## As built

- `check_rules` returns the `RuleResult` list; `rules_check` gives the same grouped by
  caption, as before. The sorted list is in `AnalysisContext.rule_results`, so it
  goes with the results it belongs to.
- The results tables read `base_elements` only after the report had rebuilt it,
  because the node elements are drawn after the network model is made. Stage 1
  alone therefore lost the node results in the report; the context of stage 2
  gives all sections one list and corrects it.
- At most 16 sections can be added by the user (before: 20 with the four fixed
  ones), so that new fixed kinds take no place from them.
- The summary takes values and limits from the results overlay (ADR 0067), so
  both always agree. Program errors have their own row and table.
- Voltages read `1.04 pu ∠ -29.96°`; `6e-05` reads 0.00006; Yes and No replace
  True and False.

## Owner decisions (2026-12-23)

1. **New sections by default:** on for new projects, off for
   existing ones until switched on, so no issued report changes by itself.
2. **Missing values (`None`, `nan`):** printed as "–", with a note under the table where a calculation gave no result.
3. **Failed rules check on the cover:** not marked; the summary shows the counts
   first.

## Verification

See the [validation log](../migration/validation.md) (2026-12-23). Planned at the
start:

- After stages 2 and 4: `pixi run -e test test` against the present baseline,
  with no difference in `report.txt` and `rules.json`.
- Stage 6: unknown sections kept through load, edit and save; rendering leaves
  the project unchanged; preview during an export; each block and formatter
  rule; rule results against messages; rules check section with failed, not
  checked, program error, switched-off and not-run cases; frontend checks and
  `npm run e2e`.
- PDF of the sample projects looked at page by page.
