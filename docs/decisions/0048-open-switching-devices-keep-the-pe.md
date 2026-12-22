# 0048. Open switching devices keep the protective conductor in the earth model

- Status: Accepted (owner, 2026-12-14; asked for on 2026-12-13, backlog C24).
  Phase 1 (code structure, identical results) and phase 2 (open devices,
  IT second fault on the earth model) implemented 2026-12-13 on
  `feat/c24-open-devices-pe`. Owner approved the values in
  [Results](#results) on 2026-12-13; baseline updated (`cov_multisheet`).
- Date: 2026-12-13
- Related: [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0039](0039-it-second-fault.md),
  [ADR 0045](0045-shared-substation-earth-and-stress-voltages.md),
  [ADR 0047](0047-earth-networks.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The return path model (`gelectrical/model/returnpath.py`) solves each
*zone*, the nodes joined by lines and closed switching devices, as two
layers: the phase conductors and the return conductors (PE, PEN, armour,
screens). Until now an open switch, breaker, fuse or contactor, and the
way of a changeover switch that is not selected, were left out of both
layers. The zone ended at the open device.

Physically only the phases open, and the neutral of a four-pole device.
The protective conductor of a switchboard runs through, and a PEN is
never switched (IEC 60364-5-54, IEC 60364-4-46). An open device is
usually a backup link, ready for use, with its PE already bonded. The
model therefore:

- left the electrodes and protective conductors beyond an open device out
  of the supplied side: RA, the earth-fault loop and the earth potential
  rise of the supplied side were computed without them;
- gave a de-energised board that is still on the PE no RA from the
  supplied side, no fault voltage from HV faults (Uf) and so no E-15 or
  E-22 check;
- reported *no earth return path* where the only electrode was beyond an
  open device.

A review of the code in the same pass found that the IT second fault
(ADR 0039) did not read the earth networks of ADR 0047. It rebuilt one
electrode per node, so two boards on one shared electrode became two
electrodes in parallel, and zones joined through a shared earth were not
attached. With the phase 1 inputs no LV zone holds a shared electrode,
so no result moved, but phase 2 of ADR 0047 would make it a real error.

## Decision

### 1. An open switching device joins the return layers of its ends

An open switch, circuit breaker, fuse or contactor, and the unselected
way of a changeover switch, join the return layers of their two nodes
without impedance. Their phases stay open. `NetworkModel.element_links`
lists the node pairs of each element with a *closed* flag; the return
path model reads it.

Lines and sources out of service keep dropping out completely, earthing
included (owner, 2026-12-13, as in ADR 0047 option B): the PE of a cable
is connected along with its phases, so a cable taken out of service is
taken out with its PE. A switching device is the different case of a
backup link whose PE stays bonded.

### 2. Zones follow the phases; open devices join their return layers

Zones are still the parts joined by lines and closed devices, so the
fault loops and pandapower's reference stay as they are. An open device
inside one zone is a return-only section (`BOND`). An open device between
two zones joins them in one group, as a shared earth network already did
(ADR 0045, 0047): each zone is solved with the return layers of the
others attached. This covers:

- a board beyond an open device (de-energised): its PE and electrodes
  are attached to the supplied zone;
- a normally open tie between two supplied zones: each zone's faults see
  the other's protective conductors and earths through the tie.

A de-energised zone has no fault of its own (pandapower gives no current
there, as before). Its nodes receive the earth potential rise and the
fault voltage Uf of the faults in the zones it is attached to, and get
their RA from the whole return layer.

### 3. No earth return path reads the attached layers

A node has an earth return path when its return layer reaches an earth
network or a bonded source, through its own zone or through the attached
return layers (open devices, shared networks). Before, only the zone's
own sections counted.

### 4. IT second fault on the earth network model

`it_second_fault` reads the same `ZoneEarth` as the line-to-earth
corrections (`zone_earth_of`), with each IT source taken as solidly
earthed and bonded (ADR 0039: the second fault closes through the
protective conductors, not through the source earth). Shared electrodes
count once, and attached return layers (open devices, shared networks)
count as for the first fault.

### 5. Neutral out of scope

Three-pole and four-pole changeovers differ in whether the neutral is
switched. Modelling that needs the neutral as its own layer, apart from
the PE. Owner, 2026-12-13: not part of this decision; it stays in the
backlog.

### 6. Code structure (identical results)

Done first, with the stored baseline identical:

- `solve_zone(nodes, branches, earth)` takes a `ZoneEarth` only and
  returns a `ZoneSolution` (`dz`, `voltages`, `transfer`); the per-node
  inputs are built with `zone_earth`. Before it took two input forms and
  returned a dict, a pair or a triple.
- RA (`electrode_resistances`) uses `return_impedances`, built on the
  same layer merge and earth connections as the fault solve, instead of a
  second copy (`thevenin_to_earth`, removed).
- One parallel-resistance rule (`_parallel`); `node_electrodes` removed.
- The node pairs of an element (changeover position, open devices) are
  read from `NetworkModel.element_links`.
- A zone that cannot be solved shows the basis *Estimate 3·RA (return
  path not solved)* with its L-G result instead of no basis (replaced by
  [ADR 0066](0066-fault-places-and-grid-earthing.md) section 3: no L-G value, basis *Not solved: no earth
  fault current*); an IT zone
  that cannot be solved gets no second-fault result instead of one
  without its electrodes. No baseline project reaches either case.

## Results

Baseline run after phase 2, against the stored baseline (2026-12-13).
Only `cov_multisheet` moves; every other project is identical. Rule
results (`rules.json`) are identical in every project.

`cov_multisheet`, sheet 2: switch Q14 is open; cable W14 runs from it to
load X14. Before, the PE stopped at Q14.

| Node | Value | Before | After |
| --- | --- | --- | --- |
| Q14 outgoing terminal | RA (`topology.json`) | none (no earth) | 9.188 Ω, the RA of the supplying board, through Q14's PE |
| W14 end (X14) | RA | none | 9.212 Ω (board RA and W14's PE) |
| Q14 outgoing terminal, W14 end | Uf (HV earth fault) | not shown | 0 V, as at the supplied boards of the sheet |

The supplied side does not move: no electrode lies beyond Q14. The
IT second fault does not move: no baseline project has a shared
electrode in an IT zone.

A first version solved every zone with an attached electrode. That added
the basis row *Return path model* (correction 0) at every node of
`cov_advanced`, and the basis and Uf = 0 V rows at the HV and LV nodes of
T2 and T3 in `cov_earthing`, where the grid's ideal neutral earth sits on
the substation earth node (backlog C20). Those zones gain nothing from
the solve, so the shortcut for zones without an electrode now only gives
way to electrodes beyond an open device.

## Consequences

- Earth-fault currents, RA, earth potential rise and fault voltages
  change wherever a switching device is open or a changeover is drawn;
  the stored baseline was updated with owner approval (2026-12-13).
- De-energised boards on the PE get RA, Uf and the E-15 and E-22 checks.
- The earth model has one input form and one result shape, which phase 2
  of ADR 0047 builds on.

## Alternatives considered

- **A switch PE as a line with earth return.** The PE across a switching
  device is the board's PE bar, with no length; a join without impedance
  is the physical model. The lines beyond it keep their own return
  conductor impedance with Carson earth terms.
- **Treat lines out of service like open switches.** Rejected by the
  owner: a cable's PE is connected with its phases.
- **One zone across open devices, with the phases split inside it.**
  Possible, but every zone function would need two connectivities. The
  attached-layer mechanism of ADR 0045 already models nodes that carry
  earth current only, so open devices reuse it.
