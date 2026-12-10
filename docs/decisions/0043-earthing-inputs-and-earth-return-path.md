# 0043. Earthing inputs and nodes without an earth return path

- Status: Accepted (owner, 2026-12-10); implementation next
  ([backlog](../backlog.md) E06). An earlier prototype of decision 6 is
  not reused.
- Date: 2026-12-10
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md) (its implementation
  note on "a part of the return layer with no electrode" is replaced by
  decision 6), [ADR 0039](0039-it-second-fault.md),
  [ADR 0042](0042-earth-electrode-resistance-ra.md), [backlog](../backlog.md) E06,
  [project format §4](../architecture/project-format.md#4-compatibility-policy-proposed),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The return path model (ADR 0038) needs to know where the network touches
earth and through what resistance. Today the inputs cannot say this
clearly.

**One number, two meanings.** The value 0 means opposite things in
different fields:

| Field | Label | 0 means |
| --- | --- | --- |
| Busbar `r_grid` | Earth electrode resistance RA | no electrode, or not known |
| Grid `r_b` | Source electrode resistance RB | solidly earthed (ideal earth) |

**Mixed roles.** At a source busbar, `r_grid` is the source neutral
electrode (RB), but its label says RA. A transformer has only `xn_ohm` (a
neutral reactor). A generator counts as an earthed source but has no
earthing fields. There is nowhere to say whether a neutral is isolated,
whether neutral and body share one electrode, or what the substation
(HV side) earth is.

**Return conductors are described unevenly.**

- *Line (Custom Geometry)* has a "Fault current return path" field
  (`cpe`: *Neutral* or *Ground return*; *Armour* or *Ground return*) on
  the OH-with-neutral and armoured cable types only, and a separate
  *Screen bonding* field on single-core cables.
- The IEC LT cable and the armoured custom cable have no bonding choice;
  they are always taken as bonded at both ends.
- *Cross-bonded* screens are treated like *Single point* (earth return
  only). For a fault, cross-bonded screens form a continuous path earthed
  at both ends, so this is wrong.

**A missing electrode looks like a perfect earth.** A part of the return
layer that reaches no electrode and no source (for example a board behind
an earth-return OH line or a cable without PE, with no electrode given) is
tied to earth without resistance, only so that the equations can be
solved. For a fault inside that part this is a false earth path, and the
fault current is overstated: the unsafe direction. Example (11 kV, grid
250/150 MVA, 5 km earth-return OH line, two 1 km armoured cables, no
electrodes at SS1, SS2, SS3):

| RB at the grid | I_k1 max at SS1, SS2, SS3 (A) | I_k1 min (A) | Physically |
| --- | --- | --- | --- |
| 0 Ω | 1467, 1204, 986 | 1145, 834, 631 | no closed path: 0 |
| 1 Ω | 1339, 1085, 892 | 1035, 756, 581 | no closed path: 0 |

With 2 Ω at each substation the result is 1293, 1217, 1102 A. With 100 Ω
the loop at SS3 is about 36 Ω, higher than with no electrode at all, so
the model is not even monotonic in the electrode resistance.

The fix cannot just treat "0" as "no electrode": in old files 0 also
stands for "not modelled", and many networks need no electrode of their
own at a node because the earth conductor comes with the supply (PE, PEN,
armour). The inputs must say which case applies.

## Decision

### 1. Names (IEC 60364-4-44 §442, IS 732)

| Symbol | Meaning | Entered at |
| --- | --- | --- |
| **RE** | substation earth: HV side earth and transformer or generator body | transformer, generator, MV busbar |
| **RB** | LV system neutral earth, where separate from RE | transformer, generator, grid |
| **RA** | earth of the exposed parts of the LV installation | LV busbar |

The return path code and ADR 0038 used "RE" for any electrode; they adopt
these names.

### 2. Busbar

**Earth electrode**: *No local electrode* (default) or *Local electrode*
with R (> 0). R is labelled RA on LV busbars and RE above 1 kV.

*No local electrode* means just that: the node is earthed only if its
return conductors reach an electrode or source elsewhere.

### 3. Grid

**Neutral earthing**: *Isolated*, *Solid* (ideal earth, for example a
utility neutral earthed at many points) or *Electrode* with RB (> 0).

### 4. Transformer and generator

Per earthed winding (the `_mv` and `_lv` windings of a three-winding
transformer each get the set):

- **Neutral earthing**: *Isolated*, *Solid* or *Impedance* (RN, XN). The
  existing grounding reactor `xn_ohm` becomes XN.
- **Neutral and body**: *Linked* (the neutral is earthed through RE) or
  *Separate* (the neutral has its own electrode RB).
- **RE**, and **RB** when *Separate*: each *Ideal* or *Electrode* with
  R (> 0).

*Linked* and *Separate* are the "a" and "b" arrangements of IEC
60364-4-44 §442 (TN-a, TT-b and so on). They decide whether an HV fault's
EPR at RE reaches the LV neutral (rule E-15).

The *Earthing system* fields (ADR 0037) stay.

New rules, in the style of E-02:

- **E-19 (fail): one electrode entry per node, since the EPR may be
  understated.** An electrode on the source and one on a busbar at the
  same node are taken as two separate electrodes in parallel. Both sit at
  the same potential, so no current circulates between them; the risk is
  in the data:
  - the same electrode entered twice halves its resistance, which
    understates the EPR and overstates the fault current;
  - two electrodes close together interact, so their combined resistance
    is higher than the simple parallel value the model uses.

  The fix is to enter the combined (measured) resistance in one place.
- **E-20 (fail): neutral earthing matches the earthing system.** *IT*
  needs *Isolated* or *Impedance*; *TN* and *TT* need *Solid* or
  *Impedance*.

### 5. Lines and cables: one return conductor field

Every line with a metallic return conductor gets one field, **Return
conductor**:

- *Connected at both ends*: the conductor carries fault current back
  (COUPLED).
- *Not connected*: earth return only (EARTH).

| Element and type | Return conductor | Replaces |
| --- | --- | --- |
| IEC LT cable, CPE other than *None* | PE, armour or both | new (was always both ends) |
| Custom, armoured cable (type 6) | armour | `cpe` *Armour* / *Ground return* |
| Custom, single core with screen (types 7, 8) | screens | `bonding` |

Lines without a return conductor (IEC cable with CPE *None*, custom OH
earth-return types 0–2) always use earth return and show no field.

**OH lines with a neutral (custom types 3–5)** get a **CPE** field, like
the IEC LT cable:

- *Neutral (PEN)*: the neutral is a PEN (TN-C, or the TN-C part of a
  TN-C-S or PME supply) and carries the fault return (COUPLED).
- *None (earth return)*: the return is through earth only (EARTH), as
  for a TT or IT installation.

The existing `cpe` options (*Neutral* / *Ground return*) already mean
this. The change is in the model: *Neutral* is PHASE today (neutral
only); as COUPLED the neutral and the earth share the return where
electrodes connect to the neutral.

Sharing is not special to TN-C. Any return conductor that is connected
at both ends and earthed by electrodes shares the return with the earth
(PEN, PE, armour or screen), and the model solves the split. What the
system type decides is *which* conductor carries the return: the PEN in
TN-C, the PE in TN-S. Overhead distribution is TN-C (PEN) in practice;
OH lines with a separate PE conductor are uncommon and are not modelled.

New rule **E-21 (warning)**: a line with CPE *Neutral (PEN)* whose load
end is not *TN-C* or *TN-C-S*. Together with E-04 (PEN size), this keeps
the CPE choice consistent with the earthing system without deriving one
from the other.

*Cross-bonded* is dropped: for a fault it equals *Connected at both ends*,
and screen circulating currents in normal operation are not modelled.

The generic *Line* has no return conductor data and stays a metallic
return (PHASE), as in ADR 0038.

### 6. No earth return path

A node has **no earth return path** when its return part (return nodes
joined by connected return conductors and switching devices) contains no
electrode and no earthed source. Such a node gets **no earth-fault
current**:

- *Isc (L-G, max)* and *Isc (L-G, min)* are 0.
- *L-G return path* shows *No earth return path*.
- No earth current or EPR is reported for a fault there.
- The rules check adds a message naming the node, so the 0 A failures of
  the disconnection rules have a clear cause.

The solver keeps its internal tie of such a part to earth, only so the
equations can be solved. It carries no current for faults outside the
part.

Not covered:

- A node with no supply at all (an island) keeps pandapower's result
  (NaN); it is not reported as *No earth return path*.
- Capacitive earth-fault current of isolated MV systems stays out of
  scope, as in ADR 0038.
- The IT second fault (ADR 0039) is unchanged; aligning it is a follow-up.

### 7. Migration

The changes alter field meanings, so they need file version
`GELECTRICAL_FILE_REFERENCE_VER_1` and one central function,
`migrate_v0_to_v1` in `gelectrical/persistence/migrations.py` (project
format §4.3). No element handles old values by itself.

| Old value | New value |
| --- | --- |
| Busbar `r_grid` = 0 | *No local electrode* |
| Busbar `r_grid` > 0, not at a source | *Local electrode*, R = `r_grid` |
| Busbar `r_grid` > 0 at a transformer or generator | moved to the source: *Linked*, RE *Electrode* = `r_grid` |
| Busbar `r_grid` = 0 at a transformer or generator | *Linked*, RE *Ideal* |
| Busbar `r_grid` > 0 at a grid node | grid *Electrode*, RB = `r_grid` in parallel with `r_b` |
| Grid `r_b` = 0 | *Solid*, or *Isolated* if the earthing system is *IT* |
| Grid `r_b` > 0 | *Electrode*, RB = `r_b` |
| Transformer or generator neutral | *Isolated* if the earthing system is *IT* and `xn_ohm` = 0; *Impedance* (XN = `xn_ohm`) if `xn_ohm` > 0; otherwise *Solid* |
| Custom type 6 `cpe` *Armour* | *Connected at both ends* |
| Custom type 6 `cpe` *Ground return* | *Not connected* |
| Custom types 3–5 `cpe` *Neutral* | CPE *Neutral (PEN)* |
| Custom types 3–5 `cpe` *Ground return* | CPE *None (earth return)* |
| `bonding` *Both ends* or *Cross-bonded* | *Connected at both ends* |
| `bonding` *Single point* | *Not connected* |
| IEC LT cable | *Connected at both ends* |

These keep today's results everywhere except: the false earth path of
decision 6, cross-bonded cables, and OH lines with CPE *Neutral* (decision 5).

## Alternatives considered

- **Keep 0 as "no electrode" and only change the solver** (the prototype).
  It also zeroes nodes where the user simply did not model earthing, and
  leaves the mixed RA and RB roles. Rejected.
- **A *Not specified* electrode option** that keeps the ideal earth.
  Keeps a placeholder that hides real gaps. Rejected (owner).
- **Migrate `r_grid` = 0 as an electrode with R = 0.** This puts an ideal
  earth at every busbar: the armour and earth then share the return in
  every cable, so L-G currents rise in ordinary cable projects; junction
  nodes without a busbar still have no electrode; EPR and touch voltage
  read 0. Rejected.
- **A nominal high resistance** for a part without an electrode. Gives a
  small current from a made-up value. Rejected.
- **Keep the current and warn.** Disconnection checks would still pass on
  a current that cannot flow. Rejected.
- **Keep *Cross-bonded*.** Adds nothing for fault calculation. Rejected.
- **Derive the OH neutral return from the earthing system.** The system
  type does not tell whether the line's neutral is a PEN (TN-C) or only
  a neutral (TN-S, TT), and it hides the choice from the line data.
  Rejected in favour of the CPE field and rule E-21.

## Consequences

- Results change at nodes behind a line without a connected return
  conductor and with no electrode beyond it, on cross-bonded cables, and
  on OH lines with CPE *Neutral (PEN)*: the earth now shares the return
  where electrodes are given (higher L-G current). Known cases:
  - `cov_radial_lv`: the node behind W2 (custom earth-return OH line),
    I_k1 1.165 / 0.753 kA (max / min) becomes 0; the disconnection rule
    fails for W2 and X2.
  - `sample` (2 nodes behind W1) and `kerala_inspectorate_sample` (1 node
    behind W1): custom earth-return OH lines, no electrodes.
  - `cov_earthing`: loads X4, X5 behind W5, W6 (TT, CPE *None*, no RA).

  Exact before and after values go in the validation log when this is
  implemented. The regression baseline is updated only with owner
  approval.
- Sample files that intend a working earth-fault current behind an
  earth-return line need an electrode entered; the release notes say so.
- Inspector, property schemas, MCP tool docs and backend schemas change
  with the fields (`--write-docs`, `--write-schemas`).
- Rules E-08, E-11, E-14, E-15 and E-18 read the new fields instead of
  `r_grid` and `r_b`; E-19, E-20 and E-21 are new.

## Verification (when implemented)

- `migrate_v0_to_v1` on every file in `sample_files/` and
  `tests/projects/`; results compared with the baseline, with only the
  cases above moving.
- Engine tests for decision 6: TT without and with RA, connected return
  never floating, electrode beyond a switch, islands left as NaN, the
  solver tie carrying no current for faults elsewhere.
- Service test of a full analysis with *No earth return path*.
- Field and migration tests for each row of the migration table.
