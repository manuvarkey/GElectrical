# 0105. Earthing design: one check of the current density, at the metal and at the edge of the soil

- Status: Proposed. Built 2027-01-01 on `claude/earthing-330`; the changed results wait for the approval of the owner
- Date: 2027-01-01
- Related: replaces D7 of [ADR 0080](0080-earthing-design-module.md), D3 of [ADR 0102](0102-earthing-soil-in-two-layers.md), and D6 and D7 of
  [ADR 0104](0104-earthing-backfill.md)

## Context

The current density was judged only where the soil starts. At metal in backfill or concrete it was shown without a limit, and concrete had a check of its own (IEEE 80, Figure 26), which
does not use the time of the fault. A fault that no protection clears had no limit. With two soil layers a part of a few centimetres in the better layer got a very high value.

## Decision

**D1. One rule, two places.** The limit is k/√(ρt). It is applied at the metal with the resistivity of the backfill or concrete, and at the edge of the soil with that of each soil layer. Without backfill
the metal is the edge of the soil, and there is one place. The worst place decides, and the results name it in words: *at the metal*, *at the edge of the backfill*.
The metal in backfill is divided between the soil layers as the edge of the backfill is, because the current that enters a layer comes from the metal beside it.

The formulas are for soil. Using them for backfill and concrete is an extension: what fails is the same, the material dries out and its resistance rises.

**D2. Concrete follows the same rule.** The check with Figure 26 of IEEE 80 is removed, with its messages. It gives a current that does not depend on the time of the fault, but the program deals with faults of a known duration.
**This is less strict for short faults**: a rod of 3 m x 20 mm in concrete, in soil of 100 Ω·m, had a highest current of 12 A. It now has 150 A for 1 s.

**D3. Faults that are not cleared: 40 A/m²,** in every material, in place of no limit.

- Read in IS 3043:1987, clause 10.3 a): long-duration loading due to normal unbalance does not cause failure up to 40 A/m² at the surface of the electrode. The clause is based on tests in clay or loam of low resistivity.
- Read by the author of the library in ENA TS 41-24 Issue 2 (2018), the note before clause 5.4.6.3: 40 A/m² is appropriate for long-term current flows.
- Not read: where the value stands in IS 3043:2018. The program therefore names the standard without an edition.
- Its use for a fault that is not cleared, and in backfill, is our reading: to the electrode it is a current that flows for long.

**D4. Judged over at least 1 m.** With two soil layers, a part of an electrode shorter than 1 m is judged together with so much of the part next to it that both have 1 m, or with all of it if the electrode is shorter.
The currents and the surfaces times their limits are added up. The value and the limit shown are the averages over this length.

**The 1 m is our choice and not from a standard.** The sharp boundary between the layers exists only in the model. Real soil changes gradually, heat spreads along the electrode, and the depth of a layer is not known to a few centimetres.
Without this rule the value rises without end as the part gets shorter. Rod of 3 m x 20 mm, top at 0.5 m, 50 A, 1000 over 100 Ω·m, IS 3043, 1 s:

| Part in the lower layer | By itself | Over 1 m |
| --- | ---: | ---: |
| 0.36 m | 184 % | 135 % |
| 0.05 m | 571 % | 152 % |

The length of a part is its height. This fits rods and vertical plates, and the pits around plates. Strips, meshes and horizontal plates lie at one depth, so they are in one layer; a trench that reaches both counts in the layer of its conductor, as in the library.

**D5. One place for the limit.** `permissible.density(layout, t_s)` gives the standard, its note and the limit for a resistivity. Another criterion is one more line there. The standard stays as before: ENA EREC S34 with the limits of ENA TS 41-24, else IS 3043.
A field of its own for the criterion, with IEEE 142 as a third choice, is not decided.

**D6. Results.** `results.densities` gives for each electrode a list of checks, the worst first, each with its place, value and limit. The colours of the 3D view are, as before, those at the edge of the soil,
and red starts at the lowest limit of the soil layers that the electrodes reach. They do not show the metal inside a backfill; the checks and the report do.

## Consequences

- No stored data changes, and no solution goes out of date. Uniform soil without backfill keeps its values, limits and verdicts for faults that are cleared.
- Verdicts change for backfill, concrete, short parts in a soil layer and faults that are not cleared. Values are in the [validation log](../migration/validation.md).
- With bentonite the metal often decides: in soil of 100 Ω·m a rod of 20 mm in a hole of 150 mm may carry 902 A for 1 s at the metal and 1070 A at the edge of the soil.
- The limit for a fault of known duration can be below 40 A/m², for example 24 A/m² for 100 s in 1000 Ω·m, while a fault that is not cleared gets 40 A/m². The standards leave this gap. It is not changed here.

## Alternatives considered

- **Keep Figure 26 beside the new rule.** Two checks of concrete that differ by a factor of ten, one without the time of the fault.
- **Judge each part by itself, as before.** Strict without limit for a part of a few centimetres.
- **The average of the whole electrode.** Not safe with a long electrode (ADR 0102 D3).

## Verification

`tests/engine/test_earthing_two_layers.py`, `tests/engine/test_earthing_backfill.py`, `tests/services/test_earthing_design_service.py` and the [validation log](../migration/validation.md).
