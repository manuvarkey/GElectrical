# 0046. TT boards fed from TN, return conductors connected at one end, E-15 per TN board

- Status: Accepted (owner, 2026-12-14); implemented 2026-12-11 on
  `claude/tn-tt-board-earthing-415fb2`, on top of `feat/earthing-inputs`
  (ADR 0045); baseline updated 2026-12-11 (owner approval).
  The closed form of section 1 for a fault onto a conductor connected at the
  source end only is replaced by the open-end fault place of
  [ADR 0066](0066-fault-places-and-grid-earthing.md) (built 2026-12-23): the open end is one more node of the
  zone model. It gives the same values for a single radial feed (the 21
  test projects move only in the last digit); at a grid bus RB is no longer
  in the loop.
- Date: 2026-12-11
- Related: [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [ADR 0045](0045-shared-substation-earth-and-stress-voltages.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

A common arrangement: TN from the transformer to the main board, then a
sub-board set to TT, with its own earth electrode RA. The incoming
cable's armour must not join the TT enclosures to the TN protective
conductor. A test of this case (11 kV supply, T1 TN-S *Linked*, RE 1 Ω,
main board B3, 16 mm² armoured cable W2 to the TT board B4 with RA 10 Ω)
showed three gaps:

1. **E-22 ignored the TT board.** It only looked at the transformer's own
   system (TN-a) and reported U2 = U0 = 240 V. The neutral of B4 comes
   from the TN system, which is on RE, so an HV earth fault raises it to
   about 1793 V while B4's enclosures stay on RA. The insulation of B4's
   equipment sees about 2033 V, above the 1440 V limit.
2. **The armour could not be connected at one end only.** The return
   conductor field offered *Connected at both ends* and *Not connected*.
   The usual practice is one end only. Common UK practice (IET guidance
   for outbuildings and EV chargers) connects the armour at the TN end and
   insulates it from the TT enclosure. Some installations earth it at the
   TT board instead.
3. **E-15 fell back to RE's own voltage.** The only TN board (B3) was
   inside the substation, so no TN node lay beyond a line. E-15 then
   checked RE's potential, which repeats E-14 for equipment that stands
   on RE.

## Decision

### 1. Return conductor connected at one end only

Two new values of the line field *Return conductor* (cable and custom
line: armour, external CPE, screens):

- *Connected at source end only*: on the earth of the end nearer the
  supply.
- *Connected at load end only*: on the earth of the receiving board.

The source end is found from the network (`get_upstream_nodes`). A line
with no single upstream end (meshed) gets no line fault value and is
checked as before.

**Faults at the nodes.** A conductor open at one end carries no current
for a fault at a node, so the line is an earth return line, exactly like
*Not connected*. Every node result (RA, Isc L-G, UE, Uf) is the same as
with *Not connected*. The pandapower zero sequence of the line is the
earth return one, as for *Not connected*.

**Fault onto the conductor itself.** The line keeps its metallic loop
(`Line.metallic_loop_impedance`; R1, X1, R0, X0 of the connected
conductor at 20 °C, stored as `metallic_values`).

- *Source end only*: the current goes out on the phase and back on the
  conductor to the source end node A. The loop is the corrected L-G loop
  at A plus the line's metallic loop:
  I = c·U0 / |(2·Z1 + Z0 + ΔZ0)/3 at A + Z_m(line)|, for the maximum and
  minimum case (`PandaPowerModel.return_conductor_faults`). If A has no
  earth return path the current is 0. Other paths that also feed the far
  end are left out. That gives the lower current, which is on the safe
  side for the disconnection check. The line shows *Isc (L-G onto return
  conductor, max/min)*. *Automatic disconnection time of line* uses this
  current in place of the L-G current of the far node.
- *Load end only*: a fault onto the conductor returns through the far
  board's earth (RA) and the earth, like a fault at the far node. The rule
  keeps the far node's current. With an MCB at the source end it fails:
  the cable needs an RCD at its source end.

The short-circuit rating of screens connected at one end is kept: they
carry the current of a fault onto themselves.

### 2. E-22 on TT boards fed from a TN system

`earthingrules.board_stress_checks`, for every busbar that sets TT:

1. Take the zone's source windings that are TN with the neutral on RE
   (*Linked*, TN-a), fed from an HV node with an earth potential result.
   A TT-a source is already checked on the transformer (ADR 0045).
2. Find the neutral node (`_neutral_node`). The neutral carries no earth
   fault current where it runs apart from the PE, so it keeps the voltage
   of the point where it was last joined to it. Walk from the board to the
   source; the downstream end of the nearest line with a PEN is that point
   (TN-C-S split). Without a PEN line it is the source node (TN-S, joined
   at the star point).
3. For each HV earth fault: U2 = |V(neutral node) − V(board)| + U0. V is
   the return-layer voltage from the coupled return path model (ADR 0045).
   V(board) is 0 for a proper TT board. It is not 0 when a return
   conductor still joins the board's enclosures to the TN PE (for example
   armour connected at both ends). Then the enclosures rise too and only
   the difference counts. The voltages are compared as magnitudes; they
   come from the same mostly resistive network, so their angles are close.
4. The limit is U0 + 1200 V up to 5 s and U0 + 250 V above (Table 44.A2),
   for the time that fault lasts. The fault with the smallest margin is
   kept.

Every TN source of the board's zone is followed, and every HV fault that
reaches the neutral counts. A board fed from more than one substation, or
from earths joined by cable screens, gets the worst case. The board shows
U2 and *U2 permissible*. E-22 now matches busbars as well as
transformers. The transformer keeps its own U1 and U2 (ADR 0045).

### 3. E-15 on each TN board

`earthingrules.tn_board_checks`, for each *Linked* TN winding:

- every TN busbar of the zone outside the substation (reached from the
  transformer through a line) is checked: Uf at its node for each HV
  fault, against UTp for the time that fault lasts. The smallest margin is
  kept. Busbars set to TT or IT are left out (their enclosures are on
  their own electrodes);
- the transformer gets the worst of all TN nodes outside the substation,
  busbar or not;
- no fallback: with no TN node outside the substation there is no E-15
  entry. The substation's own equipment stands on RE and is covered by
  E-14.

E-15 now matches busbars as well as transformers. The busbars show Uf and
UTp.

### 4. Voltages kept per HV fault

`returnpath.transferred_voltages(..., per_fault=True)` returns
`{node: {fault node: V}}`, and the earthing model keeps it as
`transferred_by_fault`. The node result Uf is still the highest of the
faults. Each fault's clearing time is that of the devices upstream of the
busbar at the fault node, or of the transformer fed from it
(`_hv_fault_times`). Without either, or without a fault current, the
rules check maximum time is used. Before this, E-15 paired the highest Uf
from any fault with the clearing time of the transformer's own HV fault.

## Not covered

- Whether the TT electrode is far enough from RE and from the TN
  electrodes to be independent, and whether TN and TT enclosures can be
  touched at the same time. The model assumes independent electrodes and
  checks neither. The installer has to confirm both.
- **The part between the cable end and the TT board's RCD.** It must be
  class II, or covered by an RCD at the source end of the cable. Not
  checked.
- **A cable connected at the source end carries the TN earth voltage to the TT
  site.** That includes an HV fault rise or a broken PEN. Its end must be
  insulated from the TT enclosure and out of reach. Not checked.
- **One-end connection of a PEN** (CPE *Neutral*) makes no sense, but the field
  allows it. The cable is then taken as earth return.
- **IT boards set below a TN system** are not checked by E-22: an IT system
  needs its own isolated source.
- **The busbar Uf shown is the highest of the faults.** UTp is for the fault with
  the smallest margin. With one HV fault location (the usual case) the two
  match.

## Alternatives considered

- **Model the open end of the conductor as its own node in the return path
  solve.** That is exact also for meshed networks, but it touches every
  part of the solver for a value only one rule uses. The closed form is
  exact for a radial feed and errs on the safe side otherwise. Rejected.
- **Use the load end fault for both one-end options.** With the source
  end connection the board fault returns through RA (about 21 A), so the
  line would always fail. That is wrong: the armour fault is a TN loop.
  Rejected.
- **Show the TT board U2 on the transformer** (worst board). The
  transformer's U2 stands for its own system (TN-a: U0). Mixing the two
  would hide which board fails. The board shows its own value instead.
- **Keep E-15 on the transformer only.** The user then cannot see which
  board fails. Kept as the transformer's summary, with each board added.

## Consequences

- New field values; old files load unchanged (no migration, the old
  values keep their meaning).
- New results: *Isc (L-G onto return conductor)* on lines connected at
  the source end; U2 and its limit on TT boards fed from TN; Uf and UTp on
  TN boards outside the substation.
- E-22 can now fail on TT boards fed from a TN system. E-15 moves from
  "highest Uf, transformer's fault time" to "each board, each fault with
  its own time". It disappears where there is no TN node outside the
  substation.
- Test case (11 kV, grid RB 0.5 Ω, 2 km screened cable, T1 TN-S *Linked*
  RE 1 Ω, Q1 63 A MCB, W2 16 mm² with 44 mm² steel armour, 30 m, B4 TT RA
  10 Ω; `tests/services/test_tn_tt_board.py`):

  | Item | Before | After |
  | --- | --- | --- |
  | E-22 on B4 (armour not connected) | not checked; T1 U2 = 240 V passes | U2 = 2033 V > 1440 V, fails |
  | E-22 on B4 (armour at both ends) | not checked | U2 = 257 V, passes (enclosures rise with the PE) |
  | E-15 | T1: Uf = 1793 V (RE itself), fails | no entry (no TN board outside the substation) |
  | W2, armour at source end only | value not available | Isc onto armour 1.04 kA (min); line check passes with the 63 A MCB |
  | W2, armour at load end only | value not available | far node 21 A; line check fails (needs an RCD at Q1) |
  | Node results, armour at one end | — | identical to *Not connected* |

- Regression baseline (capture against the ADR 0045 commit): no value
  moves. Every project: the return conductor selection list has four
  entries. `cov_multisheet`: E-15 pass entries and UTp rows (478 V) on its
  two TN boards outside the substation; the transformer keeps UTp 478 V
  (its Uf is 0, see C20). Faults that raise nothing are left out of the
  smallest-margin choice, so the limit shown belongs to the source's own
  HV fault.

## Verification

- `tests/services/test_tn_tt_board.py`: node results unchanged by a
  one-end connection; the source end fault against the closed form; the
  line rule with each connection; E-22 on B4 (TN-S, TN-C-S split at B6,
  armour at both ends); no E-15 without TN boards outside the substation;
  E-15 on a TN board B5 and its worst value on T1.
- `tests/engine/test_earthing_inputs.py`: return bonding, earth return
  section and metallic loop of the cable and custom line types; per-fault
  transferred voltages; worst fault pairing.
- Existing earthing and MV tests (`test_mv_earth_potential.py`,
  `test_earthing*.py`, `test_returnpath.py`) and the regression baseline.
