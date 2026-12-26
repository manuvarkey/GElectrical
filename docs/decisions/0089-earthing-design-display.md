# 0089. Earthing design: display of outlines, maps and results

- Status: Accepted (owner, 2026-12-26, four reviews), built. No result changes
- Date: 2026-12-26
- Related: [ADR 0080](0080-earthing-design-module.md) (replaces its bullet "Outlines are told apart by
  symbol, hatching and colour"), [earthing design](../architecture/earthing-design.md)

## Context

The owner reviewed the earthing design workbench twice (2026-12-26). The first review found:

- Bold symbol badges, hatching and fills on every outline hid the colours of the maps and of the
  current density.
- A fence was a solid coloured line with crosses, so it looked like an electrode.
- The highest band above the limit was the full danger colour (#b91c1c), with little contrast to the
  electrodes, the contour lines and the text on it (2.3:1 for the ink of the contour lines, 1.25:1 for
  network 1).
- The touch voltage of an outline was shown only while the touch voltage map was on the screen.
- The *3D view* panel held only one check box and the colours of the current density.

The second review, of the first version of this ADR, found:

- The results panel mixed warnings, verdicts and colours in no clear order, and the colours of the
  current density came after the table of the earth networks, away from their verdict.
- The earth currents of a fault were plain text.
- Verdict lines (icon and text in the colour of the result) were built twice.
- Names of the kinds (Building, Equipment) took room; symbols in muted colour say the same.
- A fence as a band took too much room.
- The badge of each earth network repeats what its colour says.
- In the 3D view the ground and the lines of the electrodes covered the colours of the current density.
- The report has the voltages along a line, the workbench had not.

The third review found:

- In the 3D view the name of the x axis lay on its last number, and the tick marks pointed to the
  middle of the ground. The grid was drawn over the elements, and its step did not follow the zoom.
- The 3D view could only show an earthing layout, though other design modules need one too.
- The table of the earth networks, the main result, was at the bottom of the results panel, and the
  checks had empty room.
- The voltages along a line covered the plan, had point markers, and could not be exported or kept
  for the report.

The touch voltage calculation itself was reviewed and needs no change: the touch voltage is
|U metal − U surface| at every point of the map within reach of the metal (1 m, or inside an area).
U metal is the voltage of the earth network, or for isolated metal the average surface potential
along it (ADR 0080 D6). Phasors are subtracted before the magnitude is taken.

The fourth review found, in the dialog of the voltages along a line:

- The lines of the electrodes had no names on the chart.
- Buildings, equipment and areas side by side looked like one shaded stretch.
- The report chart had none of these places, only a sentence.
- The dialog was modal, so the plan could not be used while it was open.

## Decision

### D1. Outlines in a muted look

Outlines are thin lines (1 px) with a faint filling (7 %) and faint hatching (25 %), as building
outlines on a map. Metal connected to an earth network has the colour of that network; other metal
is neutral, and areas to check keep their own colour and a dashed line. Buildings, equipment and
areas have the symbol of their kind in muted colour inside the upper left corner, where it fits, and
a typed name after it (above the outline where it does not fit). The name of the kind is not written.

### D2. A fence is a line with its posts

A fence is a line of 1.5 px with short marks across it for the posts every 2.5 m, when they are at
least 14 px apart. Its name, if typed, is at its start.

### D3. Plain outlines

The ribbon's *View* group has *Plain outlines*: thin neutral lines only, without filling, hatching,
symbols, post marks or names. There are two settings, one for the plan alone (off by default) and
one for the plan with colours of a result over it, that is a map or the current density (on by
default). The button changes the setting of what is shown. Over colours the lines of the outlines
are neutral either way, as the electrodes are already.

### D4. Colours of the bands

The share of the colour against the background is 12 % to 65 % below the limit (35 % for a single
band) and 30 % to 70 % above it (70 % for a single band); before it was 14 % to 90 % and 45 % to
100 %. In the light theme the highest band is now #ce6060 against #b91c1c before; black text has a
contrast of about 5.6:1 on it. The report uses the same values (`BAND_SHARES` in `plan.ts` and
`earthingplan.py`). Over a map each electrode has a line of the background colour on either side,
on the screen and in the report.

### D5. Touch voltage of the outlines without the map

A new job `earthing_design.outlines` works out the highest touch voltage of each outline that is
checked for the earth currents of the layout. It evaluates the surface potential only at the points
of the map that the result needs: those within reach of the metal, and those within two map steps of
isolated metal, from which its voltage is interpolated. The values are therefore those of the touch
voltage map: the same points, the same formula. The library has a new function
`surface_potential_points` for this; `surface_potential_map` now calls it.

The workbench starts the job after a calculation and after each change of the outlines or currents.
While the touch voltage map is shown, its own values are used. The inspector shows the result of the
selected outline at any time, and the summary has a verdict for the outlines. The results are kept in
memory only.

### D6. Current density is a result

*Current density* is a button in the ribbon's *Results* group, next to the voltages. From the plan
it opens the 3D view. The *3D view* panel is removed. While the current density is shown:

- the lines of the electrodes are not drawn, only the pieces of the calculation in their colours;
- the ground has no filling, which from above greyed out everything below it.

The ground has no filling in the plain display either.

### D7. No names of the earth networks on the drawing

The earth networks are known by their colours, which the left panel and the table of the results
explain. The drawing no longer names them; an electrode shows its network in its tooltip. Typed
names of electrodes stay. The legend of the printed plan lists the networks with their colours.

### D8. Results panel in sections

The results panel has, in this order: (1) what needs attention (not calculated, changed layout,
element size, warnings of the layout); (2) the table of the earth networks; (3) the voltage shown,
the source of the currents, its verdict, colours and steps; (4) in the 3D view, the colours and steps
of the current density; (5) *Checks*: the touch voltage of the outlines and the current density,
each a verdict line. Each section is a small component (`earthing-design/results/`), and one gap rule
spaces them.

The current density has its own number of steps, the new layout value `density_steps` (default 8,
like `map_steps`). Files without it get the default when they are read; no migration is needed.

### D9. Verdict lines are one component

`EuiVerdict` (EngineeringUI, `controls`) is a line with a status (pass, fail, warning, information):
an icon and a text in the colour of the status, with optional actions after the text. The results
panel and the inspector use it. The coordination checks keep their own status words, which are
part of a button row.

### D10. Earth currents as fields

The earth currents in the properties of a layout are fields of the property inspector: typed currents
can be changed, the currents of a fault are read-only, as are the earth fault current and the fault
duration for the limits. Only the reason for the fault duration stays a line of text.

### D11. Voltages along a line

*Along a line* in the *Results* group draws a line on the plan (two clicks, A and B). A dialog that
can be resized shows the surface potential, the touch voltage and the step voltage along it, without
point markers, with the limits as dashed reference lines, and with *Export PDF*. The places where the
line meets electrodes are vertical lines in the colour of their earth network, fences grey lines, and
the stretches inside buildings, equipment and areas shaded with their names (`geometry.crossings`);
the read-out of the pointer names them. `EuiSeriesChart` has generic `marks`, `spans`, `symbols` and
reference series for this. The job `earthing_design.profile` works out the surface potential at points about 0.1 m apart
on the line itself (at most 801 points), and the step voltage as the largest voltage to a point 1 m
away in 16 directions. The touch voltage is that of the earth network with the highest voltage at
every point, as in the report; the panel says so. The line is worked out again when the layout or
the currents change, and is gone when another layout is shown.

### D12. Report

The plan of the report follows D1, D2, D4 and D7. Its legend shows the symbol of each kind of
outline, the line of a fence, and the colour of each earth network. Over a map the outlines are thin
lines in one colour, without symbols or names.

### D13. Lines kept in the layout

A line can be kept in the layout under a name (*Keep for the report* in the dialog). Lines are a third
kind of item of a layout, `lines: [{uid, name, points}]`, next to electrodes and outlines: the same
commands add, change, move, copy and delete them with undo (`layouts.ITEMS`), at most 50 for each
layout. A file without lines loads with none; no migration is needed. The left panel lists them;
a click shows the dialog. The plan draws them dashed and muted with their names. The report prints,
after the automatic line through the highest touch voltage, a chart for each kept line with its
limits and the places of the electrodes and outlines along it, and draws the lines on its plan.

### D14. A reusable 3D view

The generic part of the 3D view is `EuiSpaceView` in EngineeringUI (`drawing/space/`, MIT): camera
and projection, turning, moving, zooming and fitting, the ground with its grid and axes, and the
order of the layers. The host gives it the ground area, the depth and height of the content, options
(ground filling, grid, axes, unit, zoom limits, inset) and layers to draw below the ground, above it
and on top. It reports the pointer and clicks; the host finds what lies there. The earthing module
only builds its layers (`spaceDrawing.ts`) and picks its items (`space.ts`).

- The grid is drawn first, so it never covers anything, and its step follows the zoom (lines at least
  14 px apart).
- The axes run along two edges of the ground. Tick marks lie on the ground at right angles to the
  edge; numbers stand upright on the screen beside them, outwards from the area; the name of each axis
  is past its last number. The y axis leaves the shared corner number to the x axis.

### D15. Places on the charts along a line, and modeless graph dialogs

- Each mark (electrode or fence) has its name along the top of its line, in its colour; left of the
  line, right of it near the start of the axis. A name that would lie on the one before it is left out;
  the read-out of the pointer still names it.
- A shaded span has thin dashed lines at its two ends, so that spans side by side stay apart. Its name
  is at the top where it fits.
- The report charts along a line, the automatic one and the kept ones, show the same: limits as dashed
  lines, electrodes in the colour of their earth network, fences grey, spans shaded with dashed ends,
  names over the curves with a white outline (`GraphImage.add_places`). The sentence with the
  distances stays under the charts of kept lines.
  Their legend is in rows under the chart (`graph_params` `'legend': 'below'`), not over the curves.
- When a limit is missing (IS 3043 has no limit for the step voltage), the dialog says why.
- `EuiDialog` has a `modeless` option: no backdrop and no focus trap, so the page stays usable, and
  the title bar moves the dialog. A resized dialog keeps its size when it is moved. The voltages along a line and the graphs of the analysis results
  (`GraphDialog.vue`) use it. With the dialog open, *Along a line* draws a new line, which replaces
  the one shown; the button is pressed only while drawing.

## Alternatives considered

- **Show the result of an outline only with the map (as before).** Rejected: the inspector is where
  a user looks for the result of a selected item.
- **Work out the results of the outlines in the query of the layout.** Rejected: the surface
  potential can take seconds on large sites, and queries run on the owner thread.
- **A fence as a narrow band (first version of D2).** Rejected by the owner: it took too much room.
- **Small squares along a fence for its posts.** Rejected: a square with a line through it already
  marks a vertical plate electrode.
- **No hatching (first version of D1).** Taken back: with *Plain outlines* over colours, faint
  hatching helps to tell the kinds apart on the plan alone.
- **Step voltage along the line from the step map.** Rejected: the line is anywhere, and exact
  points one step away are more accurate than the grid. On the grid points they agree within 5 %
  (test below).

- **Text of the axes lying flat on the ground.** Rejected: unreadable at low angles and from below.
- **Numbered marks with a key under the chart (D15).** Rejected: the reader has to look up each number.
- **Graphs in separate windows of the app (D15).** Rejected: heavier, different in the browser mode
  for development, and the state of the chart would have to pass between windows.

## Consequences

- Rule E-14, the maps, the stored results and the regression baseline do not change.
- The layout has a new value `density_steps` and a new list `lines`; old files load with their
  defaults.
- Extra short jobs run after changes of a calculated layout with checked outlines and earth
  currents, and while a line is shown. On the site of the service tests the outline job took about
  half the time of the touch voltage map.
- A fence connected to an earth network has the colour of that network, like a strip electrode of
  it; the post marks and the thinner line tell them apart.

## Verification

- `test_touch_voltage_of_outlines_without_the_map`: the outline job against the touch voltage map
  for earthed, isolated and transferred metal and an area, with currents with and without an angle:
  same places, values within 1e-9.
- `test_voltages_along_a_line`: the surface potential along a line equals that of the map at its
  points (within 1e-4), the step voltage agrees within 5 % or 0.5 V, the touch voltage is that of the
  network with the highest voltage; the edges of the mesh are found along it.
- `test_saved_lines` (add, change, move, save and open, delete, undo) and `test_report_section` (a
  chart for a kept line with the places along it).
- `test_places_along_x_with_labels_that_fit` (report chart), the chart tests of EngineeringUI (labelled
  marks, edges of spans), the dialog test (modeless, moved by the title bar) and the browser test (a new
  line drawn while the dialog is open).
- Entries in the [validation log](../migration/validation.md).
