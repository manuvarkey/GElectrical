# 0086. Neutral layer in the return path model, and single-phase circuits

- Status: **Proposed** (2026-12-25). Not built. Parts of it change results, so they need the owner's
  approval, with values before and after (section *Results that move*)
- Date: 2026-12-25
- Related: backlog C25 (option B), C36, C98, C99, C07, C31;
  [ADR 0038](0038-earth-fault-return-path-and-epr.md) (return path model),
  [ADR 0039](0039-it-second-fault.md) (IT second fault),
  [ADR 0040](0040-neutral-current-and-overload.md) (neutral current),
  [ADR 0053](0053-neutral-of-changeovers-and-four-pole-devices.md) (neutral of changeovers),
  [ADR 0066](0066-fault-places-and-grid-earthing.md) (fault places)

ADR 0085 is taken by two branches (equipment library, reusable blocks), so this one is 0086.

## Context

pandapower calculates in sequence components. It has no neutral, PE or earth conductor of its own.
The return path model fills this gap for earth faults: it solves the phase conductor, the return
conductor (PE, PEN, armour, screens) and the earth, and corrects Z0. Four things are still missing.

1. **The neutral as a conductor of its own.** Where N and PE are joined at more than one point, a
   fault also returns through the neutral, and load current flows in the PE. Neither is calculated.
2. **The phase to neutral fault.** On a circuit with a small neutral it can be the smallest fault,
   which decides the disconnection time.
3. **The voltage between N and PE.** ADR 0040 says that it needs a 4-wire solver. That is not so
   where N and PE are joined at one point: it follows from the neutral current.
4. **Single-phase circuits.** The *1ph* cable type, the poles of a device and the phase of a load are
   separate inputs, and nothing says that a circuit has one phase. This has two effects:
   - The balanced load flow (the default) spreads a single-phase load over three phases. An
     overloaded cable can pass rule L-02, and too much voltage drop can pass V-01.
   - Three phase and L-L fault currents are shown on two-wire circuits, where they cannot occur.

Sample project `voltage_test.gepro`, cable W4 with a 10 kVA load on phase A:

| | Balanced (default) | Unbalanced |
| --- | --- | --- |
| Loading | 17.5 % | 53.8 % |
| Voltage drop at the load | 0.47 % | 2.93 % |

## Decision

### D1. pandapower stays the engine; the return path model gets a neutral layer

| Study | pandapower | Return path model |
| --- | --- | --- |
| Load flow | Phase voltages, phase currents, losses | Currents and voltages of N and PE (D4) |
| Three phase and L-L fault | Everything | Nothing |
| L-PE and L-N fault | Z1 and Z0 with the factors of IEC 60909 | Correction of Z0, share of N, PE and earth (D3) |
| Circuits behind a single-phase transformer | Impedance and voltage at its primary | Two-wire calculation (D6) |

No second calculation engine is shipped. OpenDSS is used in tests only (*Verification*).

### D2. The neutral layer

The model has three layers: phase, neutral and return. Remote earth stays the reference.

- **Lines.** A line with a neutral joins the neutral layer at its two ends. Its impedance follows
  from the zero sequence data in use today: Z_n = (Z0n - Z1)/3 plus the coupling Z_cs. A line without a
  neutral is not in the layer.
- **PEN.** A line with a PEN is one conductor. N and PE are joined at both of its ends.
- **Switching devices.** *Poles* decides, as in ADR 0053. A closed device joins the neutral. An
  open one joins it too, unless it switches the neutral (SPN, DP, TPN, FP).
- **Sources.** The star point is on the neutral layer. It is joined to the return layer where neutral
  and exposed parts share an earth network, as today.
- **N-PE bond at a board.** New busbar field *N and PE joined here*, default *No*. A TN-C-S busbar
  fed by a PEN is joined without it.
- **Coupling between N and PE.** The cable data does not give it. It is taken equal to the coupling
  between phase and PE. This is an assumption and is stated in the report. It has no effect where N
  and PE are joined once.

Missing neutral data (Z0n not above Z1) gives *Not checked*, never an assumed value.

### D3. Earth faults and phase to neutral faults

1. pandapower runs as today, for the largest fault (cold conductors) and the smallest (hot ones).
2. The return path model works out two loops at each node, L-PE and L-N, through all layers.
3. Each gives its own correction dZ0, and Ik1 = sqrt(3)·c·Un / |2·Z1 + Z0 + dZ0|. Both start from
   the same pandapower run.
4. The current of the neutral is added to the currents of PE and earth.

The L-N fault is shown as a new result, *Isc (L-N, max)* and *Isc (L-N, min)*. It is not a fault to
earth, so touch voltage and the earthing rules do not use it.

- **Disconnection of a single-phase circuit** (P-01, P-02): the smaller of L-N and L-PE.
- **Breaking capacity** (P-03): the largest fault that can occur on the circuit.

The IT second fault keeps the method of ADR 0039.

### D4. Neutral and PE in the load flow

After an unbalanced load flow, the currents of pandapower go into the neutral and return layers:

1. The sum of the three phase currents of each line, as a phasor, induces a voltage in N and PE.
2. The same sums give the current that enters the neutral at each node.
3. One linear solve gives neutral current, PE current, N-PE voltage and the voltage of the PE to earth.

This is a single pass. pandapower assumes that all return current is in the neutral, and the result
is not fed back. With one N-PE bond this is exact. With more bonds the phase to neutral voltage
differs a little (0.5 % in the test below).

New results: *I PE* of a line, *U N-PE* and *U PE* of a node. *IN* of a line and rule L-07 take the
value of this step. With one bond it is the same as today.

### D5. Phases of a circuit

New field *Circuit phases* on lines and switching devices: *Inherit* (default), *ABC*, *A-N*, *B-N*,
*C-N*, *A-B*, *B-C*, *C-A*. The user sets it once, where the circuit leaves the three phase board, and
everything downstream inherits it. It is worked out in Python from the topology.

- **Loads.** The load phase must be one of the circuit. The single-phase load and motor also get
  *A-B*, *B-C* and *C-A*. pandapower takes these as a delta load.
- **Rules.** Loading and voltage drop use the phases of the circuit. New rules, numbered when built:
  - a load, motor or generator does not fit the phases of its circuit (fail)
  - a *1ph* cable, or a device with poles SP, SPN or DP, on a circuit without *Circuit phases* (warning)
- **Results.** Ik3 is not shown on a single-phase circuit. Ik2 is shown only on a two phase one.
- **Old files.** Every element starts as *Inherit*, which gives *ABC*. No fault result moves until
  the user sets the phases.

### D6. Single-phase transformer

New element with the nameplate data of one unit and *Primary connection*: phase to neutral (default)
or phase to phase. Its secondary is a two-wire network of its own, either earthed at one pole or
isolated (IT).

- **Load flow.** The transformer and the circuits behind it are solved as a two-wire network at the
  primary voltage. Its input power goes to pandapower as a load on one phase or as a delta load.
  This repeats until the power no longer changes.
- **Faults.** The two-wire calculation starts from the impedance at the primary:
  - phase to neutral: (2·Z1 + Z0 + dZ0)/3 of the L-N fault
  - phase to phase: 2·Z1
- **Medical IT** (IEC 60364-7-710). Fault between the poles, first fault from the leakage
  capacitance of the healthy pole, and second fault through the PE. Without a capacitance the first
  fault is *Not checked*, not 0.

Library transformers entered as a bank of three (branch `claude/ecstatic-turing-ejk4ca`) move to this
element. It is loaded per unit, so an overloaded unit can no longer be hidden.

## How each run works

The order stays: diagnostics, load flow, symmetrical fault, earth fault, results, rules.

| Run | pandapower | Added by this ADR |
| --- | --- | --- |
| Power flow | One load flow | D4 once |
| Power flow with diversity | One load flow, with negative loads at the busbars for the diversity factor | D4 once. The negative loads count in the neutral too, so N is reduced like the phases |
| Time series | One load flow per hour | D4 per hour. The network does not change, so its equations are prepared once |
| Symmetrical fault | Three phase max and min, peak, L-L min | Nothing. Results that cannot occur are hidden (D5) |
| Earth fault | L-G max and min | D3, then D6 |

- **Balanced or unbalanced.** If a circuit has *Circuit phases* with one or two phases, the load flow
  runs unbalanced, and a message says so. Otherwise the project setting applies.
- **Balanced run.** D4 is left out. Neutral results are not shown.
- **Unbalanced run not possible.** pandapower cannot do it with generators, impedances, extended
  wards or three-winding transformers (C36, C99). The balanced run is then used, and L-02, V-01 and
  L-07 of single-phase circuits are *Not checked*. Nothing falls back silently.
- **Time series.** L-07 uses the phase and neutral current of the same hour. Today the two maxima
  can come from different hours.

## Evidence

Prototype of 2026-12-25, not in the repository. One feeder of 150 m with five conductors, compared
with a solve of all conductors (A, B, C, N, PE) and earth. The solve of all conductors agrees with
OpenDSS to the four decimals printed.

Faults at the board, source with Z0 different from Z1:

| N-PE bonds | Fault | pandapower alone | With the correction of D3 | All conductors |
| --- | --- | --- | --- | --- |
| Source | L-PE | 1507 A | 1515 A | 1515 A |
| Source | L-N | 2098 A | 2098 A | 2098 A |
| Source and board | L-PE | 1507 A | 2460 A | 2460 A |
| Source and board | L-N | 2098 A | 2460 A | 2460 A |

Load of 20, 8 and 2 kW on the three phases, N and PE joined at the source and at the board:

| | D4 | All conductors |
| --- | --- | --- |
| Neutral current | 45.3 A | 45.1 A |
| PE current | 23.2 A | 23.1 A |
| Voltage of the PE to earth | 2.04 V | 2.03 V |
| Phase A to neutral | 232.0 V | 233.1 V |

With one bond every value agrees to the digits printed. A load of 8 + j4 kVA from phase to phase
gives 21.66 A in pandapower and with all conductors.

The present return path model was also compared with OpenDSS on the test and sample projects. At 91
nodes in 9 projects, in zones with one source and no motors, Ik1 max agrees within 0.008 %. Line and
source impedances were the same in both, so this checks the network solution, not the input data.

## Alternatives considered

- **OpenDSS as a second engine.** Rejected for now. For earth faults it gives the numbers we have.
  It needs its own IEC 60909 factors, a converter for each element and a compiled PyPI package. It
  stays the fallback for the unbalanced load flow if C99 cannot be solved in pandapower.
- **Everything on OpenDSS.** Rejected. It needs an own IEC 60909 implementation and a new baseline.
- **Own solver for all conductors.** Works in the prototype, and also covers a broken neutral. Much
  larger, as it needs every element and voltage control. Not needed for the gaps above.
- **Bank of three for the single-phase transformer.** Exact for a phase to neutral primary, but not
  possible for a phase to phase one. D6 covers both with one method.
- **Balanced load flow with a factor of three for single-phase circuits.** Rejected. It is wrong
  upstream, where circuits of different phases add up.

## Consequences

### Results that move

| Change | Projects | Stage |
| --- | --- | --- |
| L-PE fault, UE and shares where a neutral joins two N-PE bonds. Closes C25 option B | Three-pole changeover or open device between two earthed sources (E-27 lists them) | 2 |
| L-07 in a time series | Unbalanced time series | 3 |
| Loading, voltage drop, faults and rules of single-phase circuits | Only after *Circuit phases* is set | 1, 2 |

New fields and results also change the baseline files of all projects, without moving a value.

### Limits

- **Broken neutral.** Not covered. The phase voltages shift, and D4 does not feed back.
- **Several sources in a zone.** The correction stays approximate (C31, up to 2.7 % in an extreme case).
- **Three-winding transformers.** The earth fault run still stops there (C07).
- **More than one bond in the load flow.** The voltage error is known for one feeder only. Its
  size and direction in other networks are to be checked in stage 3.
- **Rule E-27** stays. Two bonds joined by a neutral remain poor practice, though they are now calculated.

## Stages

Each stage is merged on its own, with its tests and baseline update.

| Stage | Content |
| --- | --- |
| 1 | D5: circuit phases, load phases, rules, choice of the load flow |
| 2 | D2 and D3: neutral layer, L-PE through the neutral, L-N fault |
| 3 | D4: neutral and PE currents and voltages in the three load flow types |
| 4 | D6: single-phase transformer, two-wire network, medical IT |

Stage 1 comes first, as it corrects a wrong pass. C98 and C99 (generators) are separate, and extend
stages 1 and 3 to networks with generators.

## Verification

- **Unchanged results.** The baseline must pass before the new fields are set, except for the rows
  of *Results that move*.
- **Hand calculations.** L-N and L-PE loops, second bond, neutral voltage, first and second fault of a
  10 kVA isolating transformer with both primary connections.
- **OpenDSS in the test environment only** (`dss-python`): the cases of *Evidence* as tests, then the test
  projects. The package is compiled and only on PyPI, so the rule in `AGENTS.md` needs an
  exception for tests. Settings that gave wrong values in the prototype: base frequency 50 Hz,
  `x=0` on every resistor, `ppm_antifloat=0` on isolated networks.
- **New test projects.** A board with N and PE joined, a reduced neutral, single-phase circuits on
  different phases, a medical IT system.

## Questions for the owner

1. **Existing projects with single-phase loads on circuits without *Circuit phases*.** Proposed: keep
   the balanced run, and add a warning that names these loads. The alternative, an automatic
   unbalanced run, corrects them at once but moves results in existing projects.
2. **Two phase circuits (A-B)** in stage 1, or only with the transformer in stage 4? Proposed: stage 1,
   as pandapower takes the load as it is.
3. **OpenDSS in the test environment:** is the exception for a compiled PyPI package accepted?
