# 0106. Rated current and type of a circuit with an RCCB

- Status: Accepted by the owner, 2027-01-01 (decisions D1 and D3). D2 follows from them and is to be confirmed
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

The rule is in one place, `NetworkTopology.circuit_devices`, for the search upwards and downwards.

With D1 and D2 the limit can only become shorter or stay, never longer. Only a type set by hand on the breaker or fuse (D3) can make it longer.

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

## Known limits

- The cable in front of an RCCB that is rated lower than its breaker, such as MCB 80 A and RCCB 63 A, still gets the limit for 80 A (5 s), as before.
- The search for the device above goes through a transformer. A low voltage circuit without any device of its own takes the rated current of the device on the high voltage side, as before (backlog C193).

## Alternatives considered

- Only the breaker or fuse gives the rated current: simpler to say, but makes the limit of a circuit with an RCCB alone longer, see D2.
- The role *overcurrent* for both directions: see D4.

## Consequences

Limits get shorter at circuits with an RCCB, and rule E-13 finds circuits that it did not check before. P-01 and P-02 can fail where they passed.

## Verification

`tests/engine/test_circuit_rated_current.py` holds the cases of the table. See the [validation log](../migration/validation.md), 2027-01-01.
