# 0098. Supply configurations: several sources, switched or in parallel

- Status: Parts 1 and 2 accepted (owner, 2026-12-30), not built yet. Part 3 (saved configurations, report, L-04 without the guess) and the field for the fault current of an inverter are **deferred** until the application is stable. The owner asked for one general way for changeover, backup sets, sets in parallel and solar
- Date: 2026-12-30
- Related: replaces *Stage 4* of [ADR 0094](0094-networks-supplied-only-by-generators.md); backlog C83, C151, C155, C165; [ADR 0065](0065-network-lookup-and-calculation-structure.md), [ADR 0093](0093-cable-damage-curve-beyond-5-s.md)

## The problem

There are two questions, and they need different answers.

| Question | Example | Today |
| --- | --- | --- |
| **A. In one state: from which side is a device fed, and how much current does it carry?** | Solar on a board, two sets in parallel | A device with a supply on both sides has no load side. P-03 fails with the sum of both currents, and P-04 compares devices that are not above each other (C83, C155) |
| **B. Which states can the network be in?** | Grid, or set after a changeover, or one of two sets | Only the state that is drawn is checked. The user has to move the switches, run again and compare by hand |

IEC 60364-5-55, 551.2.2 and 551.4.1, asks for the fault currents and the fault protection of each source, and of each combination of sources, that can operate independently.

## Decision

1. **A solar inverter does not decide what is above or below.** Only sources whose fault current a device has to clear do: grids and generator sets.
2. **A device with a supply on both sides gets the fault current of each side**, from a calculation with this device open.
3. **A supply configuration is a named set of switch positions.** Each one is a complete run of the present calculation. Rules show the worst result and the configuration that gives it.

There is no separate handling for solar, for sets or for changeover switches.

## Part 1: inverters and the direction of supply

`NetworkModel.build_graph_model` takes every source as a start for the search "what is above". An inverter then turns the breaker of the grid into a device with two supply sides.
Its fault current is small, and it does not decide which device clears a fault. So it is treated like a load in this search.

**Measured in a trial (one condition in the code, not merged).** Only `cov_generator_supply` moves:

| Rule | Elements | Move |
| --- | --- | --- |
| P-03 | Q42, Q53 | Failed to passed |
| P-04 | Q42, Q53 | Failed to no result, as there is no device above |
| P-04 | Q44, Q45, Q54 | Failed to passed, with the partial selectivity warning P-05 |
| L-04 | W43 | Not checked to passed |
| L-06 | W43 | Failed to Not checked (lowest current of the set not entered) |
| V-04 | X21, fed by an inverter only | Passed to Not checked |

**Limit.** The current that the inverter adds to the largest fault is not in P-03 (C151). It is about the rated current of the inverter, a little more for some. It needs the maker's value: a field of its own, *not known* if it is empty.
An estimate as a default is not allowed (rule 1), so P-03 should name the inverters that are left out.
The field is deferred (owner, 2026-12-30). Until then P-03 says that the current of the inverters is not included.

## Part 2: a supply on both sides

For two sets, two transformers or a ring. With the device open, the fault current at each of its two terminals is what flows through the device from that side.

| Element of `cov_generator_supply` | Three phase fault at the board | From side 1 | From side 2 | Breaking capacity | P-03 today |
| --- | --- | --- | --- | --- | --- |
| Q1 | 18.77 kA | 10.95 kA | 7.82 kA | 42 kA | Failed |
| Q2 | 18.57 kA | 8.06 kA | 10.51 kA | 42 kA | Failed |

Measured by opening the device and running the present calculation. The two parts add up to the whole.

- **P-03**: the larger of the two sides against the breaking capacity. In a ring the value with the open device is not below the real one, so it is on the safe side.
- **Clearing a fault**: a fault on a line with two supplies is cleared when the devices on both sides have tripped. The program already takes the slowest of several devices. Each now gets its own current.
- **A line with two supply sides (C83)**: the device at each end is checked with a fault at the far end, as seen from it.
- **Selectivity (P-04, P-05)**: a pair of devices is compared where one is above the other for a fault on that side. Two incoming breakers of one board are not a pair.
- **Cost**: one more fault calculation for each such element. The fault runs of a test project take 0.1 to 0.4 s, and at most 5 elements of a project are concerned after part 1.

One place gives the answer: `fault_from_side(element, side)`, next to the present `fault_nodes`. Elements with one supply side keep their present values, which are the same by definition.

## Part 3: supply configurations (deferred)

**What it holds.** A name, and for every element with *In service*, *Closed* or *Position* the value it has. Nothing else, and no results. So generators, grids, breakers, changeover switches and loads that are shed are all handled in the same way.

| Point | Proposal | Reason |
| --- | --- | --- |
| How the user makes one | Set the switches in the drawing and choose *Save present state as configuration* | No new editor. The user sees what is meant |
| Differences from the drawing, or all values | All values | A later change of the drawing does not silently change a configuration |
| Element added later | Takes the value of the drawing, and the list says so | The configuration stays complete |
| Element deleted | Its value is dropped | |
| No configuration saved | As today: the state that is drawn | Old projects do not change |
| Automatic proposals | Later: each position of the changeover switches, each source alone | The program cannot know which switches are interlocked, so it can only propose |

**Calculation.** An analysis already works on a copy of the project. For each configuration a copy gets its values, and the present chain of calculations runs unchanged. No calculation, rule or report section has to know about configurations.
One run takes 1 to 5 s for the projects here, so four configurations take about 5 to 20 s.

**Results**

- **Rules**: one list. A rule and element has the worst result of all configurations (failed, warning, not checked, passed) with the name of the configuration. Values of two configurations are never mixed in one check.
- **Drawing, tables, graphs**: show one configuration, chosen in the analysis bar.
- **Report**: the results of the chosen configuration, the list of configurations with their switch positions, and the rules of all.
- **MCP**: the same service commands, with the name of the configuration.

**What becomes simpler**

- L-04 today checks all currents from 1.45 x Iz where a set *could* feed a line alone, because it does not know the states. If a saved configuration has the set as the only source of the line, this one gives the real value, and the guess goes for that line.
- The search for "which generators can feed this" (`generators_feeding`) is then only used for lines that no configuration covers, and to say *G1 can feed this line alone, but no configuration has this state*.

**Not covered.** The change from one state to the next, synchronising, the settings of a load sharing controller, and whether an interlock exists.

## Stages

| Stage | Content | Results that move | Size |
| --- | --- | --- | --- |
| 1 | Part 1, inverters. With C165, one list of the parts of the network and their sources | `cov_generator_supply` as above | Small |
| 2 | Part 2, current of each side; C83, C155 | P-03 of the sets in parallel, lines fed from both ends | Medium |
| 3 | Part 3: list in the project file, calculation, worst result, choice of the shown one | None without a saved configuration | Large |
| 4 | Report, L-04 without the guess, proposals for configurations | L-04 where a configuration covers the line | Medium |

Each stage is useful alone and is merged alone, with the approval of the owner.

## Alternatives considered

- **One run, with the sources combined only for the fault currents.** Faster, but it mixes values of different states, and earthing, phases and selectivity would still hold for one state only.
- **The program finds all states by itself.** Ten switches give 1024 states, most of them not possible because of interlocks that are not in the drawing.
- **Separate copies of the drawing for each state.** Possible today. Each later change has to be made in every copy.
- **A special rule for solar, and another for sets in parallel.** Two answers to the same question, against rule 11.

## Questions to the owner

Answered 2026-12-30: stages 1 and 2 are built together, with C165. The rest is deferred, and the proposals stay as they are.

| No. | Question | Proposal |
| --- | --- | --- |
| 1 | Largest fault current of an inverter: a field with *not known* as default, and a note in P-03? | Yes |
| 2 | Is the rule list of all configurations the main result, with the tables and the drawing for one chosen configuration? | Yes |
| 3 | Should the report hold the full result tables of every configuration? | No, only of the chosen one. The user can export one report for each |
| 4 | Order: stages 1 and 2 first, as they correct wrong results of today? | Yes |

## Verification

- Run: the trial of part 1 on all projects (rules compared before and after); the fault currents of part 2 for five breakers of `cov_generator_supply`; run times of 20 projects.
- Not run: a ring, a line fed from both ends, three phase and earth faults behind transformers in parallel, and any part of stage 3.
