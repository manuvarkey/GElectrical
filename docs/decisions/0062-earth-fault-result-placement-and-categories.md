# 0062. Earth fault results by bus type, UE permissible, result categories, rule E-22/E-28 placement

- Status: Accepted (owner request, 2026-12-21; decisions on the open points and baseline update approved 2026-12-21); §2 (U1 on the transformer) and §7 (categories) amended by [ADR 0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md)
- Date: 2026-12-21
- Related: [ADR 0045](0045-shared-substation-earth-and-stress-voltages.md),
  [ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md),
  [ADR 0058](0058-hv-fault-voltages-on-every-lv-board.md) (implemented here, with the amendments below),
  [ADR 0060](0060-grid-node-earthing.md)

## Context

The HV earth fault results (UE, IE, Uf, U1, U2 and their limits) were
shown where each separate check happened to put them: UE and IE on every
node with a result, U1 and U2 on the transformer, U2 on some TT boards, Uf
on TN boards (ADR 0058 lists the gaps). E-14 compared UE with UTp, but no
result showed the limit next to UE. The *No earth
fault current here* warning listed every line and load at the node. The
inspector listed results in one long table.

## Decision

1. **UE permissible.** HV buses get *UE permissible* (`ue_limit_v`) =
   UTp for the clearing time of the fault there (IEC 61936-1 10.4,
   EN 50522 5.4.2), with no touch voltage measures assumed: without
   measures the touch voltage can reach UE (owner, 2026-12-21). E-14
   compares UE with it (the limit is unchanged) and its caption says to
   provide measures and verify the touch voltages when it fails. E-14
   lists the electrode holder and the busbar at the node.
2. **Where each result shows.**
   - UE, *UE (other faults, max)*, *UE permissible*, IE and r (reduction
     factor IE/Ik1): HV buses only (vn > 1 kV), grid and substation HV
     buses included.
   - U1 and *U1/U2 permissible*: LV busbars inside the substation (the
     zone of a transformer LV winding, at the winding's node), and the
     transformer itself, with the worst U1 of its substation and at least
     its Table 44.A1 value, so U1 shows even with no busbar drawn there
     (owner, 2026-12-21). *Amended by ADR 0064 §5: U1 is on the LV nodes
     of the substation, with or without a busbar, and no longer on the
     transformer.*
   - U2, Uf, UTp and *U1/U2 permissible*: the other LV busbars fed from a
     transformer with an HV earth fault result, whatever their earthing
     system. The label *U2 permissible* is now *U1/U2 permissible*.
   - The transformer shows no Uf or UTp, and has no E-15 entry: each
     board shows its own (owner, 2026-12-21). It keeps the HV share of an
     LV earth fault (`lg_hv_factor`).
   - No other node shows these values.
3. **One board calculation** (`earthingrules.board_checks`, ADR 0058):
   for every LV busbar in the zone of an HV-fed winding, for each HV fault,
   the neutral voltage (TN: at the neutral node; linked TT/IT: the
   transferred voltage; separate: 0) and the enclosure voltage give Uf and
   the stress voltage |VN − Venc| + U0 (√3·U0 in IT). The worst over the
   sources is kept.
4. **Amendment to ADR 0058: Table 44.A1 floor inside the substation.** The
   busbar model gives U1 = U0 for a separate neutral earth (TN-b), but
   Table 44.A1 gives U1 = UE + U0 there, because the LV equipment frames in
   the substation are on RE while the neutral is on RB. Substation busbars
   take the worse of the two (`stress_checks` per winding node); the owner
   confirmed U1 = U0 + Uf here (2026-12-21).
5. **E-15 and E-22 on busbars.** E-15 is checked on outside busbars of any
   earthing system (not only TN). E-22 lists busbars only.
6. **E-28 on the busbar only.** *No earth fault current here* is reported
   on the busbar at the affected node, not on every line and load there.
7. **Result categories.** The inspector shows results under headings, as
   it shows inputs: *Load flow*, *Short circuit*, *Earth fault and
   potentials*, *Protection and selectivity*, *Ratings and limits*. The
   category follows from the result code (`elementmodel/resultcategories.py`);
   the backend sends it with each result (`ResultField.category`) in that
   order. The let-through values of the upstream device shown on a line
   (`i2t_lt_3ph`, `i2t_lt_1ph`, `ip_cut_ka`) are under *Protection and
   selectivity*, the voltage unbalance (`unbalance_perc`) under *Load
   flow*. *Amended by ADR 0064 §7: the disconnection time limit moves to
   Protection and selectivity, the fault currents onto a return conductor
   and of the IT second fault to Short circuit, and Ratings and limits
   becomes Ratings (the k²S² values).*

## Alternatives considered

- **UE permissible = 2 × UTp.** Built first, then rejected by the owner:
  with no touch voltage measures assumed, UE itself must stay within UTp.
- **U1 on the substation busbars only.** Built first, then changed by the
  owner: U1 shows on the transformer as well, so it is there also when no
  substation busbar is drawn.
- **The worst board's Uf on the transformer** (as before). Removed by the
  owner: a copy of one board's value on the transformer misleads.

## Consequences

- E-14 keeps its limit (UTp); the new E-14 entries on busbars take the
  result of their electrode holder.
- New results on busbars (Uf, UTp, U1, U2, U1/U2 permissible), removed
  from LV nodes (UE, IE) and from transformers (U2, Uf, UTp); the
  transformer's U1 is now the worst of its substation. New findings in
  cov_earth_cases: B8 (TT board whose enclosures are tied back to the TN
  earth) fails E-15 with Uf = 1300 V against UTp = 76 V; B9 fails E-22
  with U2 = 1553 V against 1440 V. These are the two cases ADR 0058 found
  unchecked.
- The TT-a U2 that was on the transformer now shows on the boards only.
- Reports still list results without the category headings (backlog C64).

## Verification

`tests/services/test_mv_earth_potential.py`, `test_tn_tt_board.py`,
`test_it_second_fault.py` (placement, values, E-14 limit, Table 44.A1
floor); `tests/engine/test_rule_ids.py` (E-28 scope, categories).
