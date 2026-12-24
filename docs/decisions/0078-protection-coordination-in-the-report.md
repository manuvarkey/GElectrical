# 0078. Protection coordination in the PDF report

- Status: Accepted (owner, 2026-12-24), built 2026-12-24. Baseline of the report text approved
  and applied the same day
- Date: 2026-12-24
- Related: backlog C51; [ADR 0075](0075-combined-protection-coordination-view.md) stage 6,
  [ADR 0070](0070-report-content-model-sections-and-typed-rule-results.md),
  [ADR 0071](0071-report-schedules-drawings-and-shared-overlay-layout.md),
  [ADR 0076](0076-selectivity-for-earth-faults.md)

## Context

The report has the selectivity results in a table and no coordination graph. The combined
view (ADR 0075) shows a selection of the user. A report has no selection, and one graph of
all devices of a network cannot be read.

## Decision

### D1. One figure for each upper device

A figure shows one device with every device, line, transformer and motor below it that it is
checked with. So each check of the network is on one figure, and none is missing or shown
twice. An HT fuse has the transformer, the LV breaker and the cable or trunking between them
on its figure; a main breaker has its feeders.

- The figures run from the supply down.
- More than 8 elements below a device make several figures.
- A device that protects only lines, without a failed check, has no figure. The section
  names these devices, and those of them with a line that could not be checked. The option *All final circuits* shows them.
- A pair with a ground release or an RCD has a second figure for earth faults, with the
  ground and the line curves (option *Earth fault figures*, on).

### D2. The figure and its table

- The figure is the combined view on paper: time, I²t and peak graphs on one current axis,
  the last two where a check uses them, and a bar for each check with tick, cross or question
  mark. Hatched protection curves, limits as badges on the axis, pale above Ik max.
- Elements with the same curves (equal feeders) are drawn once, with one name entry. The curve
  is pale above the largest Ik max of them.
- Below it a table: check, element, result, Ik min, Ik max, Is, and the reason. What the
  view shows in tooltips must be in words on paper.

### D3. Section

*Protection coordination*, after *Schedules*, on by default like every section (ADR 0071 D1).

### D4. One source

- The checks are those of `coordinationstudy.study`, the curves those of
  `coordination_dataset`, as in the view. The report calculates nothing.
- What both show in words comes from the engine: the name of a group, the verdict and its
  reasons (`group_label`, `verdict`, `reasons` of a check) and the short names of the limits
  (`symbol` of a graph item). So view and report cannot differ.
- An item is told by its role, never by its title. The k²S² of the protective conductor has
  the role `withstand-pe`, as these checks do not use it.
- The layout exists twice: `combined.ts` for the interactive graph, `coordinationgraph.py`
  for the SVG. They place the same data; neither decides a status. A change of the layout
  (second curve for an L-G fault, range of the axes, limits) must be made in both.

## Alternatives considered

- One figure for each protection path from supply to load: the upper devices would be on many
  figures, and the same check would be printed again on each.
- One figure for each pair: many pages, and the grading over several levels is not seen.
- Selections stored by the user: more to set up and to keep up to date. Can be added later.
- The chart library in the export: the report is part of the engine and must work without the
  application (project rule 6).

## Consequences

- `report.txt` in the regression baseline gets the section for the projects that have checks.
  No result, rule or curve moves.
- About one page for each figure. `sample.gepro`: 4 figures.
