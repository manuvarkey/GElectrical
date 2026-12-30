# 0050. New cable defaults and the earthing data of the sample projects

- Status: Accepted (owner, 2026-12-16). Implemented 2026-12-16 (backlog
  R06). Baseline updated with the owner's approval of the values in
  [Results](#results), 2026-12-16.
- Date: 2026-12-16
- Related: [ADR 0043](0043-earthing-inputs-and-earth-return-path.md)
  item 10, [ADR 0049](0049-parallel-circuits-share-the-earth-path.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

A new IEC cable used the neutral as its protective conductor (PEN) and
was laid by method A1 (insulated conductors in conduit, PVC). The default
earthing system is TN-S, which needs a protective conductor separate from
the neutral, so every new cable raised rule E-21. Most sample and test
projects were drawn with that default, and their transformer and grid
earths were ideal (0 Ohm), so the earth fault checks of the high voltage
side never ran on them (ADR 0043 item 10 left this to backlog R06).

## Decision

1. **New cable.** A new IEC cable is an armoured XLPE multi-core cable
   laid in the ground (method D2), and its armour is the protective
   conductor: steel wire, 77 mm², the armour of the `4x25 2XWY` library
   entry for the default 4-core 25 mm² copper cable. The default laying
   method is a multi-core one so that the default armour exists: single
   insulated conductors in conduit (A1, B1) have none. The
   defaults are set through the same field logic as a user's choice, so
   the dependent lists and enabled fields follow. Stored files keep their
   own values.
   *Added 2026-12-30 (C158, current):* a cable whose armour is taken away
   later, by a library item without armour or by hand, gets an additional
   core of the size of IEC 60364-5-54 Table 54.2 instead.
   *Added 2026-12-30 (C161, current):* a library cable names the laying
   methods that suit it, the usual one first (owner: B1 for wires in conduit,
   F for single-core cables). A method of this list is kept, as the user may
   have chosen it. Any other is replaced by the first, because its rating is
   that of another kind of cable, or 0. F gets the trefoil arrangement, whose
   rating is lower than flat (400 mm² copper: 823 A and 868 A).
2. **Sample and test projects** (owner-approved values, applied through
   the services):
   - `sample.gepro` and the Kerala sample: substation earth RE of T1
     1 Ohm, grid neutral earth RB 0.5 Ohm; spacing between parallel
     circuits 0.05 m (sample W2, W4), 0.1 m (sample W3), 0.12 m
     (Kerala W2).
   - `cov_radial_lv`: RE of T1 1 Ohm.
   - Cables in conduit (A1) that used a PEN in `voltage_test`,
     `cov_radial_lv`, `cov_advanced`, `cov_generation`,
     `cov_static_generation`, `cov_multisheet` and `cov_earthing` (W4, W7)
     get an additional protective core of the minimum size of
     IEC 60364-5-54 Table 54.2 (54F in older editions): S up to 16 mm²,
     16 mm² up to 35 mm².
   - `voltage_test` W5 (D1, aluminium multi-core cable) uses its armour,
     the 41 mm² steel strip it already stored (`4x16 A2XFY`).
   - `cov_earth_topology`, the `edge/` projects, `cov_impedance`,
     `cov_xward` and `cov_trafo3w` are unchanged.
3. **Failures kept** (owner): the sample and Kerala projects now fail
   E-14 and E-15 (an 11 kV earth fault raises the 1 Ohm substation earth
   to about 3 kV), and `cov_advanced` W2 fails the protective conductor
   heating check at 16 mm². These are what the data gives; the projects
   show them.

## Results

Balanced case; Ik1 = single line-to-earth fault current.

| Project | Node | Before | After |
| --- | --- | --- | --- |
| sample | 11 kV side of T1 | Ik1 5.364 / 2.937 kA | 2.990 / 2.053 kA; EPR 2990 V; Uf on the LV boards 2990 V |
| Kerala | 11 kV side of T1 | Ik1 5.776 / 4.798 kA | 3.155 / 2.556 kA; EPR 3155 V; Uf 3155 V |
| voltage_test | loads | Ik1 max 1.585, 0.678 kA | 1.265, 0.451 kA (W5 armour) |
| cov_radial_lv | loads | Ik1 max 3.079, 2.609, 6.508 kA | 2.471, 2.084, 5.459 kA |
| cov_advanced | loads | Ik1 max 5.127, 7.243 kA | 4.124, 5.932 kA |
| cov_generation | loads | Ik1 max 3.255 to 7.602 kA | 2.574 to 6.138 kA |
| cov_static_generation | loads | Ik1 max 4.024 to 7.581 kA | 3.192 to 6.125 kA |
| cov_multisheet | boards and loads | Ik1 max 1.927, 2.476 kA; EPR 101.3 V | 1.549, 2.012 kA; EPR 127.9 V |

Rules: E-21 no longer lists the corrected cables; E-25 no longer lists the
parallel lines of the two samples; E-14 and E-15 fail and E-22 passes in
the two samples; `cov_advanced` W2 fails *CPE conductor sized for fault
current*. No disconnection-time result changed.

## Consequences

- New cables no longer raise E-21 under the default TN-S system.
- The constructed test networks of `tools/baseline/build_earthing_project.py`
  set PVC and method A1 on their cables, so they keep the inputs they were
  built with.
- Saving through the services writes element `uid`s into the files (the
  current format); the session test now checks isolation with a new
  element.
