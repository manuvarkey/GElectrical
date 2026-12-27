# 0092. Line checks: RCCB above, reduced neutral, missing short-time current rating

- Status: Accepted (owner, 2026-12-27), built
- Date: 2026-12-27
- Related: [ADR 0091](0091-each-fault-with-the-curve-that-detects-it.md), [ADR 0077](0077-line-rule-beyond-the-damage-curve.md),
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md); backlog C120, C121, C122

## Context

Three gaps were found while ADR 0091 was built. The owner decided on 2026-12-27 to correct them. "All projects" below are the 23
projects of ADR 0091, balanced and unbalanced, compared at full precision.

## Part 1: line, transformer and motor below an RCCB (C120)

L-04, T-02, T-03, V-02 and V-03 read the line curve of the nearest device that clears a fault. An RCCB has no such curve, so they failed
for everything below one, also where the breaker or fuse above it gives the protection.

**Decision.** These rules take the nearest device with overcurrent protection and pass over an RCCB, as L-09 does. Without such a
device they fail, as before. The let-through energy and the cut-off peak come from the same device, so L-08 of bus trunking below an RCCB
uses them too. L-05 and L-06 do not change: the RCCB clears the fault to earth, and its time counts. The coordination view shows the device
that the rules use.

| Verdict that moves, all projects | Before | After | Why |
| --- | --- | --- | --- |
| L-04, `neutral_faults` W5 | Failed | Not checked | Below an RCCB. The breaker above decides now. Its let-through energy for the largest fault is not known, as for the other lines of this project |

No other verdict and no value moves. By hand: line of 20 A, 2 kA for 1 s, below an RCCB. With a C16 breaker above: failed before, passes now. With
C32: failed before and now. With no breaker above: failed before and now.

## Part 2: largest L-N fault with a reduced neutral (C121)

L-04 checks up to the largest fault at the origin, with the phase conductors. L-09 checked the smallest L-N fault, with the neutral. The larger
L-N faults were not checked against a neutral smaller than the phases, so it could overheat without a message.

**Decision: L-09 is extended.** With a neutral smaller than the phase conductors it checks all L-N faults from the smallest at the far end to the
largest at the origin. L-09 already knows the neutral, its missing data and the time it withstands. L-04 is not suited: it compares whole
curves, also the overload range. A breaker rated for the phases always fails there against the curve of a smaller neutral, though no L-N
fault is that small. A new rule would report one cause twice.

- The worst fault can lie between the two ends, for example just below the instantaneous trip of a breaker with a time delay. The trip curve
  and the damage curve are straight between their points on a logarithmic chart, so their points and the two ends are checked.
- Below 0.1 s the let-through energy of the device is used where it has this data. Without it, a fault that carries more energy in 0.01 s
  than the neutral withstands is *Not checked* (as L-04, ADR 0077).
- *Not checked* where the size of the neutral or the largest L-N fault is not known, unless another fault fails the rule.
- A neutral of at least 0.99 times the phase counts as a full one. The size of some lines follows from rounded resistances.
- Lines with a full neutral do not change.
- The caption is now *Short circuits (L-L, L-N) are cleared before the line conductors overheat*.

IEC 60364-4-43 431.2 asks for overcurrent detection in a neutral smaller than the phases, unless the device of the phases protects it against
short circuit. This check shows whether it does. **Not verified** against the text, as in ADR 0091. The other condition of the clause, the
largest neutral current in normal service, is rule L-07. *Correction (owner, 2026-12-27):* the two rules together do not replace
the detection that the clause asks for in a smaller neutral. See [ADR 0091](0091-each-fault-with-the-curve-that-detects-it.md), *Clauses*, and backlog C128.

| Verdict that moves, all projects | Before | After | Why |
| --- | --- | --- | --- |
| L-09, `neutral_faults` W4 | Passed | Not checked | Half a neutral. The largest L-N fault of 32 kA carries 10.3e6 A²s in 0.01 s, the neutral withstands 2.1e6. The let-through energy of the breaker Q4 (C16) is not known. L-04 is not checked there for the same reason |

No other verdict and no value moves. By hand (`tests/engine/test_neutral_fault_rules.py`), half a neutral:

| Case | L-09 before | L-09 now |
| --- | --- | --- |
| C16, neutral withstands 160000 A²s, largest L-N 3 kA (90000 A²s in 0.01 s) | Passed | Passed |
| The same with 7 kA (490000 A²s), no let-through data | Passed | Not checked |
| The same with let-through data below 160000 A²s | Passed | Passed |
| The same data, neutral of 0.2 times the phase (25600 A²s) | Passed | Failed |
| Breaker with 0.3 s delay up to 12 kA, neutral withstands 25e6 A²s, L-N 5 to 14 kA | Passed | Failed (43e6 A²s just below 12 kA) |

## Part 3: line without a short-time current rating (C122)

55 of the 109 lines in the library have no short-time current rating (1 s), for the phases or for the protective conductor. L-04 had no damage
curve to compare with and failed, as if the device were wrong. L-05 and L-06 failed in the same way for the protective conductor.

**Decision.** The rules are *Not checked* and name the missing rating, where nothing else fails them:

| Rule | Not checked | Still fails |
| --- | --- | --- |
| L-04 | No rating of the phase conductors | No overcurrent protection above, no trip curve, or a device rated above the line |
| L-05, L-06 | No rating of the protective conductor of a generic line, the only one with this value as an input | No device above, no trip curve, or no protective conductor (0 for a cable, or R0g open) |

L-09 does this already (ADR 0091). The coordination view draws no strip for such a line. T-02 and V-02 use other data.

No verdict and no value of the projects moves. By hand (`tests/engine/test_line_checks.py`), line of 20 A without a rating, C16 above: L-04 failed
before, *Not checked* now. With C32: failed before and now.
