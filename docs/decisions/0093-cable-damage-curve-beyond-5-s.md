# 0093. Cable damage curve beyond 5 s, and how overload coordination is checked

- Status: Accepted (owner, 2026-12-28) with option H, see *Decision*. The curve of lines stays as it was. The change of L-04 is built, see *Built*. The owner approved the choices and the verdicts that move on 2026-12-28, with changes for generators and adjustable breakers
- Date: 2026-12-28
- Related: [ADR 0091](0091-each-fault-with-the-curve-that-detects-it.md) (part 6 is questioned here), [ADR 0092](0092-line-checks-rccb-neutral-and-missing-rating.md),
  [ADR 0077](0077-line-rule-beyond-the-damage-curve.md), [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md), [ADR 0040](0040-neutral-current-and-overload.md);
  backlog C119, C128 to C131. Numbers come from `tools/cable_damage_study.py`,
  removed when the study was finished; it is in the git history up to commit `6915f5f`

## Recommendation of the study

*The owner did not take point 3 (option C). Option H replaces it, see* Decision *at the end.*

1. **Go back to the curve of `master`**: 1.45 Iz at 1 h for every rating, straight on the logarithmic chart to the 10 s point, then (k S / I)². Take back the 1 h to 4 h end point
   of ADR 0091 part 6 for lines. The new trip curves of breakers in part 6 stay. No source was found that supports a longer time, and one drawing of a maker supports 1 h.
2. **Check overload by 433.1 itself, with two numbers**: In ≤ Iz and I2 ≤ 1.45 Iz, stated in the rule and also checked where the largest fault is small.
3. **Keep the curve comparison over its whole range, with one exception.** If a device meets both numbers and is slower than the curve in a range that *starts at 1.45 Iz*, this first range
   does not fail L-04. Overload there is decided by 433.1, short circuits there by L-09. The range ends at the 5 s current at the latest, and the device must stay below the same curve drawn with its
   own conventional time (2 h to 4 h). Every other range fails as on `master`.
4. **Draw the part above 5 s as a convention** (dashed, with a note), and no withstand time between Iz and 1.45 Iz.
5. **No separate I²t curve of the cable.** The k²S² level in the let-through chart is enough.

Point 3 needs the owner's decision: it is the only place where a verdict could be milder than on `master`. Without it, 433.1 and the `master` curve contradict each other for devices above 63 A
(*Compatibility*). The stricter alternative is to do only 1, 2, 4 and 5, and to accept that such devices fail.

**Plainly: no source read here confirms the 160/140/250 °C beyond 5 s.** The two IEC documents that define them limit them to 5 s. Every curve beyond 5 s, that of `master` included, is a convention.

## Context

A straight line joins two points: the current the cable withstands for 10 s, and 1.45 Iz at a conventional time. ADR 0091 part 6 raised that time from 1 h to 1–4 h by rating, so that a gG fuse
that meets 433.1 exactly passes. The owner finds the result too lax and asked five questions.

| Owner's point | Answer |
| --- | --- |
| 1. IEC 60949 up to 1–4 h is too lax | Agreed, for a stronger reason than the numbers: it holds the 5 s temperature for hours. At 1.45 Iz it even gives *no limit* for many cables. Between about 2 and 4 Iz it is stricter than `master` for most PVC cables, though |
| 2. May the short-circuit temperatures be used for 1–4 h? | Not by any text read. IEC 60724 and IEC 60986 state validity up to 5 s, IEC 60502-1 "5 s maximum duration" |
| 3. 433.1 defines overload protection by the device only | Confirmed in the text. It gives no withstand time. It also warns that currents below I2 may not be cleared, and advises a larger cable if they last |
| 4. Must the curve be physical, with coordination by Iz only? | Below 5 s yes. Above, no confirmed physical curve exists. So overload goes to 433.1, which is a check of lines (as L-02 and L-04 are already), and the generic comparison stays as an additional limit |
| 5. Values wanted | Iz: no time limit. Between Iz and 1.45 Iz: no value exists. 1.45 Iz: 1 h, a convention. 0.1 s to 5 s: (k S / I)². Below 0.1 s: k²S² against the let-through I²t; the line drawn to 0.01 s is only its extension |

## Sources

*Text*: read in the standard, or in the free preview of it. *Secondary*: read in another publication. *Memory*: not confirmed, must be compared with the text.

| Statement | Source | Read |
| --- | --- | --- |
| Short-circuit temperatures hold for up to 5 s. The limit belongs to the temperatures, not to the adiabatic method. PVC 160 °C up to 300 mm², 140 °C above; XLPE and EPR 250 °C. 10 °C less for thermoplastic insulation where buried or clamped with pressure | IEC 60724:2000+A1:2008, 3.1, 3.2.2, clause 4, Table 1 | Text ([preview][i60724]) |
| The same for 6 to 30 kV. The limits rest on practice, with little test data | IEC 60986:2000, 3.1 | Text ([preview][i60986]) |
| Short-circuit temperature "5 s maximum duration". No overload temperature | IEC 60502-1:2004 and 2021, Table 3 | Text (previews) |
| IB ≤ In ≤ Iz, I2 ≤ 1.45 Iz. No withstand time. Sum of the ratings for parallel conductors that share equally | IEC 60364-4-43:2008, 433.1, 433.4.1 | Text ([preview][i43]) |
| t = (k S / I)² for up to 5 s. Below 0.1 s, or with a current-limiting device, k²S² has to exceed the let-through I²t. k for sizes below 10 mm² is "under consideration". Bus trunking: Icw and Ipk, time of Icw not below the operating time | IS 732:2019, 4.4.5.5.2, Table 3 (Indian adoption of IEC 60364-4-43, 434.5.2) | Text |
| 90 °C and 250 °C (XLPE), 70 °C and 160 °C (PVC). No overload temperature found | IS 7098-1:1988, IS 1554-1:1988 | Text |
| Amendment 1 does not add a time limit to the formula | IEC 60949 Amd 1:2008 | Text (preview) |
| **Drawing with the same shape as `master`**: Iz for good, dashed from Iz to 1.45 Iz, 1.45 Iz at 1 h, a curve to 5 s, then k²S². PVC conductor at 1.45 In: 116 °C | ABB brochure 2CDC400002D0201, figure 2 | Secondary ([ABB][abb]) |
| Intermediate zone from 10 s to 6 h with one time constant K by size (0.33 h to 6 h). Emergency temperatures: XLPE, EPR 130 °C; THW (75 °C normal) 95 °C. Such curves are "typically not shown" on a time-current chart | SKM application guide 4, after IEEE 242 | Secondary ([SKM][skm]) |
| XLPE emergency temperature 105 °C or 130 °C, only for limited hours in a year | Makers, EPRI, Cableizer | Secondary |
| IEC 60949 factor sqrt(1 + X sqrt(t/S) + Y t/S), X and Y of XLPE | Two calculation sites | Secondary |
| X and Y of PVC | Worked out from constants of clause 5.1. The same constants give the published values of XLPE | Memory |
| Upper time limit of the IEC 60949 formula | Not found | – |
| Overload temperature of 70 °C PVC, with a duration | Not found in IEC or IS. The study assumes 90 °C (20 K above normal, as THW has) | – |
| Conventional times: 1 h to 4 h (gG), 1 h and 2 h (breakers) | IEC 60269-1, IEC 60898-1, IEC 60947-2 | Memory |

What other programs do:

| Program | Overload | Short circuit | Read |
| --- | --- | --- | --- |
| SIMARIS design | Two numbers: In ≤ Iz, I2 ≤ 1.45 Iz | k²S² over I²t, and disconnection times at the smallest and largest fault | Secondary (manual 2020) |
| SKM | Ampacity mark at 1000 s; emergency curve usually not drawn | Curve from 0.01 s to 10 s | Secondary |
| ETAP | Not found | I²t curve by ICEA P-32-382 or IEC 60949, 1 s to 10 s in an older version | Search summary only |
| Ecodial, EasyPower | Nothing found | Nothing found | – |

## Comparison of the curves

Withstand time in seconds, copper. *Extended* is (k S / I)² beyond 5 s. *One body* has one time constant from Iz and k S and ends at the short-circuit temperature.
*IEEE* is the intermediate zone with 130 °C (XLPE) and an assumed 90 °C (PVC). "–" is no limit.

**10 mm² PVC in air (Iz 60 A)**

| x Iz | 1.45 | 1.6 | 2 | 2.5 | 3 | 5 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `master` | 3600 | 2400 | 957 | 382 | 180 | 21.9 | 3.66 |
| 1 h to 4 h by rating | 3600 | 2400 | 957 | 382 | 180 | 21.9 | 3.66 |
| Extended | 174 | 143 | 91.5 | 58.6 | 40.7 | 14.6 | 3.66 |
| One body | – | – | 226 | 91.1 | 53.7 | 16 | 3.74 |
| IEC 60949 | – | 10447 | 693 | 210 | 104 | 23.1 | 4.47 |
| IEEE | 613 | 406 | 198 | 110 | 71 | 23.4 | 5.64 |

**240 mm² PVC in air (Iz 430 A)**

| x Iz | 1.45 | 1.6 | 2 | 2.5 | 3 | 5 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `master` | 3600 | 2890 | 1756 | 1067 | 711 | 227 | 48.4 |
| 1 h to 4 h by rating | 14400 | 10977 | 5933 | 3207 | 1940 | 474 | 70.1 |
| Extended | 1954 | 1605 | 1027 | 657 | 456 | 164 | 41.1 |
| One body | – | – | 2531 | 1022 | 603 | 180 | 42 |
| IEC 60949 | 11483 | 6824 | 2735 | 1322 | 786 | 219 | 46.8 |
| IEEE | 2786 | 1844 | 898 | 499 | 324 | 106 | 25.6 |

At 0.1 s and 0.01 s all curves without heat loss are the same: 3.63 kA and 11.5 kA for 10 mm², 87 kA and 276 kA for 240 mm². The full tables (copper and aluminium, 1.5 to 400 mm²) come from
`curves` and `strict`; there is no current rating for 400 mm² laid by these methods, so 300 mm² is the largest size compared.

Against `master`, between 1.45 Iz and the 5 s current (lowest and highest quotient of the times):

| Curve | Stricter than `master` | Above `master` |
| --- | --- | --- |
| 1 h to 4 h by rating | Nowhere | All lines above 63 A, up to 2, 3 and 4 times |
| Extended | Everywhere, except the largest buried cables. 0.01 to 0.05 for small cables at 1.45 Iz | 240 mm² XLPE and 300 mm² copper, buried: up to 1.38 |
| One body | At about 1.8 Iz and above, lowest 0.13 (small buried PVC). Little difference for the largest buried cables | Near 1.45 Iz: no limit |
| IEC 60949, PVC in air | 4 to 300 mm² copper, 6 to 300 mm² aluminium. Lowest 0.54 (16 mm², 2.7 Iz) | Near 1.45 Iz (3 times and more, or no limit), and 1.5 and 2.5 mm² at all currents |
| IEC 60949, PVC buried | 4 to 95 mm² copper, 16 to 120 mm² aluminium. Lowest 0.69 (10 mm², 3 Iz) | Near 1.45 Iz, and all other sizes |
| IEC 60949, XLPE | In air only, 16 to 185 mm² copper and 35 to 185 mm² aluminium, 0.88 to 0.99 | Everywhere else |
| One body, overload temperature | Everywhere, 0.01 to 0.93 | Nowhere |
| IEEE | Near 1.45 to 3 Iz, lowest 0.15 to 0.22 in air | Near 5 s for small sizes (up to 30 times), and large buried cables up to 3.3 times |

- **The claim about small PVC is confirmed as arithmetic**: 10 mm² at 2.5 Iz has 382 s on `master` and 210 s by IEC 60949. As that formula still allows 160 °C for minutes, 210 s is not a
  confirmed safe time either. The effect is not limited to small sizes. No device tested below passes `master` and fails IEC 60949.
- IEEE takes one K for everything below 33.6 mm², so it is of no use for small cables. Only the lower of it and `master` could be used.
- Methods that end at an overload temperature contradict 433.1. At 1.45 Iz, held for good, a conductor reaches about 114 °C (PVC) and 156 °C (XLPE) in air, more if the rise of the resistance counts.
  433.1 accepts this, so its 1.45 Iz is not a point of 90 °C or 130 °C.
- With the K of IEEE, 240 mm² XLPE in air at 1.45 Iz is at 122 °C after 1 h and 147 °C after 3 h. Beyond 1 h the 130 °C is passed in air even for large cables. This is an indication against the 1 h to 4 h curve.

## Compatibility with 433.1

Generic devices, each on the smallest copper cable in air that 433.1 allows, derated so that 433.1 is met exactly (`devices`, `conflicts`). Conventional times of the devices are from memory.

| Curve | Correct devices shown as too slow near 1.45 Iz |
| --- | --- |
| `master` | MCB 80 and 100 A: 1.45 to 1.50 Iz, up to 2.0 times. gG 80 to 160 A: up to 1.74 Iz, 2.0 times. gG 200 to 400 A: up to 1.91 Iz, 3.0 times. gG 500 and 630 A: up to 2.26 Iz, 4.0 times |
| 1 h to 4 h by rating, IEC 60949 | None |
| One body | None at 1.45 Iz, but many gG 16 to 100 A at about 2 Iz, up to 4.2 times |
| Extended, one body with overload temperature | All, up to 80 and 141 times |
| IEEE | Nearly all, up to 12 times |

**The conflict of `master` with 433.1**: only above 63 A, always starting at 1.45 Iz, because the device may take 2 h to 4 h there and the curve allows 1 h. The device meets the curve in full if Iz is
1.04 times (MCB), 1.09 to 1.19 times (gG 80 to 400 A), or 1.25 to 1.28 times (gG 500, 630 A) the smallest value of 433.1. This is useful advice to give in the message.

**A second group is not a conflict of the overload range.** All curves without heat loss show it alike, at 2.1 to 12 Iz:

| Device | Smallest PVC cable | Smallest XLPE cable |
| --- | --- | --- |
| MCB C16 | 1.5 mm²: 2.8 times | 1.5 mm²: 1.7 times |
| MCB C20 | 2.5 mm²: 1.4 | 1.5 mm²: 2.8 |
| MCB C25 | 2.5 mm²: 2.4 | 2.5 mm²: 1.4 |
| MCB C32 | 4 mm²: 1.4 | 2.5 mm²: 2.5 |
| MCB C40 | 6 mm²: 1.9 | 4 mm²: 2.9 |
| MCB C50 | 10 mm²: 1.0 (just above) | 6 mm²: 1.9 |
| MCB C63 | 16 mm²: passes | 10 mm²: 1.1 |
| MCCB 100 | 25 mm²: 1.7 | 16 mm²: 2.7 |
| gG 16, gG 20 | 1.5 mm²: 1.4 (gG 16) | 1.5 mm²: 1.8 (gG 20) |

For most of the breakers the slow part reaches below 5 s, where the formula is confirmed. So these stay failed in every option: 434.5.2 is a requirement of its own. The heat loss of IEC 60949,
which IEC 60724 allows within 5 s, would clear many of them or bring them to 1.1 to 1.4 times (MCCB 2.0). It can be added once Table III is confirmed, up to 5 s only.

## Options

| Option | Safe | Confirmed | Correct devices fail | Verdict |
| --- | --- | --- | --- | --- |
| A. As on this branch, 1 h to 4 h | Up to 4 times above `master` | No | No | Not recommended |
| B. `master` curve, one comparison | As today | Below 5 s; 1 h by a secondary source | Yes, above 63 A | Default if the owner wants no exception |
| **C. 433.1 by two numbers, `master` curve, first range from 1.45 Iz left to 433.1 and L-09** | As B. In the exempt range the device decides by 433.1 | The two numbers in the text | No | **Recommended** |
| D. 433.1 by two numbers, curve only from the 5 s current on | Milder than `master` between 1.45 Iz and 5 s: a slow device in that range is not seen | All of it | No | Only if the owner wants confirmed limits only |
| E. As D, but from a multiple of Iz on | 2 Iz is not enough for gG 500 and 630 A | No, the number would be made up | Some | Rejected |
| F. Lower of `master` and IEC 60949 | Stricter than B | No | As B | Later, if the formula is confirmed beyond 5 s |
| G. Lower of `master` and an overload temperature | Strictest | XLPE secondary, PVC not | Nearly all | Rejected, contradicts 433.1 |

**Said openly:** for the standard devices above, option C gives the same L-04 verdict as option A. The difference is the reason and the reach: no cable is claimed to withstand 2 h to 4 h, L-09 and the
chart use 1 h, and a device that is slow only at higher currents still fails.

Limits of the exemption: the range begins at 1.45 Iz and ends where the device first meets the curve. A device with I2 above 1.45 Iz, or In above Iz, fails before the exemption
is looked at. A short circuit that falls in the range is judged by L-09 at the smallest fault, with the 1 h curve and without exemption, so it still fails. If L-09 is *Not checked*, that is shown there.
What remains is an overload of up to 1.5 to 2.3 Iz for more than half an hour. 433.1 accepts it. If the owner prefers, L-04 can say *Not checked* there, with the reason, in place of passing.

## Effects of option C

| Part | Effect |
| --- | --- |
| L-04 | In ≤ Iz as today. I2 ≤ 1.45 Iz becomes explicit. Today it follows from the start of the curve, and is skipped where the largest fault is below 1.45 Iz. Curve comparison with the exemption above |
| L-09 | Still fails a fault below I2. From I2 to 1.45 Iz the time is 1 h. A device that needs 2 h to 4 h there fails: 433.1 is about overload and does not excuse a short circuit |
| L-02 | No change (loading up to 100 %). It covers IB ≤ Iz |
| Transformers (T-02), motors, V-02 | No change. They have their own curves, and 433.1 is not used for them. The generic comparison has to stay for them |
| Chart and report | A mark at Iz and at 1.45 Iz, no curve between them. Dashed from 1.45 Iz at 1 h to 5 s, solid below 5 s. Note: "Above 5 s by convention, not a limit from a standard". The same data for the coordination chart and the report |
| I²t | The let-through chart has the k²S² level of the phase and protective conductors. This covers 434.5.2 below 0.1 s. A cable I²t *curve* would be a constant up to 5 s and add nothing |
| Reduced neutral | Its own Iz and k S, at 1 h. L-07 and L-09 stay as they are. Overcurrent detection in the neutral is C128 |
| Parallel cables | Sum of the ratings (433.4.1), valid only for equal sharing (C129) |
| No cross-section or material | The `master` curve needs only Iz and k S. IEC 60949 and IEEE need the size, so they would not work for library lines without it |
| No short-time rating | Not checked, as today (ADR 0092). The two numbers of 433.1 can still fail the line |
| Bare lines | No insulation, so 433.1 and the short-circuit temperatures of insulation do not define the limit above 5 s. No source searched for. The `master` curve stays, by convention |
| Bus trunking | Confirmed only up to the time of Icw, 1 s. The part from 1 s to 10 s and the point at 1.45 Iz are conventions. They need IEC 61439-6 or data of the maker |

## Rule results that move

The 24 projects of the full precision comparison (`sample_files`, `tests/projects`, `tests/circuit_phases`, `tests/neutral_faults`), balanced and unbalanced, with the curve or comparison replaced in memory: 4328 verdicts per option.
Four projects give no verdicts in this capture, with this branch unchanged too: `cov_impedance`, `cov_trafo3w`, `cov_xward` and `edge__empty`.

| Option | Verdicts that move against this branch, both modes together |
| --- | --- |
| `master` as it is (exported and run), and this branch with the `master` curve | 0 |
| C, recommended | 0, not run as such: it can only be as strict as `master` or as mild as this branch, and these two give the same verdicts |
| D, curve from the 5 s current on, with the two numbers | 0 |
| E, from 2 Iz on, with the two numbers | 0 |
| F, lower of `master` and IEC 60949 | 0 |
| Extended | 60, all L-04: 18 passed and 42 not checked become failed. `cov_earth_topology`, `cov_earthing`, `cov_generation`, `cov_multisheet`, `cov_neutral_currents`, `cov_static_generation`, `circuit_phases`, `neutral_faults` |
| G with IEEE | 28, all L-04: 12 passed and 16 not checked become failed. The same projects without `cov_earthing` |

**The projects cannot tell B, C and D apart.** None has a device above 63 A that meets 433.1 just so. The tables under *Compatibility* are the evidence, and tests of these cases are needed when this is built.

## What the owner has to supply

| Document | Needed | For |
| --- | --- | --- |
| IEC 60949:1988 | Scope, clause 5 with any limit on time, Table III | Heat loss up to 5 s; option F |
| IEC 60364-4-43:2023 | 431.4.2 (was 433.1), 431.5.4 (was 434.5), 431.6 (was 435), Table 2 | That nothing changed from 2008 |
| IEC 60269-1; IEC 60898-1; IEC 60947-2 | Tables of conventional times and currents | Size of the conflict with 433.1 |
| IEEE 242-2001 | 9.5.2, Tables 9-4 to 9-6 | Only for option G |
| Any standard or maker's data for 70 °C PVC | Overload temperature with its duration | Only for option G |
| IEC 61439-6 | Icw for times other than 1 s | Bus trunking beyond 1 s |

None of these is needed for the recommendation. The first two could make it stricter or remove failures below 5 s.

## Decision

By the owner, 2026-12-28:

1. **Damage curve:** 1 h at 1.45 Iz for all lines and bus trunking, as before. It is a convention above 5 s. The 1 h to 4 h of ADR 0091 part 6 are withdrawn.
2. **No separate I²t curve** of the cable.
3. **L-04 by option H.** Option C is not taken: for standard devices it gives the verdicts of the curve that the owner found too lax.

**Option H** (from the review of this study, not covered by it):

| Check | Basis |
| --- | --- |
| Overload: In ≤ Iz and I2 ≤ 1.45 Iz, two numbers and no curve | 433.1 |
| Short circuit: trip curve against damage curve, only from the smallest to the largest fault on the line, faults to earth included | 434.5.2, which is about short circuits that can occur |

- It needs no exemption and no made-up limit: L-04 no longer compares the curves at currents that no fault on the line can have.
- It clears both groups under *Compatibility*, also the small MCBs, where the smallest fault is large enough.
- It is **milder than today** below the smallest fault. A device that is slow there is judged by the two numbers only. So the smallest fault has to be known, or the
  rule is not checked.

**To be measured before it is built in:** the verdicts that move. The owner approves them first. See *Built*.

## Built: L-04 in two parts (2026-12-28, accepted by the owner)

`gelectrical/model/lineprotection.py`. The rule itself reads one value, `line_protected`. Clauses are those of the 2008 edition. Which edition to follow is an open question to the owner (C128).

### Choices

| Question | Choice | Why, and what else was possible |
| --- | --- | --- |
| One rule or two | One rule L-04 with two named parts. The reason says "Overload: ..." or "Short circuit: ...", or both, with the values | Number, caption, clauses, the stored setting `check_lines`, the layout of the report and the coordination study stay as they are. Only the reasons are longer, and lines with different reasons are listed apart. *Two rules*, with a new number for the short circuit: clearer counts, but one failed device gives two entries, and the new number is permanent. *L-04 for the overload only and L-09 for all short circuits*: least overlap, but verdicts move between the rules |
| Smallest fault | The smallest L-L, L-N, L-G and three phase fault of all nodes that the line feeds, up to the next protection device or transformer | A fault behind a thinner cable without a device of its own flows through this line too. *Only the far end of the line* would miss it |
| Largest fault | At the origin of the line, for each type | As before |
| Each fault as the device sees it | At the voltage of the device, with its share through a transformer, and with the curve that detects it (ADR 0091 part 1) | L-N and L-G behind a Dyn transformer reach the device with 58 % of their current, so they take longest |
| Which conductor | The phase conductor carries every one of these faults, faults to earth too | The protective conductor stays with L-05 and L-06, a reduced neutral with L-09 |
| Which curve for faults to earth | The fastest of the line curve, the earth fault release of the device, and an RCCB between the device and the line. Behind a transformer that passes no residual current only the line curve | A fault that an RCD clears in 0.3 s does not count as one that the MCB needs 20 s for. *The line curve alone* would fail nearly every TT circuit without need |
| Does the range hide a gap for the MCB then? | No. Each type of fault has its own range and its own curves. L-L and L-N are always checked with the line curve alone, whatever the earth fault does | One common range from the smallest earth fault up would fail without need. Leaving out faults to earth would hide those that only the MCB clears |
| Fault below 1.45 Iz | The curve says nothing there and L-04 does not judge it. L-09 checks that L-L and L-N trip the device. P-01, E-17 and E-18 check faults to earth | In TT and IT the fault to earth is often below I2 of the device. This is right with an RCD, and P-01 fails without one |
| Fault to earth that no device is meant to clear | It counts for the heating, for example at MV with a high impedance neutral | P-01 does not apply there. A current above 1.45 Iz that stays on is still too much for the cable |
| Fault to earth without a way back (0 A) | Heats nothing. Only the fault at the origin counts | P-01 reports it |
| IT system | The second earth fault is one more type, with the line curve only | Both faults can be below one device, and then there is no residual current |
| Smallest or largest fault not known | *Not checked*, with the missing data named. If the overload part fails, or the device is too slow for the largest fault, the rule fails | Never passed. If the overload part holds, the message says so and adds that the short circuit protection is not known |
| Overlap with L-09 | Accepted: at the smallest L-L or L-N above 1.45 Iz both can fail | L-09 adds faults below 1.45 Iz, and the neutral. *Taking these two out of L-04* would leave the short circuit part of L-04 with a hole that only another rule fills |
| L-04 and L-09 both not checked | Both are listed as *Not checked* with the same missing data | The added words in L-04 show that nothing is known about short circuits on this line |
| No overload protection by design: magnetic-only motor breaker, or another device protects against overload (433.2, 433.3) | Fails as before. The message now names the overload part alone, so it can be judged | The program has no input for it. To pass or to leave out the part without one would be a guess. Backlog C137 |
| Parallel cables | Sum of the ratings, as before (433.4.1) | C129 |
| Coordination study | The strip of a line runs from the smallest to the largest fault, with a gap where no fault can have a current. The strip and the rule use the same ranges | With the old strip a passed line could show a red part |

I2 is `sure_trip_current`, as in L-09: the current from which the upper trip curve is reached.

### Adjustable breakers (owner, 2026-12-28)

In of 433.1 is the selected overload setting, not the rated current of the frame. This is the note of 433.1 for adjustable devices. **It is cited from memory and has to be compared with the text.**

- `overload_setting` reads the parameter *Ir* of the trip curve, or *Is* of a relay, in multiples of the field *In*. All 55 curve files of the library with such a setting are tested: I2 moves in proportion to it.
- Without a setting (MCB, fuse, magnetic release only) the field *In* stays. It stays too where the long time protection is switched off, as its setting has no effect then.
- The message says "current setting" where it differs from In.
- No other rule compares In of a device with Iz: L-02 compares the load current. `earthing.py` takes the field *In* to tell final circuits from distribution circuits (up to 32 A or 63 A, for the disconnection time). This is not changed.

### Generators (owner, 2026-12-28)

The smallest fault of a generator is calculated with its first current. The sustained current is smaller and not calculated yet (backlog C100). Where a generator can be the only source of a line, L-04 therefore
compares the curves from 1.45 Iz up to the largest fault, as before option H, until C100 is solved.
*Since [ADR 0094](0094-networks-supplied-only-by-generators.md) stage 2:* not where one generator is the only possible source and its lowest current is entered. The smallest fault is calculated with it there.

Which lines this concerns is decided from the network (`NetworkTopology.generators_feeding`), on the strict side:

| Case | Counts | Why |
| --- | --- | --- |
| Generator and grid in parallel | Yes | The grid can be lost. The network does not say that the generator stops then |
| Generator out of service, or behind an open breaker | Yes | It can be put in use. Interlocks between breakers are not known to the model |
| Generator on another voltage level, or on the load side of the line | Yes | It can feed back |
| Changeover switch between grid and generator | The lines behind the common terminal and on the generator side. Not those on the grid side | The switch never joins its two ways, whatever its position. This is the only case that the model can tell for certain |
| Static generator | No | It feeds a current into a network that another source holds at its voltage. The program has no fault currents with a static generator alone |

- Each type of fault keeps its own curves, so an RCD still clears the faults to earth.
- If the device is too slow at a calculated fault too, the message names this fault. If only the smaller currents fail, it adds which generator the reason is.
- A smallest fault that is not known still gives *Not checked*.
- Limit: a sustained current below 1.45 Iz is not covered. It was not before either. L-09 checks only the calculated smallest fault. Part of C100.
- With the conventional time of 2 h to 4 h a device above 63 A at the very limit of 433.1 fails on these lines, as on all lines before.

### Behind a single-phase transformer (ADR 0086 stage 5)

There are two wires, so there is no three phase and no L-L fault. L-04 uses the faults that can occur:

| Type of fault | From | To |
| --- | --- | --- |
| Between the two poles (named L-N) | Smallest at the far end | Largest at the origin |
| Fault to earth, where one pole is earthed | Smallest at the far end | Largest at the origin |
| Second earth fault, IT | Smallest second fault, c U/(2 Zs) | Largest between the poles |

- **Device above the transformer:** it sees the current by the *rated* ratio (`FaultCurrent.ratio`), once. Example, 380/110 V between two phases of a 400 V network, C16 above, line without a device of its own:
  300 A behind are 300 x 110/380 = 86.8 A at the C16, which takes up to 125/((86.8/23.2)² - 1) = 9.6 s. The line withstands (Isc 1 s/300 A)² s. In is 16 x 380/110 = 55.3 A and I2 80.1 A at the line. With the primary
  between phase and neutral (220/110 V): 150 A and 3.1 s.
- **Let-through data** is not used through a transformer, as before.
- **Coordination view:** the strip of a line lies on the drawn curves, as the ratio is in the voltages of the curves. Only the part that another transformer further up adds is drawn beside it.

### Why the comparison is exact

All curves are straight between their points on the logarithmic chart. The worst current is therefore at a point of a curve, where two ways to trip cross, or at an end of the range. Only these are looked at, no steps are chosen.
Two curves that start at the same current (a device with I2 = 1.45 Iz exactly) are compared 1e-9 decades above it, as `ProtectionModel.contains` does.

### Verdicts that move

24 projects (`sample_files`, `tests/projects`, `tests/circuit_phases`, `tests/neutral_faults`) at full precision, balanced and unbalanced. 118 lines have a verdict of L-04, the same in both modes:

| L-04 | Before | After |
| --- | --- | --- |
| Failed | 57 | 56 |
| Not checked | 35 | 37 |
| Passed | 26 | 25 |

Why the 57 lines failed, and what becomes of them:

| Reason before | Lines | After |
| --- | --- | --- |
| No breaker or fuse above the line | 31 | Failed, same reason |
| In above Iz. 24 of them have I2 above 1.45 Iz too | 25 | Failed. In two of them the short circuit part fails as well (`sample` W5, `cov_earth_faults` W7) |
| Curve alone, at 316 A | 1 | *Not checked*, `cov_radial_lv` W3 |
| Let-through energy | 0 | |

**Two lines move, none from failed to passed.** No value and no verdict of another rule moves.

| Line | Before | After | Check by hand |
| --- | --- | --- | --- |
| `cov_radial_lv` W3 | Failed | Not checked | Q3 is an MCB of 63 A. In 63 A ≤ Iz 100 A, and I2 91.35 A ≤ 145 A. It failed at 316 A only: 22.8 s to trip, 10 s to withstand. The smallest fault is 6.61 kA (L-G), so no fault has 316 A. The largest is 15.2 kA (L-N). It carries 2.3·10⁶ A²s in 0.01 s, the line withstands 1 kA for 1 s, which is 1·10⁶ A²s. The let-through energy of Q3 is not known, so nothing is proven (ADR 0077) |
| `cov_multisheet` W13 | Passed | Not checked | In 32 A ≤ Iz 73 A, and I2 46.4 A ≤ 105.9 A. There are no short circuit results at the load end, so the smallest fault is not known. L-09 is not checked for the same reason |

**These projects show little of what gets milder.** The tests below do: a C16 on 1.5 mm² passes with a large smallest fault and fails with a small one.

### Limits

- A fault behind a transformer that the line feeds is not in the range. T-02 checks the device for the transformer.
- An RCCB is trusted to clear the fault to earth. P-03 checks its breaking capacity.
- That 434.5.2 speaks of a fault "at any point of the circuit" is from memory and not compared with the text.
- An overload that is not a short circuit, between 1.45 Iz and the smallest fault, is judged by the two numbers only. This is option H as decided.

## Alternatives considered

See *Options*.

## Consequences

The damage curves in the regression baseline keep their values. L-09 stays. The reasons of L-04 in the rules check and in the report change for all failed and unchecked lines, and
`tests/baseline/` holds them since the owner approved the verdicts (2026-12-28).
`tests/engine/test_line_protection.py` has MCB 80 A and gG 80, 200 and 630 A at exactly 433.1, a device just outside it, C16 on 1.5 mm² with a large and with a small smallest fault, a line without a known smallest
fault, a small fault to earth with and without RCD, a device behind a transformer, and bus trunking.

## Verification

- `tools/cable_damage_study.py check`: the IEEE formula gives the 25 published values of the SKM table within 1 %, the constants of IEC 60949 for XLPE and one published factor agree (1.0133 against 1.0134).
- Verdicts: throwaway script on the capture of `tools/baseline/full_precision.py`, not kept in the repository.
- Not run for the study: engine, service and frontend tests, as it changed no code of the application.
- Option H: [validation log](../migration/validation.md), 2026-12-28.

[i60724]: https://cdn.standards.iteh.ai/samples/17314/4390f89a33d341fb87fd561f75241beb/IEC-60724-2000-AMD1-2008-CSV.pdf
[i60986]: https://cdn.standards.iteh.ai/samples/6578/bc99391df2cb4a43ab9acb57dd4751e6/IEC-60986-2000.pdf
[i43]: https://cdn.standards.iteh.ai/samples/12974/f60aed57106343c38c677919978afb15/IEC-60364-4-43-2008.pdf
[abb]: https://library.e.abb.com/public/114371fcc8e0456096db42d614bead67/2CDC400002D0201_view.pdf
[skm]: https://www.skm.com/applicationguides4.html
