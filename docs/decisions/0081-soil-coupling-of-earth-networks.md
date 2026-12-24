# 0081. Soil coupling of the earth networks of a layout in the network analysis

- Status: **Proposed** (2026-12-24). Nothing is built: results of the network analysis
  change, so this waits for the owner
- Date: 2026-12-24
- Related: backlog E08; [ADR 0080](0080-earthing-design-module.md),
  [ADR 0047](0047-earth-networks.md) section 6 (*mutual resistance*),
  [ADR 0066](0066-fault-places-and-grid-earthing.md)

## Context

A layout of the earthing design module gives the whole resistance matrix **R** of
its earth networks:

- `R11`, `R22`: resistance of each network to remote earth;
- `R12`: transfer resistance, the voltage that 1 A into one network causes in the other
  one through the soil.

The network analysis uses only `R11` and `R22`. Each earth network is a shunt 1/R to
remote earth, independent of the others. So close networks have a wrong fault current,
and the voltages of the analysis and of the layout do not agree. In the owner's test
project (11 kV, generator earth *RB G1* and transformer earth *RE T1*, 6 m apart) the loop of
an earth fault at T1 is taken as `R11 + R22` = 8.85 Ω, but it is
`R11 + R22 - 2·R12` = 6.81 Ω.

## Decision (proposed)

### D1. The full resistance matrix

For the networks of one layout, U = **R**·I holds between their voltages to remote
earth and their currents into the soil. The return path model uses its inverse
**Y** = **R**⁻¹ in place of the separate shunts:

- diagonal: `Y11` in place of `1/R11`;
- between two networks: `Y12`, which is negative or 0.

It is one more coupled element in the nodal equations of
`gelectrical/model/returnpath/solver.py`, in the return path solve and in the solve
of the return layer alone.

For two networks:

| Fault path | Today | With coupling |
| --- | --- | --- |
| Out of network 1, back into network 2 | R11 + R22 | R11 + R22 − 2·R12: **higher** fault current |
| Both bonded together, to remote earth | R11 ∥ R22 | (R11·R22 − R12²)/(R11 + R22 − 2·R12): **higher** resistance and voltage |
| Fault current in network 1 only | U1 = R11·I, U2 = 0 | U1 = R11·I, U2 = R12·I: **transferred voltage** on network 2 |

### D2. Current into the soil

The current of an earth network is I = **Y**·U, no longer U/R. This applies to every place
that divides by R: the currents of a fault for the layout, the electrode current IE and
the reduction factor r.

### D3. What stays the same

- **Soil is not a conductor.** The coupling joins no networks metallically. The worked-out
  earthing system (TN, TT, IT, rule E-23) and the parts without an earth return do not
  change.
- `r_earth` of a network stays its own resistance, also in the checks that use the
  resistance of a single electrode.
- The earth return of lines (Carson) is a separate effect along the line. Nothing is
  counted twice.
- Networks in different layouts, or in none, are independent, as today.

### D4. Zones

Two zones whose networks are coupled are solved with each other's return layer attached,
as with an earth link (ADR 0047, 3c).

### D5. Source of the data

- Only a layout with a current result gives a coupling. When the layout has changed, the
  analysis keeps using the last calculated matrix and shows the warning that it shows today
  for the resistances.
- `r_earth` and the transfer resistances always come from the same solve.
- The *Earth networks* dialog lists the transfer resistances below the links as *Soil
  coupling*, read-only. MCP `get_topology` gives them too.
- Measured transfer resistances can follow later with the same model. They would need a check
  that the matrix is physical (`R12` not above the smaller of `R11` and `R22`).

## Effect on results

Only projects that have a layout with two or more earth networks and a result can change. No
project of `tests/projects/` or `sample_files/` has a layout, so `tests/baseline/` does not
move.

The owner's test project, calculated with a prototype of D1 (kept outside the repository).
R11 = 4.301 Ω (*RE T1*), R22 = 4.547 Ω (*RB G1*), R12 = 1.021 Ω:

| Value | Today | With coupling |
| --- | --- | --- |
| Earth fault current at Q1, T1 (11 kV), maximum | 740.9 A | **943.1 A** (+27 %) |
| – minimum | 639.7 A | **800.2 A** (+25 %) |
| UE of *RE T1* for this fault, in the analysis | 3187 V | **3093 V** |
| – in the layout, same fault | 2430 V | **3093 V** |
| UE of *RB G1* for this fault, in the analysis | 3369 V | **3325 V** |
| – in the layout, same fault | 2612 V | **3325 V** |
| Uf on LV enclosures fed by T1, worst HV fault | 3187 V | **3093 V** |
| Time in which Q1 clears the fault | 0.183 s | **0.053 s** |
| UTp for that time | 434 V | **478 V** |
| Earth fault current at G1, W1 (11 kV) | 1501.1 A | 1501.1 A |
| All LV earth faults | – | unchanged |

Of the 10 586 values in the results, 17 move, all of them for this fault. The LV faults do not,
because the TN-S system returns through the protective conductor and not through the soil.
After the change the analysis and the layout give the same voltages, and all touch and step
voltages of the layout for this fault rise in proportion to the current (+27 %).

The prototype has D1 and the fault currents of D2. It does not have IE and r, which it
showed as 719 A and 0.76; with D2 they are 943 A and 1.0.

**Hand check:** with 8.848 Ω the current is 740.9 A and with 6.806 Ω 943.1 A. The ratio is
1.273 and that of the resistances 1.300. The difference is the rest of the loop: source,
transformer and line.

## Alternatives considered

- **An earth link of `R12` between the networks:** wrong. A link of 1.021 Ω carries the
  current in parallel to the soil: 3758 A in place of 943 A, and it joins the networks
  metallically, so a TT board could work out as TN.
- **Equivalent links and changed resistances** (for this project 5.251 Ω, 5.644 Ω and a link of
  18.131 Ω): the same fault current, 943.1 A, was calculated with it. But the resistances are no
  longer those of the networks, the current into the soil comes out as 589 A in place of 943 A, and
  the link would need an exception in the earthing system.
- **One shared resistance** (`R12` common to all networks, `R11 − R12` and `R22 − R12` each):
  exact for two networks only.
- **Repeat analysis and layout until they agree:** the currents of the analysis stay wrong, since it
  has no transfer resistance to agree on.
- **Transferred voltages only, currents as today:** the voltages would be those of a wrong
  current.

## Verification (when built)

- Two and three coupled networks against closed formulas (table in D1).
- A layout with networks far apart gives the results of today.
- Voltages of the analysis against those of the layout, for every fault.
- `tests/baseline/` unchanged; the values above for the test project.
