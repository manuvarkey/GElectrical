# 0058. HV earth fault voltages on every LV board: one calculation for Uf and the stress voltage

- Status: Implemented by [ADR 0062](0062-earth-fault-result-placement-and-categories.md) with amendments (2026-12-21): U1 on substation busbars instead of the transformer, the Table 44.A1 value as a floor inside the substation, E-15 on every outside busbar
- Proposed: owner request, 2026-12-18
- Date: 2026-12-18
- Related: [ADR 0045](0045-shared-substation-earth-and-stress-voltages.md),
  [ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md),
  [ADR 0047](0047-earth-networks.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

An HV earth fault raises the substation earth RE. Through the LV
earthing conductors and the neutral this passes two voltages to the LV
equipment of the installation (IEC 60364-4-44 442.2):

- **Uf**, the voltage of the equipment enclosures against earth. It is a
  touch voltage and must stay within UTp (Figure 44.A2). Rule E-15.
- **The stress voltage**, between live parts and enclosure, which the
  equipment insulation must withstand: U1 inside the substation, U2 in
  the installation. The limit is U0 + 1200 V for faults up to 5 s and
  U0 + 250 V above (Table 44.A2). Rule E-22.

Today these are worked out by separate checks, each for one earthing
arrangement:

| Check | Busbars it covers | Shows |
| --- | --- | --- |
| `tn_board_checks` (ADR 0046 §3) | TN busbars outside the substation | Uf, UTp |
| `board_stress_checks` (ADR 0046 §2) | Busbars that **set** TT themselves, LV, fed from a linked TN source | U2, *U2 permissible* |
| `stress_checks` (ADR 0045) | Transformers only, from Table 44.A1 by the winding's system | U1, U2, *U1, U2 permissible* |

A busbar shows these fields only when its arrangement matches one of the
checks. The owner found that users are confused by fields that appear on
some busbars and not on others with no visible reason. A value that
passes is better shown than left out (AGENTS.md: "Show a result wherever
it applies, 0 included").

The split also leaves two real cases unchecked:

1. **A TT busbar that inherits TT** (below a TT busbar, or in a TT zone)
   with its own electrode. Its neutral still comes from the source, and
   its enclosures sit on yet another earth. It shows no U2 and E-22 does
   not check it.
2. **A TT busbar whose enclosures are tied back to the TN earth.** That
   happens with a return conductor connected at both ends, or an
   electrode on the same or a linked network as RE. Its enclosures rise
   with the TN earth, but E-15 leaves out TT busbars, so its Uf is not
   checked. Rule C22(a) reports the conductor, not the voltage.

The cases of Table 44.A1 (TN-a, TN-b, TT-a, TT-b, IT-a, IT-b) are not
separate physics. Each is one calculation, the neutral voltage against
the enclosure voltage, worked out for one arrangement. The coupled return
path model (ADR 0045) already gives the voltage at every LV node for
each HV fault, so the calculation can be done directly at every board.

## Decision

### 1. Which busbars

Every in-service LV busbar (nominal voltage known, up to 1 kV) in a zone
that contains at least one source winding fed from an HV node with an
earth potential result (`_hv_fed_windings`), whatever its earthing system
(TN, TT or IT) and whether or not it has its own electrode.

Without such a source (an LV-only project, or before a line-to-ground
short-circuit run) no HV earth fault reaches the board. Nothing applies,
so the fields are not shown. That is the only condition left, and it can
be stated in one sentence.

### 2. Inside or outside the substation

For each source, `_substation_nodes` (ADR 0047 phase 3) splits the
busbars:

- **Inside** (enclosures on RE, or joined to the transformer by switching
  devices only): the stress voltage is shown as **U1** with
  *U1 permissible*.
- **Outside**: the stress voltage is shown as **U2** with
  *U2 permissible*, and Uf is shown with **UTp**.

Inside the substation the ground rises together with the enclosures, so
Uf against remote earth is not the touch voltage. Comparing it with UTp
would show a failure that is not real. Touch voltage there is rule E-14,
on the substation earth. A busbar inside the substation therefore shows
Uf without UTp, and its tooltip says that the touch voltage is checked on
the substation earth (E-14).

A busbar fed from more than one source is inside for a source when it is
inside that source's substation. It takes the worst case over its
sources (section 4), with the caption of the source that gives it.

### 3. The calculation

For each HV fault f that reaches the zone (`transferred_by_fault`) and
each source winding s of the zone:

- **V_enc(f)**: the return-layer voltage at the busbar node, from the
  coupled return path model. It is 0 where the fault passes no voltage to
  the node (for example a TT board on an independent electrode).
- **V_N(f, s)**: the voltage of the neutral at the board.
  - Source with the neutral joined to the protective conductor (TN): the
    voltage at `_neutral_node`. That is the load end of the nearest line
    with a PEN on the way to the source, else the source node (ADR 0046
    §2).
  - Source with the neutral on an earth of its own (TT, IT): the voltage
    of the earth network that holds the neutral. *Linked* (neutral on RE):
    the voltage of RE, which is the voltage at the source node. *Separate*
    (RB): the voltage of RB, 0 when RB is independent of RE. Isolated
    neutral: 0, taken at remote earth, as Table 44.A1 does.
- **Uf(f)** = V_enc(f).
- **Stress(f, s)** = |V_N(f, s) − V_enc(f)| + U_s, with U_s = U0, or
  √3·U0 in IT (a first fault may be present, as in ADR 0045).
- The limits are those used now. UTp is for the time fault f lasts
  (`_hv_fault_times`). The stress limit is from Table 44.A2 for that time,
  with the line-to-line voltage in place of U0 in IT without a
  distributed neutral.

The voltages are compared as magnitudes, as in ADR 0046. They come from
the same mostly resistive return network, so their angles are close.

The cases of Table 44.A1 come out without special handling:

| Arrangement | V_N | V_enc | Stress |
| --- | --- | --- | --- |
| TN board, neutral on RE (TN-a) | rises | rises (a little less with local electrodes) | ≈ U0 |
| Substation board, neutral on RB (TN-b, TT-b) | ≈ 0 | RE | RE + U0 (U1) |
| TT board, neutral on RE (TT-a, or TT below TN) | rises | 0 | V_N + U0 (U2) |
| TT board tied back to the TN earth | rises | rises | difference + U0; Uf shown and checked |
| IT board, neutral on RE through its impedance (IT-a) | rises | 0 | V_N + √3·U0 |

### 4. Worst case and display

Each busbar keeps, from all faults and sources, the Uf with the smallest
margin to UTp and the stress voltage with the smallest margin to its
limit (`_worst_fault`, as now). Where no fault raises anything, Uf is 0
and the stress voltage is U_s, with the time of the source's own HV fault
(as now). These values are shown, 0 included.

The values are also added to the node results of every LV node in such a
zone, so node elements show them too. Rule entries stay on busbars and
transformers, as now.

### 5. Rules

- **E-15** checks Uf against UTp on every busbar outside the substation,
  whatever its system. Its caption drops the leading "TN:": *Voltage on
  LV equipment enclosures (Uf) from a high voltage earth fault within the
  permissible touch voltage (E-15)*. The transformer keeps the worst of
  its boards outside the substation, any node (as now).
- **E-22** checks the stress voltage on every busbar of section 1, and on
  the transformer as now.
- **The transformer keeps its own U1 and U2 from Table 44.A1** (ADR 0045).
  They describe the equipment of the winding's own system and cover LV
  equipment that is not drawn as a busbar. ADR 0046 rejected showing the
  worst board on the transformer, and this ADR keeps that. With section 3
  the busbar values of that system should equal the transformer's, which
  makes a consistency check (Verification).

### 6. Captions and tooltips

| Field | Caption | Tooltip |
| --- | --- | --- |
| `uf_v` | Uf | Voltage on the metal enclosures of the equipment here, for the worst HV earth fault. |
| `u_tp_v` | UTp | Permissible touch voltage for the time that HV earth fault lasts. |
| `u1_v` / `u2_v` | U1 (substation) / U2 (installation) | Voltage between live parts and enclosure of the equipment here, for the worst HV earth fault. It is the rise of the neutral against the enclosures, plus U0. |
| `u12_limit_v` | U1 permissible / U2 permissible | As now (Table 44.A2 values on their own lines). |
| `uf_v`, inside the substation | Uf | Voltage on the metal enclosures of the equipment here, for the worst HV earth fault. The ground in the substation rises with them; touch voltage is checked on the substation earth (E-14). |

The field codes stay as they are. The busbar result fields are not
stored in `.gepro` files, so no migration is needed.

### 7. Code

- `earthingrules.board_checks(earthing)` replaces `tn_board_checks` and
  `board_stress_checks`. It returns one entry per LV busbar and node:
  `(gnode, ekey or None, inside, Uf, UTp, stress, limit, t_f)`.
  `epr_checks`, `RuleContext.stress` and
  `EarthingModel.add_transformer_results` read from it. `stress_checks`
  (transformer) stays.
- V_N of a TT or IT source with a *Separate* neutral needs the voltage of
  the RB network. Today `returnpath.transferred_voltages` gives node
  voltages only. The voltage of an earth network that holds no node's
  enclosures must be added to its result. The model solves it already,
  so this is a read-out, not a new model.

## Alternatives considered

- **Keep the system-by-system checks and add the two missing cases.**
  This closes the gaps but keeps fields appearing on some busbars and not
  others, which is the user's complaint. It also keeps three code paths
  that must agree.
- **Show U2 and Uf on busbars with an earth electrode only.** An
  electrode does not decide whether a voltage applies. The earthing
  arrangement does. A TN board without an electrode has the highest Uf,
  and a TN board with one still has U2 ≈ U0.
- **Show Uf with UTp inside the substation as well.** This would report
  failures that are not real, because the ground rises with the
  enclosures. A failing value with no failing rule confuses more than a
  missing one.
- **Show the worst board on the transformer.** Rejected by ADR 0046, and
  kept rejected (section 5).

## Consequences

- Every LV busbar fed from a transformer with an HV earth fault result
  shows Uf, and either U1 or U2 with its limit; outside the substation
  also UTp. Most of these values pass (Uf ≈ 0 on TT boards, stress ≈ U0
  on TN boards).
- E-15 and E-22 get new entries, most of them passing. New failures can
  appear only in the two gap cases of the Context, and they are real.
- Results change, so this needs before/after values on `sample_files/`
  and `tests/projects/` and owner approval of the baseline update
  (regression baseline §6). No value that is shown today should move,
  except where a busbar's worst case now includes a source or fault that
  was skipped before. Each such move is listed.
- The E-15 caption change is wording. It is taken in with the baseline
  update of the value changes.
- `docs/features.md` (E-15, E-22) and the user manual pages on earthing
  are updated. ADR 0045 and ADR 0046 get a note that the busbar checks
  are replaced by this ADR.

## Not covered

- Electrode independence and simultaneous reach (ADR 0046, *Not
  covered*) stay unchecked.
- IT boards set below a TN or TT source (no isolated source of their
  own) are checked with the source's neutral, as the formula gives. The
  configuration itself is not valid, and the earthing system rules report
  it.
- A TT busbar with no electrode has no earthed enclosures. Its Uf is 0
  and its stress voltage takes the enclosures at remote earth. The rules
  already report that no earth fault current flows there.

## Verification

To be done when this is implemented:

- `pixi run -e test test`. The new checks must give, on the ADR 0046
  test case (T1 TN-S *Linked*, RE 1 Ω, TT board B4 with RA 10 Ω), the same
  U2 = 2033 V on B4 with the armour not connected, and 257 V with it
  connected at both ends.
- Constructed cases, one per row of the table in section 3. The stress
  voltage of each busbar must match the transformer's Table 44.A1 value
  where it applies to that board, and each gap case must report its value.
- Before/after on `sample_files/` and `tests/projects/`: list every new
  E-15 and E-22 entry and every moved value. Record them in the
  [validation log](../migration/validation.md).
- `npm run e2e` and a manual check in the app: the fields appear on every
  LV busbar after a line-to-ground run, with their tooltips; a busbar
  inside the substation shows Uf without UTp.
