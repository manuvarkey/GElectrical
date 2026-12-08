# 0039. IT second fault

- Status: Accepted (owner, 2026-12-08). Not implemented; after ADR 0038.
- Date: 2026-12-08
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md)
  (owner decision 3: first fault only, second fault in a later ADR),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md) (return-path model)

## Context

ADR 0037 checks the IT first fault (E-11, RA·Id ≤ UL) and the insulation
monitoring device (E-12). The second fault is not checked. The disconnection
checks of lines and loads use the minimum L-G current of the normal
short-circuit run, which in an IT zone (isolated or high-impedance neutral)
is not the current that flows for a second fault; what pandapower returns
there today is to be measured before implementation.

IEC 60364-4-41 §411.6.4:

- Exposed-conductive-parts interconnected by a protective conductor
  (collectively earthed): conditions as for TN, Zs ≤ U/(2·Ia) without a
  distributed neutral, or Z′s ≤ U₀/(2·Ia) with a distributed neutral, with
  the TN disconnection times (ADR 0037 already gives IT circuits the TN
  column of Table 41.1).
- Exposed-conductive-parts earthed in groups or individually: conditions
  as for TT, RA·Ia ≤ 50 V.

## Decision

### 1. Arrangement of exposed parts from the data

The second-fault current flows from phase A at the first fault, through
whatever connects the two exposed parts, to the second fault on phase B.
The return-path model of ADR 0038 calculates that connection:

- A metallic PE path between the two points (exposed parts interconnected):
  RA ends up in parallel and drops out; the TN-like condition applies.
- No metallic path between groups (separate electrodes, a TT busbar
  override below the IT source): the current goes through RA₁ + RA₂ in
  series; the TT-like condition applies.

The arrangement is therefore derived from the cable CPE data, the busbar
`r_grid` electrodes and the busbar overrides; no separate setting.

### 2. Data

- New field on IT-capable sources (grid, generator, transformer, both
  sides of the three-winding transformer): *Neutral distributed* (bool,
  default false), shown only for IT like the other IT fields.

### 3. Calculation

- Per line and load in an IT zone, Zs (or Z′s) is the phase-PE loop from
  the return-path model with the IT source neutral taken as solidly
  earthed. The 1/2 factor of §411.6.4 covers the worst-case position of the
  second fault, so pairs of fault locations are not enumerated.
- I_2nd = U/(2·Zs), or U₀/(2·Z′s) with a distributed neutral; minimum
  case (c_min, conductors at the fault end temperature as for the L-G
  minimum). Stored as a node result.
- Where the ladder handles the zone (radial), no second pandapower run is
  needed: the source neutral impedance is a ladder input. Meshed zones use
  an extra L-G run with the IT sources solidly earthed. The implementation
  records which applies.

### 4. Rules

- In IT zones the disconnection checks of lines and loads use I_2nd in
  place of the normal minimum L-G current.
- **E-17** (exposed parts interconnected): second-fault disconnection
  within the TN time of Table 41.1. Fail.
- **E-18** (exposed parts in groups): RA·Ia ≤ 50 V for the device of the
  group (RCD I_Δn where fitted). Fail.

## Alternatives considered

- **A setting for the arrangement of exposed parts**: proposed first;
  replaced by derivation from the data once ADR 0038 was accepted.
- **Enumerating second-fault pairs**: exact but combinatorial; the
  standard's 1/2 factor gives the design condition.

## Consequences

- Only IT zones change; in the baseline only `cov_earthing`. Before/after
  values and owner approval (regression baseline §6).
- Depends on ADR 0038 for the return-path model.

## Verification

- Unit tests against hand calculations: interconnected exposed parts with
  and without a distributed neutral, two groups with separate electrodes.
- `cov_earthing.gepro` IT zones; regression baseline changes listed and
  approved.
