# 0045. Shared substation earth and stress voltages (IEC 60364-4-44 §442)

- Status: Proposed (owner asked for backlog E07 and C18 on 2026-12-11);
  implemented 2026-12-11 on `feat/earthing-inputs`; baseline updated 2026-12-11 (owner approval).
  Owner acceptance of the ADR is pending.
- Date: 2026-12-11
- Related: [backlog](../backlog.md) E07, C18 (new: C20),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

A transformer's substation earth RE is one electrode. ADR 0043 enters it
on the transformer and places it in the return path model twice: as an
electrode at the HV node, and as the LV neutral earth (*Linked*) or the
earth of the LV exposed parts at the substation (*Separate* in TT or IT,
isolated neutral). The model solves the HV zone and the LV zone apart, so
each zone sees its own copy of RE and nothing of the other zone:

- For an HV earth fault, the LV PEN and the LV electrodes are not in
  parallel with RE. The EPR is overstated, and the voltage that reaches
  the LV exposed parts is not computed.
- E-15 (TN-a fault voltage) used Uf = EPR, or 0.5·EPR where the LV zone
  has another electrode (IS 732 4.5.2.2.1). The factor 0.5 is a rule of
  thumb. In the test chain of `tests/services/test_mv_earth_potential.py`
  (11 kV, RE 1 Ω, a 16 mm² cable with PE to a board with RA 10 Ω) the
  board sees 0.996 of the EPR, not half of it: the PE is a much better
  conductor than the 10 Ω electrode.
- With *Separate* earthing only E-15 (*Linked*) was checked. The stress
  voltages U1 and U2 of IEC 60364-4-44 §442.2 on LV equipment were not
  (backlog E07).

## Decision

### 1. One electrode, two zones (C18)

`NetworkModel.substation_earth_links` lists each two-winding transformer
whose RE (> 0) is on the return layer at both of its nodes: *Linked*,
isolated neutral, or *Separate* in TT or IT. A *Separate* neutral in TN
puts the LV return conductors on RB, so it has no link. An ideal RE (0)
already earths both nodes ideally, so it needs no link either.

Each zone is solved with the return layer of every zone linked to it
(transitively) attached at RE (`returnpath.AttachedEarth`):

- the attached zones bring their return conductors (Z_ss), switching
  devices and PHASE sections as joins, and their electrodes and bonded
  source neutrals;
- RE is counted once: the zone being solved keeps its own entry, and the
  attached side drops its copy;
- attached parts that do not reach the zone are left out (they carry no
  current for its faults);
- the neutral earth of a grid in an attached zone is left out. The grid
  stands for the upstream network, whose neutral is earthed at its own
  source and not at the node where the grid is drawn. Without this rule a
  grid drawn at the HV terminal would earth the LV side ideally (RA 0).

The phase conductors of an attached zone carry no current for a fault in
the zone being solved, so only its return layer is needed. The solve gives
the voltage at every attached node per unit fault current (`transfer` in
`lg_corrections`).

The same attached view gives RA (`electrode_resistances`), so RA, the L-G
corrections and the EPR use one model.

### 2. Fault voltage from the model (C18)

New node result **Uf** (`uf_v`) on LV nodes: the highest return-layer
voltage that an earth fault above 1 kV passes on to the node
(`returnpath.transferred_voltages`). Only values above 0 are written.

**E-15** takes Uf as the highest `uf_v` at the LV nodes of the
transformer's zone outside the substation: nodes reached from the
transformer through a line, not only through switching devices (the
substation LV board is at RE's potential and inside its earth area, which
E-14 covers). Without such nodes, Uf is the potential of RE. The 0.5
factor is removed. The limit (permissible touch voltage for the fault
duration) and the fault duration are unchanged.

This is an upper bound: the voltage is taken against remote earth, as the
EPR in E-14. The soil near an LV electrode that carries current rises
with it, which lowers the real touch voltage; that needs a surface
potential model (out of scope, as in ADR 0038).

### 3. Stress voltages, rule E-22 (E07)

**E-22 (fail): Voltage across LV equipment insulation (U1, U2) from a
high voltage earth fault within the permissible limit.** Checked on transformer LV windings
(up to 1 kV) whose HV node has an EPR result, with R·IE the potential of
RE (the larger of the own and the received EPR of the HV node, as E-15):

| System | Arrangement | U1 (LV equipment in the substation) | U2 (LV equipment of the installation) |
| --- | --- | --- | --- |
| TN | a (*Linked*) | U0 | U0 |
| TN | b (*Separate*) | R·IE + U0 | U0 |
| TT | a | U0 | R·IE + U0 |
| TT | b | R·IE + U0 | U0 |
| IT | a | √3·U0 | R·IE + √3·U0 |
| IT | b, or isolated neutral | R·IE + √3·U0 | √3·U0 |

These follow from where the neutral and the exposed parts are earthed
(IEC 60364-4-44 442.2, Table 44.A1): U1 rises where the exposed parts of
the substation are on RE and the neutral is not; U2 rises where the
neutral is on RE and the installation's exposed parts are on their own
electrodes. IT takes √3·U0, since a first fault may be present. An
isolated IT neutral is taken as arrangement b (it is not connected to
RE).

The limit is U0 + 250 V for a fault lasting more than 5 s and U0 + 1200 V
up to 5 s (Table 44.A2), with the line-to-line voltage as U0 where the IT
neutral is not distributed (table note). The data is in
`gelectrical/database/standards/stress_voltage.json`, read by
`core/standards.permissible_stress_voltage`. The fault duration is that
of E-15.

### 4. Smaller fixes

- `NetworkModel.node_electrodes` read the earth entries with the TN-S
  default instead of the project default system, so a source with
  *Default* and a *Separate* neutral lost its RE electrode where the
  project default is TT or IT. It now takes `default_system`. No test
  project moves.

### 5. Presentation (owner, 2026-12-11)

Results use the symbols of the standards as captions, with a short
description in the tooltip of each result row (result records now carry
the field tooltip to the inspector):

| Where | Caption | Meaning |
| --- | --- | --- |
| Node | UE, IE | Earth potential rise of the electrode and current into it, L-G fault at this node (IEC 61936-1); was *EPR (L-G fault here)*, *Earth current (L-G fault here)* |
| Node | UE (other faults, max) | Highest UE from L-G faults at other nodes of the same voltage level; was *EPR (L-G faults elsewhere, max)* |
| LV node | Uf | Potential of the exposed parts from HV earth faults through RE (IEC 60364-4-44 §442) |
| Transformer | Uf, UTp | Value and limit of E-15 |
| Transformer | U1, U2, *U1, U2 permissible* | Values and limit of E-22 |
| Transformer | L-G fault current share on HV side | ADR 0044 HV share (1/√3 for Dyn) |

- A result is shown wherever it applies, 0 included (owner, 2026-12-11):
  UE and IE at every earthed node (0 where the fault current returns only
  through metallic conductors, for example at the transformer LV board),
  *UE (other faults, max)* at earthed nodes where faults at other nodes of
  the level were computed, Uf at every LV node that HV faults reach through
  RE.
- *UE (other faults, max)* counts faults of the same voltage level only.
  The voltage from HV faults through RE is Uf, so the two no longer
  report one effect twice.
- The HV share was a node result on every LV node of a transformer zone
  (ADR 0044). It is a transformer property, so it moves to the
  transformer. The coordination view takes it from the earthing model
  (`EarthingModel.hv_side_factors`) of the analysed copy for its HV side
  markers. The share holds for one transformer between the node and the
  HV device; a selection spanning two transformer stages (for example
  33/11/0.415 kV, Dyn and Dyn: 2/3 at 33 kV) still uses the share of the
  first transformer only.
- Rule captions and tooltips are written in plain words (AGENTS.md, *User-facing
  text*): E-15 *TN: voltage on LV equipment enclosures (Uf) from a high
  voltage earth fault within the permissible touch voltage*, E-22 *Voltage
  across LV equipment insulation (U1, U2) from a high voltage earth fault
  within the permissible limit*, and the no-return warning *No earth fault
  current here: the earthing conductors reach no earth electrode or earthed
  source*.

No value changes with these; the stored baseline changes in captions and
rows only.

## Not covered

- RE of a three-winding transformer at its HV node (backlog C07) and the
  body earth RE of a generator with a *Separate* neutral in TN: no link,
  E-15 keeps Uf = EPR there.
- **A grid drawn at a transformer's HV node** earths that node ideally
  through its *Solid* neutral (or through RB), so the EPR there is 0 and
  E-14, E-15 and E-22 pass trivially. This was already so before this ADR
  (ADR 0043 notes, `cov_multisheet`). Physically the utility neutral is
  earthed at its own source and an HV fault at the substation returns
  through RE and the earth. Recorded as backlog C20.
- The IT second fault (ADR 0039) keeps its own solve without attached
  zones.

## Alternatives considered

- **Keep the 0.5 factor** with the coupled EPR. It double counts the LV
  electrodes, which already lower the EPR in the model, and it can
  understate Uf by half where the PE is a good conductor. Rejected.
- **One network for all zones.** The phase layers of the other zones
  would carry no current but add unknowns, and the zones would no longer
  map to pandapower's per-zone loop correction. Rejected in favour of
  attaching the return layers only.
- **Take Uf at every LV node, the substation board included.** Uf is
  then always the EPR, and E-15 duplicates E-14 for equipment inside the
  substation earth area. Rejected.
- **Check only *Separate* windings in E-22** (backlog wording). TT-a and
  IT-a stress the installation's equipment (U2) as much as b stresses the
  substation's (U1). Both are checked.

## Consequences

- MV L-G currents, EPR and earth current change where a transformer has
  RE > 0 and the LV side has return conductors with electrodes or other
  earthed sources; E-15 values change wherever the LV zone has nodes
  beyond a line. RA at LV nodes can fall where the HV side has further
  earths (screened cables to other substations).
- New results: Uf on LV nodes; Uf, UTp, U1, U2 on transformers; E-22
  entries in the rules check.
- Test chain (11 kV, grid RB 0.5 Ω, 2 km screened cable, T1 *Linked* RE
  1 Ω, TN-S, W2 16 mm² with PE to B4):

  | Case | Before: I_k1 at B2, EPR, E-15 Uf | After |
  | --- | --- | --- |
  | B4 without electrode | 8.8933 kA, 1793.4 V, 1793.4 V | unchanged (the LV PE reaches no other earth) |
  | B4 with RA 10 Ω | 8.8933 kA, 1793.4 V, 896.7 V (0.5·EPR) | 8.8808 kA, 1681.3 V, 1675.2 V |
  | TT-a, E-22 | not checked | U2 = 2033.0 V > 1439.6 V (U0 + 1200 V), fails |
  | TN *Separate* RB 5 Ω, E-22 | not checked | U1 = 2033.0 V > 1439.6 V, fails |

- Regression baseline: only `cov_multisheet` moves (new E-22 pass on T1;
  its EPR is 0, see C20). No baseline project has an MV chain with
  RE > 0 (open item of E03).

## Verification

- `tests/services/test_mv_earth_potential.py`: the coupled EPR, earth
  current into RE and board voltage against the closed form
  RE' = RE ∥ (Z_ss + RA); E-15 equal to the board voltage; E-22 values for
  TN-a, TT-a and TN-b.
- `tests/engine/test_standards.py`: Table 44.A2 values and the 5 s
  boundary.
- The Table 44.A1 formulas and the Table 44.A2 values were written
  without the standard's text at hand (the formulas also follow from
  where the neutral and exposed parts are earthed). The owner to check
  them against IEC 60364-4-44 and IS 732:2019 4.5.2.2 before acceptance.
- Regression baseline capture before and after (validation log,
  2026-12-11).
