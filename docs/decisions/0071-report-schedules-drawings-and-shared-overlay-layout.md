# 0071. Report schedules, drawings, earthing networks and a bill of quantities by type

- Status: Accepted by the owner on 2026-12-23 (samples and answers in the
  session of that day), on `claude/determined-sagan-estw4i`
- Date: 2026-12-23
- Related: [ADR 0031](0031-report-definition-and-settings-refresh.md),
  [ADR 0032](0032-report-font-boq-tables-and-number-format.md),
  [ADR 0047](0047-earth-networks.md),
  [ADR 0067](0067-network-graphs-results-overlay-and-drawing-modes.md),
  [ADR 0070](0070-report-content-model-sections-and-typed-rule-results.md)

## Context

The report has a table for each element and a graph for each result. It is long,
main results are hard to compare, and "Node 5" cannot be found on any drawing in
it. The bill of quantities lists elements and results, not quantities. The earth
networks are not in the report. Some rule captions print "X" in place of a limit.

The report definition was made during the migration and has not been released,
so it needs no compatibility with earlier definitions. Project files of the GTK
version have none and must still open (project rule 5).

## Decisions

### D1. The definition alone says what the report has

- The *Reports* page of the project fields goes. Its stored values in old files
  are ignored, as for other fields that no longer exist.
- Every section is on by default, for every project. Graphs in the tables of
  *Elements* and *Detailed results* are an option of those sections.
- `reading.py` goes: a definition is read by the strict check. One that cannot
  be read gives the default report and a warning, and stays in the file until
  the user changes the report settings. This replaces ADR 0070 D5.
- A section that a definition does not list is added after the one it follows in
  the default order. This replaces the "comes first" flag.

### D2. Sections, in the default order

Summary, Rules check, Basis of calculation, Drawings, Results on drawings,
Elements, Bill of quantities, Load profiles, Earthing networks, Schedules, Main
graphs, Detailed results; then the notes and sign-offs of the user.

*Basis of calculation* has the analysis options, the methods, the limits of the
rules check and the standards that its rules name. The earthing systems move to
*Earthing networks* and the selectivity table to *Schedules*.

### D3. Tables with chosen columns

One description (`columns.py`) serves every section that has such tables. A
section returns the cells of each row by column key. The user chooses the tables
and columns of *Bill of quantities* and *Schedules* in the same way.

- **Schedules**: lines, transformers, nodes and busbars, earth fault voltages
  (UE, Uf, U1, U2 with the permitted values), protection devices, selectivity,
  loads. Values, limits and states are those of the results, the results overlay
  and the rules check. Nothing is calculated.
- **Bill of quantities**: equal items in one row with their quantity and their
  references. Lines in metres (length x parallel lines), other equipment in
  numbers. No results and no loads. An item whose type is not given is not
  joined with others.
- **Widths**: a table can have one column that takes the width the others leave
  (`Column.fill`). In the bill of quantities the common columns so have the same
  width in every table.

### D4. Main graphs

The element with the highest value of each result over the day, two graphs in a
row. Voltage drop and power show all three phases where the power flow is
unbalanced.

### D5. Drawings

- Each sheet fills a page, without its frame and title block, cut to what is
  drawn. The page is the paper of the report, portrait or landscape, whichever
  shows more. If the drawing would be smaller than 70 % of its size, it is A3.
  A drawing is never enlarged. Since ADR 0072 all drawings have one scale.
  Replaced by [ADR 0073](0073-report-drawings-at-full-size-on-their-own-paper.md):
  each drawing at full size on a page of the size of its sheet.
- Node numbers are shown, with an option to leave them out.
- *Results on drawings* prints the chosen results of the results overlay, each
  with a legend.

### D6. One layout for the results overlay

The frontend placed the badges and had its own texts and signs of the states.
These move to the engine: `model/resultoverlay.py` has the states with their
texts and signs, and `symbols/overlay.py` places the boxes and badges on a
sheet. `analysis.overlay` returns the places and the report draws them as SVG.
The frontend keeps only the theme colours.

The earthing overlay followed in [ADR 0072](0072-one-scale-of-report-drawings-and-earthing-drawing.md).

### D7. Earth networks in the engine

What connects to each earth network, the designation of each connection (RB, RE,
RA, PE) and the open ends of return conductors were worked out in the service of
the overlay. The report is part of the engine and may not import the backend
(project rule 6), so this moves to `model/earthnetworkview.py`. Both use it.

### D8. Limits in the rule captions

A rule names the project setting of its limit (`Rule.limit`).
`ruleinfo.shown_caption` puts the value in place of "X" for the messages, the
results overlay and the report. P-01 and P-02 have a limit for each circuit; they
read "within the permitted time", and the schedules list the times.

## Consequences

- The text of the report and the captions of L-03, V-01, P-01 and P-02 change in
  the regression baseline, and the *Reports* page leaves `model.json`. No
  calculated value changes. Approved by the owner and applied on 2026-12-23.
- The voltage unbalance is shown for a single unbalanced power flow only, as a
  time series does not calculate it (backlog C87).
- Phase currents and loading of each phase, and the earthing overlay in the
  report, are not part of this decision.
