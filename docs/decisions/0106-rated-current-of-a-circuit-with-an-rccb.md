# 0106. Rated current and type of a circuit with an RCCB

- Status: Accepted by the owner, 2027-01-01 (D1 to D4). D5 added on 2027-01-02, form chosen by the owner, changed values not yet approved
- Date: 2027-01-01
- Related: [evaluation of the code structure](../audits/2027-01-01-code-structure.md) F1, [ADR 0037](0037-earthing-systems-and-disconnection-times.md) section 3,
  [ADR 0092](0092-line-checks-rccb-neutral-and-missing-rating.md)

## Context

IEC 60364-4-41 Table 41.1 gives the longest disconnection time of a final circuit, up to a rated current of 63 A with socket outlets and 32 A with fixed equipment. All other circuits have
the longer time of a distribution circuit. The program took the rated current from the nearest breaker or fuse above, and a breaker or fuse below made the circuit a distribution circuit.

An RCCB is a breaker by its element, but it trips on earth fault current only. So a 16 A circuit with an RCCB of 40 A counted as one of 40 A and got 5 s in place of 0.4 s. The cable between the
two counted as a distribution circuit. Rule E-13, a 30 mA RCD for socket outlets up to 32 A, was not applied. These errors are on the unsafe side.

## Decision

**D1. An RCCB does not start or end a circuit.** It gives no overcurrent protection. A circuit starts at a breaker or fuse, and ends where the next one starts another circuit. The cable between a miniature circuit
breaker (MCB) and an RCCB has the limit of the final circuit. An RCCB that feeds several MCBs is in a distribution circuit, as before.

**D2. Rated current: the lowest one of the breaker or fuse at the start of the circuit and the RCCBs from there to the element.** An RCCB never raises it.
An RCCB without a breaker or fuse above it keeps its own rated current: a circuit cannot be rated higher than a device in it. Without this rule such a circuit would have no rated current, or that of a
breaker in front of the transformer, and its limit would go from 0.4 to 5 s.

**D3. A circuit type set by hand counts on an RCCB too,** for all that is below it in the circuit. If both devices have one, the nearest to the element counts. A type set on the breaker or fuse now also holds
below an RCCB that is set to *Auto*; before, the RCCB stopped it.

**D4. Contactors stay as they are.** A contactor is a part of the circuit, with or without an overload relay. The role *overcurrent* of `topology.devices_above`, which the evaluation proposed, would stop at a
contactor with a relay. The cable from the MCB to the contactor of a motor would then be a distribution circuit with 5 s in place of 0.4 s.

**D5. The circuit behind a transformer is another circuit** (2027-01-02, backlog C193). The search for the breaker or fuse above stops at the transformer, for the rated current and for a type set by hand. Before, a 400 V circuit
without a device of its own took the 20 A of a breaker at 11 kV as they are. Such a circuit has no known rated current now and gets the time of a distribution circuit, as a circuit without any device did already. It is usually large, or protected
in front of the transformer. The text beside the limit says that there is no protective device on this side of the transformer, and up to which rated current the shorter time of Table 41.1 is needed.

The search downwards still goes through a transformer. A cable in front of it that feeds circuits with their own breakers stays in a distribution circuit.

The rule is in one place, `NetworkTopology.circuit_devices`, for the search upwards and downwards.

With D1 and D2 alone the limit can only become shorter or stay, never longer. Only a type set by hand on the breaker or fuse (D3) can make it longer.

## Values before and after

TN-S, 231 V to earth, Table 41.1 time 0.4 s, distribution circuit 5 s:

| Circuit | In before | Limit before | In after | Limit after |
| --- | --- | --- | --- | --- |
| Fixed equipment, MCB 16 A | 16 A | 0.4 s | 16 A | 0.4 s |
| Fixed equipment, MCB 16 A, RCCB 40 A | 40 A | 5 s | 16 A | 0.4 s |
| Socket outlets, MCB 32 A, RCCB 80 A | 80 A | 5 s | 32 A | 0.4 s |
| Cable between MCB 16 A and RCCB 40 A | 16 A | 5 s, distribution circuit | 16 A | 0.4 s |
| Fixed equipment, fuse 16 A, RCCB 40 A | 40 A | 5 s | 16 A | 0.4 s |
| Socket outlets, MCB 16 A, RCCB 40 A 300 mA: rule E-13 | 40 A | not applied | 16 A | warning |
| The same, RCCB 25 A | 25 A | warning | 16 A | warning |
| RCCB 40 A 300 mA first, then MCB 16 A: rule E-13 | 16 A | warning | 16 A | warning |
| Cable between MCB 32 A and RCCB 40 A that feeds MCBs of 16 and 10 A | 32 A | 5 s | 32 A | 5 s |
| Cable below that RCCB | 40 A | 5 s | 32 A | 5 s |
| Two supplies, MCB 20 A with RCCB 80 A, and MCB 32 A | 32 A | 0.4 s | 20 A | 0.4 s |
| Socket outlets, RCCB 40 A alone | 40 A | 0.4 s | 40 A | 0.4 s |
| Socket outlets, MCB 80 A, RCCB 63 A | 63 A | 0.4 s | 63 A | 0.4 s |
| Motor, MCB 32 A, contactor with or without relay, both cables | 32 A | 0.4 s | 32 A | 0.4 s |

Sample and test projects, all 26, results and rule verdicts of the stored study settings:

| Project | Change |
| --- | --- |
| `tests/neutral_faults`, W5 and X5 | In of the circuit 40 to 16 A, limit 0.4 s as before. Rule E-13 now applies to X5 and passes |
| All others, among them every project of `tests/baseline` | None |

### D5: circuits behind a transformer

TN, no device behind the transformer unless stated:

| Circuit | In before | Limit before | In after | Limit after |
| --- | --- | --- | --- | --- |
| 400 V, fixed equipment, 20 A at 11 kV (also two transformers in series, or a three-winding one) | 20 A | 0.4 s | None | 5 s |
| The same, socket outlets | 20 A | 0.4 s, E-13 warns | None | 5 s, E-13 does not apply |
| The same, MCB 16 A behind the transformer | 16 A | 0.4 s | 16 A | 0.4 s |
| Socket outlets, RCCB 40 A alone behind the transformer | 20 A | 0.4 s, E-13 warns | 40 A | 0.4 s, E-13 does not apply |
| Fixed equipment, RCCB 40 A alone behind the transformer | 20 A | 0.4 s | 40 A | 5 s |
| 110 V control circuit, MCB 6 A at 400 V | 6 A | 0.8 s | None | 5 s, see the known limits |
| 690 V behind a step-up transformer, MCB 40 A at 400 V | 40 A | 5 s | None | 5 s |
| Type *Final circuit, fixed equipment* set on the breaker at 11 kV, 20 A | 20 A | 0.4 s | None | 5 s |
| Cable in front of the transformer, MCB 16 A, no device behind | 16 A | 0.4 s | 16 A | 0.4 s |
| The same, with an MCB behind the transformer | 16 A | 5 s | 16 A | 5 s |
| No device up to the source | None | 5 s | None | 5 s |

Sample and test projects, all 26, balanced and unbalanced:

| Project | Change |
| --- | --- |
| `tests/projects/cov_multisheet`, X1 (Q0, 63 A at 11 kV) | Limit 0.4 to 5 s, and its text. No rule verdict changes |
| `sample_files/sample`, W5 (Q1, 80 A at 11 kV) | Text only: *In 80 A* is left out. 5 s as before |
| All others | None |

## Known limits

- **A small circuit behind a transformer that is protected in front of it only**, such as a 110 V control circuit behind an MCB of 6 A at 400 V, gets 5 s, which is too long. Its real limit is that of a final circuit (0.8 s in TN). The text beside the limit says so, but no rule
  reports it, and a type set by hand on the device in front does not help. A breaker or fuse drawn behind the transformer gives the right limit.
- Rule E-13 (30 mA RCD for socket outlets up to 32 A) does not apply without a rated current, as for a circuit without any device.

- The cable in front of an RCCB that is rated lower than its breaker, such as MCB 80 A and RCCB 63 A, still gets the limit for 80 A (5 s), as before.

## Alternatives considered

- Only the breaker or fuse gives the rated current: simpler to say, but makes the limit of a circuit with an RCCB alone longer, see D2.
- The role *overcurrent* for both directions: see D4.
- D5, the rated current of the device in front referred to the voltage of the circuit (20 A at 11 kV are 550 A at 400 V): right for the small control circuit too, but more code for a rare case.
- D5, the short time of Table 41.1 where no rated current is known: on the safe side, but too strict for most of these circuits, which are large.
- D5, the search downwards stops at the transformer as well: two cables of `cov_two_wire`, which feed circuits with their own breakers behind a transformer, would become final circuits with 0.4 s in place of 5 s.

## Consequences

Limits get shorter at circuits with an RCCB, and rule E-13 finds circuits that it did not check before. P-01 and P-02 can fail where they passed. Behind a transformer limits get longer (D5), so P-01 and P-02 can pass where they failed.

## Verification

`tests/engine/test_circuit_rated_current.py` holds the cases of the table. See the [validation log](../migration/validation.md), 2027-01-01 and 2027-01-02.
