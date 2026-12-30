# 0067. Network graphs, results on the drawing, click to drop, and the neutral as PEN

- Status: Built 2026-12-23 on `claude/network-export-ui-improvements-29b8be`,
  requested by the owner. The baseline update for the new line input (D1) was
  approved by the owner and applied on 2026-12-23
  ([regression baseline §6.1](../migration/regression-baseline.md#61-pending-baseline-update-current))
- Date: 2026-12-23
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md) (earthing
  overlay), [ADR 0047](0047-earth-networks.md) (earth networks),
  [ADR 0066](0066-fault-places-and-grid-earthing.md) §8,
  [backlog](../backlog.md) C79

## Context

- The generic line and bus trunking could not use their neutral as protective
  conductor, so they could not be used in a TN-C installation. The *PEN* line
  symbol of the generic line changed the drawing only.
- The analysis export had a graph of the pandapower network made by pandapower
  itself: all elements look alike and it loads its script from the internet.
  Nothing showed the earth network.
- An element was moved by dragging and dropped when the button was released, so
  a small slip of the mouse moved elements by accident.
- The description of the insert mode was one paragraph in the inspector. It was
  not seen with the *Results* tab in front or the panel hidden, and there was
  none while pasting or moving.
- Results were read one element at a time in the inspector.

## Decisions

### D1. *CPE Conductor* of the generic line and bus trunking

Both types get the input `cpe`: *Separate (PE, armour or screens)*, the
default and the meaning of every existing file, or *Neutral (PEN)*.

| With *Neutral (PEN)* | Generic line | Bus trunking |
| --- | --- | --- |
| Earth fault loop | R0n, X0n and C0n take the place of R0g, X0g and C0g | Rn and Xn take the place of Rpe and Xp-pe |
| Return conductor | Connected at both ends | Connected at both ends |
| Thermal rating of the CPE | As before | Phase Icw 1 s, reduced by R/Rn where the neutral is smaller |
| Rules | E-21 checks that the system is TN-C | The same |
| Inputs that no longer apply | Hidden | Hidden |

The line symbol follows the choice. An old file that shows the *PEN* symbol
keeps its calculation (separate conductor), since the symbol never said more.

Rule E-04 (least section of a PEN) needs the section of the neutral, which
neither type has. It does not apply to them; the user checks it.

### D2. Two network graphs

`reports/networkgraphs.py` builds the graphs, `reports/graphpage.py` draws them
as one web page without any outside files.

- **Power network** (`network.html`, `export.network_html`; replaces the page
  of pandapower). A symbol and colour for each kind of element, captions with
  the main values, a tooltip with the inputs and results, a legend, and the
  pandapower tables below.
- **Earth network** (`earth_network.html`, `export.earth_html`). The protective
  conductors with their impedance, the neutral points of grids, transformers
  and generators, the earth networks with their resistance to earth, and the
  earth links.

Both are in the analysis export folder and on the *Analysis* ribbon. The
values come from the pandapower network and the return path model of the run;
nothing is worked out again for the graph.

### D3. Results on the drawing

The *Results* overlay shows one result at a time: voltage drop, unbalance,
loading, line losses, current, short circuit levels, breaking capacity,
selectivity, disconnection time, earth potential rise, fault voltage,
overvoltage, and the rules check (all rules or one group).

- The query `analysis.overlay` returns the values, the limit of each value and
  its state (`model/resultoverlay.py`). The frontend judges nothing.
- A limit is one the application already uses: a project setting, a rating or
  a permitted value among the results. *Near* means above 80 % of the limit. It
  draws attention and is not a rule.
- Without a limit the values are shown in five equal steps of one colour.
- Each state has a sign as well as a colour. Values that need attention come
  first in the list; a click shows the element or node.
- A value that is missing is shown as missing, with the reason, never as good.
- Results that are out of date are not shown.
- The earthing overlay and the results overlay replace each other, as both
  colour the elements.

### D4. A drag picks up, a click drops

Dragging an element picks it up. It follows the pointer after the button is
released, and a click drops it. Escape or a right click leaves it where it
was. An element dragged out of the palette behaves the same way. This changes
B10 of the feature inventory. The move itself is the same command with one
undo entry.

### D5. Mode panel over the drawing

While inserting, pasting or moving, a panel over the drawing lists the mouse
actions and keys that work in that mode, one per line, with a *Cancel* button.
For an insert it also holds the properties that can be set beforehand (B03),
which leave the inspector. It can be collapsed, and stands at the lower right,
where the title block is.

### D6. Neutral data of the generic line library

Owner, 2026-12-23. With a PEN the fault loop uses R0n and X0n, and
R0n = R + 3·R of the neutral. The LV items of `line.csv` had R0n = R0g = R, a
return conductor without resistance, so the fault current was too high.

- **NAYY 4x50, 4x120, 4x150**: R0 = 4·R and X0 = 4·X for R0n, X0n, R0g and
  X0g, as IEC LT cables with four equal cores. The fault loop of the cable goes
  from 0.657, 0.262 and 0.247 to 1.295, 0.478 and 0.446 Ohm/km.
- **0.4 kV overhead lines**: each of the four items becomes two, in two
  categories. The conductor spacing follows from X and the conductor diameter.
  - *3 wire*: R0n and X0n 10000 Ohm/km (no neutral, as `LV Line`); R0g and X0g
    the earth return (Carson) at 50 Hz and 100 Ohm.m; D the mean spacing of the
    phases. With *Return conductor* set to *Not connected* the line works the
    earth return out from D and the project's soil resistivity and frequency.
  - *4 wire*: neutral of the same size, conductors in a vertical row at equal
    spacing with the neutral at one end: R0 = 4·R, X0 = 4·X + 0.138 Ohm/km
    (50 Hz); D the mean distance from the phases to the neutral. R0g and X0g
    have the same values, so the loop is right with either CPE choice.
- The library does not set *CPE Conductor* or *Return conductor*; the category
  name says what to choose.
- Rule E-30 warns of a generic line with a PEN whose R0n is not above R.

Lines already drawn keep their stored values.

- **Overhead lines of 10, 20 and 110 kV** (24 items): 3 wire values, worked out
  as for the 0.4 kV *3 wire* items. The spacing comes to about 1.0 m, 1.4 m and
  4.0 to 5.9 m. Earth wires are not included. The fault loop goes for example
  from 0.859 to 1.012 Ohm/km (48-AL1/8, 20 kV).
- **Overhead lines of 220 and 380 kV** (4 items): not changed, they still have
  R0g = R and no earth return. Their X is that of twin (220 kV) and quad
  (380 kV) bundles, while R and Imax are those of one conductor. *All lines of 110 kV and above
  were taken out with [ADR 0099](0099-results-that-could-be-wrong.md).*
- **Check that the stored values are for single conductors.** R agrees with the
  wires of one conductor (EN 50182) within 0.1 %, 1.4 % for 679-AL1/86. X and C
  up to 110 kV both give a possible spacing for one conductor and none for a
  bundle. The source of the values (pandapower, from Heuck) says the same:
  single at 110 kV, twin at 220 kV, quad at 380 kV.

## Alternatives considered

- **Mode panel in the side panel, shown when needed.** The side panel would
  open and close by itself and move the drawing under the pointer.
- **Several overlays at once.** The colours and badges would cover each other.
- **Limits chosen in the overlay.** They could differ from those of the rules
  check, and two answers for one element are worse than one.
- **Keeping pandapower's graph.** It cannot show the earth network, and needs
  an internet connection to open.

## Consequences

- Project files get one more input for the two line types. Old files load with
  the default, and no result changes.
- The export folder has one more file.
- Elements need one click more to move, and are no longer moved by accident.

## Later options

Not built; candidates for the overlay or the ribbon:

- the fault current path of one chosen fault, drawn on the diagram,
- the let-through energy I²t of a cable in % of what it withstands,
- the hour of the highest value in a time series,
- a comparison of two runs.
