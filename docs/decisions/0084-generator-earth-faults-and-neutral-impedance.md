# 0084. Generator earth faults: zero sequence impedance and neutral earthing

- Status: Accepted (owner, 2026-12-25) and built. The changed results (section *Changed
  results*) are in the baseline
- Date: 2026-12-24
- Related: issue #19, backlog C17, C36, C31;
  [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [ADR 0066](0066-fault-places-and-grid-earthing.md),
  [ADR 0039](0039-it-second-fault.md)

## Context

GElectrical is used for DG sets, LV and HV, that run alone as a backup source or as a
synchronised group. HV sets of a group share one neutral earthing resistor (NGR).

**The earth fault current of a generator supply is wrong.** pandapower 3.5.6 gives every
generator the same zero sequence impedance, 1000 + j1000 per MVA
(`pd2ppc_zero._add_gen_sc_impedance_zero`), about 244 Ω at 415 V, and has no input for the
real one. Two 1 MVA sets in `cov_earthing` give 24.6 kA for a three phase fault and 3.1 A
for an L-G fault. Every check that uses the L-G current of such a network is unreliable:
disconnection times, protective conductors, breaking capacity.

A generator also has no neutral impedance input, so an NGR could not be entered (C17).

## Decision

### D1. Inputs

The Generator gets `x0_pu` (X0, per unit on its rated power and voltage), `r0_ohm` (R0) and,
as transformers have, the *Impedance* neutral with `rn_ohm` and `xn_ohm`.

### D2. A typical X0 as default

`x0_pu` starts at 0.05, also in files saved before the field existed. It is only typical: the
library values lie between 0.007 and 0.124. For a 1 MVA, 415 V set the maximum L-G current is
18.4 kA with X0 = 0, 15.3 kA with 0.05 and 13.1 kA with 0.10, against 3 A before. With an NGR
the resistor sets the current and X0 hardly matters. The tooltip asks for the data sheet value.
0 is a value like any other. (Owner, 2026-12-24. The first version gave no result without X0.
That needed a search for the affected networks, a rule E-31 and extra *Not checked* cases.)

### D3. Calculation

For the L-G fault only, each generator in service is replaced by a pandapower grid with the same
impedances (IEC 60909-0 6.6.1):

- Z1 = Z2 = K_G·(RG + jX''d), as pandapower uses for the generator itself,
- Z0 = K_G·(R0 + jX0) + 3·(RN + jXN). K_G does not apply to the neutral impedance.

A generator with an *Isolated* neutral is not replaced: it carries no zero sequence current. The
exception is D6. The three phase and L-L faults and the load flow keep the pandapower generator.

### D4. One earthed neutral in a synchronised group

There is no *shared neutral* object. The user earths one set (*Solid* or *Impedance*) and
sets the others to *Isolated*, as on site with one neutral contactor closed. The isolated
sets feed the fault through their other sequences only.

| On site | Input | Result |
| --- | --- | --- |
| One neutral contactor closed | One set earthed, the rest *Isolated* | Exact |
| Each set earthed on its own | Every set *Solid* or *Impedance* | Exact on the common busbar |
| All neutrals tied to one NGR | One set *Impedance*, the rest *Isolated* | The total is very close (four 2 MVA, 11 kV sets with 15.9 Ω: 396 A against 398 A). The share of each set is not shown |

LV sets that really are all earthed must be entered so: with one earthed neutral the maximum
L-G current would be too low.

### D5. Rules

- **E-20** accepts an *Isolated* neutral in TN and TT where another source in service, joined
  by lines and closed switches, is earthed. With no such source it fails: this also warns when
  the earthed set is switched off.
- **E-03** counts only the sources with an earthed neutral, as only these bond N and PE.

### D6. IT systems

With every neutral isolated the first fault current stays 0. The second fault (ADR 0039, LV only)
is a fault between two phases through the protective conductors. Its current is worked out from
the impedances of the same L-G run, with the source taken as solidly earthed, and so needs X0. In
an LV network where every neutral is isolated the generators are therefore replaced too. HV has
no such check, so isolated HV sets stay open. The neutral impedance of a generator now counts in
the first fault current, as that of a transformer.

### D7. Library of DG sets and alternators

`gelectrical/database/generator.csv` has 127 entries, in categories named as those of the circuit
breakers (type first, then the maker):

| Category | Entries |
| --- | --- |
| DG set 415 V - Cummins | 27, 7.5 to 2500 kVA (India range) |
| DG set 11 kV - Cummins | 9, 1875 to 2750 kVA (4 India range, 5 of the range outside India) |
| DG set 415 V - Kirloskar | 18, 15 to 750 kVA (W50 / WS50 range of the 2024 brochure) |
| Alternator 415 V - Stamford | 73, 7.5 to 4250 kVA, 4 pole, winding 311 or 312 |

The bare alternators are for sets of other makers: no other Indian maker was found that publishes
the reactances of its whole range. Sn is then the class H rating of the alternator, and must stay
so, as X''d and X0 are per unit of it; P is set to the rating of the DG set.

The data behind the library, not shipped with the application:

- `source/generator.csv`: rating, alternator and both data sheets of each DG set.
- `source/generator_alternators.csv`: all reactances, time constants and resistances of the
  alternator sheets, as printed. `X0_used` holds the value for the library where the printed X0 is
  taken as wrong, with the reason in `note`.

How the values are made (checked by `tests/engine/test_generator_library.py`):

- X''d and X0 are the saturated values of the 415 V or 11 kV column. For a DG set they are
  converted from the rating of the alternator to that of the set. The Leroy-Somer sheet gives
  400 V values (X0 unsaturated); they are converted to 415 V.
- RG is the IEC 60909-0 6.6.1 value: 0.15·X''d up to 1 kV, 0.07·X''d above.
- R0 is the value of the sheet, or the stator winding resistance (22 °C) where it gives no R0, or
  0 where it gives neither (Kirloskar 825W50).
- Where the brochure names two alternators, each has an entry with the alternator in the name.
  The brochure adds that the alternator may vary, so the name plate decides.

**Corrected X0** (owner, 2026-12-25). None of these is confirmed by the maker (C102). Currents are
the maximum L-G current at the terminals of the alternator:

| Alternator | X0 printed | X0 used | L-G current (kA) | Reason |
| --- | --- | --- | --- | --- |
| S5L1D-E4 | 0.12 | 0.012 | 8.2 → 12.2 | Decimal slip. S5L1M-E4 has the same winding and prints 0.01 at 530 kVA; a tenth of the printed values fits all its 16 columns. Other windings of the core: 0.01 to 0.02 |
| S6L1D-E4 | 0.07 | 0.01 | 14.1 → 17.1 | Windings 07 and 26 of the core print 0.01, the neighbouring models 0.01 to 0.02. Against it: S6L1M-E4 with the same winding prints 0.06 |
| HCI544C, D, F | 0.09, 0.08, 0.07 | 0.01 | 6.4 → 8.6, 8.4 → 11.3, 11.6 → 15.2 | S5L1D-C4, D4 and F4 have the same rating and X''d. Their sheets had these X0 values in 2018, and 0.01 since 2025 |
| HCI544E | 0.07 | 0.012 | 9.7 → 12.2 | As S5L1D-E4, whose 2018 sheet had 0.07 |

Eight DG sets use an HCI544. The higher current is the safe side for the breaking capacity, but
not for the disconnection time. For S1L2-N (Kirloskar 44W50) the sheet prints X'd below X''d,
which is not possible. X''d is kept: the short circuit curve of the sheet agrees with it, and X'd
is not used.

Only sets with both sheets found are in. The other Kirloskar sets sold in India (KG models with a
*Kirloskar Green* alternator) have no published X''d and X0. The rest is in the backlog (C102).

## Alternatives considered

- **No result without X0.** Built first, then dropped (D2): much code, and existing projects
  lose their results.
- **A shared neutral as a project list item**, or neutral terminals drawn on the diagram.
  Not needed for one closed contactor; can be added later if each set's share matters.
- **Changing pandapower's constant at run time.** Rejected: relies on private code.

## Consequences

- Projects with generators get new L-G results at once, from the default X0. Nothing marks a
  default that was never replaced by the data sheet value.
- An *Isolated* neutral keeps pandapower's 244 Ω (415 V) path, an error below 0.1 % in the
  tested groups.
- An LV IT network that feeds another network through a YNyn transformer: the L-G current behind
  the transformer is too high, as the generator is not open there (D6).
- Fault currents are the initial ones (X''d). The current of a set decays, so slow trips may
  be judged too well: open, C100. *Since [ADR 0094](0094-networks-supplied-only-by-generators.md) stage 2* the smallest fault takes the lowest current of the data sheet, and X2 has a field of its own.
- Not changed: a network fed only by generators still has no reference source for the load
  flow, and the network diagnostics stop the run (C98); no unbalanced load flow (C99, C36).
  Until then, the faults of a DG only network need *Run diagnostics* and *Run power flow* off.
- An *Isolated* transformer in parallel with an earthed source still counts its zero sequence
  impedance in pandapower. Found here: C101. *Corrected with [ADR 0099](0099-results-that-could-be-wrong.md).*

## Changed results

Three projects with generators. X0 is the default 0.05. No three phase or L-L value moves.

| Project | Node | Ik1 max / min before (kA) | After (kA) |
| --- | --- | --- | --- |
| `cov_earthing` (G4, G5: 1 MVA, no grid) | B5 | 0.0031 / 0.0028 | 30.6 / 27.7 |
| | X6 | 0.0031 / 0.0028 | 0.90 / 0.52 |
| `cov_earth_faults` (G21, G22, no grid) | B11 | 0.0031 / 0.0028 | 30.6 / 27.7 |
| | X8 | 0.0031 / 0.0028 | 1.26 / 0.73 |
| `cov_generation` (G2: 62.5 kVA beside a transformer) | B1 | 28.33 / 14.37 | 28.95 / 14.93 |
| | X1 | 3.195 / 1.882 | 3.198 / 1.884 |
| | X2 | 2.574 / 1.513 | 2.575 / 1.514 |
| | X3 | 4.207 / 2.485 | 4.213 / 2.489 |
| | X4 | 6.138 / 3.639 | 6.152 / 3.650 |

Rules that follow:

- `cov_earthing`: W7 and X6 from Failed to Passed in L-06, P-01 and P-02.
- `cov_earth_faults`: W8 and X8 from Failed to Passed in P-01 and P-02.
- `cov_generation`: W1 to W4 from Passed to *Not checked* in L-04. The L-G fault is now the
  largest one, and the breakers have no let-through data for it.

## Verification

`tests/services/test_generator_earth_faults.py`: one LV set, two earthed LV sets, a group with one
earthed neutral, HV groups of one and four sets with one NGR, X0 = 0, a set out of service, isolated
HV sets behind a YNyn transformer, a group left without an earthed neutral, and an IT system,
against hand calculations with the formulas above. `tests/engine/test_generator_library.py` checks
the library against the data sheet values in `source/`. No published worked example was used.
