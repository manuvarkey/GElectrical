# 0060. Grid node earthing: faults at the grid bus return through the grid's neutral earth

- Status: Accepted (owner request, 2026-12-21; baseline update approved 2026-12-21).
  Decisions 1 to 3 are replaced by the grid fault place of [ADR 0066](0066-fault-places-and-grid-earthing.md) (built
  2026-12-23, baseline update approved 2026-12-23): the fault current enters the return
  layer at the grid bus, and the return conductors that leave the bus take
  their share (C63). Without such conductors the value is the same. The
  TN-only condition is gone: the return layer at the grid bus always joins
  the grid neutral earth. The *L-G return path* reads *Grid substation earth*.
- Date: 2026-12-21
- Related: [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [ADR 0047](0047-earth-networks.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

A grid element stands for the utility substation that feeds the
installation. Its earthing system (TN, TT, IT, or *Default*) says what the
grid supplies downstream. The return path model (`returnpath.lg_corrections`)
treated the grid bus like any other node:

- With TT, the grid's neutral earth is not bonded to the protective
  conductors downstream, and the grid busbar has no electrode of its own.
  The earth fault at the grid bus found no return, so Ik1 = 0. Example: an
  11 kV grid with TT feeding an overhead line.
- With TN, the fault at the grid bus returned through Z0 of the grid with no
  earth resistance, so Ik1 was the metallic value (cov_earth_cases G1:
  26.24 kA with RB = 0.5 Ohm), and UE at the grid bus was 0.

In the utility substation the frame and the transformer neutral are on one
common earth (IEC 61936-1). A fault at the grid bus therefore returns
through that earth, whatever system the grid offers downstream.

## Decision

1. A node fed only by grids, with at least one grid whose neutral is
   earthed (has a neutral earth network), uses the grid's neutral earth for
   faults at its own bus. The earthing system of the grid applies
   downstream only.
2. The earth resistance RE at that node is the parallel value of the grid
   neutral earth networks and any busbar electrode at the node (local
   networks only, as `lg_corrections` already does for other nodes).
3. The zero sequence correction is 3·RE: Ik1 = √3·c·Un/|2·Z1 + Z0 + 3·RE|,
   with Z0 from the grid's R0/X0 and X0/X. The whole earth fault current
   flows through RE: IE = Ik1, UE = IE·RE, reduction factor r = 1.
4. The node result *Return path* reads *Grid neutral earth*
   (`returnpath.BASIS_GRID`).
5. An ideal neutral earth (0 Ohm) takes all the current: IE = Ik1 (fix in
   `earth_potentials`, which divided by RE).

## Alternatives considered

- **Keep the zone's system at the grid bus.** Gives Ik1 = 0 for TT and no
  UE at the source, which is wrong for the utility substation.
- **Share the grid bus fault with earths linked through cable screens or
  PE.** More exact where the screens of the outgoing cables are bonded at
  both ends (part of the current returns to the downstream substation
  earth). Not done now: the grid bus correction uses the grid's own earth
  only. This gives a higher UE at the grid bus and a lower Ik1 there than
  the shared model would. Recorded in the backlog (C63).

## Consequences

Values that move (max case unless stated; all at grid buses only, no other
node changes):

| Project | Node | Ik1 max (kA) | Ik1 min (kA) | IE (kA) | UE (V) |
| --- | --- | --- | --- | --- | --- |
| sample | G1 bus (RB 0.5 Ohm) | 15.75 → 9.56 | 5.24 → 4.74 | 0 → 9.56 | 0 → 4781 |
| kerala_inspectorate_sample | grid bus (RB 0.5 Ohm) | 18.37 → 10.62 | 18.37 → 9.99 | 0 → 10.62 | 0 → 5312 |
| cov_earth_cases | B1 (G1, RB 0.5 Ohm) | 26.24 → 11.85 | 5.25 → 4.85 | 0 → 11.85 | 0 → 5927 |

cov_multisheet and cov_radial_lv only change the *Return path* label at
the grid bus. The minimum earth fault at the grid bus sets the
coordination chart marker *If min* of sample sheet 1 (5.24 → 4.74 kA), so
`packages/engineering-ui/stories/fixtures/charts/coordination-sample-s1.json` needs
regenerating with the baseline.

E-14 at a grid bus now uses this UE. In the three projects above it
fails (4.8 to 5.9 kV against UTp = 76 V at the 5 s default clearing
time): the expected finding for a 0.5 Ohm source earth with a 10 kA earth
fault, and it prompts touch voltage measures. Grid buses with an ideal
neutral earth (0 Ohm) keep their Ik1 and now show UE = 0, IE and r; E-14
is evaluated there, and at the transformers whose HV terminal is that bus
(cov_earth_faults T4, T7, T10, T12; cov_earth_topology BH1, T1 to T3, T5,
T6; cov_earthing T2, T3), and passes.

## Verification

- `tests/services/test_mv_earth_potential.py::test_grid_bus_earth_fault_returns_through_the_grid_neutral_earth`
  (TN and TT grid): Ik1 at B1 equals the closed form above within 0.1 %,
  UE = Ik1·RB.
- The baseline capture of 2026-12-21 (validation log) gives the values
  of the table above; Ik1 at every other node is unchanged.
