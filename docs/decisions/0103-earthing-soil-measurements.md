# 0103. Earthing design: soil measurements and the table field

- Status: Accepted (approved by the owner on 2026-12-31, including the points under *Decided points*)
- Date: 2026-12-31
- Related: part 2 of the inputs of [ADR 0102](0102-earthing-soil-in-two-layers.md); [ADR 0080](0080-earthing-design-module.md),
  [ADR 0100](0100-earthing-library-as-a-dependency.md)

Backfill is part 3 ([ADR 0104](0104-earthing-backfill.md)).

## Context

The two soil layers of a layout come from a measurement with four pins (Wenner). Until now the user had to find them outside the program.
The library `earthing` has `apparent_resistivity` and `Soil.from_measurements`. The readings need a table that can be filled by hand and from a spreadsheet;
the property inspector had none.

## Decision

**D1. Readings belong to a layout.** `measurements` of the layout record holds `values` (`reading`: Resistance or Resistivity; `pin_depth`; `conditions`, free text for the date and the condition of the soil), `readings`
(`use`, `spacing` and the measured value, at most 100) and `used`, the soil values that were taken from them. Only what was measured is stored; the other
value is calculated. Readings that are off are stored too. Copying a layout copies them. The schema of the module stays 1, and
the geometry hash does not contain them, so no stored solution becomes out of date. If *Readings are* is changed, the stored readings are converted
(six digits), so that they stay the same readings.

**D2. One place for the fit.** `design/earthing/measurements.py` (`evaluate`) gives the soil, the curve, the differences, the messages and the notes. The window, the report and
MCP all use it. The soil is rounded to four digits directly after the fit, so that the curve and the differences belong to the values that are shown and used.

**D3. What the fit does.** The library minimises the sum of the squares of ln(curve/reading), so the relative differences count and every reading counts alike. It needs three different
spacings. It tries ratios of the resistivities up to 100 and depths from half of the smallest to the largest spacing. The window says this in plain words, always shows the largest
difference, and never calls a fit good.

**D4. Pin depth.** It is used only for the message that pins are deeper than a tenth of a spacing. The resistivity is 2πaR (IEEE 80, Eq. (45)).
Eq. (44) takes a pin as a point at the depth of its tip. A calculation of driven pins as lines shows that this is less accurate than Eq. (45):

| Depth / spacing | Error of Eq. (45) | Error of Eq. (44) |
| ---: | ---: | ---: |
| 0.05 | −0.15 % | +0.29 % |
| 0.1 | −0.58 % | +1.1 % |
| 0.2 | −2.2 % | +4.2 % |
| 0.3 | −4.7 % | +8.5 % |
| 0.5 | −11 % | +17 % |

A depth of 0 means *not given*, so no depth is assumed.

**D5. Messages.** Each states a fact that can be explained:

- fewer than three different spacings: no result;
- pins deeper than a tenth of a spacing, with the spacings;
- both layers less than 10 % apart: use one value. The resistance of any earth is between those in uniform soil of either layer, so it changes by less than that;
- a value at the end of the range that is tried: the real layer can be thinner or deeper, or the contrast larger;
- the largest spacing used is smaller than the longer side of the area of the electrodes: both lengths are stated, as information without a verdict. Readings say less about the soil
  deeper than their spacing. No limit for the ratio could be confirmed in IEEE 80 or IEEE 81. [Southey and Dawalibi](https://www.sestech.com/pdf/161_short%20pin%20spacing%20paper.pdf) write that the
  largest spacing needed is not easy to state; [Kherif et al. (2024)](https://orca.cardiff.ac.uk/175168/1/FINAL%20VERSION%20%28POST%20PRINT%29.pdf) found the lower layer up to 45 % different with short spacings.

The window has a field for the date and the condition of the soil. Its tooltip says that wet soil can make the earth look better than in the dry season. No correction factor is applied.
The difference of a reading is 100 (reading − curve)/reading: + means that the reading is above the curve.

**D6. No message "does not show two layers clearly".** The approved design asked for one only if it can be explained and is backed by a check. Tried on 160 random soils with 4 to 6 readings and 3 % noise, each
reading then moved by 5 %: of the 146 cases without a warning of the library, 21 still moved a value by more than a factor of three, and many of the 14 with a warning hardly moved.
No simple definition separated them. The window has a permanent note instead: several soils can fit, and switching readings off shows how much the result depends on them.

**D7. Commands.** `earthing_design.set_measurements` replaces the values or all readings, `earthing_design.use_measurements` sets *Two layers* with the three values; each is one undo step. All wrong
cells are reported together (`details.errors`). If a soil value is changed by hand, or the readings change, the design data says so; the program never changes the soil by itself.

**D8. Table field.** The property inspector has a new field type `table`. Python describes the columns like fields (`Value.column`) and gives the rows.

- After one edit, one paste or one switch of a column the inspector emits `rows` with all rows. It does not validate. Errors come back by `code[row].column` and are shown at the cell, where the typed text stays.
- The last row is always empty, to type or paste a new row in; *Add row* goes there. An empty row is never sent. Each other row has a button that removes it, by mouse or keyboard.
- A row that is off is grey and locked; a wrong value in it can still be corrected.
- With a height given by the host (`--eui-table-field-height`) the rows scroll below fixed headings, and *Add row* stays in view. The measurements window does this so that the chart and the soil stay visible. The chart takes the height that is left beside the table, and both follow the size of the window.
- A new row is sent when its numbers are filled in, so an unfinished row is not an error.
- Pasted numbers with commas only are read with decimal commas, and a message says so with an example. With commas and points together, or two commas in a number, nothing is pasted and the message says why.
- Typed commas are not converted: the host refuses them, with a hint.

**D9. Chart.** `EuiLogLogPlot` can draw separate points (`symbols`, filled or hollow) and label an axis at 1, 2 and 5 (`fineLabels`). The charts of the report can draw hollow points.

## Alternatives considered

- **Keep the points table of strips and outlines and extend it.** It has two fixed columns and no adding, pasting or errors, so nearly all of it would be new. It can move to the table field later:
  Python describes X and Y as columns with the least number of rows, the inspector gets the points as a field, `earthing_design.set` reports its errors by cell, and a new point needs a place in the
  middle of the table (the field adds at the end only).
- **Finding the soil in a job.** The fit has a fixed number of steps. It takes about 0.5 s for usual readings, and up to 3.5 s was measured for random ones on a fully loaded machine. The last results are kept, so a job would only add code.
- **A quality mark for the fit.** See D6.

## Consequences

- No result of an existing project moves.
- Older development versions ignore the readings and drop them on save.
- Backfill can use the table field.

## Decided points

The owner approved these on 2026-12-31:

| Point | Decision |
| --- | --- |
| Pin depth in the calculation | Only checked (D4) |
| "Almost equal" | Below 10 % |
| Largest spacing against the size of the layout | Information with both lengths, no limit |
| Readings that do not show two layers clearly (D6) | No warning, only the permanent note |
| Step voltage | It is always checked, worked out in the background after each change |

## Verification

Own series of images, both signs of the contrast, noise, three published examples and cases with several solutions: `tests/engine/test_earthing_measurements.py` and the
[validation log](../migration/validation.md).
