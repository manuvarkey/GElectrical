# 0064. Fault durations with each limit, grid earth fault clearing time, disconnection time, U1 on the LV node

- Status: Accepted (owner request, 2026-12-21; baseline update for the added and moved results approved 2026-12-21)
- Date: 2026-12-21
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md),
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0060](0060-grid-node-earthing.md),
  [ADR 0062](0062-earth-fault-result-placement-and-categories.md) (amended here)

## Context

UE permissible, UTp and *U1/U2 permissible* depend on how long the HV
earth fault lasts (tF), but no result showed that time or what it came
from. A fault with no protective device drawn upstream took the rules
check maximum disconnection time (5 s by default). That is always the
case at the grid bus, because the utility's protection is not drawn.

U1 showed on the LV busbars in the substation and, as a copy, on the
transformer. A substation with no LV busbar drawn showed U1 only on the
transformer, never on its LV node.

The disconnection rules P-01 and P-02 compared the device's clearing
time at Ik min with the Table 41.1 limit, but only the limit was shown.
The limit sat under *Ratings and limits*, apart from the protection
results it belongs to.

## Decision

1. **Grid earth fault clearing time.** The grid gets *Earth fault
   clearing time* (`fault_clear_time`, s): the time the utility's backup
   protection takes to clear an HV earth fault. New grids get 3 s. No
   standard gives a default clearing time. IEC 62271-1 lists 1 s as the
   preferred rated short-time duration, with 0.5, 2 and 3 s as
   alternatives; 3 s is the conservative one, and it covers backup
   protection. Stored grids get 0, which means *not given*, so their
   results do not move (migration `ELEMENT_V0_VALUES`).
2. **Order of the fault duration** (`EarthingModel.fault_duration`):
   the protective devices drawn upstream (slowest upper-curve time at
   Ik1), else the longest given clearing time of the in-service grids in
   the zone of the fault node, else the rules check maximum disconnection
   time. With no fault current, the maximum disconnection time applies.
   A current below a device curve, or a device without a curve, never
   clears the fault (1e6 s), as before.
3. **One function per limit check.** Each check returns
   `Check(value, limit, t_f, basis)` (`earthingrules.Check`):
   `hv_earth_checks` (UE, E-14), `board_checks` (Uf against UTp, E-15;
   the stress voltage against Table 44.A2, E-22) and `_table_stress`
   (Table 44.A1). The rules and the results read the same values. The
   limit formulas stay functions of their inputs:
   `standards.permissible_touch_voltage(t)` and
   `standards.permissible_stress_voltage(t, U0)`.
4. **tF with each limit.** Each permissible value is followed by its
   fault duration and a text naming the fault and the device:

   | Limit | Duration | Basis |
   | --- | --- | --- |
   | UE permissible (HV nodes) | `ue_limit_t_s` *tF (UE permissible)* | `ue_limit_basis` |
   | UTp (LV busbars outside the substation) | `u_tp_t_s` *tF (UTp)* | `u_tp_basis` |
   | U1/U2 permissible (LV busbars and substation nodes) | `u12_limit_t_s` *tF (U1/U2 permissible)* | `u12_limit_basis` |

   Example basis: *Earth fault at B2, 4.85 kA, cleared by Q1*, or
   *Earth fault at B1, 9.56 kA: no protective device upstream, clearing
   time of grid G1*. A tooltip is one fixed sentence per result, so the
   fault and the device are in their own text result.
5. **U1 on the LV node (amends ADR 0062 §2).** U1 and *U1/U2
   permissible* are worked out for every LV node inside the substation,
   with or without a busbar. Inside means: the transformer's LV node,
   the nodes joined to it by switching devices only, and the busbars
   whose exposed parts are on RE. They show on the node results and on
   the busbar there. The transformer no longer carries a copy; it keeps
   the HV share of an LV fault (`lg_hv_factor`). E-15 lists busbars
   only. E-22 lists the busbars and, for the nodes of a substation with
   no busbar, the transformer, with the worst such node, unless a busbar
   of that substation already shows a U1 as bad or worse (backlog C70,
   2026-12-21).
6. **Disconnection time.** Lines and loads with a disconnection time
   limit get *Disconnection time* (`disc_time`, s), the slowest
   upper-curve time of the upstream devices at the fault current of rules
   P-01 and P-02. That current is the device's Ik min, or the lower fault
   onto a return conductor earthed at the source end only. They also get
   *Disconnection time from* (`disc_time_from`), the current and the
   device. Where no time can be given, only that text is shown: no
   device, no curve, or a current below the curve. IT second-fault
   circuits (rules E-17, E-18) get neither (backlog C68). The limit's
   basis caption is now *Disconnection time limit basis*.
7. **Result categories (amends ADR 0062 §7).**
   - *Protection and selectivity*: the disconnection time, its limit and
     both basis texts, with the device let-through values.
   - *Short circuit*: every fault current, including the faults onto a
     return conductor and the IT second fault.
   - *Earth fault and potentials*: voltages, earth currents and their
     limits with tF.
   - *Ratings and limits* is renamed *Ratings* and holds the conductor
     withstand values k²S² (Icw²t on bus trunking).

## Consequences

- No calculated value moves in stored projects: their grids have no
  clearing time, so the fault durations stay as they were. The baseline
  gains the new result keys, and the transformers lose `u1_v` and
  `u12_limit_v`. A new grid gives 3 s, so UE permissible at a grid bus
  with no device drawn becomes UTp(3 s) = 77 V, against 76 V at 5 s.
- Found while doing this (backlog C69): P-01, P-02 and E-17 referred
  the device's trip current the wrong way across a transformer. Fixed by
  the addendum below (owner approved).

## Alternatives considered

- **Name the fault and device in the tooltip.** Not possible: a
  tooltip is one fixed sentence per result code.
- **Keep U1 on the transformer.** Rejected by the owner: the LV node is
  where the stress voltage applies.
- **A grid default equal to the maximum disconnection time.** That
  would only repeat the 5 s fallback; 3 s is still conservative and
  closer to utility practice.

## Addendum A1: trip current referred across a transformer (C69, owner approved 2026-12-21)

A device at vn_device sees the fault current of a circuit at vn_node as
I_node·vn_node/vn_device (power balance; the CPE rules, line protection
and the clearing times already used this). Its trip current Ia is
therefore referred to the circuit with vn_device/vn_node. P-01, P-02 and
E-17 used vn_node/vn_device, and the E-18 operating current
(`earthingrules._operating_current`) did the same. That made the check
lenient by (vn_device/vn_node)², about 700 for 11/0.415 kV. All four now
use vn_device/vn_node.

Effect in the baseline projects: cov_multisheet X1 (0.415 kV load, only
the 11 kV breaker Q0 upstream, limit 0.4 s), P-02 *Passed* → *Failed*.
Q0 needs 630 A (11 kV side) to trip within 0.4 s; Ik min 6.026 kA at
0.415 kV gives Q0 about 227 A, and its disconnection time is 48 s.
sample W5 (5 s limit) passes as before. No other rule result moves.

Still open (backlog C21): the HV share of an LV earth fault (1/√3 for
Dyn) is applied neither here nor in the clearing times.
