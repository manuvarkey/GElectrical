# 0042. One definition of the earth electrode resistance RA

- Status: Accepted (owner, 2026-12-10); implemented 2026-12-10. The parallel
  sum of electrodes is replaced by the Thevenin impedance of the return
  layer ([ADR 0043](0043-earthing-inputs-and-earth-return-path.md)
  implementation note 5, owner 2026-12-10).
- Date: 2026-12-10
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0039](0039-it-second-fault.md), [backlog](../backlog.md) S06,
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The application used two different values for "the earth electrode of the
exposed parts at a node" (RA):

- `NetworkModel.gnode_res_mapping`: on every path from the node to each
  source, the first busbar with an electrode (`r_grid`); the electrodes
  found are taken in parallel. Paths stop at transformers and ignore
  whether the lines have a protective conductor, and the search also used
  switched-off lines and open switches. It gave RA for rule E-08 (TT,
  RA x IΔn), the IT first fault (E-11) and the simple 3*RA correction of
  the line to earth fault.
- The IT second fault (E-18) already used the electrodes of the node's
  *metallic group*: the nodes joined by metallic return conductors.

The first definition can take an electrode the exposed parts are not
connected to (the source electrode across a TT cable without PE), and it
misses electrodes of other boards joined by the PE.

## Decision

RA at a node is the parallel resistance of all electrodes joined to the
node by metallic return conductors (PE, PEN, armour, screens bonded at
both ends) in the in-service network, 0 if there is none
(`returnpath.electrode_resistances`, IEC 60364-4-41 411.5: RA is the sum
of the resistances of the earth electrode and the protective conductor of
the exposed parts). Lines without a metallic return (CPE *None*, earth
return geometries) separate the groups; transformers end them.

This one value is used by E-08, the IT first fault, the IT second fault
(E-18) and the simple 3*RA correction. `gnode_res_mapping` and its path
search (`all_simple_paths` per node and source) are removed.

## Consequences

Before/after on the regression projects (baseline capture of the previous
commit against this one). No analysis result, report or rules check
message changed; only the per-node RA recorded in `topology.json` moved:

| Project | Nodes | RA before (Ohm) | RA after (Ohm) | Why |
| --- | --- | --- | --- | --- |
| cov_earthing | far ends of W5, W6 (loads X4, X5) | 50 | 0 | cables with CPE *None*: the loads' exposed parts reach no electrode |
| cov_multisheet | 11 nodes of boards joined by PEN cables | 10 or 100 | 9.09 | both board electrodes (10 and 100 Ohm) in parallel instead of the nearest one |
| cov_multisheet | beyond W13 (out of service) and Q14 (open) | 10 | 0 | switched-off parts reach no electrode |

Elsewhere RA can now be lower (more electrodes in parallel), or 0 where
no protective conductor reaches an electrode; E-08 then reports "RA not
given" (E-08_NV) instead of using an unconnected electrode.
