# 0102. Earthing design: soil in two layers

- Status: Accepted (owner, 2026-12-31), with the size limit (D6)
- Date: 2026-12-31
- Related: adds to D5 and D7 of [ADR 0080](0080-earthing-design-module.md); [ADR 0081](0081-soil-coupling-of-earth-networks.md),
  [ADR 0089](0089-earthing-design-display.md), [ADR 0100](0100-earthing-library-as-a-dependency.md)

Part 1 of the new earthing inputs. Soil measurements (part 2) and backfill (part 3) follow after a review by the owner.

## Context

Soil often has a resistivity that changes with depth. Taken as uniform, the resistance of an earth can be wrong by more than a factor of two,
in both directions. The library `earthing` calculates soil with two level layers since 3.0.0.

## Decision

**D1. Inputs.** *Soil resistivity from* of a layout has a third choice, *Two layers*, with the resistivity of the upper layer (`rho_upper`),
of the lower layer (`rho_lower`) and the depth of the upper layer (`layer_depth`). Both resistivities start at 100 Ω·m, so that no difference is
assumed that nobody measured; the form then says that the soil is uniform. `rho` stays the value of *Own value*.
The soil of the project stays uniform, as the line impedances use it.
The schema of the module stays 1: it is not released yet, and old records are read as before.

**D2. One place for the soil.** `layout.soil(project, layout)` gives the `Soil` of the library, and everything takes it from there:

| Use | Soil |
| --- | --- |
| Resistances, currents, maps, voltages along a line, isolated metal, check with elements twice as long | Both layers, through the library |
| Soil coupling in the network analysis (ADR 0081) | Both layers, as it uses the stored matrix **R** |
| Permissible touch and step voltage of IEEE 80 | Upper layer: people stand on it |
| Permissible touch voltage of IS 3043 / IEC 61936-1 and ENA TS 41-24 | Does not depend on the soil |
| Permissible current density (IS 3043, ENA EREC S34) | The layer of each part of the electrode (D3) |
| Hash of the geometry | All three values. For uniform soil the hash is the same as before, so stored solutions stay valid |
| Element size | Does not depend on the soil. The library also divides rods and conductors where the layers meet |
| Line impedances with earth return | Project value, uniform |
| Formulas for a first estimate | The application has none |

*D3 is replaced by [ADR 0105](0105-current-density-at-the-metal-and-in-the-soil.md) (proposed): a part shorter than 1 m is judged over 1 m.*

**D3. Current density.** Changed 2026-12-31. The part of an electrode in each layer, its current divided by its surface there, is checked against the limit of that layer, and the worst part counts.
The current gathers in the layer that conducts better. The standards state the limit for a whole electrode, so checking each part is the stricter reading.

The first rule compared the average of the whole electrode with the lower of the two limits. It was meant to be on the safe side, but was not always: with only a short part in the better layer,
that part can be far above its limit. In other cases it was too strict. Rods of 20 mm with the top at 0.5 m, IS 3043, 1 s:

| Electrode | Soil (Ω·m, Ω·m, m) | First rule | Upper part | Lower part |
| --- | --- | ---: | ---: | ---: |
| Rod 3 m, 100 A | 450 / 100, 3.0 | 531 against 357 A/m², 149 % | 87 % | **216 %** |
| Rod 2.8 m, 100 A | 450 / 100, 3.0 | 568 against 357 A/m², 159 % | 106 % | **285 %** |
| Rod 3 m, 50 A | 1000 / 100, 3.14 | 265 against 239 A/m², 111 % | 46 % | **184 %** |
| Rod 6 m, 100 A | 103 / 462, 3.14 | 265 against 352 A/m², 75 % | **62 %** | 31 % |
| Corner rods 6 m of a 20 m grid, 500 A | 1000 / 100, 3.14 | 190 against 239 A/m², 79 % | 10 % | **42 %** |

A calculation without images agrees within 3 %. The element size matters little: 5 to 80 pieces move the lower part of 0.36 m by 1.7 %, one of 3 cm by 4 %.
Known limit: the end face of a rod is left out of its surface. For a part shorter than about its diameter the value is therefore far too high, and the depth of a soil layer is not known that closely either.

The solution of a layout with two layers therefore also stores the current and the surface of each part (`layers`), from `current_density()` of the library. Solutions of development versions
without it count as out of date. Uniform soil gives the same values, bit by bit.
In the colours of the 3D view red starts at the lowest limit of the layers that the electrodes reach.

**D4. Plates.** The library cannot calculate a vertical plate that reaches both layers. The layout shows a warning, and the calculation stops with a
message that names the plate. A plate that ends exactly where the layers meet counts as well, because rounding decides there.

**D5. Drawing field.** The property inspector of EngineeringUI has a new field type `drawing`, and each field can have a `message` (`EuiVerdict`).
Python describes the drawing in the layer format of the schematic symbols (`symbols/scene.py`), with colour roles (*tones*) and no colours or markup. New tones are `area-1`,
`area-2` and `series-1` to `series-8`. `scene.model_layers` and `text_items` work without a network element.
The new component `EuiDrawing` (MIT) draws it. The report draws the same data with `scene.layers_svg`.
First use: the section through the soil (`design/earthing/soilsection.py`) with both layers, their values and the electrodes.

**D6. Size limit.** The time grows with the number of images that the library adds up for each element: 2 in uniform soil, 70 for a ratio
of the resistivities of 4.5, 150 for 10, 1454 for 100. It does not depend on the depth. The limit is therefore **500,000 images of all elements together**, beside the 12,000 elements of before:

| Ratio of the resistivities | Images | Most elements |
| ---: | ---: | ---: |
| 1 (uniform) | 2 | 12,000, as before |
| 2 | 30 | 12,000 |
| 4.5 | 70 | 7,142 |
| 10 | 150 | 3,333 |
| 30 | 438 | 1,141 |
| 100 | 1,454 | 343 |

Measured at this limit (4 cores, square mesh, 80 m x 80 m; the solve includes the check with elements twice as long):

| Ratio | Elements | Images | Solve | Step voltage map, 32,761 points | Peak memory |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 300 | 1,454 | 2 s | 60 s | 0.14 GB |
| 10 | 3,165 | 150 | 15 s | 82 s | 0.25 GB |
| 4.5 | 6,896 | 70 | 37 s | 73 s | 0.85 GB |

The map takes longest: its time follows elements x images x points, so the largest map (60,000 points) takes about 1.8 times as long, some 2.5 minutes. It runs as a job
that can be cancelled.

*Update 2027-01-01:* with version 3.3 of the library ([ADR 0100](0100-earthing-library-as-a-dependency.md)) the time of a map hardly depends on the number of images. At this limit (ratio 10, 3,312 elements) the solve takes 4 s and
a map of 60,025 points 16 s.

*Update 2027-01-01, approved by the owner (C192):* the limit is now **1,500,000 images of all elements together**, three times as high. Most elements: 12,000 up to a ratio of about 8, 10,000 for 10, 3,424 for 30,
1,031 for 100. Measured with library 3.3.0 on 4 cores (mesh of 80 m x 80 m, map of 60,025 points):

| Ratio | Elements | Images | Solve | Step voltage map | Peak memory |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 (uniform, for comparison) | 11,809 | 2 | 29 s | 21 s | 2.3 GB |
| 8 | 11,809 | 122 | 39 s | 28 s | 2.3 GB |
| 10 | 9,960 | 150 | 29 s | 24 s | 1.6 GB |
| 30 | 3,384 | 438 | 6 s | 16 s | 0.23 GB |
| 100 | 1,025 | 1,454 | 3 s | 6 s | 0.06 GB |

A ratio above 1000 is refused. The message gives the number of elements that is possible and suggests a larger element size. Memory is the same as for uniform soil
with as many elements.

**D7. 3D view.** *Soil layers* in the *View* group (on by default) shows the surface where the lower layer starts. Electrodes are darker below it.
With the colours of the current density only the edge of the surface is drawn, and nothing is darkened, so that the colours stay those of the legend.

## Alternatives considered

- **Two layers in the project settings.** Line impedances (Carson) need one value, so there would be two meanings of one input.
- **Average limit of the current density by the length in each layer.** Hides a short part with a high density.
- **A picture as SVG text from Python.** Raw markup in the page is a risk, and its colours could not follow the theme.
- **A fixed smaller number of elements for two layers.** Too strict for similar layers and too loose for very different ones.

## Consequences

- No result of an existing project moves.
- Files with *Two layers* open in older development versions with the default soil source, as any unknown value.
- Backfill can use the drawing field with a further tone, and soil measurements the messages.
- The schematic could use `EuiDrawing` later: the data is the same. It needs the schematic tones and the placing of each element added.

## Verification

Against a calculation without images and without the library: the layers are matched for each wave number, and the result is integrated numerically
(`tests/engine/test_earthing_two_layers.py`). Values are in the [validation log](../migration/validation.md).

The coordinating session checked a whole grid with a calculation of its own (line segments with images, no library): 20 m x 20 m, 5 x 5 conductors
of 12 mm at 0.5 m, four 6 m rods of 20 mm.

| Upper / lower layer, depth | Own | Library |
| --- | ---: | ---: |
| 103 / 103.1 Ohm.m, 3.14 m | 2.164 Ohm | 2.199 Ohm (+1.7 %) |
| 103 / 462 Ohm.m, 3.14 m | 5.353 Ohm | 5.399 Ohm (+0.9 %) |
| 400 / 80 Ohm.m, 3 m | 3.065 Ohm | 3.132 Ohm (+2.2 %) |
| 100 / 450 Ohm.m, 0.3 m | 8.795 Ohm | 8.959 Ohm (+1.9 %) |
| 50 / 2000 Ohm.m, 5 m | 5.096 Ohm | 5.117 Ohm (+0.4 %) |
