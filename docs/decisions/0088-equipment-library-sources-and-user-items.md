# 0088. Equipment library: sources, new equipment and user items

- Status: Accepted (merged at the owner's request, 2026-12-26), built. No baseline change
- Date: 2026-12-25
- Related: backlog C103 to C110

## Context

A review of `gelectrical/database/` found motor currents below those of the standard, values
without a source, failed conversions that became 0 silently, and missing equipment.
A user library file replaced the bundled file, so one own cable hid all bundled cables.

## Decision

### D1. Motor power factor follows the standard full-load current

IS 12615 gives the largest full-load current at 415 V and the smallest efficiency, no power factor.
`cos_phi` is now the value that gives this current with this efficiency. The tables and the program
that builds the rows are in `tools/library/motors.py`. IS 12615 has no full-load current above
375 kW, so 400 to 1000 kW are rows of one maker (ABB, IE4). 125 kW is no standard rating.

### D2. Every row states its source

The column `source` names the standard and table, or the maker and edition. Rows of unknown origin
say so. `source`, `k_factor_rated`, `inrush_ratio` and `leakage_ma` are shown with the item and never applied to an
element (`METADATA_COLUMNS`). *Added 2026-12-30 (C161):* `laying_methods` of a cable is such a column too, but
a cable laid in another way gets the first method of it ([ADR 0050](0050-new-cable-defaults-and-project-earthing-data.md)). A value that could not be checked is left out.
The generator library ([ADR 0084](0084-generator-earth-faults-and-neutral-impedance.md)) has its sources in
`source/generator.csv` and `source/generator_alternators.csv` instead.

### D3. Conversion of library values

`bool` cells are read as text (`bool('False')` was True). Cells that cannot be read are logged as
errors. `tests/engine/test_library_data.py` checks every row of every file.

### D4. K-factor is information only

The name and the column `k_factor_rated` of the K-rated transformers give the K-factor (UL 1561).
Elements have no input for harmonic currents of loads or for the K-factor, and no rule compares
them (owner, 2026-12-26: no new fields on the elements). The user checks this by hand; backlog C110.

### D5. Transformer rows

- IS 1180 (Part 1) Amendment 4 (2021) moved the loss levels: its level 1 is the former level 2. The
  new rows are categories of their own, and the former rows stay.
- All Dyn rows, former ones included, and the default of a new transformer have a phase shift of
  330° in place of 30° (owner, 2026-12-26). The sources ask for Dyn11, and pandapower counts the
  shift clockwise: 30° was Dyn1. The pandapower standard types stay Dyn5 (150°).
- Medical isolating transformers are single-phase and pandapower has no such element. The rows are
  a bank of three, one on each phase, with the rating of the bank. *Since [ADR 0086](0086-multiphase-zone-solver.md) stage 5 they are
  single units of the element 1ph Transformer, in `transformer_1ph.csv`.*

### D6. User items add to the bundled library

`core.database.load_library` reads the bundled file, then the user file of the same name. An item
with the same category and name takes the place of the bundled item, with all its values. Files that
a user item names are searched in the user library, then in the bundled one.

## Alternatives considered

- One typical power factor for all motors: gives currents up to a third below the standard.
- Inputs for harmonic currents of loads and the K-factor of transformers, with a rule after
  IEEE C57.110. Built and removed again: the owner wants no new fields.
- Merging single values of a user item into the bundled item: the result would be equipment that
  nobody makes.

## Consequences

- Stored projects do not change: an element keeps its values until a library item is loaded again.
- Motors loaded from now on draw more current. Example IE3, 4 pole: 2.2 kW 15.6 % more, 7.5 kW
  6.8 %, 75 kW 3.7 %, 0.37 kW 47 %.
- The voltage angles below a transformer loaded or added from now on differ by 60° from those of
  before. Voltages, currents and losses are the same. A stored transformer keeps 30°. It must not
  run in parallel with a new one of 330°: set the same phase shift on both.
- The bundled blocks ([ADR 0085](0085-reusable-blocks.md)) were built again. The 13 motor blocks have the higher
  currents; the breaker is one size up at 11, 22, 45 and 55 kW and the cable at 22, 45 and 55 kW. The 10
  transformer blocks have 330° and the tap range +5 to -10 % of IS 1180.
- A user library that holds a full copy of an old bundled file still covers the corrected rows. Such
  copies should be cut down to the user's own items.

## Verification

See the [validation log](../migration/validation.md), 2026-12-25 and 2026-12-26.
