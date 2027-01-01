# 0107. Devices without a usable trip curve are passed over

- Status: Accepted by the owner, 2027-01-01
- Date: 2027-01-01
- Related: [evaluation of the code structure](../audits/2027-01-01-code-structure.md) F2, [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md), [ADR 0065](0065-network-lookup-and-calculation-structure.md).
  Replaces the decision D1 of 2026-12-23 in ADR 0065 D3, where a device above has a curve

## Context

A breaker or fuse can be without a trip curve: a custom device whose curve was never entered, or a curve file with an error. The checks failed for the first. Of a curve with an error, the faulty points were left out
and the rest was used, which is a wrong curve. Selectivity already passed over a device without a curve.

## Decision

**D1. A curve is used whole or not at all.** With an error in any part, the release has no curve. An expression that is not allowed ([ADR 0011](0011-safe-expressions.md)) is still reported as an error.

**D2. All checks pass over a breaker or fuse without a trip curve and use the next device above that has one.** This is on the safe side for lines, loads and fault durations: if the device above clears the fault in time, the circuit is protected.
The zone in which that device must clear the faults then reaches past the device without a curve. An earth fault release alone counts for earth faults only.

**D3. If no device above has a trip curve, the checks fail** and name the nearest breaker or fuse. This holds for each way to a source, also for one without any other device on it. The clearing time of the utility is not used in this case.

**D4. Rule P-06 (warning) lists the devices with a missing curve or one with an error**, also where the other release of the device is good. Not listed: a contactor without a relay, an RCCB for its line curve, a device without an earth
fault release, and a release that the user switched off while the other one is there. If all releases are switched off, the device is listed, as it then protects nothing.

The rated current of a circuit ([ADR 0106](0106-rated-current-of-a-circuit-with-an-rccb.md)) still follows from the nearest breaker or fuse, with or without a curve.

The rule is in one place, `NetworkTopology.devices_above`. Its roles *line curve* and *earth curve* are the same as *overcurrent* and *clearing* now and are removed.

## Limits that the user must know

- **Selectivity is that with the next device above that has a curve.** *Total* then says nothing about the device that was passed over, which can trip first. P-06 lists it.
- If only the earth fault release of a device has an error, its line curve is used. For the clearing of faults this is on the safe side. But *Selectivity L-G* can show *Total* although this release of the upper device trips first. No rule reads this value, and
  P-06 lists the device.

## Values before and after

No value and no verdict of the sample and test projects moves, as no device in them is without a curve. What happens when the curve of each device is removed or spoiled is in the [validation log](../migration/validation.md), 2027-01-01.

## Alternatives considered

- Checks that need the curve are *Not checked*, a message when the project opens, and refusal of faulty files: built first and taken back, as it was much code for a rare case.

## Verification

`tests/engine/test_missing_trip_curves.py`.
