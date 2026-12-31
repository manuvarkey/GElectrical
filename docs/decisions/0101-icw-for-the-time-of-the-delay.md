# 0101. Icw of a breaker for the time it may take to trip

- Status: Proposed. Built 2026-12-31, waits for the approval of the owner
- Date: 2026-12-31
- Related: C177 of the [backlog](../backlog.md). Changes the short-time delay part of
  [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md)

## Context

The selectivity limit Is of a breaker with a short-time delay is at most its short-time withstand current Icw. An Icw holds for a stated time.
That time was in the library data, but was not compared with the time the breaker may need to trip.

In the library only the Legrand DPX3 1600 with electronic release is affected. Its Icw holds for 0.5 s, and its longest delay setting is 0.5 s.
The trip curve adds 20 %, so the breaker may take 0.6 s. The delays below 0.5 s are not affected (0.4 s gives 0.48 s).
The Legrand DMX3 and L&T C-Power have an Icw for 1 s and trip within 0.36 s and 0.64 s at that current.

## What the sources say

| Source | Content |
| --- | --- |
| IS/IEC 60947-2:2003, 4.3.5.4 (4.3.6.4 in later editions) | Icw is the current *assumed constant during the short-time delay*. The delay that belongs to it is at least 0.05 s, preferred values 0.05, 0.1, 0.25, 0.5 and 1 s. No conversion to another time |
| The same, 8.3.6.4 | After the Icw test the breaker has to break the same current, after it stayed closed for the *maximum available* delay setting |
| IS/IEC 60947-1:2004, 8.3.4.3 a), which the Icw test of part 2 refers to | If the test station cannot hold the current, it may fall below the specified value and the time is increased, provided that the I²t is not smaller and the peak is reached |
| ABB, *Low voltage selectivity with ABB circuit-breakers* (1SDC007100G0204), page 9 | Time selectivity with the instantaneous release off: Is = Icw. Tolerances count for the delays. Nothing about the time of the Icw |
| ABB, *The standard IEC 61439 in practice* | For assemblies I²t is constant up to 3 s, as long as the peak withstand current is kept |

Not confirmed: the present text of IEC 60947-2 (edition 6, 2024) and IEC 60947-1, as only the older Indian editions are public, and IEC 61439-1 itself.
No maker's guide was found that converts the Icw of a breaker to another time. The Icw of the DPX3 1600 and its 0.5 s come from technical sheet F01964EN/01.
Edition 02 was read and does not state them in its text.

## Decision

1. The time that counts is the longest trip time of the breaker at its Icw, read from the upper trip curve of its line protection. It has the tolerance and the opening time.
2. If the Icw holds for this time, Is is at most Icw, as before.
3. If not, Is is at most **Icw × √(time of the Icw / trip time)**, the current with the same I²t.
4. The current is never raised for a shorter time. The Icw test also proves the peak current, and a higher current has a higher peak.
5. An Icw without a time holds for 1 s, as before. A device without an Icw has no such limit, as before (C50 stays open).

`Device.icw_a` in `model/selectivity.py` answers this for all users: Is, the status over the fault current in the coordination view, and earth faults.
Where the current is lowered, a note beside the method says so.

## Alternatives considered

- **No limit value for a longer time, so no selectivity shown.** There is no such rule in the sources, and I²t is the measure that the test itself uses.
- **Compare with the delay setting without tolerance.** 8.3.6.4 can be read so: the breaker is tested at its longest setting, and the Icw would then hold for the DPX3 1600.
  The trip curve is on the safe side and needs no knowledge of the setting. The difference is 8.7 % of Is, at one setting.

## Consequences

| DPX3 1600, delay 0.5 s | Icw for 0.5 s | Limit of Is before | Now |
| --- | --- | --- | --- |
| 500 to 800 A | 10 kA | 10 kA | 9.13 kA |
| 1000 and 1250 A | 15 kA | 15 kA | 13.7 kA |
| 1600 A | 20 kA | 20 kA | 18.3 kA. Is stays 16 kA if the trip curves decide it |

A pair changes from total to partial only if its largest fault current lies between the two limits.

Known limits:

- The time is read at the Icw, not at the lowered current. With *I2t ON* the delay is longer at a lower current, so I²t can be up to about 20 % above that of the Icw
  (up to about 10 % in current) at the longest setting. This is the tolerance of the trip curve, and no lower current would remove it.
- For earth faults the time of the line protection counts, also where a ground release trips earlier. This is on the safe side.
- A breaker with an Icw but without a line trip curve keeps its Icw, as its trip time is not known.

Bus trunking needs no change: its rules compare I²t with Icw² × 1 s, so the time is part of the check.

## Verification

See the [validation log](../migration/validation.md), 2026-12-31.
