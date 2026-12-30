# 0099. Corrections of results that could be wrong

- Status: Built 2026-12-30. The moved results wait for the owner's approval; `tests/baseline/` is not updated yet
- Date: 2026-12-30
- Related: step 2 of *Current order* in the [backlog](../backlog.md): C169, C40, C101, C96, C36, C37, C38, C99, C125, C86, C108, C162. Changes parts of
  [ADR 0056](0056-line-data-temperature-armour-return-and-defaults.md), [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0067](0067-network-graphs-results-overlay-and-drawing-modes.md), [ADR 0084](0084-generator-earth-faults-and-neutral-impedance.md),
  [ADR 0086](0086-multiphase-zone-solver.md), [ADR 0095](0095-transformer-taps-in-the-load-flow.md) and [ADR 0097](0097-first-release-clears-an-earth-fault.md)

There are no new fields, settings or models. The moved values are in the [validation log](../migration/validation.md).

## 1. Second earth fault of an IT system (C169)

**Wrong before.** Two earth faults in two circuits below the same device add up to 0 in it. An earth fault release or RCD does not trip, but E-17 and E-18 counted it, so they could pass wrongly.

**Now.** An earth fault release or RCD counts for the second fault only if the device feeds one circuit (`NetworkTopology.feeds_one_circuit`): one load or transformer, or one line with nothing at its end.
Otherwise the line curve decides, and an RCCB is passed over, so the device above has to clear the fault.

L-04 keeps the line curve in all cases. This is on the safe side, and one function for both is not needed for a right result.

## 2. Temperatures of custom geometry cables (C40)

**Wrong before.** Types 6, 7 and 8 of *Line (Custom Geometry)* are cables, but started with 70 and 200 °C, the values of a bare conductor. For XLPE the smallest fault current was up to about 10 % too high.

**Now.** Ti and Tf follow the line type and the insulation: 70 / 160 °C for PVC, 90 / 250 °C for XLPE/EPR. Types 7 and 8 are XLPE. A pair that the user entered stays when the type is changed.

**Stored projects.** `migrate_line_data` changes a cable only if it has exactly 70 and 200 °C. No insulation has this pair.

- A user who entered 70 and 200 on purpose cannot be told apart, and gets the values of the insulation each time the file is opened.
- A file of type 6 without a chosen insulation counts as PVC, the stored default.
- An XLPE cable with 70 / 160 °C in a file stays, as the user may have entered it.

## 3. Isolated neutral beside an earthed source (C101)

**Wrong before.** The zero sequence impedance of a transformer with an *Isolated* neutral counted as a path to earth. With two equal transformers, one earthed, the L-G current was 49.42 kA in place of 38.05 kA.

**Now.** Such a transformer gets a vector group with an open star point for the zero sequence network, a public setting of pandapower. Grids and generators with an isolated neutral get no zero sequence path in the same way.

*Isolated* means that the star point carries no current. If it is joined to the neutral bar of an earthed source, enter *Solid* and the same earth network.

## 4. Search for the selectivity limit (C96)

**Wrong before.** The search went up in steps of 5 % and passed over a narrower overlap of the curves. Is was then too high.

**Now.** The search looks at each point of the curves as well, with the function that the coordination view uses (`split_range`). There is one search in place of two.

## 5. A message in place of a load flow that is not possible (C36, C37, C38, C99, C125)

| Element or case | Before | Now |
| --- | --- | --- |
| Impedance, inductance, Ward, XWard or three-winding transformer in the unbalanced run | Error of the program, or a Ward left out | Balanced run. A message names the elements |
| Vector groups other than Dyn, YNyn and Yzn in the unbalanced run | The same, if a circuit has one or two phases | The same message in every run |
| Impedance, inductance, XWard or three-winding transformer in the line to ground short circuit | Error of the program | The analysis stops with a message that names the elements and says how to get the other results |
| XWard with an impedance of 0 | Error of the program | Error in the diagnostics |
| No solution of the load flow | Error text of pandapower | Message in plain words |
| On-load tap changer in the unbalanced run or time series | General note in the dialog | Message with the transformers whose tap stays |
| Diversity factor of a busbar that feeds a load only in part (ring, sources in parallel) | General note in the dialog; the factor was applied | The factor is taken as 1, on the safe side. A message names the busbars |
| Generators in the unbalanced run | Message, no wrong value | Not changed |

`NoResult` is the error for a result that cannot be given. Its text is shown as it is, with the elements to click. The general notes in the analysis dialog and the report are removed.

## 6. Library items of 110 kV and above (C86, C108, C162)

Taken out: 8 transformers, 2 three-winding transformers, 14 overhead lines and 4 cables. They had no vector group, or values that do not fit together, and nobody needs them for LV and MV networks.
The library of three-winding transformers has no items now. A [user library](0088-equipment-library-sources-and-user-items.md) can still add some. The category *Overhead 10 to 110kV* is now *Overhead 10 to 20kV*.
Projects keep their values, as they do not read the library again.

## Alternatives considered

- **C169: follow both faults to the devices.** Exact also where a device feeds several circuits and the faults are known, but every pair of circuits would have to be checked.
- **C36: stop the analysis** in place of a balanced run. The program already runs balanced for circuits with one or two phases, so one rule holds for both.
- **C36, C37, C99: new models.** Not in this phase.

## Known limits

- C99: no unbalanced load flow with generators beside circuits with one or two phases. No unbalanced load flow or line to ground fault with impedances, XWard and three-winding transformers.
- A Ward or impedance that is out of service also leads to the balanced run.
- With the diagnostics switched off, an XWard with an impedance of 0 still stops with an error of the program.
