# 0094. Networks supplied only by generators, and the fault current of a generator over time

- Status: Accepted in direction (owner, 2026-12-29). Stage 1 is built 2026-12-29 (*Stage 1 as built*), stage 2 2026-12-30 without option B (*Stage 2 as built*). Stages 3 to 5 are proposed
- Date: 2026-12-28
- Related: issue #19; backlog C36, C98, C99, C100, C101, C125, C140 to C143; [ADR 0084](0084-generator-earth-faults-and-neutral-impedance.md),
  [ADR 0086](0086-multiphase-zone-solver.md), [ADR 0087](0087-analysis-layers.md), [ADR 0091](0091-each-fault-with-the-curve-that-detects-it.md),
  [ADR 0093](0093-cable-damage-curve-beyond-5-s.md) (*Generators*), [ADR 0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md).
  Numbers: `tools/generator_supply_study.py` (removed when the study was finished; it is in the git history up to commit `6915f5f`), and a prototype that is not kept (*Effect on projects*)

*Set* is short for generating set, *sustained current* for the fault current that is left after the first fraction of a second. *x In* is a multiple of the rated current of the set.

## Summary

1. **Reference.** In each part of the network without a grid, the largest set in service holds voltage and angle. All sets there share P and Q by rating. No slack settings for the user.
2. **Supply cases.** The user can list cases such as *Grid* and *Generator*, each with its switch positions. All are calculated, and a rule shows its worst verdict and the case it comes from.
   Without a list everything stays as today: one run of the drawing as it stands.
3. **Fault currents.** Largest fault: first current, as today. Smallest fault: the sustained current from the data sheet, by the formula of IEC 60909 for such generators.
   Without this data the rules that need it are *Not checked* where only sets supply the fault.
4. **Trip time.** The time is taken at the *lowest* current of the maker's curve, as the current dips before the excitation supports it. Or at the sustained current plus the time until it flows, if that is shorter.
   A set that cannot sustain a current needs the decay with its time constants (stage 3).
5. **Unbalanced load flow.** Each set becomes a grid of pandapower with its own X2 and X0. One design covers C98 and C99, with the same reference and shares.

## Decisions

Approved by the owner on 2026-12-29.

| No. | Subject | Decision |
| --- | --- | --- |
| 1 | Grid and generator operation | **Supply cases.** IEC 60364-5-55 asks for each source and each combination. It costs one full run per case: 0.8 to 2.4 s for the test projects |
| 2 | No data on the sustained current | *Not checked*. 10 verdicts of the test projects go from Passed to Not checked. The first current is about 3 times the sustained one, so a pass on it says little |
| 3 | Load of the sets of a group | Shared by rating. A field *Fixed power* for one set only if it is needed later |
| 4 | X2 of a set | A new field, X''d as today if it is empty. X2 is above X''d in nearly all sheets (median 1.45 times), so today's L-N current is too high: with X2 it is 0.84 of it (median) |
| 5 | Overloaded set | A new rule. S above Sn or P above Sn x power factor fails. Power fed back into the set, or a leading power factor, warns. Smallest load only shown, as its limit is a value of the engine maker |
| 6 | Data of the library | Taken from the sheets in `source/`. The sustained and the lowest current are marked as valid only with excitation support (PMG or auxiliary winding). Reactances and time constants hold without it too |
| 7 | Set in parallel with the grid | Voltage control unchanged: it holds its voltage and can give more reactive power than it is rated for. The rule of decision 5 shows it |
| 8 | Order of the stages | 1 reference, shares, messages and overload rule; 2 sustained and lowest current, X2; 3 decay; 4 supply cases; 5 unbalanced load flow. The decay comes early because small sets often have no excitation support and stay *Not checked* until it is there |

**To be supplied by the owner:** the text of IEC 60909-0:2016 (or 2026) on the steady-state current, ISO 8528-3:2020 clause 8.3 and the clause on short circuits in ISO 8528-5, IEC 60034-1 on the sustained current;
the test certificate of a small set you really use, to confirm its alternator, winding and excitation; the usual excitation of the Kirloskar sets sold in India.

## Worked examples: a small and a large set of the library

Line to earth fault in A, solidly earthed. *Final circuit* is an assumption: 30 m, 2.5 mm² copper for phase and protective conductor, warm, directly at the set.
*Type C* is the largest breaker that surely trips at once there (10 x its rated current, memory).

| | CI 35D5P, 35 kVA, self-excited | CI 35D5P with auxiliary winding | C1500D5P, 1500 kVA, PMG |
| --- | --- | --- | --- |
| Alternator, rated current | S1L2-J, 49 A | S1L2-J, winding 711, 49 A | S7L1D-C4, 2156 A |
| Terminals, calculated today | 538 | 538 | 21 200 |
| Terminals, first current with X2 | 392 | 392 | 19 400 |
| Terminals, lowest / sustained | 128 after 0.1 s, 56 after 0.4 s / none | 153 / 252 | 10 200 / 12 900 |
| Final circuit, calculated today | 302 | 302 | 447 |
| Final circuit, lowest / sustained | 98 after 0.1 s, 55 after 0.4 s / none | 138 / 197 | 447 / 448 |
| Type C today, and with this ADR | C25, **C6** | C25, **C10** (C16 with the sustained current alone) | C40, C40 |

- **Small set: today's result is wrong in a dangerous way.** The program accepts a C25 that may not trip. Whether the set has support decides the result, and the standard version of this set has none.
- **Large set: nothing changes in final circuits**, as the cable limits the current. At its terminals and main breaker the current halves.
- The sustained current of the large set flows only from about 0.9 s, later than the 0.4 s allowed for final circuits. So the time until it flows may not simply be added: part 5 uses the lowest current.

| Value | Source | Read |
| --- | --- | --- |
| CI 35D5P: "Self-excited alternator", PMG optional | [Cummins sheet 25 to 40 kVA][c35] | Text |
| C1500D5P: separately excited, PMG standard | [Cummins sheet 1250/1500 kVA][c1500] | Text |
| Sustained 147 A (3.0 x In, winding 711 only) and 6984 A (3.24 x In). Reactances, resistances and time constants at 415 V | Stamford sheets ESA055R769 and ESA062L868, linked in `source/generator_alternators.csv` | Text |
| Lowest three phase current 1.4 x In (400 V curve) and 4900 A (4500 A at 380 V x 1.09 of the sheet) | The curves of the same sheets | By eye, about 10 % |

That each set really is built with this alternator and winding comes from the library, not from a test certificate. The maker's factor 2.5 gives 368 A and 17 500 A at the terminals, so the formula is on the safe side.
The voltage factor and K_G are left out in all rows.

## What is wrong today

- **Load flow (C98).** Without any grid the diagnostics stop the run: "No power source found in the model". **If another part of the project has a grid, the run goes on.** The part with the
  set is only listed as disconnected and has no load flow results. L-02 and V-01 of its lines and loads then *fail*, although nothing is overloaded.
- **Smallest fault (C100).** It is calculated with X''d, which holds for about two cycles. For 78 alternators the three phase current is 9.1 x In at first (median), 2.2 x In after 0.1 s and 0.5 x In after
  0.4 s if nothing supports the excitation. With support it comes back to about 3 x In.
- **Unbalanced load flow (C99, C125).** pandapower gives no numbers with a generator in service. Confirmed for `cov_generation`: with the set replaced by a fixed power the same run gives values.
  `cov_advanced` has no generator. Its failure has another cause and is not part of this ADR.

## Sources

*Text*: read in the document. *Secondary*: read in another publication. *Memory*: not confirmed.

| Statement | Source | Read |
| --- | --- | --- |
| The prospective short circuit and earth fault current is assessed for each source, or combination of sources, that can operate independently | IEC 60364-5-55:2011, 551.2.2 | Text ([preview][i55]) |
| Fault protection is provided for each source or combination that can operate independently. RCDs stay effective for every intended combination | 551.4.1, 551.4.2 | Text |
| A set as switched alternative may not rely on the earthed point of the public network | 551.4.3.2 | Text |
| The current of a set may depend on time and be much less than that of a transformer | 551.5.1, note | Text |
| Smallest steady-state current of generators with compound excitation: Ik = c_min Un / (√3 √(Rk² + Xk²)) with the generator as X_dP = UrG / (√3 I_kP). I_kP is the three phase current at the terminals and comes from the maker. Also for several similar sets in parallel | IS 13234:1992 (= IEC 909:1988), 12.4.3, equations 64 and 65 | Text ([IS 13234][is]) |
| Static exciter fed from the terminals, without forcing: smallest steady-state current of a three phase fault is zero | 12.2.1.4, note | Text |
| Salient pole machines: X2 = (X''d + X''q)/2 | 11.5.3.6 | Text |
| The same formulas in the edition of 2016 | IEC 60909-0:2016 | Memory |
| Self-excited alternators cannot sustain a three phase fault: practically zero after about 0.35 s. A PMG, an auxiliary winding or a battery can. 3 x In "is no more a given". Longest duration 10 s (three phase), 5 s (L-L), 2 s (L-N) | Cummins/Stamford AGN 005 D | Text ([AGN 005][agn]) |
| Sustained L-L = 1.5 and L-N = 2.5 times the three phase current. At the lowest point 1.8 and 3.2 times | AGN 005, and the 73 sheets below | Text |
| Sustained three phase current of the 73 alternators at 415 V in the library: 69 give one, 2.4 to 4.3 x In, median 3.1. **17 are below 3.** 4 small ones print none. For the S0L2 and S1L2 types the value holds only for winding 711 with auxiliary winding. The library has winding 311, which sustains nothing | Stamford data sheets linked in `source/generator_alternators.csv` | Text, read by a script |
| Sets of a group share P and Q by rating, with droop or isochronous load sharing | – | Memory |
| Contents of ISO 8528-3, ISO 8528-5 and IEC 60034-1 on the sustained current | Only the title of 8528-3, 8.3 was seen | – |

## 1. Reference and load sharing

### What pandapower 3.5.6 does (measured)

Load 0.6 MW + 0.3 MVAr, sets of 1 and 0.5 MVA.

| Case | Result |
| --- | --- |
| Set without grid, no slack | Stops: no reference |
| One set with `slack` | Right |
| Both on one busbar, both `slack` | P in halves, not by rating |
| The same, `distributed_slack` with weights | P by rating. **Q in halves** |
| 50 m of cable between them, both `slack` | One set takes everything, the other nothing |
| The same, `distributed_slack` | P by rating. **Q -0.51 and +0.83 MVAr**: both hold 1.0 pu, so Q circulates and overloads the 0.5 MVA set |
| Two islands, `slack` | Right |
| Two islands, `distributed_slack` | Not implemented, stops |

So the `slack` and `slack_weight` of issue #19 are not enough: Q is wrong and several islands are not possible.

### Method

- A *part* is what lines, transformers and closed switches join. With a grid in service it is calculated as today.
- Without a grid, the set with the largest Sn is the reference (the first by key if equal). The others get their share of P and Q as a fixed power. The run is repeated until the shares are right.
  Measured with two islands and a grid in one network: five runs to 1e-8 MVA.
- *P* of a set is not used in such a part, as the load decides it. The tooltip says so.
- Overload, power factor and power fed back are seen in the results (decision 5). pandapower does not hold the reference to a reactive limit, also with `enforce_q_lims`.
- **Solar inverters** (static generators) count as a fixed power and are never the reference. A part with only these stays without results, with the message "No grid or generator holds the voltage here".
  If they give more than the load, the set has negative power, which decision 5 reports.
- **Motor starting** on a set is not part of this ADR. It needs X'd and the voltage regulator, so it is a study of its own.

| Alternative | Why not |
| --- | --- |
| Fields *Slack* and *Weight* for the user | Two more ways to a wrong result. The rating already is the weight |
| `distributed_slack` of pandapower | Table above |
| Each set as a grid with impedance, also in the balanced run | Possible, as in part 2, but the impedance has no physical meaning there |

## 2. Unbalanced load flow (C99)

A grid of pandapower keeps the positive sequence voltage at its terminals, with Z2 and Z0 behind it. That is what a set with voltage regulator does.

| Measured | Result |
| --- | --- |
| Grid with X2 0.17 and X0 0.05, 0.17 or 0.30, against a solution of its own | Voltages and line currents equal, 1e-7 pu |
| **Power of the grid in pandapower's result where X0 differs from X2** | **Wrong**: 308, 198, 243 kW instead of 338, 203, 208 kW. The lines at the grid have the right values |
| Two sets 50 m apart, voltage and angle of the second one changed until it has its share | Four steps to 1e-10 MVA |

This answers C99: **take the power of a source from what leaves its node, never from pandapower's result of the grid.** The same method covers C98 (one set is the reference), a set beside a grid (P and voltage given)
and groups. Sets on one busbar become one grid with their impedances in parallel, and the result is divided afterwards. An isolated neutral is a very large Z0.

The zone solver needs little: it already takes the voltage and current of a grid at its border node. It has to know generators as sources, and to divide the current of several sources at one node by rating and
not equally. Results of zones with sets have to be checked against OpenDSS. This was not measured.

Open points of the backlog that stage 5 meets, as a set becomes a grid there and often has loads or capacitors on its own busbar: an unbalanced load at the node of a grid (C140) and a capacitor at that node (C142).
Both have to be solved first, or the run gives no result or a slightly wrong voltage. Until then both are known limits, and so is the
connection of capacitors (C143, owner, 2026-12-29). C143 names a clean way for all capacitors that was built and taken back, which stage 5 can look at again.

## 3. Supply cases

IEC 60364-5-55 (551.2.2, 551.4.1) wants the checks for each source and combination. The highest current comes from the grid or from everything in parallel, the lowest from the smallest set.
A verdict from one state says nothing about the other.

| | A. One run per state, as today | B. Supply cases (chosen) | C. One run, sources only combined for faults |
| --- | --- | --- | --- |
| How | Change switches, run, compare by hand | Named list. Each case has its own switch positions and elements in service | Smallest fault with the weakest source, largest with all |
| Rules | Of the last run only | Worst verdict, with the name of the case | Fault rules only. Load flow, earthing and selectivity stay on one state |
| Results | One set | One set per case. The drawing and tables show the chosen case | Mixed: no real state has them |
| Report | One state. The other is easily forgotten | Results per case, one rule table with the case | Hard to explain |
| Time | One run | Number of cases x 0.8 to 2.4 s (measured, a time series being the slowest) | Little more |
| Effort | None | Largest stage of this ADR | Medium |

Points for B:

- Each case is a complete analysis: earthing, neutral of the changeover, phases and return path change with the source. A rule is evaluated within one case. Values of different cases are never mixed in one check.
- The worst verdict is Failed, then Warning, then Not checked, then Passed.
- A case holds only what differs from the drawing: position of changeover switches, closed or open, in service. Loads that are shed on the set are switched off the same way.
- *Grid lost* is a case like any other. It replaces the guess which lines a set can feed alone, but only if the user has listed the cases. The program cannot find them all, so without a list it keeps the present caution in L-04.
- The list names elements by their `uid`, which stays the same when others are deleted. A case whose element is gone is reported, not silently changed.

A remains possible at any time and is what stages 1 to 3 use: the user switches and runs again.

## 4. Fault currents

### Which value for which purpose

| Purpose | Rules | Value |
| --- | --- | --- |
| Breaking and making capacity, peak, let-through | P-03, L-08 | First current (X''d), all sets of the case. As today |
| Largest fault for heating and selectivity | L-04 upper end, L-05, P-04, P-05 | First current. As today. A decay only makes it milder |
| Disconnection for shock protection | P-01, P-02, E-17, E-18 | Lowest or sustained current (part 5) |
| Smallest fault for heating and tripping | L-04 lower end, L-06, L-09 | Lowest or sustained current for the time, first current for the heat of the first part (part 5) |
| Touch voltage | E rules | Voltage from the first current (larger), duration from the sustained one |

### Calculation of the sustained current

The formula of IEC 60909 above fits the present code: the run of the smallest fault gets X_dP in place of X''d. It holds at any distance from the set and for sets in parallel with a grid.

The standard gives it for the three phase fault. For the others this ADR uses the sequence impedances: L-L = √3 E/(X_dP + X2) and L-N, L-G = 3 E/(X_dP + X2 + X0). **This is an extension, not in the text read.** It is on the safe side of the maker's factors:

| Ik3 sustained = 3 x In | Three phase | L-L | L-N, L-G |
| --- | --- | --- | --- |
| Maker's factors | 3.0 | 4.5 | 7.5 |
| This formula, median of 78 (range) | 3.0 | 3.4 (3.0 to 4.0) | 5.6 (4.2 to 6.6) |
| Today, median | 9.1 | 7.9 | 11.1 |

The maker's factors hold at the terminals only, so they serve as a check and not as the method. The factor λ of the standard (static values from Xd and the excitation) is not needed: AGN 005 says not to use Xd
for a forced excitation, and without forcing the program uses 0.

### Inputs

| New field of the generator | Used for | If empty |
| --- | --- | --- |
| *Excitation during a short circuit*: Not known (default), Keeps up a current, Does not keep up a current | Choice of the method | *Not known*, see below |
| *Ik sustained*, x In, three phase | X_dP | Rules *Not checked* |
| *Lowest current*, x In, three phase, and *Sustained from*, s | Part 5. One of the two is enough | Both empty: rules *Not checked* |
| *X2*, pu | Z2 of all unbalanced faults and of the unbalanced load flow | X''d as today (decision 4) |
| *X'd*, *Xd*, *T''d*, *T'd* (stage 3) | Decay | Rules *Not checked* for sets without support |

| Excitation | Smallest fault |
| --- | --- |
| Keeps up a current, with data | Sustained current |
| Does not | 0 in the long run. The device has to trip in the first part (stage 3). Until then *Not checked* |
| Not known, a grid also feeds the fault | The set counts as 0. This is a lower limit, not a made-up value |
| Not known, only sets feed the fault | *Not checked*, "sustained fault current of G1". A rule that fails already with the first current stays failed |

A trap found with the prototype: with a current of 0, L-06 *passes*, as nothing is heated. A fault that nothing clears must not pass there, so 0 has to give *Not checked* or *Failed*.

What the library has: `source/generator_alternators.csv` holds X'd, Xd, X2, T''d and T'd for all 78 alternators used. The sustained current is printed in 69 of the 73 sheets at 415 V, and is in that file since stage 2. The time from which it flows has
to be read from the curves by hand. The same alternator is sold with and without support, so the library cannot know the excitation of a set.
For the small types with winding 311 it can: *Does not keep up a current*.

## 5. Trip time with a changing current

The curves of four sheets, read by eye (about 10 %):

| Alternator, voltage | Lowest point, three phase | Sustained | From | L-N at the lowest point (x 3.2) | L-N by the formula of part 4 |
| --- | --- | --- | --- | --- | --- |
| S1L2-J, 400 V | 1.4 x In at 0.04 s | 2.9 | 0.07 s | 4.5 | 5.1 |
| UCI274E, 380 V | 1.2 x In at 0.08 s | 3.0 | 0.2 s | 3.9 | 5.0 |
| S4L1D-D4, 380 V | 1.7 x In at 0.1 s | 2.6 | 0.25 s | 5.5 | 4.0 |
| S7L1D-C4, 380 V | 2.0 x In at 0.35 s | 3.1 | **0.9 s** | 6.3 | 5.4 |

**So the sustained current alone is not the safe side:** for a short time the current can be lower. A delayed release can drop out in this dip and start again.

| Option | Assessment |
| --- | --- |
| A. Sustained current alone | Simple. Too favourable during the dip, which can last longer than the limit of 0.4 s |
| **B. Time until the sustained current flows + trip time at that current** (chosen with E) | Safe for every type of device, as nothing is assumed about the first part. Alone it is too strict: every final circuit of the 1500 kVA set would fail, though its breaker trips at once |
| **E. Trip time at the lowest current** (chosen with B) | Safe, as the current is never below it. The lowest current replaces the sustained one in the formula of part 4, so a far fault hardly changes. For L-N it stays below the maker's factor: 3.2 against 4.5 x In (small set), 4.8 against 7.3 (large set). Strict for delayed releases near the set, where B can be shorter |
| C. Integration over the trip curve | Right for inverse time relays (IEEE C37.112, secondary). Not valid for breakers with fixed delays or for fuses with bands, which are most of the library |
| **D. Trip in the first part** (stage 3, in addition) | The device has surely tripped at time t if it needs no longer than t at the *lowest* current up to t. Exact enough, no integration, valid for all curves. Needs the decay data |

Each of B, E and D is an upper limit of the time, so the shortest holds: B and E in stage 2, D in addition in stage 3. The first part also heats the conductor: without decay data I''² times its duration, or times the whole trip time if the duration is not given (too much, but safe), with it the integral. Median integral over 0.3 s without forcing: 2.4 In²s, the same as 0.27 s at 3 x In.

The decay formula was compared with one sheet (S4L1D-D4, 380 V): 3179 A after 1 ms and 761 A after 0.1 s, the curve shows about 3200 and 780 A.

| Effect on | |
| --- | --- |
| P-01, P-02 | Trip time at the lowest current. Final circuits near a small set change, others hardly |
| L-04 | The range starts at the calculated smallest fault again. **The stopgap from 1.45 Iz can go where the sustained current is known**, and has to stay where it is not. ADR 0093 needs a note then |
| L-05 | No change |
| L-06, L-09 | Longer times, see above. L-09 also has to trip at the smaller current |
| P-04, P-05 | No change. The curves are compared at all currents up to the largest fault |
| Disconnection time shown, duration for touch voltages | Longer |
| Sets without support | Only devices that trip within about 0.1 s clear a fault. In stage 2 all these are *Not checked* |

## Effect on projects

23 projects have been looked at. Only five have a generator, one of them out of service. The others cannot move. The prototype changed the program in memory and used the rules as they are, balanced load flow.
It has neither the added time of option B nor the lowest current of option E, so more verdicts can move near a small set.

| Change | Project | Effect |
| --- | --- | --- |
| Stage 1: reference | `cov_earthing` | L-02 of W7 and V-01 of X6: Failed to Passed |
| | `cov_earth_faults` | L-02 of W8 and W10, V-01 of X8 and X10: Failed to Passed |
| | `cov_generation`, `neutral_faults` | None: a grid is there |
| Stage 2, data not known (all old files) | `cov_earthing` | Passed to Not checked: L-06, L-09 and P-01 of W7, P-02 of X6. **Estimated** from the present verdicts |
| | `cov_earth_faults` | Passed to Not checked: L-06, L-09 and P-01 of W8, P-02 of X8, L-06 and L-09 of W10. P-01 of W10 and P-02 of X10 stay Failed. **Estimated** |
| | `cov_generation` | No verdict. Three phase min at B1 14.61 to 13.91 kA |
| | `neutral_faults` | Three phase min at B6 31.36 to 20.24 kA, L-G 36.0 to 29.7 kA |
| Stage 2, 3 x In entered | `cov_earthing` | No verdict. At B5 three phase 22.2 to 7.9 kA, L-L 19.3 to 10.1, L-G 27.7 to 15.7. At the end of the line 0.524 to 0.523 kA |
| | The others | No verdict |
| Set without support, current 0 | `cov_earthing`, `cov_earth_faults` | Fails P-01, P-02 and L-09. Shows that the input matters |
| X2 = 1.45 X''d entered | `cov_earthing` | L-G max at B5 30.6 to 25.9 kA, min 27.7 to 23.4. No verdict. The largest fault gets smaller too |
| L-04 | All | *Not checked* before and after for lines of sets, as let-through data is missing. **What the stopgap does was not measured** |
| Stage 4: cases | All | Nothing moves without a list |
| Stage 5: unbalanced | `cov_generation`, only if set to unbalanced | Values instead of none |

Small final circuits at the end of a cable hardly see the difference. It matters near a small set: a type C breaker needs 10 x its rated current (memory), so on a median set without support it can have at most about a fifth
of the rated current of the set for a three phase fault, if it needs 0.1 s. With the first current the program accepts nine tenths.

## Compatibility

- All new fields have defaults that mean *not known*. An old file loads without a migration: a missing key takes the default. No field changes its meaning, so the loader needs nothing for stages 1 to 3.
- *P* of a set stays as it is. In a part without a grid it has no effect.
- New section of the project file for the cases in stage 4. Old files have none.
- Library: new columns. Sets placed from the library before get no values; the user picks the entry again.
- Messages: "No power source found in the model" becomes one message for each part, with its elements, also where another part has a grid.

## Structure and stages

A clean-up of the code comes before stage 1 and may move some of these places. What counts is which part is responsible for what.

| Layer | New |
| --- | --- |
| `elementmodel/generator.py`, `core/equipment.py` | The fields and their data. No calculation |
| `model/powerengine/` | `supplies.py`: which part has which reference, and the shares. `shortcircuit.py`: impedances of a set for the first and the sustained current, a run for Z2 |
| `model/studies/` | The load flow repeats with the shares. Faults take the case *smallest* from the sustained current |
| `model/protectionduty.py` | The clearing time with a current that changes, in one place for all rules |
| Rules | No knowledge of generators. They read the current, the time or *missing data* |
| `services`, UI | Fields, results per case (stage 4) |

`BusFault` gets a `z2` of its own. Today 2·Z1 stands for Z1 + Z2 in several places.

| Stage | Content | Moves | Tests |
| --- | --- | --- | --- |
| 1 | Reference, shares, messages, overload rule | 6 verdicts Failed to Passed, new results | Hand calculation with one set, a group on one busbar and 50 m apart, two islands, solar only, reverse power. OpenDSS |
| 2 | Sustained and lowest current, X2, options B and E, L-04 without the stopgap where the data is there | About 10 Passed to Not checked, smallest faults | IEC formula by hand at the terminals and behind a cable, set beside a grid, maker's factors as upper limit, current 0 in every rule that reads it |
| 3 | Decay, option D | Not checked to Passed or Failed | The decrement curves of three sheets, currents and trip times by hand |
| 4 | Supply cases | Nothing | One case gives the same as no list. Two cases give the same as two runs by hand |
| 5 | Unbalanced load flow, with zones | Unbalanced runs with sets | OpenDSS, own solution as in the tool, sum of powers |

No stage needs a later one:

- Stage 1 is for the balanced load flow. Until stage 5 an unbalanced run with a set in service gives no values, as today, but stage 1 says so in a message. The overload rule is *Not checked* there.
- Stage 2 treats sets without support as *Not checked*. Stage 3 needs X2, the field for the excitation and the clearing time of stage 2.
- Until stage 4 a verdict holds for the switches as drawn, and the caution of L-04 for *grid lost* stays where the data is missing. **With a grid in service the present guess decides which lines a set can feed alone**, and stage 2 uses it for L-04 only.
- In stage 4 a case with sets has the same limit for unbalanced runs as stage 1, until stage 5.

### Stage 4: supply configurations for any sources (proposed)

*The plan is now in [ADR 0098](0098-supply-configurations.md).*

*Proposed. The owner asked on 2026-12-30 for one general way to handle several sources, not one for each kind.*

- **Now.** The rules hold for the circuits that are closed and in service as drawn. There is one configuration, the present one.
- **What a configuration is.** A name, the positions of the switches, and the sources in service. Examples: *grid*, *grid with solar*, *sets in parallel*, *one set alone*, *set with solar*. It has no values of its own.
- **Finding them.** The program can propose configurations from the changeover switches, the sources and their switches. The user confirms, changes or adds them. It does not guess which switches may be closed together.
- **Checks.** Each configuration is calculated like a project drawn that way. A rule takes the worst result of all configurations and names the one it comes from.
- **Several sources at the same time.** Within one configuration a fault is fed from both sides of some devices (C83, C155). The current of each side is then needed, not only the sum at the fault. This is the same question for grid and solar, for sets
  in parallel and for two transformers, so it gets one answer: the part of the fault current that each device carries, from each side.
- **Open.** The fault current of inverters (C151), the time that many configurations take, and which rules need all of them.

### Stage 1 as built

*Current.*

| Place | Content |
| --- | --- |
| `powerengine/supplies.py` | `network_parts`: the parts and what feeds each. `set_references`: the largest set is `slack` of pandapower. `LoadSharing`: the others as fixed powers |
| `studies/balanced.py` | `BalancedLoadFlow`: repeats the run until no share changes by more than 1e-8 MVA |
| `studies/unsupplied.py` | Parts without a result: only inverters, a set in an unbalanced run, or nothing at all that feeds them (C147). The rules say *Not checked* with the reason |
| `generatorload.py` | Rules V-09 (overload, fails) and V-10 (power into the set, warning). Two rules, as a rule has one level |
| `powerengine/diagnostics.py` | One message for each part without a source. Its nominal voltage may be unknown, which does not stop the calculation of the other parts (C153) |

- **First shares.** The run starts with the shares of the load without losses. Starting with everything on the reference finds no solution where one set alone could not feed the load through its cable, but all together can.
- **Runs needed.** One on one busbar, 4 with 50 m of cable, 12 with 500 m (voltage 0.79 pu), about 0.06 s each. 72 for a day with two sets 50 m apart: 2.1 s instead of 1.0 s for one set.
- **Reactive limits.** pandapower works out Q from the limits of the set. With its own of 1e9 MVAr, Q is rounded to 1e-7 MVAr and the shares do not settle. The reference gets limits of 1 MVAr, which do not limit anything.
- **Known limits.** Below about 0.7 pu no solution is found, although there may be one; a message names the sets. Transformer taps had no effect in any load flow at that time ([ADR 0095](0095-transformer-taps-in-the-load-flow.md) corrects it).


### Stage 2 as built

*Current.*

**Fields of the generator.** 0 is *not known*, in old files too. There is no preset.

| Field | Code | Where to find it | Without it |
| --- | --- | --- | --- |
| X2 (pu) | `x2_pu` | Data sheet of the alternator, saturated value | X''d |
| Ik sustained (x In) | `ik_sustained` | Printed below the short circuit curve in the sheet, in A. Only with excitation support | No effect |
| Ik lowest (x In) | `ik_lowest` | The lowest point of the short circuit curve in the sheet. Only with excitation support | Rules *Not checked* where only such sets feed the fault |

| Place | Content |
| --- | --- |
| `studies/generatorfaults.py` | The one place that decides which current and which X2 each set has in the two cases, and where the smallest fault is not known |
| `powerengine/shortcircuit.py` | `generator_impedances`: Z1 from X''d or from the current, Z2, Z0. As in ADR 0084, pandapower gets a grid with these values |
| `studyresults.py`, `faultzones.py` | The nodes where the smallest fault is not known, with the reason |
| `rulescheck.py` | A rule marked `smallest_fault` that passes there becomes *Not checked*. One place for L-06, L-09, P-01, P-02, E-14, E-15, E-17 and E-22. A failed rule stays failed, as a smaller current trips the device later |
| `lineprotection.py` | L-04 |

**Calculation of the smallest fault**

- Z1 = R + jUr/(√3·k·Ir), with k the lowest current, or the sustained one if the user entered a smaller value there. This is the steady-state formula for similar sets (IS 13234 12.4.3, the text that was read).
  Z2 from X2 and Z0 from X0 for L-L and earth faults are **an extension of this ADR**, and leaving out K_G is an assumption.
- The lowest current stands for the whole duration. So the trip time is that of option E, and no rule needs a time that changes.
- A set without its lowest current gives nothing where a grid or another set with this value feeds the fault: a lower limit.
- Where only such sets feed the fault, the results stay (first current, or the sustained one of the sheet), with the note *Isc (min) too high, missing data* at the node.
- The duration of an earth fault that only sets feed (E-14, E-15, E-22) comes from the lasting current, the voltage from the first one.

**Different from the plan**

| Plan | Built | Reason |
| --- | --- | --- |
| Options B and E | E only | B needs a second set of smallest faults in every check. It gives a current 1.26 (large) to 1.65 times (small set) higher near the set. E is on the safe side |
| Field for the time from which the sustained current flows | Left out | Only option B reads it |
| Field for the excitation support | Left out | An empty *Ik lowest* says the same. Stage 3 needs it |
| `BusFault` with its own Z2 | (Z1 + Z2)/2 as Z1 and Z2 of the set | L-L and earth faults need only the sum, so this is exact for one set as the only source. Else the current is too low: see *Limits of stage 2* |
| X2 in the largest fault | Only where one set is the only source | With a grid or a second set the mean would give up to 6 % too little (L-L), so X''d stays. X2 is not below X''d for any set of the library, so this is on the safe side |
| L-04 without the stopgap where the data is there | Only where one set is present and it is the only possible source | With a grid or several sets, a set can be left alone. Its smaller fault is not calculated before stage 4 |

**Library.** X2 of all sets, and the sustained current from the sheets of the alternators (all 79 were read again). The sheets give the lowest current only as a curve, so it is not in the library. No sustained current:

- S0L1: none printed. S0L2 and S1L2: only with winding 711, the library has winding 311. LSA 49.1 M75: 300 %, without a clear rating that it refers to.
- The value holds only with PMG or EBS excitation. A set may be sold without it. By itself the value makes no rule pass.

**Limits of stage 2**

- Beside a grid (5 % transformer, set of 0.5 to 4 times its rating) the smallest L-L and L-G faults are up to 14 and 12 % too low for k = 1.5, 7.5 and 6.3 % for k = 3. Two different sets with the same k: up to 3.4 %; with k = 1.5 and 3: up to 11 %. On the safe side. A separate run for Z2 would be exact (backlog C172).
- The higher current of the first 0.1 to 0.3 s is left out in the heating of cables: up to 0.4 % of k²S² for cables that suit the set.
- *Ik min* of a device is shown too high where the data is missing. The note is only at the node.
- The time of an earth fault on the high voltage side with a grid in service comes from the largest current, as before.
- The verdict holds for the switches as drawn: a set beside a grid is not checked for the time when the grid is lost, except in L-04.

Each stage is merged on its own, with the owner's approval of the baseline. Published worked examples of a set with sustained current were not found. IEC TR 60909-4 may have one for large machines (not checked).

## Limits

- Speed and frequency, stability, load steps and motor starting are not calculated.
- An inverter that forms the grid has no model here. It limits its current and needs data of its own.
- Sets of different makers can share a fault differently. The formula covers "similar" sets.
- The current before the fault is left out. The maker's curves are for no load; a loaded set gives more.
- C101 was corrected later, with [ADR 0099](0099-results-that-could-be-wrong.md).

## Found along the way

The unbalanced load flow gave no results if X0/X1 of a grid was not 1, because its power check read pandapower's power of the grid (part 2). Independent of generators. Corrected as backlog C141, see ADR 0086.

## Verification

- Run: the four commands of `tools/generator_supply_study.py`; the prototype on the four projects with a generator in service; the run times of `sample`, `cov_earth_faults`, `cov_radial_lv` and `voltage_test`.
- Not run: the test suites, as no code of the application changed. OpenDSS, unbalanced load flow in the prototype, zone solver with sets, time series with sets.

[i55]: https://cdn.standards.iteh.ai/samples/16213/947e48ce78234e8f9bca5799ea462cf5/IEC-60364-5-55-2011.pdf
[is]: https://law.resource.org/pub/in/bis/S05/is.13234.1992.pdf
[c35]: https://www.cummins.com/sites/default/files/2023-09/india-spec-sheets/25-40-kVA-spec-sheet-india.pdf
[c1500]: https://www.cummins.com/sites/default/files/2023-05/1250_1500kVA-KTA50-G3_Specsheet_Rev-4.pdf
[agn]: https://www.stamford-avk.com/sites/stamfordavk/files/AGN005_D.pdf
