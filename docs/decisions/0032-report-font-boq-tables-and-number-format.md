# 0032. Report fonts, bill of quantities columns, number format and inline units

- Status: Accepted (owner, 2026-12-08)
- Date: 2026-12-06 (revised the same day after the owner's review: columns
  after GEstimator, graph font, matching font controls, no logo in the
  report form, inline units)
- Related: [ADR 0031](0031-report-definition-and-settings-refresh.md),
  [ADR 0028](0028-report-graphs-plain-svg.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes),
  GEstimator report columns (`modern/backend/reporting/tables.py`,
  `modern/src/components/ReportSectionLayout.vue` at `505d7df`)

## Context

Owner review of the report (2026-12-06) asked for:

1. report text and graph fonts chosen per report, with the program settings
   as defaults;
2. bill of quantities (BOQ) tables that can be left out, with a choice of
   columns per table, as flexible as GEstimator's report columns;
3. no blank last line in the node table;
4. right-aligned numbers in the BOQ tables with a fixed number of decimals
   per column;
5. units next to the values in the element, result and analysis option
   tables instead of a unit column;
6. grey grid lines in report graphs instead of green;
7. no logo in the report form (it is set in the project settings).

The BOQ tables were built with `pandas.DataFrame.to_html` from four lists
of field codes and captions, with column widths in the stylesheet by
position (`nth-child`), units in the first body row and floats printed with
`str(round(value, decimal))` (`0.3`, `6e-05`, `1`). The blank node row was
a display node with no results (node 15 of `sample.gepro` is not connected
to the analysed network). Report graph grids used the schematic grid colour
(`style.COLOR_GRID`, green) at 30 % opacity.

## Decision

1. **Fonts.** The report definition gains optional `font` and `graph_font`
   (`"<family> <size>"`, as the program font settings). Empty parts take
   the program settings *Report Font* and *Report Graph Font*: `"9"`
   changes only the size. Sizes 4 to 72 pt; families are limited to
   letters, digits, space and `.,'-` and reach the stylesheet only as an
   escaped CSS string. Graph text stays at least one point below the report
   text, as before. The graph font is passed explicitly to `GraphImage`
   (no process-wide state).
2. **Column catalogue** (`reports/document/columns.py`, adapted from
   GEstimator): each BOQ table is a fixed list of known columns (element
   field, result, computed load value, class name or serial number) with a
   title, decimals, unit, total flag and a width weight by meaning. A
   table's `columns` is `null` (the default columns) or a nonempty ordered
   subset of its keys; widths of the chosen columns are scaled to the table
   width. The definition never holds expressions.
3. **BOQ tables in the definition.** The `boq` section gains `tables`:
   `{key: {enabled, columns}}` for `boq_lines`, `element_loads`,
   `element_switches` and `element_nodes`; missing entries are shown with
   their default columns.
4. **Data and markup apart.** `boq.py` builds rows, units and totals
   (`TableData`); the shared `report/table.html` template renders every BOQ
   table (autoescaped). The unused pandas builder `elements_to_table` is
   removed.
5. **Compatible storage.** `font`, `graph_font` and tables at their
   defaults are left out of `proj_report`, so the stored value of a report
   that does not use them stays readable by earlier versions.
   `schema_version` stays 1 (additive keys with defaults).
6. **Number format.** BOQ numbers are right aligned (tabular figures) with
   fixed decimals per column: line length and Imax 3, derating factor 2,
   % loading 1, P loss (MW) 5, % P loss 2; load rated power and per-phase
   powers 2, PF 2; switch Un 3, In 1; node Vn 3, ΔV and short-circuit
   currents 2. Units are a second header row (repeated with the header).
   Totals are summed from the values and printed with the column's
   decimals.
7. **Nodes without results** are left out of the node table once any node
   has results (before an analysis every node is listed).
8. **Inline units.** `fields_to_table` (element, result and analysis option
   tables) has three columns: Sl.No., Description, Value. A unit follows
   its value after a no-break space in a `unit` span (muted colour); empty
   values and graph images get no unit.
9. **Graph grid** is an opaque light grey (`#c8cdd2`). The schematic grid
   colour is unchanged.
10. **UI.** The report form has a *Fonts* card (family and size lists of
    equal style for text and graphs; the first entry of each is the program
    setting) and, in the BOQ section, one block per table: include check
    box, "Customize columns" (off: the default columns are listed) and a
    list of columns with include check boxes and move up/down buttons
    (selected columns first, in print order; one column always stays). The
    logo is no longer shown in the report form. `report.definition`
    returns the column catalogue, the program report and graph fonts, the
    installed font families and the size limits, and no longer the logo.

## Alternatives considered

- **A text scale in percent** (GEstimator's `font_scale`): the size list
  matches the program font settings, which are the defaults.
- **Drag to reorder columns** (GEstimator): move buttons match the section
  list of the same form and work by keyboard without a drag helper.
- **Keeping pandas for the BOQ tables**: per-cell classes, header widths and
  a unit header row need post-processing of its HTML.

## Consequences

- The report text changes for every project with a report (BOQ numbers,
  unconnected node rows, units joined to values): `tests/baseline/*/report.txt`
  was updated under regression baseline §6 with owner approval
  (2026-12-06; only those files).
  Engineering results do not change.
- Report files using the new keys show the defaults and a warning in
  versions before this ADR (as for any unreadable definition).
- Element tables still create `GraphImage` with `graph_params` in the
  position of `inactivate` (legacy), so their graphs use default parameters;
  kept unchanged here.

## Verification

See the [validation log](../migration/validation.md) (2026-12-06, ADR 0032).
