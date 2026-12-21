# 0063. Bus trunking R temperature, and the defaults of new elements

- Status: Accepted (owner request, 2026-12-21)
- Date: 2026-12-21
- Related: [ADR 0047](0047-earth-networks.md) §2d,
  [ADR 0050](0050-new-cable-defaults-and-project-earthing-data.md),
  [ADR 0056](0056-line-data-temperature-armour-return-and-defaults.md)

## Context

1. **Bus trunking R temperature (backlog C41(a)).** The Legrand catalogue
   values in `line_busbar.csv` are at 40 °C (owner, 2026-12-21). The short
   circuit used them as 20 °C values, so R was high and the maximum fault
   currents low. The generic line already has *Temperature of R values*
   and converts R with (B + T)/(B + 20) (ADR 0056).
2. **Placeholder defaults (C41(c)).** A new bus trunking had R = X = Rn =
   Xn = Rpe = 0.1 Ohm/km, Xp-pe 0.5, Icw 1 kA, Ipk 2 kA, Iz 0.1 kA and no
   outside size, so the protective conductor choice was hidden.
3. The owner asked for sane defaults for every element type, for new
   elements only.

## Decision

### Bus trunking

1. `line_busbar.csv` gets two columns per row: `conductor_material`
   (Aluminium or Copper, from the category) and `r_temp_degree` = 40.
2. `BusTrunking` gets the generic line's *Temperature of R values*
   (`r_temp_degree`) and shows *Conductor material* (it sets B).
3. The short-circuit resistances are brought to 20 °C with the factor
   (B + T)/(B + 20) of the conductor material
   (`BusTrunking.sc_resistances`): R, R0n = R + 3·Rn and, with the PE
   connected at both ends, R0g = R + 3·Rpe. With an earth return
   (R0g = R + 3·Re Z_cs) only R is converted; the earth part is not a
   conductor. The coupled return path section and the metallic loop of a
   PE connected at one end use the same 20 °C values. Load flow keeps the
   catalogue values (operating temperature), as on the generic line.
4. A new bus trunking starts with the library item 630A-SCP-AL (aluminium,
   R at 40 °C), with an outside size of 50 × 100 mm (owner) so that the
   protective conductor choice shows. Ti (70 °C), Tf (155 °C) and Icw PE
   (0 = Icw) are unchanged.

### Defaults of new elements (all types reviewed)

| Element | Field | Before | Now | Reason |
| --- | --- | --- | --- | --- |
| Bus trunking | Conductor material | Copper (hidden) | Aluminium | 630A-SCP-AL |
| | R, X | 0.1, 0.1 Ohm/km | 0.084, 0.023 | 630A-SCP-AL |
| | Rn, Xn | 0.1, 0.1 Ohm/km | 0.077, 0.023 | 630A-SCP-AL |
| | Rpe, Xp-pe | 0.1, 0.5 Ohm/km | 0.125, 0.1 | 630A-SCP-AL |
| | Icw, Ipk | 1, 2 kA | 22, 48 kA | 630A-SCP-AL |
| | Iz | 0.1 kA | 0.63 kA | 630A-SCP-AL |
| | Temperature of R values | (none, 20 °C) | 40 °C | catalogue |
| | Width W, Height H | 0, 0 mm | 50, 100 mm | owner |
| External grid | R/X min, R0/X0 min | 0, 0 | 0.1, 0.1 | R/X = 0 is not physical; same as the max case |
| External grid | Earth fault clearing time (new field, ADR 0064) | — (stored: 0, not given) | 3 s | Conservative utility backup clearing time; no standard default |
| Static generator 3ph and 1ph | k | 0.1 | 1.2 | pandapower uses k as Isc/In (`shortcircuit/currents.py`: I = k·Sn); 0.1 gave a fault contribution of a tenth of the rated current. 1.2 is typical of inverters (owner confirmed 2026-12-21) |

The static generator caption *In/Isc* is corrected to *Isc/In*, and its
tooltip says what k is.

Reviewed and kept (sane as they are): switch, fuse (gG 63 A, 50 kA),
circuit breaker (MCB C 63 A, 10 kA), contactor, changeover switch, busbar
(200 A, 16 kA), grid (11 kV, 500/100 MVA), transformer (1 MVA 11/0.433 kV,
Dyn, uk 5 %), 3-winding transformer (110/20/10 kV, 40/20/20 MVA),
loads, motors, generator (1 MVA 0.415 kV, X''d 0.12 pu, RG = 0.15·X''d as
IEC 60909-0 for LV generators), impedance, inductance, shunt, shunt
capacitor, ward and xward (zero = no effect), generic line (ADR 0056), LV
cable (IEC) (ADR 0050). Not changed for want of a source: the custom
geometry line's Iz (0.1 kA for 50 mm² Al overhead, backlog C65).

### Stored projects

Defaults apply to new elements only. Stored files hold every field an
element had when it was saved, so a stored element keeps its values. A
field that was added later is missing from older files; the new step
`migrations.migrate_element_defaults` (every version, after
`migrate_line_data`) gives it the value it meant before
(`ELEMENT_V0_VALUES`), so the results of old files do not change: bus
trunking without `r_temp_degree` keeps 20 °C, without width and height
keeps 0 (no earth coupling). A bus trunking stored before this change
that still holds a library item (designation and R, X, Rn, Xn, Rpe,
Xp-pe as the bundled library gives them) is the exception (owner,
2026-12-21, as ADR 0056 did for the A2XFY cables): its values stay as
stored, the 40 °C catalogue values, and it gets *Temperature of R values*
40 °C and the item's conductor material, so the calculation converts R
to 20 °C. An edited trunking keeps 20 °C.

## Alternatives considered

- **Keep stored library bus trunking at 20 °C.** Built first; the owner
  chose to treat the stored catalogue values as 40 °C values.
- **A library item's size (130 × 130 mm) with its data.** The owner asked
  for 50 × 100 mm.

## Consequences

- New bus trunking: Ik max through it rises (R at 20 °C is 0.084/1.081 =
  0.0777 Ohm/km instead of 0.084).
- Stored library bus trunking: the short-circuit currents behind it rise.
  sample W5 (library item, aluminium): at its end Ik3 max 18.94 →
  18.97 kA, ip 38.99 → 39.26 kA, Ik1 max 17.07 → 17.15 kA, Ik1 min 13.64
  → 13.75 kA; downstream boards Ik3 max 5.40 → 5.41 kA. No rule result
  changed.
- Clipboard text of an earlier version is not migrated (as C46).

## Verification

`tests/engine/test_line_data.py`: conversion of R, R0n, R0g, the earth
return part not converted, 20 °C values used as entered, new element =
library item, library rows give material and 40 °C, old elements load with
their earlier defaults, stored elements unchanged.
`tests/engine/test_returnpath.py`: the bus trunking return path tests at
20 °C.
