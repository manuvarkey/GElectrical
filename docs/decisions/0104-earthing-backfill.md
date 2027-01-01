# 0104. Earthing design: backfill around electrodes

- Status: Accepted (approved by the owner on 2027-01-01, including the points under *Decided points*)
- Date: 2026-12-31
- Related: part 3 of the inputs of [ADR 0102](0102-earthing-soil-in-two-layers.md) and [ADR 0103](0103-earthing-soil-measurements.md);
  [ADR 0080](0080-earthing-design-module.md), [ADR 0100](0100-earthing-library-as-a-dependency.md)

## Context

Electrodes are often placed in bentonite or concrete. This lowers their resistance and the current density in the soil. The library `earthing` 3.2.0
calculates backfill of all electrode types, and plates or pits that reach both soil layers.

## Decision

**D1. One description for all types.** `layout.backfill_of(electrode)` gives a `Backfill(material, rho, size)` or None. It is the only place that reads the
fields. `backfill.py` holds the rest: the space it takes, what cannot be calculated, warnings, field messages and the check of concrete.

**D2. Fields.** `backfill` is None, Bentonite (2.5 Ω·m), Concrete (90 Ω·m) or Own value. Each material has its own resistivity field (`bentonite_rho`, `concrete_rho`, `backfill_rho`),
so that an edited value is kept when the material is changed. An own value has no default: 0 means *not given* and is reported. The sizes are the hole diameter of a rod, the width and height of the trench of a
strip or mesh, and the width, height and thickness of the pit of a plate. Fields that are not used are not shown.

**D3. Stored data.** The schema of the module is 2, because an older program would refuse the unknown choices and drop the electrodes. It now keeps the data as stored instead. The geometry hash contains the
backfill only where there is one, so the stored solutions of existing projects stay valid. The solution also stores `alone`, the resistance of each electrode with backfill as if it were the only one, with and without it.

**D4. What is calculated.**

| Electrode | Model of the library | Two soil layers |
| --- | --- | --- |
| Rod | Round shell with the diameter of the hole, as a series resistance | Calculated, also through both layers |
| Strip, mesh | Round shell with the cross-section of the trench | Calculated in the layer of the conductor. If the trench reaches both layers there is a warning: up to about 10 % too low |
| Plate | Elements on the six sides of the pit | Calculated, also through both layers |

The plates of the application always have a horizontal side, so the stop for plates in both layers is removed and no case is left that needs a message.

**D5. What stops the calculation,** with a message that names the electrodes: no resistivity; backfill that does not enclose the metal; backfill above the ground; a trench too large for its depth; backfill
that touches an electrode or backfill of another earth network. The program checks the last one itself, by the real shapes, because the library notices another network only if the middle of an element is
inside. Electrodes of the same earth network may lie in the backfill of each other. The library counts such a place once, so the resistance is up to about 10 % too high; the results name them.

*D6 and D7 are replaced by [ADR 0105](0105-current-density-at-the-metal-and-in-the-soil.md) (proposed): the metal has a limit too, concrete follows the same rule, and Figure 26 is no longer used.*

**D6. Current density.** It is judged at the edge of the soil, each part against its own soil layer. The value at the metal is shown without limit or verdict. The pieces of the edge are marked
(`backfill` of `results.elements`), so that no view takes them for metal. The reach of the touch voltage goes from the outlines, as before, and does not depend on the backfill.

**D7. Concrete.** Only Figure 26 of IEEE 80, as `max_current_concrete` of the library: 36·√ρ/R in A, with R of the electrode alone in its concrete. There is a warning only above it, without a margin. The figure
is for soil of 10 to 750 Ω·m. Outside this range nothing is extrapolated: the result says that it is not checked. With two layers the lowest resistivity of the layers that the electrode reaches counts, as it gives the lower limit.
Eq. (57) is not used.

**D8. Messages.** A warning if the backfill conducts worse than the soil around it. The line *This rod alone: … Ω, against … Ω without backfill. The effect on the whole layout is smaller.* is worked out while the user types if it is
fast enough (500 elements, or 25 000 with their images), else it comes with the calculation.

**D9. Views.** Plan, 3D view, section through the soil and report draw the backfill with the new tone `area-3`. Over a voltage map it is left out, as it would hide the colours.

## Accuracy

Compared with own finite volume calculations that do not use the library (soil 100 Ω·m, or 100 over 400 and 100 over 20 Ω·m):

| Case | Result of the library |
| --- | --- |
| Rod | 0.7 to 1.6 % too high with good backfill, up to 12 % too high if the backfill conducts worse than the soil |
| Strip in a usual trench | Within 0.2 % of the resistance with good backfill, about 3 % too high at three times the resistivity of the soil; a wide flat trench comes out too high |
| Plate | 3 % too low to 2 % too high; 12 % too high at three times the resistivity of the soil |
| Trench through the layer boundary | Mostly up to 6 % too low, at worst about 10 % too low; up to 41 % too high |

The author of the library states 1 to 6 % too low for a plate whose backfill conducts better than the soil. **This is the unsafe side.** The error of the whole layout is smaller, as the plate is only one part of it, but a layout
of one plate has it in full. The report says so below its table, and the inspector below the pit size of such a plate. A design that meets a required resistance by less than 6 % with such a plate should not be taken as passed. Soil resistivity is usually known less well than this.

## Alternatives considered

- **Take a plate with a pit as a plate of the size of the pit.** Not physical, and too low.
- **Refuse a trench in both layers.** It would stop layouts whose error is small. A warning is enough.
- **A correction factor for plates.** The error depends on the shape and the soil; a factor would be made up.

## Consequences

- No result without backfill moves (8303 values compared at full precision).
- Backfill is calculated with a constant resistivity. Bentonite that dries out is not modelled.

## Decided points

The owner approved these on 2027-01-01:

| Point | Decision |
| --- | --- |
| Schema (D3) | 2. Older versions keep the data but do not show the layouts |
| Trench in both layers (D4) | Calculated, with a warning |
| Concrete in two layers (D7) | The lower resistivity counts |

## Verification

`tests/engine/test_earthing_backfill.py` and the [validation log](../migration/validation.md).
