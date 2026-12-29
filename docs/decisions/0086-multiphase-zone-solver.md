# 0086. Multiphase zone solver beside pandapower, and single-phase circuits

- Status: **Accepted in direction** (owner, 2026-12-26). Stage 1 is built, see *As built: stage 1*
  (baseline update approved by the owner, 2026-12-27). Stage 2 is built and moves no result, see *As built: stage 2*.
  Stage 3 is built, see *As built: stage 3*. Its values before and after were approved by the owner (2026-12-27).
  Stage 4 is built, see *As built: stage 4*; its values were approved by the owner (2026-12-27).
  C124 is corrected, see *As built: correction of the asynchronous motor*. C112 is corrected, see *As built: diversity of
  loads between the phases*; its values are approved (owner, 2026-12-29). C141 is corrected, see *As built: grids with
  Z0 other than Z1*. It moves no result of the existing projects.
  C138, C139 and C143 are corrected (2026-12-29), see *As built: diversity counts what a load draws*, *diversity above transformers* and
  *shunts between the phases*. Stage 5 is built and moves
  no result, see *As built: stage 5*. Its choices were accepted by the owner (2026-12-28). Its open questions need the text of the standards
- Date: 2026-12-26
- Related: [ADR 0087](0087-analysis-layers.md) (code structure, built first);
  backlog C25 (option B), C31, C36, C98, C99, C07;
  [ADR 0038](0038-earth-fault-return-path-and-epr.md) (return path model),
  [ADR 0039](0039-it-second-fault.md) (IT second fault),
  [ADR 0040](0040-neutral-current-and-overload.md) (neutral current),
  [ADR 0053](0053-neutral-of-changeovers-and-four-pole-devices.md) (neutral of changeovers),
  [ADR 0066](0066-fault-places-and-grid-earthing.md) (fault places),
  [ADR 0084](0084-generator-earth-faults-and-neutral-impedance.md) (generator earth faults)

## Context

pandapower calculates in sequence components. Its unbalanced load flow (`runpp_3ph`) takes
different loads on each phase, from phase to neutral or from phase to phase. It has no neutral, PE or
earth conductor of its own: all return current flows through one path, given by Z0.

The return path model (ADR 0038) fills this gap for earth faults, with a phase layer and a return
layer. Five things are still missing.

1. **The neutral as a conductor of its own.** Where N and PE are joined at more than one point, a
   fault also returns through the neutral, and load current flows in the PE. Neither is calculated.
2. **The phase to neutral fault.** On a circuit with a small neutral it can be the smallest fault,
   which decides the disconnection time.
3. **The voltage between N and PE.**
4. **Single-phase circuits.** The *1ph* cable type, the poles of a device and the phase of a load are
   separate inputs, and nothing says that a circuit has one phase. The balanced load flow (the
   default) spreads a single-phase load over three phases, so an overloaded cable can pass rule L-02
   and too much voltage drop can pass V-01. Three phase and L-L fault currents are shown on two-wire
   circuits, where they cannot occur.
5. **Single-phase transformers**, also for medical IT systems (IEC 60364-7-710).

Sample project `voltage_test.gepro`, cable W4 with a 10 kVA load on phase A:

| | Balanced (default) | Unbalanced |
| --- | --- | --- |
| Loading | 17.5 % | 53.8 % |
| Voltage drop at the load | 0.47 % | 2.93 % |

## Decision

### D1. The return path solver grows into a multiphase zone solver

pandapower stays the main engine. The solver of the return path model gets the conductors L1, L2, L3, N
and PE, with earth as the reference. It replaces the present solver, so there are still two solvers,
not three. It solves one zone at a time. A zone is the network between transformers, as today.

| Study | pandapower | Zone solver |
| --- | --- | --- |
| Balanced load flow | Everything | Nothing |
| Unbalanced load flow | Grid, HV network, transformers, and every zone where its model holds (D4) | N and PE in every zone. The whole zone where pandapower's model does not hold |
| Three phase and L-L fault | Everything | Nothing |
| L-PE and L-N fault | Z1 and Z0 with the factors of IEC 60909, motors and generators included | Correction for the real N, PE and earth paths (D3) |
| Circuits behind a single-phase transformer | Nothing | Everything (D6) |

No second engine is shipped. OpenDSS is used in tests only (*Verification*).

### D2. What a zone contains

- **Lines.** A line gives a matrix of the self and mutual impedances of its conductors, for hot and
  cold conductors (ADR 0087 D3). The return path data gives phase, PE and their coupling. The neutral
  depends on the line type:
  - Cables of known construction: directly from the cross-section, material and temperature of the neutral.
  - Generic lines and bus trunking, whose data sheets give Z0n: Z_n = (Z0n - Z1)/3 plus the coupling.
- **PEN.** One conductor, with N and PE joined at both of its ends.
- **Line without a neutral.** It has no neutral conductor. The present stand-in value of 10000 Ω/km is not used.
- **Switching devices.** *Poles* decides, as in ADR 0053. An open device still joins the neutral,
  unless it switches the neutral (SPN, DP, TPN, FP).
- **Sources.** A source is a voltage behind Z1 and Z0, from pandapower (D4). Its star point is on the
  neutral. It is joined to the PE where neutral and exposed parts share an earth network, as today.
- **N-PE bond at a board.** New busbar field *N and PE joined here*, default *No*. A TN-C-S busbar
  fed by a PEN is joined without it.
- **Earth networks**, their resistances and their coupling through the soil stay as they are.
- **Coupling between N and PE.** The cable data does not give it. It is taken equal to the coupling
  between phase and PE. The report states this assumption. It has no effect with one N-PE bond.

Missing neutral data (on a line that gives Z0n: Z0n not above Z1) gives *Not checked*, never an assumed value.

### D3. Faults

1. pandapower runs as today, for the largest fault (cold conductors) and the smallest (hot ones).
2. The zone solver works out the loop impedance at each node twice: with the real conductors, and with
   the path that pandapower assumes. The difference dZ corrects pandapower's loop:
   Ik1 = c·Un/sqrt(3) / |(2·Z1 + Z0)/3 + dZ|.
3. This is done for L-PE and for L-N, from the same pandapower run.
4. The zone solver also gives the share of N, PE and earth, and the touch voltages.

**Each source has its own Z1 and Z0 in both loops.** The present model takes the sources as ideal,
which is wrong where a fault divides between them (C31). With their own impedances the correction is
exact in the test below.

Motors stay in pandapower's Z1 and are left out of dZ, as today.

*Changed by [ADR 0091](0091-each-fault-with-the-curve-that-detects-it.md) part 3:* the L-N fault does not count for P-01 and P-02.
Rule L-09 checks it, on three phase circuits too, and Ik min includes it wherever there is a neutral.

The L-N fault is a new result, *Isc (L-N, max)* and *Isc (L-N, min)*. It is not a fault to earth, so
touch voltage and the earthing rules do not use it.

- **Disconnection of a single-phase circuit** (P-01, P-02): the smaller of L-N and L-PE. For a two
  phase circuit also L-L.
- **Breaking capacity** (P-03): the largest fault that can occur on the circuit.

The IT second fault keeps its method and values (ADR 0039), solved with the new solver.

### D4. Unbalanced load flow

**Step 1.** `runpp_3ph` solves the whole network, as today.

**Step 2.** For each zone, pandapower's model holds if all of its return current stays in one path:

- one N-PE bond in the zone, or several that no neutral conductor joins
- no interrupted neutral
- no single-phase transformer

Loads from phase to neutral, loads from phase to phase and single-phase circuits all fit this. Here pandapower's
voltages and currents are kept, and the zone solver only adds N and PE, in one pass.

**Step 3.** Every other zone is solved by the zone solver, and pandapower sees it as a load:

1. pandapower gives the voltage V at the source, and the zone solver gave the current I in the last
   pass (0 at first).
2. The zone is solved with the source voltage E = V + Z·I behind the impedance Z of the source.
3. The power of each phase at the source goes to pandapower as an unbalanced load, in place of the
   lines and loads of the zone.
4. Repeat until voltages and currents of two passes agree.

**Pass E and Z, not the voltage alone.** The voltage alone works for one source. With two transformers
on one busbar it did not converge.

A transformer that is fed from such a zone and feeds another one is a load of the first zone. This
case is not tested yet.

New results: *I PE* of a line, *U N-PE* and *U PE* of a node. *IN* of a line and rule L-07 take the
value of the zone solver. With one bond it is the same as today.

**No convergence** is reported for the zone, and its results are *Not checked*.

### D5. Phases of a circuit

One letter means phase to neutral, two letters mean phase to phase. The tooltips say so.

| Field | Elements | Options | Default |
| --- | --- | --- | --- |
| *Circuit phases* (new) | Lines, switching devices | *Inherit*, *ABC*, *A*, *B*, *C*, *A-B*, *B-C*, *C-A* | *Inherit* |
| *Phase* (extended) | Load 1ph, Motor 1ph, Static generator 1ph | *As circuit*, *A*, *B*, *C*, *A-B*, *B-C*, *C-A* | *As circuit* |

**Circuit.** The user sets the phases once, at the first device or cable of the circuit. Everything
downstream inherits them. They are worked out in Python from the topology.

- *Inherit* gives *ABC* where nothing upstream sets the phases. The output of a three phase transformer
  starts with *ABC* again.
- Going downstream a circuit can only lose phases: *ABC* to *A* or *A-B* is allowed, *A* to *B* or back
  to *ABC* is not.
- Only closed devices pass the phases on. Behind a **changeover switch** the circuit takes the phases of the
  selected way, so a main supply on *A* and a backup on *B* are allowed. The phases are set on the two
  incoming circuits. The changeover and everything behind it stay on *Inherit*, and the loads on *As
  circuit*, so that they follow the switch. A load with a fixed phase fails the check when the other way
  is selected. As today, an analysis covers the selected way only.
- Behind a single-phase transformer (D6) there is a two-wire circuit of its own. Loads there use *As circuit*.

**Load.** *As circuit* takes the phases of the circuit, so they are entered once. Any other option must
be part of the circuit. pandapower takes a phase to phase load as a delta load.

*As circuit* on an *ABC* circuit leaves the phase open. The load then fails the check below, and the unbalanced
load flow does not run. No phase is assumed. Until now a new load was on phase A without anyone
having chosen it. The balanced load flow runs, as it does not use the phase.

| Example | Setting | Phases |
| --- | --- | --- |
| Three phase board | none | ABC |
| Breaker SPN | *A* | A |
| Cable 1ph | *Inherit* | A |
| Load 1ph | *As circuit* | A |

**Rules.** Loading and voltage drop use the phases of the circuit. New rules, numbered when built:

- a load, motor or generator does not fit the phases of its circuit, or its phase is open (fail)
- a device or line does not fit the phases of the circuit above it (fail)
- two circuits with different phases are connected together through closed devices (fail). This is a
  short circuit between phases
- a *1ph* cable, or a device with poles SP, SPN or DP, on an *ABC* circuit (warning)

**Results.** Ik3 is not shown on a single-phase circuit. Ik2 is shown only on a phase to phase one.

**Old files.** Lines and devices get *Inherit*, which gives *ABC*. Loads keep their stored *A*, *B* or *C*,
with the same meaning. No result moves until the user sets the phases. The default of *Phase* changes, so
a stored load without this field gets *A* in the loader (`migrate_element_defaults`, as for other changed
defaults).

A circuit of two phases and neutral is not covered. It can be added as further options.

### D6. Single-phase transformer

New element with the nameplate data of one unit and *Primary connection*: phase to neutral (default)
or phase to phase. Its output is a two-wire network, earthed at one pole or isolated (IT). The zone
solver holds it as an element between the conductors of the two sides, so no separate method is needed.

- **Load flow.** Part of step 3 of D4.
- **Faults.** The source impedance is the L-N or L-L loop at the primary, from D3.
- **Medical IT.** Fault between the poles, first fault from the leakage capacitance of the healthy
  pole, and second fault through the PE. Without a capacitance the first fault is *Not checked*, not 0.
- **Correction factor K_T.** IEC 60909-0 gives it for three phase transformers. Whether it applies
  here is settled against the standard before stage 5.

Library transformers entered as a bank of three (ADR 0088, backlog C105) move to this
element. It is loaded per unit, so an overloaded unit can no longer be hidden by the bank. A bank that
is already in a project stays an ordinary three phase transformer, without special code for it.

## How each run works

The order stays: diagnostics, load flow, symmetrical fault, earth fault, results, rules.

| Run | pandapower | Zone solver |
| --- | --- | --- |
| Power flow, balanced | One load flow | Nothing |
| Power flow, unbalanced | One load flow, and one more for each pass of D4 step 3 | Once per zone, or once per pass |
| With diversity | As above, with negative loads at the busbars | The negative loads count in the neutral too, so N is reduced like the phases |
| Time series | As above, for each hour | The network does not change, so its equations are prepared once. Each hour starts from the result of the last one |
| Symmetrical fault | Three phase max and min, peak, L-L min | Nothing. Results that cannot occur are hidden (D5) |
| Earth fault | L-G max and min | D3 and D6 |

- **Balanced or unbalanced.** If a circuit has *Circuit phases* with one or two phases, the load flow
  runs unbalanced, and a message says so. Otherwise the project setting applies.
- **Unbalanced run not possible.** pandapower cannot do it with generators, impedances, extended wards
  or three-winding transformers (C36). Until that is solved the balanced run is used, and L-02, V-01
  and L-07 of single-phase circuits are *Not checked*. Nothing falls back silently.
- **Time series.** L-07 uses the phase and neutral current of the same hour. Today the two maxima
  can come from different hours.

## Evidence

Prototype of 2026-12-26, not in the repository. The input data is at the end of this section, so that the
cases can be built again as tests.

**The solver itself.** One feeder with five conductors, against OpenDSS: neutral and PE currents,
voltages, an interrupted neutral, an isolating transformer with both primary connections, and L-L, L-N
and L-PE faults. They agree to the four decimals printed, faults within 0.02 A.

**Load flow with one source.** Transformer in pandapower and feeder in the zone solver (D4 step 3),
against all in one network:

| Case | Neutral | PE | Largest voltage difference |
| --- | --- | --- | --- |
| One N-PE bond | 69.2 A | 0 A | 0.009 V |
| N-PE bond at both ends | 45.6 A | 23.3 A | 0.009 V |
| Interrupted neutral, voltages 129, 285 and 339 V | 0 A | 0 A | 0.010 V |

The first two settled after two passes, the third after three.

**Load flow with two sources.** 250 kVA and 1000 kVA transformers on one zone, joined by 30 m of cable
or by a closed coupler:

| Passed to the zone | Result |
| --- | --- |
| Voltage only | Did not converge in either case |
| Voltage behind Z1 and Z0 | Change of 0.002 V in the third pass. 0.004 V from the full network |

**Faults with two sources.** Same two transformers, bond at the board, fault at the board:

| Case | Fault | pandapower alone | Correction, ideal sources (today) | Correction, own Z1 and Z0 | Exact |
| --- | --- | --- | --- | --- | --- |
| 30 m between the sources | L-PE | 1530 A | 2562 A (-1.15 %) | 2591 A | 2591 A |
| | L-N | 2184 A | 2581 A (-0.40 %) | 2591 A | 2591 A |
| 300 m between the sources | L-PE | 1484 A | 2407 A (+0.04 %) | 2406 A | 2406 A |

**The present return path model** agrees with OpenDSS within 0.008 % (Ik1 max) at 91 nodes in 9 test and
sample projects, in zones with one source and no motors. With motors the difference is up to 0.21 %.
Both got the same impedances, so this checks the network solution, not the input data.

**Input data of the cases.** 415 V, 50 Hz. Feeder of 150 m with the impedances in Ω/km: self
0.369 + j0.882 (phases and N) and 0.689 + j0.882 (PE), between any two 0.049 + j0.800. Loads
20 + j6, 8 + j3 and 2 + j0.5 kVA on A, B and C, as constant impedances for the interrupted neutral. Earth resistance 1 Ω at the source and 10 Ω at the
board. Grid 11 kV, 500 MVA, R/X 0.1. Transformer 250 kVA Dyn, 4 %, 1.2 % resistive. The second one is
1000 kVA with the same percentages, an earth resistance of 2 Ω and in the load flow 50 + j20,
100 + j40 and 150 + j60 kVA at its busbar. The board has a second N-PE bond in the cases with two sources.

## Fields of the elements

The present fields stay, with their codes and meanings. ADR 0087 D3 changes how the solvers read them.
This ADR adds:

| Element | Field | Stage |
| --- | --- | --- |
| Lines, switching devices | *Circuit phases* | 1 |
| Load 1ph, Motor 1ph, Static generator 1ph | *As circuit*, *A-B*, *B-C*, *C-A* in *Phase* | 1 |
| Busbar | *N and PE joined here* | 3 |
| Single-phase transformer | New element | 5 |

The default of each new field gives the present behaviour, so none of them needs a migration. Only the changed
default of *Phase* needs an entry in the loader (D5). Compatibility code is written there only
(`persistence/migrations.py`). The solvers, studies and rules never test for old data.

A three phase motor has no neutral conductor, but the load flow holds it as a star load with neutral. This
makes no difference with balanced voltages. Stage 4 settles it for unbalanced ones.

## Alternatives considered

- **Neutral layer on the present model, one pass after pandapower.** The first version of this ADR.
  Rejected: not exact with several bonds, no interrupted neutral, and single-phase transformers need
  a method of their own. The zone solver covers all of them with one set of equations.
- **Own multiphase solver for the whole network.** Works in the prototype. Rejected: it needs its own
  model of every element, tap changers, generator control and the IEC 60909 factors.
- **OpenDSS as a second engine.** Rejected. For earth faults it gives the numbers we have. It needs
  IEC 60909 factors, a converter for each element and a compiled package.
- **Zone solver for every zone in the unbalanced load flow.** One path instead of two. Rejected for
  now, as it moves values of existing projects within the solver tolerance and gives nothing new there.
- **Balanced load flow with a factor of three for single-phase circuits.** Rejected. It is wrong
  upstream, where circuits of different phases add up.

## Consequences

### Results that move

| Change | Projects | Stage |
| --- | --- | --- |
| Loading, voltage drop and rules of single-phase circuits | Only after *Circuit phases* is set | 1 |
| L-PE fault, UE and shares where a neutral joins two N-PE bonds. Closes C25 option B | Three-pole changeover or open device between two earthed sources (E-27 lists them) | 3 |
| L-PE fault, UE and shares where several sources feed one zone. Closes C31 | Parallel transformers, generator sets | 3 |
| Load flow of the same zones, L-07 in a time series | Unbalanced load flow only | 4 |

New fields and results also change the baseline files, without moving a value.

### Limits

- **Three-winding transformers.** The earth fault run still stops there (C07).
- **Generators in the unbalanced load flow** (C98, C99). The zone solver can hold a generator as a source
  behind its impedances, but its power and voltage control need a design of their own. Not tested.
- **Interrupted neutral.** The solver can calculate it. A study for it, with its input and rules, is not
  part of this ADR. Constant power loads may then have no solution.
- **Zero sequence data.** The neutral is only as good as Z0n of the cable data.
- **Rule E-27** stays. Two bonds joined by a neutral remain poor practice, though they are now calculated.

## Stages

ADR 0087 is built first. Each stage is merged on its own, with its tests and baseline update.

| Stage | Content | Results of existing projects |
| --- | --- | --- |
| 1 | D5: circuit phases, load phases, rules, choice of the load flow | Do not move |
| 2 | D1 and D2: the solver with L1, L2, L3, N and PE, giving the present earth fault results | Do not move |
| 3 | D3: neutral in the L-PE fault, L-N fault, own impedance of each source | Move, see above |
| 4 | D4: N and PE in the load flow, zones solved with pandapower in turns | Move, see above |
| 5 | D6: single-phase transformer, medical IT | Do not move |

Stage 1 comes first, as it corrects a wrong pass. It uses only pandapower.

The bundled blocks of distribution boards (ADR 0085) have about 350 breakers with one or two poles. Stage 1
sets their *Circuit phases* in `tools/build_blocks.py`, spread over A, B and C. Otherwise a placed block
starts with the warning of D5.

## As built: stage 1 (2026-12-27)

`model/circuitphases.py` works out the phases, `model/studies/choice.py` chooses the load flow. The rules are
V-05 (load), V-06 (device or line against the circuit above), V-07 (circuits connected together) and V-08 (warning
for a *1ph* cable or an SP, SPN or DP device on three phases). Existing results do not move.

Where the text above left something open, or the code showed a reason to differ:

1. **More cases use the balanced run.** Besides generators, impedances, extended wards and three-winding
   transformers, these also stop the unbalanced run: Ward equivalents (pandapower leaves them out without a
   message), transformer vector groups that pandapower does not take (such as Yyn), a load with an open phase,
   and circuits whose phases do not fit or are connected together wrongly. A message names the reason and the
   elements.
2. **Not checked** also covers L-03 (line losses). Its value comes from the same run as L-02.
3. **The project setting *unbalanced* without any circuit of one or two phases** works as before, except
   that an open phase stops it. The elements that pandapower does not support are still only a note there (C36).
4. **Ik3 is hidden on circuits with one or two phases, but kept inside the program.** Breaking capacity,
   selectivity and let-through checks go on using the largest of the calculated faults, Ik3 or L-PE. The L-PE current
   alone could be much too low, for example in TT and IT. On a phase to phase circuit Ik3 is about 15 % above
   Ik2. On a circuit of phase and neutral it is not an upper limit: close to a Dyn transformer the L-N fault
   is larger, as Ik1/Ik3 = 3·Z1/(2·Z1 + Z0) and the HV grid is in Z1 but not in Z0. Estimate: up to about
   1.11 (1.6 MVA, 100 MVA HV fault level, Z0/Z1 of the transformer 0.9). In TN the L-PE value largely covers
   this. In TT and IT it does not, so P-03, selectivity and let-through can use a value that is too low
   there. Closed in stage 3: these checks use the L-N fault (backlog C114).
5. **IT circuits with one phase have no smallest fault current.** The first fault does not trip, and L-N comes
   in stage 3. The rules that need it are *Not checked*. Since stage 3 this holds only without *Neutral distributed*.
6. **A-B to A does not fit.** The circuit A-B has no neutral.
7. **Three phase loads on a circuit with one or two phases** fail V-05, and transformers there fail V-06.
8. **SPN boards in the bundled blocks** stay on *Inherit*. They take the phase of the feeder they are placed
   on. The three phase boards have their ways on A, B and C.

## As built: stage 2 (2026-12-27)

`model/zonesolver/solver.py` solves a zone with L1, L2, L3, N and PE against earth. It replaces the return path
solver; there is no second one beside it. `core/equipment.py` holds the new plain data: `Section` with its conductors
and neutral, the poles of `SwitchData`, `SourceData` and `ZoneLoad`. No result of a project moves.

### Assumptions that the results kept in stage 2

The solver can do more than the results use. These places keep the assumption of the model before it, and
stages 3 and 4 change them. The list is also in the text at the top of `model/zonesolver/__init__.py`.

| Assumption | Where | Differs from | Ends in |
| --- | --- | --- | --- |
| Only the faulted phase and the PE take part. The neutral between two N-PE bonds is left out | `FAULT_LOOP_CONDUCTORS` in `solver.py` | D2, D3 | Ended in stage 3 |
| Sources are ideal, without Z1 and Z0 of their own | `ZoneModel.solve`, `ZoneSet` | D3 | Ended in stage 3 |
| The L-N and L-L loops are not used | `ZoneModel.faults` | D3 | L-N ended in stage 3. L-L comes from pandapower |
| The load flow of a zone is not used | `ZoneModel.load_flow` | D4 | Stage 4 |

### What differs from the text above, or was left open there

1. **The neutral of a line comes from Z1 and Z0n**, for cables of known construction too, not from the
   cross-section. These are the values that pandapower gets, rounded to three decimals. The two solvers then hold
   the same line, and the matrix gives back Z1, Z0n and Z0g.
2. **Coupling between phase and neutral** is not in D2. It is taken equal to the coupling between the phases. Only
   custom overhead lines give their own value, from the geometry.
3. **Generic cables without a neutral.** The library has MV cables with a Z0n that is the value of the armour. They
   count as lines with a neutral. Settled in stage 3: no neutral above 1 kV.
4. **Missing neutral data.** Where Z0n is not above Z1 the neutral is marked as unknown and left out of the
   equations. Since stage 3 the faults that need it have no value.
5. **PEN.** N and PE are joined at both ends of a PEN. If the PEN is not connected at both ends, the neutral counts as a
   conductor of its own.
6. **Two transformers on one grid.** Each source has its own Z1 and Z0. The impedance of the grid is common to both,
   so it is counted once for each. In the example of *Evidence* the fault current is then 2593 A, not 2591 A (0.1 %).
   Settled in stage 3, exact.
7. **Cable temperature.** A line gives hot and cold conductors, as for the faults. The working temperature of the
   load flow comes with stage 4.

### Found on the way

The second fault of an IT system gives a current where the exposed parts of a board have neither a protective conductor
to the source nor an electrode. It is the value of an ideal connection to earth. It was so before, and is not
changed here. Corrected in stage 3 (backlog C115).

### Field *N and PE joined here*

The solver takes such a bond as input, and the tests use it. The field came with stage 3, together with the results that use
it (owner, 2026-12-27).

### Comparison with OpenDSS

`dss-python` 0.15.7 is in the test environment only. It installs and runs on Linux and Windows with Python 3.14 (checked on
GitHub). For macOS the lock file has ready built packages, not tried. The tests compare loads from phase to neutral and phase to phase, one and two bonds, an interrupted neutral, a
PEN, two sources with their own impedances, and L-L, L-N and L-PE faults. Load flow: within 0.000002 V
and 0.00003 A. Fault currents: within 0.0004 %, which comes from the small resistances that OpenDSS needs
in place of a joint without impedance.

`ppm_antifloat` is a parameter of the transformer in OpenDSS, not a general setting, and no transformer
is used here. The other settings under *Verification* are used as given there.

## As built: stage 3 (2026-12-27)

The owner approved the values below on 2026-12-27, and `tests/baseline/` holds them.

### What the results use now

| Part | How |
| --- | --- |
| Neutral in the L-PE fault | `ZoneModel` solves with N where it joins two N-PE bonds. With one bond the neutral carries nothing, and the smaller system is solved as before |
| Impedances of the sources | `powerengine/sourcenetwork.py` reduces pandapower's own matrices to the source nodes of each zone (point 1 below). The solver uses them in the real loop and in the loop it compares with |
| L-N fault | Same pandapower run and same solver as L-PE. Shown up to 1 kV as *Isc (L-N, max)* and *Isc (L-N, min)*, at nodes with a neutral. In IT only with *Neutral distributed*. Not shown on a circuit between two phases |
| P-01, P-02 of a circuit of phase and neutral | L-N and L-PE are both checked, each with its own current. L-N uses the line curve of a device, not the ground curve. An RCCB does not see it, so the overcurrent device above must clear it. The result names the slower fault |
| P-01, P-02 of a two phase circuit | L-L and L-PE, as since stage 1 |
| P-03, L-04, V-02, selectivity, let-through | Three phases: largest of Ik3, L-PE and L-N. Phase and neutral: L-N and L-PE. Two phases: L-L and L-PE |
| *N and PE joined here* | Busbar field, default No. In a TT system the zone then counts as TN, as its PE reaches the star point |
| IT second fault (C115) | Exposed parts with neither a PE to the source nor an electrode: no value, *Exposed parts: Not connected to earth*, and E-18 is *Not checked* |

### Points settled before the results used them

1. **Several sources behind one grid: exact.** The grid is no longer counted once for each source. The impedance matrix between
   the source nodes comes from pandapower's sequence matrices (Kron reduction), so everything above the zone is in it,
   shared parts included. The loops then equal those of pandapower within 1e-15 Ohm at grids of 500, 100, 20 and 5 MVA. The ideal
   sources of before gave an L-PE current up to 12 % too low at the smaller transformer (250 and 1000 kVA, 30 m between them,
   500 MVA).
2. **Library cables whose Z0n belongs to the armour.** Zones above 1 kV have no neutral: no current in it and no
   L-N fault. This covers all MV cables of the library. *Not covered:* a generic line with the default data of an 11 kV cable that
   is used at LV, and MV lines with four wires.
3. **Rounding of Z1 and Z0n to three decimals** changes the L-N loop of a cable by up to 0.01 % (up to 16 mm²), 0.09 %
   (50 to 240 mm²) and 0.14 % (400 to 630 mm²). It stays, as both solvers then hold the same line.

### Results of existing projects

All 21 projects at full precision, balanced and unbalanced. Only the values below move. All others are within 1e-9
relative or 1e-11 Ohm.

| Change | Project, element | Result | Before | After | Reason |
| --- | --- | --- | --- | --- | --- |
| Neutral in L-PE | - | - | - | - | No existing project has a neutral between two bonds |
| Impedances of the sources | - | - | - | - | No existing project has a zone with sources at two or more nodes |
| C115 | `cov_earth_faults`, B9 | IT second fault, min | 2.036 kA | none | Exposed parts without earth |
| C115 | same | Exposed parts | In groups | Not connected to earth | same |
| L-N in the rules | `cov_earth_faults`, Q16 | Ik max | 26.499 kA | 26.888 kA (+1.5 %) | L-N above Ik3 at a Dyn transformer |
| | Q17 | Ik max | 12.291 kA | 15.310 kA (+24.6 %) | L-N at a generator, X0 below X''d |
| | `circuit_phases`, Q2 | Ik min | 0.731 kA | 0.523 kA (-28.5 %) | Neutral decides, its loop is longer than that of the PE |
| | Q3, Q5, Q6 | Ik min | 0.516 kA | 0.327 kA (-36.6 %) | same |
| | Q7 | Ik min | 0.952 kA | 0.782 kA (-17.8 %) | same |
| | Q8, Q9 | Ik min | 0.336 kA | 0.231 kA (-31.1 %) | same |
| | Q8, Q9 | Ik max | 2.651 kA | 1.631 kA (-38.5 %) | There is no three phase fault on a circuit of one phase |
| | W2, W3, W5, W7 to W9 and their loads | Disconnection time from | Ik min ... | L-N fault ... | Names the fault that decides |

New results, no value before: *Isc (L-N, max)* and *Isc (L-N, min)*. At the end of W10 in `cov_radial_lv` (node 10) the
data gives no neutral impedance, and a text says so.

**Rules that change:** E-18 for W6 and X6 of `cov_earth_faults`, from not applying to *Not checked* (C115). No rule changes
from passed to failed or from failed to passed.

### New test project `tests/neutral_faults`

The neutral and the sources show here, as the existing projects have no such case. Before is the program of stage 2, which
does not know the bond at B3.

| Element | Result | Before | After | Reason |
| --- | --- | --- | --- | --- |
| B1 (1000 kVA) | L-PE max / min | 31.342 / 24.269 kA | 32.041 / 24.816 kA (+2.2 %) | Sources, neutral |
| B2 (250 kVA) | L-PE max / min | 15.489 / 11.384 kA | 18.907 / 13.599 kA (+22 / +19 %) | same |
| B3 (N and PE joined) | L-PE max / min | 4.173 / 2.473 kA | 6.402 / 3.845 kA (+53 / +55 %) | Current returns in N and PE |
| Q4 (half a neutral) | Ik min | 0.760 kA | 0.651 kA (-14 %) | L-N decides |
| Q5, Q6 (one phase) | Ik max | 22.081 kA | 18.907 kA (-14 %) | No Ik3 on this circuit |
| Q9, Q10 (IT) | Ik max | 26.499 kA | 26.888 kA (+1.5 %) | L-N above Ik3 |
| Q10 (IT, one phase) | Ik min | none | 0.327 kA | L-N, first value |

The project is not a regression project until the owner accepts a baseline for it.

### Comparison with hand calculations and OpenDSS

| Case | Difference |
| --- | --- |
| Radial TN and TT with one source, IEC 60909-0 by hand, max and min | below 0.2 % |
| `tests/neutral_faults` by hand: two transformers, second bond, half a neutral, TT, IT | below 0.2 % |
| IEC TR 60909-4, table 4a, L-E currents | below 0.3 %, as before |
| Two transformers with a strong and a weak grid (500 and 5 MVA), with and without a bond, OpenDSS | 0.001 % |
| Transformer in parallel with a generator, OpenDSS | 0.01 % |

The L-N fault next to a Dyn transformer is larger than Ik3: 1.015 times with a grid of 500 MVA, more than 1.05 times with
100 MVA. P-03 uses it.

### What differs from the text above, or was left open there

1. **D2 only names Z0n that is not above Z1.** Two more cases have no data for the share of the neutral, and give no value: a line
   without the distance D whose N and PE both join two sources, and an unknown neutral between two bonds. A
   PEN is one conductor and needs no D. The example of IEC TR 60909-4 is therefore entered with *Neutral (PEN)*.
2. **Three phase circuits** do not use L-N in P-01 and P-02, as D3 says. A neutral with half the cross-section on such a circuit
   shows in the L-N result only (backlog C118).
3. **L-N not known on a circuit:** *Ik max*, selectivity, P-03 and the rules with Ik min are *Not checked* there. The largest of the
   remaining faults could be too low.
4. **IT without *Neutral distributed*** has no L-N value. A circuit of phase and neutral there stays *Not checked*.
5. **IT with an impedance to earth.** The solver now holds the impedance at the neutral point, so the second fault no
   longer takes it out itself. No value moves.
6. **RA of exposed parts** is worked out with the neutral open where its data is not known.
7. **Coupling between N and PE** (D2) is stated in the user manual and not in the report.
8. **Transformers on one MV busbar** have their enclosures joined there without impedance. This was so before. It carries a share of the
   L-PE and L-N currents between their LV boards.
9. **A grid at LV** uses its own Z0 for L-N too.
10. **An MV zone fed back through transformers below it** does not count them as sources. Motors stay out of dZ (D3).

### Found on the way, not corrected here

Backlog C116, C117 and C118. The owner decided to correct them before stage 4 (2026-12-27).

## As built: stage 4 (2026-12-27)

`studies/unbalanced.py` runs pandapower and the zone solver, `powerengine/zoneexchange.py` holds what they tell each
other, `zonesolver/loadflow.py` the load flow of a zone. Only the unbalanced load flow changes. The balanced one gives the same
values as before.

### Findings on the open questions

**1. The 0.13 % between the prototype and pandapower.** `runpp_3ph` takes the grid as an ideal source in the positive
sequence. The impedance of the grid counts in the negative and zero sequence only. The prototype had it in all three.

| Model of the source (30 m feeder, loads of 25 % and 10 % of the transformer on A and B) | Difference in voltage |
| --- | --- |
| Z1, Z2 and Z0 as pandapower has them | 0.0000 % |
| Z0 without the magnetising branch of the transformer | 0.007 to 0.011 % |
| Grid in all sequences, as in the prototype | 0.026 % (500 MVA, 250 kVA) to 0.52 % (50 MVA, 630 kVA) |

The exchange as built has no model of the source of its own: E = V + Z·I takes V and I from pandapower. The result does not
depend on Z, which only sets the number of passes. So the difference is gone. With all LV zones of the existing projects solved in turns, although
pandapower's model holds there, voltages agree within 2e-7 pu, and loading within 1.4e-4 %.

**2. A transformer between two solved zones** works. `tests/projects/cov_neutral_currents` has one of 63 kVA, 690/400 V, with a second N-PE bond
on both sides. The three networks there need 3 passes. OpenDSS, which solves each whole network at once, gives the same
phase voltages within 0.02 V and the same U N-PE and U PE within 5 mV.

**3. A 24 hour series.** Each hour starts from the state of the hour before.

| Case | Time |
| --- | --- |
| All existing projects that run unbalanced, sum | 20.6 s before, 24.4 s after |
| `tests/projects/cov_neutral_currents`, the same loads each hour | 3 s, 1 run of pandapower for each hour after the first |
| The same with random loads of 0 to 150 % | 7 to 10 s, 4 runs for each hour |

Every hour converged, and is the same as a single run within 0.4 mV and 0.4 mA.

**4. Loads near the voltage limit.** One load at the end of a feeder has a largest power in closed form. The zone solver gives
the exact voltage up to 99.9 % of it, and no solution at 100.1 %. In `tests/projects/cov_neutral_currents` all loads can be 8 times as large (lowest
voltage 0.71 pu, 10 runs). At 9 times pandapower finds no solution in its first run, and the load flow stops with an error, as before.
*Limit:* that first run has the model of pandapower also in the zones that it does not cover. Close to the voltage limit it
can fail where the real zone still has a solution. That gives an error and never a wrong value.

**5. Three phase motors** take no zero sequence current, so they are connected in delta in the unbalanced load flow. The same holds for every
three phase load and static generator that no neutral reaches. With balanced voltages this is the same as star. What moves
in the existing projects is below 0.02 % of loading (next section).

### How it differs from D4

1. **The zone stays in pandapower.** D4 replaces its lines and loads by one load. Instead they stay, and an added load at each border
   node carries the difference of the currents. So a transformer below the zone stays supplied, and the first run is a good start.
2. **Loads from phase to neutral that no neutral reaches** are taken out of pandapower, which finds no solution with them (its zero
   sequence has no way back there). The zone solver has them.
3. **Open neutral: not calculated.** Loads that share a star point without any way back have no usable solution with constant power.
   With three equal loads the voltage of the star point is not defined, and two different voltages solve the equations for slightly unequal
   ones. With two loads the larger one would get the higher voltage, the opposite of what a resistance does. The network has no
   results, and a message names the loads. Question 1 below.
4. **What has no result:** all that lines, closed switches and transformers join to the zone, as it gets a wrong current from it. Other networks keep
   their results. The rules are *Not checked*, with the reason.
5. **Data that a line lacks** (impedance of the neutral, distance between phase and PE): the zone is solved at both limits of the data. A value is shown only
   if both agree.
6. **IN** is shown only for a line with a neutral or PEN, and up to 1 kV. Before, the sum of the phase currents was shown for all
   lines.
7. **U N-PE and U PE** are shown up to 1 kV, where a neutral reaches the node, and where the PE reaches an earth.
8. **Losses** of a line in a zone solved in turns are those of all its conductors, N and PE included, divided over the phases by the square of their
   currents.
9. **Reference of the phase voltages.** At a node with a neutral they count from its N. Where no neutral reaches the node, they count from the N of the
   nearest node that has one, along the phases. pandapower does the same: no zero sequence current flows on from there, so the zero sequence voltage
   stays as it is. So the voltage and the voltage drop do not depend on which program solves the zone. Rule V-01 of a motor or
   load without a neutral uses this voltage drop. It includes the voltage of the neutral up to that node, which such a load does not feel itself.
10. **L-07 in a time series** compares IN and the third harmonic of the same hour. Before, it took the largest of each over the day.

### Results of existing projects

All 21 projects, `tests/circuit_phases` and `tests/neutral_faults` at full precision: load flow, with diversity and time series, each
balanced and unbalanced, with all rules. No zone of these projects is solved in turns. Balanced runs: nothing moves (a circuit of one phase makes `circuit_phases`
run unbalanced, and it gets the new results). Unbalanced:

| Change | Project, element | Result | Before | After | Reason |
| --- | --- | --- | --- | --- | --- |
| Motor in delta | `sample`, nodes 3 to 14 | Voltage drop, each phase | e.g. 0.42035 % (A, node 9) | 0.41799 % | No zero sequence current in the motor |
| | same | Voltage unbalance | 0.20618 % (node 9) | 0.20596 % | same |
| | nodes 4, 8, 9 | Voltage | 0.9599, 0.9897 pu | 0.9600, 0.9898 pu | same |
| | W5 | I, IN | 0.2654, 0.1065 kA | 0.2653, 0.1064 kA | same |
| | W2, plain and with diversity | IN | 0.0001 kA | 0 | same: only the motor gave W2 a zero sequence current |
| | W2 | Pc entering | 0.0028 MW | 0.0029 MW | same |
| | W2 | Loading before rounding | | up to 0.017 % less or more | same |
| Three phase load or generator without a neutral in delta | `cov_static_generation`, node 6 and next to it | Voltage drop | 0.03945 % | 0.03942 % | same |
| | same | Voltage unbalance | 0.04861 % | 0.04863 % | same |
| | `cov_radial_lv` | All load flow results | none, no convergence | calculated | pandapower finds no solution for a motor in star on a cable without a neutral |
| IN | `sample` W1, 2 lines of `kerala_inspectorate_sample`, 2 of `cov_earth_cases` | IN | 0 | none | MV line, or no neutral conductor |
| | `cov_earth_faults` (2), `cov_multisheet` (2), `cov_earthing` (1), `cov_generation` (4), `edge__islanded` (1) | IN | not a number | none | No supply or no result there |

New results, no value before: *I PE* (0 in all of them, as no zone has a second bond), *U PE* (0) and *U N-PE* (up to 0.17 V in `sample`,
3.89 V in `voltage_test`, 0.68 V in `cov_radial_lv`, 4.32 V in `circuit_phases`).

**Rules that change:** only `cov_radial_lv`, unbalanced, which has results now: L-02 and L-03 of W1 to W6, T-01 of T1 and V-01 of its six loads from
*Not checked* to passed, and L-07 of W1, W5 and W6 from not applying to passed. No rule changes from passed to failed or from failed to
passed.

**Baseline.** 19 projects differ in `tests/test_baseline.py`: the values above, the new results, the type of the connection in the stored input
tables, and for `cov_impedance`, `cov_trafo3w`, `cov_xward` and `cov_advanced` the length of the stored error text of a run that failed before too. The chart
fixture `result-series.json` moves in two points by the last digit (motor of `sample`). Both were updated after the approval of the owner (2026-12-27).

### New test project `tests/projects/cov_neutral_currents`

Before, the unbalanced load flow of this project did not converge, so the project had no load flow results.

| Element | Result | After |
| --- | --- | --- |
| W2, second bond at B2 | IN / I PE | 13.2 / 8.5 A, together the 21.7 A that the phases do not balance |
| B2 | U PE | 0.59 V |
| Motor M5, no neutral, behind B2 | Voltage A / B / C, drop for V-01 | 1.0295 / 1.0359 / 1.0383 pu, 1.23 % |
| W10, between two transformers | IN / I PE | 7.2 / 3.9 A |
| W21 and W24, on both sides of a transformer | IN / I PE | 7.7 / 4.9 A and 11.8 / 7.6 A |
| B30, B31, no neutral at B31 | all | Not calculated, X32, X33 and X34 named |

The owner accepted it as a regression project (2026-12-27).

### Answers of the owner (2026-12-27)

1. **Open neutral.** Loads without a way back give no result, and the message names them: accepted. Still open (backlog C126): a study for it with the loads as impedances at their rated voltage,
   the usual model for a broken neutral. It shows which loads get too much voltage. It is not in the load flow now, as it changes what a load is.
2. **The values above** are approved for the baseline.
3. **C124** (asynchronous motor) is corrected before stage 5.

### Found on the way, not corrected here

Backlog C123 to C127. C112 stays as it is.

## As built: correction of the asynchronous motor (C124, 2026-12-27)

**What was wrong.** `runpp_3ph` of pandapower 3.5.6 collects the power of the loads and static generators of the types *wye* and *delta* only
(`pf/runpp_3ph.py`, `_get_elements`), and leaves out any other type without a message. The element *Asynchronous Motor*
(`element_async_motor`) is a static generator of the type *motor*, which the short circuit needs. Its power still stood in the result table of the
element, but no line had its current. The zone solver has the same filter, so zones solved in turns lacked it too.

**No project was affected.** This element is not registered (ADR 0051, decision 3): it is not in the palette, and a file that contains it
cannot be opened. The two motors of the load group are loads and were right.

**Decision.**

- The motor is connected in delta in an unbalanced run, as the other three phase motors. In the short circuit it stays as it is.
- After each unbalanced run of pandapower, `powerengine/powerbalance.py` compares the power from the grids with the power of the elements, as entered, and the
  losses. If they differ, the load flow stops with an error and shows no results. An element that is left out is named.
- Allowed difference: 1e-7 MVA for each node (pandapower stops at 3e-8 MVA for each) and 1e-6 of all the power that is added up, for rounding.
  In the existing projects the largest difference is 4.5e-8 MVA.
- `tests/engine/test_power_balance.py` checks each type of element by hand, solved by pandapower alone and in turns, and against the balanced run. It fails if
  a type of element is added without such a check.

**Other elements and tables:**

| Element | Unbalanced run |
| --- | --- |
| Loads, both motors of the load group, static generators, shunts, capacitors | Right |
| Ward equivalent | pandapower has only the impedance part of it. The run stopped with an internal error, as there is no result table for it. Now the message names the element. An element that is out of service still gives the internal error (C36) |
| Generator, XWard, impedance, inductance, 3-winding transformer | As before (C36, C99) |
| Element at the node of the grid | Its power was missing in the result of the grid only (C123, next section) |

**Diversity and time series.** A time series scales the motor with its load profile, balanced and unbalanced alike. The diversity factor of a
busbar does not hold for this motor, as it is not one of the loads that the factor counts. This is the same in both runs and was not changed.

| Compared with | Difference |
| --- | --- |
| Balanced run, 15 kW, cos phi 0.8, behind a line | Power below 1e-5 kVA, voltage below 1e-8 pu. Before: no current |
| By hand, also in turns, with 24 hours | Current below 1e-5 of itself |
| OpenDSS, beside a load of 8 kVA on phase A | Voltage below 1 mV, current below 2 mA |

**Results of existing projects.** All 24 projects of the comparison, balanced and unbalanced, load flow, with diversity and time series: no value and no verdict moves.

## As built: power of the grid (C123, 2026-12-27)

**What was wrong.** In an unbalanced run pandapower works out the power of a grid from the voltages and the admittances of the lines,
transformers and shunts at its node. Two errors follow, in the result of the grid only. Currents and voltages are right.

- Loads and static generators at the node of the grid, also behind closed switches, are missing.
- With several grids at one node, each one gets the power of all of them. Two grids then show twice the power that is used. This was found with C123.

The cause is not that of C124: no element is left out of the calculation. But the check of C124 needs the right power of the grids, so
both use the same function (`source_powers`).

**Decision.** The powers of the elements at the node of the grid are added, for each phase at its voltage there. Several grids at one node share the
power equally, as in the balanced run. This holds in zones solved in turns too, where the first grid got all of it.

**Results of existing projects**, unbalanced: the powers of the grids below. Balanced: nothing. No verdict moves.

| Project, grid | Value | Before | After |
| --- | --- | --- | --- |
| `cov_static_generation`, G1 | P (MW) | 0.0236 | 0.0046, as balanced |
| | PF | 0.8 | 0.28, as balanced |
| | P in A, B, C (MW) | 0.0106, 0.0065, 0.0065 | 0.0056, -0.0025, 0.0015 |
| | Time series: highest P (MW), lowest PF | 0.0236, 0.8 | 0.0046, 0.04 |
| `edge__many_sheets`, G1 | P (MW), also highest in the time series | 0.008 | 0.0096 |
| | P in A, B, C (MW) | 0.0027 each | 0.0032 each |
| `edge__missing_loadprofile`, G1 | P (MW), also highest in the time series | 0.004 | 0.0056 |
| | P in A (MW) | 0.0013 | 0.0029 |

The runs with diversity move by the same values. The results hold these powers to 0.1 kW.

By hand (`tests/engine/test_power_balance.py`): each type of element at the node of the grid beside a line with a load, by phase, solved by pandapower
alone and in turns: below 2 VA. Two grids at one node: half of the balanced result each.

## As built: grids with Z0 other than Z1 (C141, 2026-12-28)

**What was wrong.** An unbalanced load flow stopped with "not consistent" for a grid whose X0/X1 is not 1, or whose R0/X0 is not R1/X1. The
network was solved correctly. pandapower's power of the grid (`res_ext_grid_3ph`) was wrong, and the check of C124 and the power shown for the grid (C123) started from it.

The cause is in `runpp_3ph`. It adds the impedance of the grid to the node, solves, and takes it out again to get the power. In the zero sequence it
takes out the impedance of the negative sequence. What remains is a zero sequence current of V0·(1/Z0 - 1/Z2), which is 0 only if both are equal. Example (`voltage_test`, 10 MVA, X0/X1 = 3): 20.9, 6.5 and -1.3 kW in place of 14.8, 5.7 and 5.7 kW.

**Decision.** The power of a grid is what leaves its node: into the lines, transformers, loads, static generators and shunts there. pandapower's own value is no longer read.

An element that is left out at that node would now be missing on neither side, so the comparison of the powers cannot find it. A second check does: **the negative and zero sequence
voltages at the grid have to be the voltage drop of these currents in Z2 and Z0 of the grid.** They come from pandapower's solution, and the currents
come from the elements.

| Left out by pandapower | Found by |
| --- | --- |
| Element without a connection in star or delta, anywhere | Its name, as before. The comparison of the powers finds it too |
| Any other, away from the grid | Comparison of the powers |
| Any other with unbalanced currents, at the grid | Voltages of the grid |
| Three equal phases with a valid connection, at the grid | Not found, and nothing is wrong then: the voltage there is given, so no other result depends on it, and the power of the grid has it from the element |

The second check allows what one pass of pandapower can change, I·(V0 + V2)/V1 with a factor of 2. pandapower does not look at the node of the grid
when it decides to end (C140), so with a load only there it ends one pass early. This makes the check coarse for a large unbalanced load at a weak grid.

A shunt or capacitor at the node of the grid beside a load from phase to neutral still stops the run, now as before: pandapower's voltages are wrong there (C142; corrected since with C143).

**Results of existing projects.** All use X0/X1 = 1 and the same R/X. No value moves by more than rounding (5e-15 MVA, in the power of the grids), and no verdict moves.

## As built: diversity of loads between the phases (C112, 2026-12-28)

**What was wrong.** In a load flow with diversity each busbar gives back a part of the power of the loads below it, as a static generator. For an
*asymmetric load* in delta this generator was connected from phase to neutral. The power of A-B was given back in phase A, that of B-C in B and that of
C-A in C. So the phase currents and voltages above the busbar were not right, and the neutral carried a current that no load causes. With a small
diversity factor the run could stop with the message that the power is not consistent.

**Decision.** The generator has the connection that the load has in the network (`LoadFlowStudy.between_phases`), for every kind of load. The zone solver takes the loads and
generators from the same network, so one correction holds for both.

**Other loads between two phases:** single phase loads and motors between two phases, circuits of two phases, single-phase transformers with a primary
between two phases, and three phase loads that no neutral reaches were right. A time series has no diversity factors, and its loads in delta are right.
Found and not corrected here: backlog C138 to C140. C138 and C139 are corrected since, see below.

**Values.** Feeder of 0.1 + j0.02 Ω for a phase and 0.15 + j0.03 Ω for the neutral, 415 V, load of 6 + j2 kVA between A and B and 3 kVA between B and C at the busbar.
"After" is the same as by hand in all digits.

| DF of the busbar | Value | Before | After |
| --- | --- | --- | --- |
| 0.8 | Current A / B / C | 11.10 / 15.99 / 7.26 A | 12.27 / 14.58 / 5.81 A |
| | IN | 5.40 A | 0 |
| | Voltage A / B / C | 0.99906 / 0.99383 / 0.99395 pu | 0.99519 / 0.99399 / 0.99766 pu |
| 0.5 | Current A / B / C | 7.74 / 12.84 / 7.25 A | 7.65 / 9.09 / 3.62 A |
| | IN | 13.47 A | 0 |
| | Voltage A / B / C | 1.00661 / 0.99591 / 0.98929 pu | 0.99700 / 0.99625 / 0.99854 pu |

The current of a phase could be too low before (A at a factor of 0.8), so an overload could stay hidden.

**Results of existing projects.** All 25 projects of the comparison, balanced and unbalanced, load flow, with diversity and time series: no value and no verdict moves. None of
them has an asymmetric load in delta.

**Checks** (`tests/engine/test_power_balance.py`, `test_two_wire_circuits.py`): each kind of load with factors of 0.4 and 0 by hand, solved by pandapower alone and in turns; two busbars in
series with loads in delta, in star and between C and A against OpenDSS (voltages within 1 mV, currents within 2 mA); a single-phase transformer on A, C, B-C and C-A by hand; loads
between the phases for the 24 hours of a time series by hand.

## As built: diversity counts what a load draws (C138, 2026-12-29)

What a busbar takes off now comes from the power that the load draws in the run: with its own demand factor *DF*, and nothing for a load that is out of service.
Before, it came from the rated power, so the feeder current was too low. This holds for the balanced and the unbalanced run (`loadflow.element_power`). Loads behind a
single-phase transformer already counted both, as `TwoWireCircuits.loads` gives their power, so nothing is counted twice.

| 20 kVA below a busbar | Power in the feeder before | Now |
| --- | --- | --- |
| DF of the load 0.5, of the busbar 0.8 | 6 kVA | 8 kVA |
| DF of the load 0.5, of the busbar 0.5 | 0 | 5 kVA |
| DF of the busbar 0 | -10 kVA with DF 0.5 at the load | 0 |

In the test projects only `edge__unusual_values` moves, in the power flow with diversity. Its load X1 has DF 0, and the busbar gave back power that nobody draws: its
415 V side fed 8 kW into the transformer. No verdict moves. The [validation log](../migration/validation.md) has the values.

## As built: diversity above transformers (C139, 2026-12-29)

A busbar on the primary side of a transformer now takes off the power of the loads behind it in the phases in which it flows there. Before, it took it off in the phases of the
loads. The code is in `studies/diversity.py` (class `Diversity`), moved out of `LoadFlowStudy`.

**Model.** The part taken off is the same load, connected to the busbar through transformers without impedance. This is the assumption that already holds for a busbar on
the side of the load, where the load is taken off as if it were connected to the busbar itself, without the lines between them. The model is exact for this assumption:

1. The voltage of the busbar is turned to the side of the load: positive sequence by the phase shift, negative sequence by the opposite angle. Zero sequence passes only
   through YNyn. The shifts of transformers in a row add up, in both directions (step-down and step-up).
2. The load, in star or delta, gives its currents at this voltage.
3. The currents are turned back to the busbar. If no zero sequence passes, they are put between the phases, so they need no neutral.

The powers follow the voltage of the busbar, so the run is repeated until they change by less than 0.001 VA (at most 50 times, then the run has no solution). Networks without a transformer
between a busbar and its loads have one run as before. The balanced run is not changed.

**Limit.** If transformers with a different vector group or phase shift feed the same loads in parallel, there is no single answer. The run stops and names the busbar.

Example: 50 kW on phase A behind a Dyn transformer (330°), feeder at 11 kV with the busbar at its end. Currents of the feeder in A, for the phases A, B and C:

| Load | DF of the busbar | Before | Now |
| --- | --- | --- | --- |
| Phase A, 50 kW | 1 | 4.561, 4.561, 0 | the same |
| Phase A, 50 kW | 0.5 | 2.233, 4.560, 0 | 2.287, 2.287, 0 |
| Phase A, 50 kW | 0 | 4.483, 4.559, 0 | 0.055, 0.055, 0 (losses of the transformer) |
| A-B, 50 kW | 0.5 | 3.450, 5.261, 2.630 | 1.318, 2.636, 1.318 |
| Three equal phases, 150 kW | 0.5 | 3.962, 3.962, 3.962 | the same |

No value of the 25 projects moves by more than rounding.

## As built: shunts between the phases (C143, 2026-12-29)

Shunts and capacitors are connected between the phases, without a neutral, in every unbalanced run (decision of the owner). pandapower has shunts only from phase to neutral and no
setting for it. But it has loads between the phases, so each shunt is one in an unbalanced run (`loadflow.ShuntLoads`). Only public functions of pandapower are used.

- **Power.** A load of pandapower has a constant power. That of a shunt follows the square of the voltage: S_ab = S_n/3 · (U_ab/U_n)², and the same for B-C and C-A. So the run is
  repeated with the powers that fit to the last voltages, until no phase changes by more than 0.001 VA (`studies/followingpowers.py`, `FollowingPowers`). The diversity of busbars above transformers uses
  the same repeat, so there is one for both. A network with neither has one run as before.
- **Start.** The first run is without the shunts. With their rated power a capacitor could cancel the loads of its node exactly, for example 5 kvar beside a load of 5 kvar on
  one phase, and pandapower then ends its passes too early (C140). Later runs, and the next hour of a time series, start with the last powers.
- **Counted once.** The shunts are out of the shunt table during the run. The zone solver, the border between both solvers, the check of the power and the power of the grid see only the
  loads. So no part of the program treats shunts apart in an unbalanced run.
- **No solution.** A shunt that is too large for its supply gives a message in plain words.
- The balanced run keeps the shunt of pandapower. A shunt has no result of its own in an unbalanced run, as before.
- **C142 is gone.** pandapower writes the shunts of a node in the place of the grid there, also one that is out of service (as 0). Now there are none.
- **Time.** A single run needs 3 to 5 runs of pandapower with usual shunts, up to 9 for 200 kvar at the end of a weak line. 24 hours of a small network with one capacitor and a load that changes every hour take 4.9 s in
  place of 1.7 s (96 runs in place of 24). Without shunts the time is the same.
- **Above 1 kV** the same holds. Capacitor banks are usually in delta or in star without earth there, which is the same for the network. A bank or
  reactor with an earthed star point, as in networks of about 100 kV and more, would have a zero sequence current. The program has no input for it.

Rejected: replacing the function of pandapower that adds the shunts to the zero sequence network. Changes to the code of a library are not accepted unless critical (owner). It was also less exact: at the node
of a grid pandapower leaves the shunt out of the negative sequence (3·10⁻⁴ pu at 2 MVA).

## Stage 5: design checked against the code (2026-12-28)

D6 was written before stages 1 to 4. This section says how it fits the code as it is now. The points marked **For review** are choices
with alternatives, of which the recommended one is built. The owner accepted them on 2026-12-28. *Open questions* at the end lists what needs the owner or the text of a standard.

### S1. Element (**for review**: one field for the primary)

- `element_transformer_1ph`, *1ph Transformer*, in the group *Transformers*. D6 names a field *Primary connection*. **Built instead:** the field
  *Phase* that single phase loads have (*As circuit*, A, B, C, A-B, B-C, C-A). It gives the connection and the phases at once, with the
  rules V-05 and V-06 and the same words as a load. *Alternative:* two fields, which can contradict each other.
- Rated power in kVA, both rated voltages, Usc, load loss and iron loss in W, no-load current. The values of a new element are those of a
  published data sheet, as for the other transformers (the source of the library rows, ADR 0088).
- The secondary has the earthing inputs of a source: earthing system, one pole earthed or not, its earth network, that of the enclosure, and for
  IT the insulation monitor and the leakage capacitance. There is no *Neutral distributed*: a two-wire circuit always has both poles.

### S2. A two-wire circuit in *Circuit phases* (**for review**: the main choice)

| Option | For | Against |
| --- | --- | --- |
| **a. A value of its own, *Two wires*** (recommended, built) | Says what it is. Nothing can be mistaken for phase A of the network. Loads *As circuit* fit, all others are found by V-05 and V-06 | Each place that reads the phases has to know it |
| b. The circuit is called *A* | No new value | Reads as phase A of the main network. A load for A would fit, one for B not, without a reason |
| c. A fictitious three phase network of 0.398 kV | Existing code runs unchanged | Wrong nominal voltage in every result and report, and three phase faults that do not exist |

*Two wires* cannot be selected. It follows from the transformer. Inside, the circuit is on the conductors L1 and N of the zone solver, with N the
pole that can be earthed. The impedance of its lines is that of the loop out and back, from Z1 and Z0n, as in a circuit of phase and neutral.
If the owner prefers b, only the name and the rules V-05 and V-06 change, as the calculation does not depend on it.

### S3. Nominal voltage

The nominal voltage of the nodes is the rated voltage between the poles (for example 0.23 kV). There is no factor √3 between the voltage
of a pole pair and that of a fault to earth. One function gives the voltage to neutral or earth of a node, and all places use it.

### S4. pandapower and the zone solver

- Everything behind the transformer is left out of the networks of pandapower. The transformer is there as a single phase load, whose power the
  zone solver gives. Both are repeated until the voltage and the power agree. This holds for the balanced and the unbalanced run, and for
  each hour of a time series.
- A balanced run divides the load of the transformer over three phases, like that of every other single phase element, and the same message names it. The circuit
  behind it has its real current in both runs, with the voltage of that run on the primary.
- Three phase and line to line faults of the main network do not change, as the transformer feeds nothing back.

### S5. Faults

- The source is the rated secondary voltage behind the impedance of the transformer and the loop at the primary, referred by (U2/U1)²:
  the phase to neutral loop with its real neutral (D3), or 2·Z1 between two phases.
- *Between the poles* and *to earth* are worked out like the faults L-N and L-G of a circuit of phase and neutral. There is no three phase fault.
- IT, first fault: from the leakage capacitance entered at the transformer, that of the lines and the insulation monitor. Without any
  capacitance it is *Not checked*.
- IT, second fault: as in [ADR 0039](0039-it-second-fault.md) with a distributed neutral, I = c·U/(2·Zs).
- The devices on the primary side see the fault current times U2/U1. It flows in one phase and the neutral, or in two phases, and never to earth: a residual
  current device or an earth fault release above the transformer does not detect a fault behind it.

### S6. Limits (**for review**)

Not calculated, and said so: two transformers or any other source on one two-wire circuit, and a single-phase transformer behind another one. The parallel
operation of isolating transformers and their cascade are rare, and each would need its own model.

### Open questions

The text of IEC 60364-7-710, IEC 61558-2-15, IEC 61557-8 and IEC 60364-4-41 is not at hand. Nothing below is taken as confirmed. Rules that
need it are only proposed here.

| # | Question | Needed | What is built until then |
| --- | --- | --- | --- |
| Q1 | Impedance correction factor K_T of IEC 60909-0 for a single-phase unit | Does 6.3.3 of IEC 60909-0:2016 cover it? | Not applied. This is said in the tooltip of *Usc*. The effect is below 5 % at uk 3 % |
| Q2 | Leakage and first fault current allowed in a medical IT system | Clause and limit of IEC 60364-7-710, 710.411.6 | Id and touch voltage are calculated, rule E-11 checks UL of the project. No medical limit is checked |
| Q3 | Touch voltage limit in group 1 and group 2 locations | 710.411.3 and 710.41 (the value of UL) | The project setting UL. A lower value can be entered there |
| Q4 | Rated power, no-load current, inrush and uk allowed for the transformer | 710.512 and IEC 61558-2-15 | Shown as input only. No rule |
| Q5 | Insulation monitoring: internal resistance, measuring voltage, alarm value | 710.411.6.3 and IEC 61557-8 | The input *IMD provided* and its impedance, rule E-12 as today. No alarm value |
| Q6 | Overload and temperature monitoring of the transformer, and no overload trip in its circuits | 710.411.6 and 710.53 | No rule |
| Q7 | Table 41.1 for a two-wire circuit: which voltage is U0, with one pole earthed and in IT | IEC 60364-4-41 411.3.2.2 and 411.6.4 | U0 = voltage between the poles, as each pole can have it to earth. This gives the shorter time |
| Q8 | Second fault with two poles | Formula of 411.6.4 for a circuit with no line to line voltage | I = c·U/(2·Zs), with U between the poles |
| Q9 | Is the rated secondary voltage given at no load or at rated load? | IEC 61558-1 and the maker | At no load, as for power transformers (IEC 60076-1) |
| Q10 | Damage curve and inrush curve | A source for units up to 10 kVA. IEEE C57.109 starts higher | No curve. T-02 and T-03 are *Not checked* with the reason |

Proposed rules, left out until Q2 to Q6 are answered: rated power of the unit within the range of the standard, insulation monitoring that meets
IEC 61557-8, first fault current within the medical limit, and no overload trip on the output.

## As built: stage 5 (2026-12-28)

Built as in S1 to S6. No result and no verdict of an existing project moves.

| Part | Where |
| --- | --- |
| Element, data, translation | `elementmodel/transformer.py` `SinglePhaseTransformer`, `core/equipment.py` `SinglePhaseTransformerData`, `powerengine/translation.py` (a single phase load) |
| Which circuits there are, and why one is not calculated | `model/twowire.py` `TwoWireCircuits`, reached as `NetworkModel.two_wire` |
| Load flow, also with diversity and for each hour | `model/studies/twowireflow.py` `TwoWireLoadFlow` |
| Faults | `model/studies/twowirefaults.py` `TwoWireFaults` gives the loops. The earth fault study adds the lines, as for all other nodes |
| What the devices above see | `protectionduty.FaultCurrent.ratio` and `through_single_phase` |
| Library | `transformer_1ph.csv`: the 12 medical units that were banks of three in `transformer.csv`. Projects that hold a bank keep it as an ordinary transformer |

Details that were settled while building:

- **Voltage of the fault.** c·U with U the rated secondary voltage, also where the nominal voltage above gives a little more (415/√3 V on a
  primary of 230 V). This is the equivalent voltage source of IEC 60909-0 at the nominal voltage of the circuit. c is that of the LV network.
- **Coordination view.** Curves are compared by the *rated* ratio of the transformer. It is not the ratio of the nominal voltages for a primary from
  phase to neutral, where these differ by about √3. The axis keeps the real voltage.
  *Corrected in review (2026-12-28):* the strips, ranges, limits and markers of the checks were still placed by the nominal voltages, up to
  1.8 times away from the curves. Python now gives `vn_curves_kv` with these currents and `base_curves_kv` with the view, and the app and the report
  place them only with these two. The real `vn_kv` is for texts. The `share` of a strip is the part of the current beside this ratio, so that the ratio of a
  single-phase transformer does not count twice. No verdict was affected.
- **Voltage drop** counts from the terminals of the transformer, as behind any other transformer.
- **First fault in IT.** One pole is earthed by the fault, so only the capacitance of the other pole drives the current:
  Id = U·Y/|1 + RA·(Y + Y′)|, with Y the admittance to earth of the sound pole and Y′ that of the faulty one.
- **Rules.** L-01 to L-07, L-09, T-01, P-01 to P-05, V-01, V-05, V-08 and the earthing rules hold as they are. *Not checked* with the reason: T-02 and T-03
  (no curve), L-08 (no peak current is worked out behind the transformer), and all rules that need a value of a circuit that is not calculated.
- **Motors** behind the transformer give no part of the fault current, as in all faults to neutral and earth.
- **Rules T-02 and T-03** have a variant for the single-phase transformer, with the same number.

### Results of the test project

`tests/projects/cov_two_wire.gepro` (`tools/baseline/build_two_wire_project.py`): TM, 230/230 V on phase A, IT, and TC, 400/230 V between B and C, one pole
earthed. Both have 10 kVA, Usc 3 %, 210 W. The owner accepted it as a regression project (2026-12-28).

| Value | TM | TC |
| --- | --- | --- |
| Loading | 58.7 % | 51.1 % |
| Between the poles at the terminals, max / min | 0.993 / 0.756 kA | 1.324 / 1.128 kA |
| First fault, touch voltage (0.01 µF, RA 1 Ω) | 0.72 mA, 0.7 mV | |
| Second fault at the board B2, min | 0.378 kA | |

E-17 fails for the circuits of TM, and rightly: the smallest second fault at the end of W4 is 149 A, and a 16 A breaker with curve C needs 160 A
to trip at once.

### Verification of stage 5

- By hand: load flow with all kinds of primaries, balanced and unbalanced, faults between the poles and to earth, first and second fault.
- OpenDSS: load flow and faults between the poles for primaries on A, C, B-C and C-A. Voltages agree to 2 mV, load currents to 0.001 %, fault currents to 0.02 %.
- Not compared with OpenDSS: first and second fault in IT (by hand only).

## Verification

- **Unchanged results.** The baseline must pass with its present tolerances in stages 1, 2 and 5.
- **Cross-check in every unbalanced run of the tests.** In a zone where pandapower's model holds, D4
  step 3 must give pandapower's result. Prototype: up to 0.13 % in voltage with a model of the whole
  network. The cause is to be found before stage 4.
- **Hand calculations.** L-N and L-PE loops, second bond, neutral voltage, first and second fault of a
  10 kVA isolating transformer with both primary connections.
- **OpenDSS in the test environment only** (`dss-python`). The package is compiled and only on PyPI
  (exception accepted, see the answers below). Settings that gave wrong values in the
  prototype: base frequency 50 Hz, `x=0` on every resistor, `ppm_antifloat=0` on isolated networks.
- **To be tested first in stage 4:** a transformer between two solved zones, time and convergence of a
  24 hour series, and loads near the voltage limit.
- **New test projects.** A board with N and PE joined, two different transformers on one busbar, a
  reduced neutral, single-phase circuits on different phases, a medical IT system.

## Answers of the owner (2026-12-26)

1. **Existing projects with single-phase loads on circuits without *Circuit phases*:** they keep the
   balanced run, with a warning that names these loads.
2. **Two phase circuits (A-B)** are part of stage 1.
3. **OpenDSS in the test environment** is accepted, as an exception to the rule on PyPI packages. It is
   never shipped. The rule in `AGENTS.md` is changed when the package is added (stage 2).
4. **Backward compatibility** is handled in the loader only.
5. **Names of the phases:** *A*, *B*, *C* stay for phase to neutral. *As circuit* is added for loads (D5).
