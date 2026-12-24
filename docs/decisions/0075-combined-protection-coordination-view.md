# 0075. Combined protection coordination view

- Status: Accepted (owner, 2026-12-23); all stages built by 2026-12-24 (stage 2 is
  [ADR 0074](0074-generic-gg-fuse-curves-by-monotone-interpolation.md), stage 5
  [ADR 0076](0076-selectivity-for-earth-faults.md), stage 6
  [ADR 0078](0078-protection-coordination-in-the-report.md)). **D11 is the present view**; it
  replaces what differs in D4, D5, D6 and D10
- Date: 2026-12-23
- Related: backlog C51, C89, C90, C92, C93;
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0006](0006-charts.md), [ADR 0029](0029-header-bar-and-graph-views.md),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md),
  [ADR 0074](0074-generic-gg-fuse-curves-by-monotone-interpolation.md),
  [ADR 0076](0076-selectivity-for-earth-faults.md)

## Context

The coordination view shows time-current, let-through I²t and cut-off peak as
separate graphs, so the user must line them up by eye. The usual study covers a
whole supply path, for example an HT fuse, a cable, a transformer, an LV breaker,
bus trunking and a feeder breaker. The checks exist in the engine (selectivity,
line protection, transformer damage and inrush), but the view does not show
their verdicts or where along the current they hold.

Two defects were found while reviewing the view:

- **The Is marker is never drawn** (C89). `selectivity_marker` reads the results
  of the live project, but the analysis writes them to its own copy. On
  `sample.gepro` five devices have an Is and no marker is shown.
- **The prospective peak line is too low when curves are referred to a higher
  voltage** (C90). The factor n is taken at the referred current. For 25 kA at
  415 V drawn at 11 kV the line shows 49.9 kA in place of 74.2 kA. Display only.

## Decision

### D1. Two choices in one dialog

| | Separate | Combined |
| --- | --- | --- |
| **Line** | Time, I²t and peak graphs, as today | Time panel, I²t and peak panels, line checks |
| **Ground** | Ground graph, as today | Time panel with ground and line curves, checks of ADR 0076 |

*Separate* keeps the present graphs. *Ground / Combined* is offered when a selected
device has a ground protection curve (stage 5, built 2026-12-24).

### D2. The whole selection is shown

- The time panel is always shown, with every selected element.
- The I²t and peak panels each open if a check among the selected elements uses
  them. The user can switch each on or off.
- All panels share one current axis, one crosshair, one zoom and one legend. A
  device has the same colour in every panel.
- A limit line (k²S², pre-arcing I²t, √2 × Ii min, Ipk) is drawn only over the
  currents where it matters, in the colour of its element, with a short label.
- Selecting a check highlights its elements and dims the others. Selecting it
  again clears this. Nothing is locked to a pair.

### D3. Checks

The checks come from the network, not from the order of the selection. Two
parallel feeders have no check between them. Each check belongs to a group:

| Group | Check | Panels | Verdict from |
| --- | --- | --- | --- |
| Selectivity | Device with the nearest device above it | Time; I²t below a fuse; peak below a breaker with an instantaneous trip | `model/selectivity.py` (P-04, P-05) |
| Protection | Device with a cable or bus trunking | Time, I²t; peak for trunking | L-04, L-08 |
| Protection | Device with a transformer or motor damage curve | Time | T-02, V-02 |
| Inrush and starting | Device with a transformer inrush or motor starting curve | Time | T-03, V-03 |

- The view shows the verdict of the engine. It never works one out itself.
- The panels do not all have to pass. Below 0.1 s the maker's data takes the
  place of the curves, by the method of the upstream device (ADR 0059 §3).
- *Protection* is not called selectivity.
- A check that cannot be made is shown as *Not checked* with the reason, for
  example a three-winding transformer, which has no damage curve.

### D4. Strips

Under the panels, on the same current axis, each selectivity and protection
check has a strip. Strips are listed by group; a group shows its worst result
and opens to its strips, and starts open if it has a problem. Inrush and
starting checks have a status label, no strip.

| Status | Meaning |
| --- | --- |
| Selective | The curves do not overlap, or the maker's data shows selectivity. The method is named |
| Not selective | The curves overlap at 0.1 s or longer, or the maker's data shows that the upstream device can act |
| Not proven | The curves overlap below 0.1 s and there is no maker data |
| Protected, Not protected | Protection checks |

- There is no *marginal* status, because no margin is defined. The read-out
  gives the time, I²t and peak margins as numbers.
- A strip ends at the largest fault of the downstream element, capped at the
  breaking capacity. Is is marked on it.
- Below Ik min the strip is marked *Overload range*. The check still covers it:
  an overlap there is a real problem.
- Status is given by text or pattern as well as by colour.

### D5. Fault range

- Each device has a thin bar from its Ik min to its Ik max. For a selected check
  the panels are shaded over the range of the downstream element.
- A curve is drawn faint above the Ik max of its own device, not of one common
  bus. Dotted and dashed lines keep their present meaning.
- Ik min of a device above a transformer leaves out faults on the other side
  (ADR 0059 A8). The view says so.

### D6. Voltage base

- A *Voltage* list gives the voltages of the selected elements; the user chooses
  the one the axis refers to. It is hidden if there is only one. It serves both
  *Separate* and *Combined*.
- At first *Combined* takes the voltage with the most selected elements, the
  lower one if equal, and *Separate* the highest voltage, as today.
- The choice moves what is drawn, not the verdicts. Labels give the values at
  the element.
- Behind a Dyn transformer the HV device sees a smaller share of an L-G fault.
  Its main curve is at the three phase position. The L-G position is a second,
  faint curve. A selectivity check across the transformer has one strip per type
  of fault.

### D7. Values follow an edit

Changing a curve does not change the fault currents, so the checks can follow an
edit without a new analysis. The backend works them out on a detached copy of
the analysed project that carries the edited curve fields, with the fault
currents of the analysis. It never writes to the live project or to the analysis
results. After any other change the checks are shown as out of date. Which
fields count as curve fields (*In*, *Isc*, *I0* and the trip unit are also
edited in the view) is decided by a test that they leave the fault currents
unchanged.

### D8. Protection path

*Show protection path* on a transformer, line or device selects the path: the
elements up to the nearest clearing device above, and below it down to the next
level of devices. If that level has several devices, the one with the worst
selectivity is taken, else the one with the largest rating. The user can add
or remove elements.

### D9. Where the code goes

- **Engine:** `selectivity.py` gives the status intervals, from the same
  conditions as `selectivity_limit`. A new `model/coordinationstudy.py` collects
  checks, intervals, ranges, panels and read-out values.
- **Backend:** a new query `protection.study`. `protection.coordination` stays as
  it is. The read-out values are sent on a grid of currents, so TypeScript only
  looks them up.
  *As built (2026-12-23):* `selectivity.status_intervals` and `split_range` give
  the intervals; `Selectivity.cases` the comparisons that both the results and
  the study use. The strips name the method, and why a status is not proven: *No
  maker data*, or *Beyond the damage curve*. The study does not depend on the
  rule groups that are switched on. `protection.study` answers with `state`:
  `current`, `edited` (D7), `stale` or `none`.
- **EngineeringUI:** a new component `EuiStackedLogPlot`: one ECharts instance
  with one grid per panel and rows of labelled intervals. It knows panels, series
  and intervals, not protection.
- **App:** the *Combined* mode of the coordination dialog.

### D10. As built in stage 4 (2026-12-24)

- The zoom is on the common current axis only. Each panel keeps its whole range
  of time, energy or peak; *Separate* still zooms both axes.
- The groups of checks are a list beside the graph, with verdicts and reasons.
  An open group shows its strips under the panels. A check can be selected in the
  list, on its strip, or with the bracket keys.
- The fault range of each device (D5) is a thin bar under the strips.
- *Overload range* is underlined on the strip and its limit is in the strip's name.
- *Protection path* (D8) is a command on the Analysis tab. It selects the path on
  the drawing and opens the combined view. It works without an analysis; the device
  below is then the one with the largest rating.
- `protection.coordination` takes the voltage (`base`) and answers with the
  `voltages` to choose from. `protection.study` gives the currents over which a
  limit is used (`levels`). `protection.path` gives the path.
- The view opens in the mode used last, *Separate* the first time.
- *Ground / Combined* came with stage 5. The PDF export of the view has the panels and strips
  as shown.

### D11. Changes after review (owner, 2026-12-24)

These replace the parts of D4, D5, D6 and D10 that differ.

- **Bars:** one low bar for each check, its name (*Q1 → T1*) on the left and all else
  in the tooltip. A tick, a cross or a question mark says what holds. Grey parts,
  *< Itrip* and *> Ik max*, are outside the check. The second bar behind a transformer
  is named *L-G*. The bars of the fault range of each device are gone; the tooltip has
  the values.
- **Selected check:** *Ik min*, *Is* and *Ik max* are lines with a badge on the axis. The
  range is tinted in the colours of the bar, each part on the graph that decides it
  (`panel` of an interval, from the engine). The side of the limit where the element is
  damaged, or where the device must not trip, is hatched. If the L-G fault behind a
  transformer is the worse one, the curve for it is the strong one.
- **Limits:** k²S² of a line and Ipk of bus trunking are drawn over the whole range of
  their check, with or without let-through data. The damage curve of a line ends at
  0.01 s, and k²S² takes its place for faster clearing (IEC 60364-4-43 434.5.2). The peak
  graph opens when there is bus trunking, as rule L-08 checks it. The time graph and the
  damage curves are not extended below 0.01 s.
- **Lines:** starting curves have a long dash, prospective values are thin grey lines,
  marker lines are thin and translucent. Points are shown on damage, starting and
  let-through curves, which have few; not on trip bands, which are fitted.
- **Hidden curves:** the legend, the *Curves* list and the read-out use one state. A
  hidden curve stays in the legend.
- **Names of limits** (*k²S² W2*, *Ipk W5*) are badges on the left axis; the value is in
  the read-out.
- **Side pane:** the reason of a verdict is in the tooltip of its check. A heading has no
  status, only a dot if it is closed and has a problem. The notes are in a help popover.
- Both views share these marks (`logLogMarks.ts` in EngineeringUI).

## Stages

Each stage is its own branch and review.

| Stage | Content | Results change? |
| --- | --- | --- |
| 1 | Defects C89 and C90, with tests | No; two displayed items corrected |
| 2 | gG curves, ADR 0074 | **Yes**, needs approval |
| 3 | Engine: intervals, checks, ranges; `protection.study` | No |
| 4 | `EuiStackedLogPlot` and *Line / Combined*, protection path, follow an edit | No |
| 5 | L-G selectivity, ADR 0076, and *Ground / Combined* | New results |
| 6 | Combined graph in the PDF report (C51), [ADR 0078](0078-protection-coordination-in-the-report.md) | Report content |

Stages 1, 3 and 4 do not depend on stage 2. Doing it before them means that the
new tests are written on the final curves.

## Alternatives considered

- Lock the view to one pair at a time: rejected by the owner. A study covers a
  whole path.
- Require time, I²t and peak to pass together: wrong. Only one method applies to
  an upstream device, and pairs that are selective would fail.
- A selectivity strip for device and cable: it checks protection, a different
  question, and is a group of its own.
- One Ik max for the whole selection: wrong for elements at different levels.
- Three linked charts: three zooms and exports to keep in step.

## Consequences

- None of the 17 device pairs with a result in `sample.gepro` and
  `tests/projects/` (without `edge/`) has let-through data. A project with such data is needed to
  test the I²t and peak panels and *Not proven*.
- `Selectivity.result` has one *Is* per device. The intervals show more, for
  example an overlap that ends again at a higher current. The verdict and Is
  stay those of `selectivity_limit`.
- A strip can show more than the verdict: Is of a pair that is *Not selective* can lie above
  the start of a narrow overlap (C96), an open point of the engine, not of the view. Rule L-04 passed a line
  beyond the end of its damage curve; since [ADR 0077](0077-line-rule-beyond-the-damage-curve.md)
  it is *Not checked* there, where the strip says *Not proven*.
- The line checks do not see an upstream ground release. The checks of ADR 0076 do.
  The *Line* choice says in its tooltip that it covers the line protection.

## Verification

- Intervals against `selectivity_limit` for every pair of the projects and every
  hand-worked pair of `test_selectivity.py`: the first current that is not
  selective is Is, and the verdicts agree.
- Verdicts of the view equal those of the rules check.
- A transformer path (HT fuse to LV feeder, Dyn) checked by hand on both voltage
  bases, for three phase and L-G faults.
- An edit in the view gives the same checks as saving it and analysing again.
- Regression baseline unchanged by stages 1, 3 and 4.
- EngineeringUI stories (both themes, keyboard, axe) and an e2e test. Time to
  redraw after an edit measured on the largest sample.
