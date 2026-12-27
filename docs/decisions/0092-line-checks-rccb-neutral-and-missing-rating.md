# 0092. Line checks: RCCB above, reduced neutral, missing short-time current rating

- Status: Built, awaiting the owner's approval of the verdicts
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
