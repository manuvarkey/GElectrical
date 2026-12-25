# 0085. Equipment library: sources, harmonics of loads and user items

- Status: **Proposed** (2026-12-25), built on `claude/ecstatic-turing-ejk4ca`. The baseline update
  waits for the owner
- Date: 2026-12-25
- Related: [regression baseline §6.1](../migration/regression-baseline.md#61-pending-baseline-update-current),
  backlog C103 to C109

## Context

A review of `gelectrical/database/` found motor currents below those of the standard, values
without a source, failed conversions that became 0 silently, and missing equipment. Loads had no
harmonic currents, so a transformer that feeds drives or computers was checked at its full rating.
A user library file replaced the bundled file, so one own cable hid all bundled cables.

## Decision

### D1. Motor power factor follows the standard full-load current

IS 12615 gives the largest full-load current at 415 V and the smallest efficiency, no power factor.
`cos_phi` is now the value that gives this current with this efficiency. The tables and the program
that builds the rows are in `tools/library/motors.py`. IS 12615 has no full-load current above
375 kW, so 400 to 1000 kW are rows of one maker (ABB, IE4). 125 kW is no standard rating.

### D2. Every row states its source

The column `source` names the standard and table, or the maker and edition. Rows of unknown origin
say so. `source`, `inrush_ratio` and `leakage_ma` are shown with the item and never applied to an
element (`METADATA_COLUMNS`). A value that could not be checked is left out.
The generator library ([ADR 0084](0084-generator-earth-faults-and-neutral-impedance.md)) has its sources in
`source/generator.csv` and `source/generator_alternators.csv` instead.

### D3. Conversion of library values

`bool` cells are read as text (`bool('False')` was True). Cells that cannot be read are logged as
errors. `tests/engine/test_library_data.py` checks every row of every file.

### D4. Harmonic currents and the K-factor

- Loads have *Harmonic currents* (`harmonics`, text such as `5:32 7:9` in percent of the
  fundamental). Empty is a linear load, the default.
- Two-winding transformers have *K-factor rating* (`k_factor_rated`, default 1) and *Winding eddy
  loss PEC-R* (`pec_r_percent`, default 0 = not known).
- Rule T-04: K = Σ(Ih/I)²h² of the loads below the transformer. With a K-factor rating, K must not
  exceed the rating (UL 1561). Otherwise the current must stay below
  √((1 + PEC-R)/(1 + F_HL·PEC-R)) of the rated current (IEEE C57.110). Without PEC-R the rule is
  not checked; no typical value is assumed.
- Harmonic currents of the loads are added in phase, which overstates K. Loads count with rated
  power and demand factor. Parallel transformers share by rating. Zero sequence orders do not pass
  a delta winding.
- Harmonics do not enter the load flow: voltages, losses and currents are those of the fundamental.

### D5. Transformer rows

- IS 1180 (Part 1) Amendment 4 (2021) moved the loss levels: its level 1 is the former level 2. The
  new rows are categories of their own, and the former rows stay.
- Medical isolating transformers are single-phase and pandapower has no such element. The rows are
  a bank of three, one on each phase, with the rating of the bank.

### D6. User items add to the bundled library

`core.database.load_library` reads the bundled file, then the user file of the same name. An item
with the same category and name takes the place of the bundled item, with all its values. Files that
a user item names are searched in the user library, then in the bundled one.

## Alternatives considered

- One typical power factor for all motors: gives currents up to a third below the standard.
- A default PEC-R (5 % is often quoted): not a value of the transformer; the rule would pass or fail
  on a guess.
- Harmonic load flow: needs impedances over frequency that no element has.
- Merging single values of a user item into the bundled item: the result would be equipment that
  nobody makes.

## Consequences

- Stored projects do not change: an element keeps its values until a library item is loaded again.
- Motors loaded from now on draw more current. Example IE3, 4 pole: 2.2 kW 15.6 % more, 7.5 kW
  6.8 %, 75 kW 3.7 %, 0.37 kW 47 %.
- A user library that holds a full copy of an old bundled file still covers the corrected rows. Such
  copies should be cut down to the user's own items.

## Verification

See the [validation log](../migration/validation.md), 2026-12-25.
