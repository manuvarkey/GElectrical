# Library breakers without let-through data: sources (2027-01-01)

*Current.* For the evaluation of the breaker library ([backlog](../backlog.md) C191, and C189 for the rule). Nothing of this is built.

126 low voltage breakers of the library clear within 0.01 s and have no let-through data. Pages are pages of the PDF.

## With a source (34)

The charts were seen, their values are not read off yet.

| Breakers | Number | Source |
| --- | ---: | --- |
| L&T MCB, D curve, 6 to 63 A | 9 | Lauritz Knudsen catalogue *AU MCB, RCCB, RCBO* (file of 2025-07-16, no document number found), page 70, 1 to 10 kA |
| Legrand DX3, D curve, 6 to 63 A | 9 | F01559EN/03, pages 49 (2P, 230 V), 50 (2P, 400 V), 51 (1P, 3P, 4P, 400 V). The sheet marks class 3 for B and C curves only |
| Legrand DX3, C curve, 80, 100 and 125 A | 3 | F01204EN/01, pages 14 (2P, 230 V), 15 (1P, 3P, 4P, 400 V), 16 (2P, 400 V) |
| Schneider C120, C curve, 63 to 125 A | 4 | Acti9 Protection Catalogue (copy of a reseller, no document number found), pages 85 (240 V) and 86 (240/415 V) |
| Schneider iC60a, C curve, 6 to 63 A | 9 | Energy limiting class 3 with the limits for Icn 4.5 kA, so up to 4.5 kA only: BEAMA guide to low voltage circuit-breakers 3.4.9. The class is stated in the sheets of 6 A and 20 A. The sheet of 63 A does not state it, the other six ratings were not checked |

## Without a source (92)

| Breakers | Number | Reason |
| --- | ---: | --- |
| RCBO IEC 61009-1, B and C curve, 6 to 63 A | 54 | Generic, of no maker. EN 61009-1 has class limits in tables ZD.1 and ZD.2, not read |
| L&T DSINE MCCB with MP release, DN2 | 12 | The catalogue has no let-through chart |
| Schneider iC60a, B curve (9) and D curve (9) | 18 | No sheet found for B. The classes cover B and C curves only. The charts of iC60N, H and L are not for iC60a |
| Schneider C120, B curve (4) and D curve (4) | 8 | The chart is for the C curve only |

The class 3 limits of generic B and C curve MCBs up to 63 A are in `gelectrical/database/mcb_generic/`, but no library row uses them.

## Breaking capacity of the Schneider iC60a

The library has 10 kA. Three product data sheets, all C curve, give 6 kA at 380 to 415 V and 10 kA at 220 to 240 V (IEC 60947-2), and 4.5 kA at 400 V
(IEC 60898-1): A9F64306 (3P, 6 A, 2023-03-15), A9F64220 (2P, 20 A, 2016-09-12) and A9F64363 (3P, 63 A, 2023-03-15). A check of the breaking capacity
at 400 V can pass wrongly with the library value. B and D curves were not checked.
