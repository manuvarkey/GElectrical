# 0066. Places of an earth fault, grid earthing without special handling, and the transformer LV return earth

- Status: Accepted (owner decisions of 2026-12-23). Built 2026-12-23 on
  `claude/adr-0066-fault-places`; baseline update approved by the owner and
  applied 2026-12-23. See [As built](#as-built)
- Date: 2026-12-23
- Related: [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md),
  [ADR 0047](0047-earth-networks.md),
  [ADR 0048](0048-open-switching-devices-keep-the-pe.md),
  [ADR 0060](0060-grid-node-earthing.md),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) (D5),
  [backlog](../backlog.md) C20, C31, C63, C75,
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

This ADR carries out D5 of ADR 0065 (one return path model for every earth
fault) together with owner decisions on grid earthing, the transformer's
protective conductor earth and rule E-19.

## Terms

- **Layer.** The return path model holds each node twice: once in the *phase
  layer* (the phase conductors) and once in the *return layer* (PE, PEN,
  armour, screens, and the exposed parts at the node).
- **Zone.** The part of the network joined by lines and closed switching
  devices. A zone ends at transformers, because an earth fault current
  returns to the winding that feeds it.
- **Group.** Zones whose return layers are joined, through an earth network
  they share or an open switching device. A fault in one zone raises the
  return layer of the others (ADR 0045, 0048).
- **Earth network.** One body of electrodes with one resistance to remote
  earth (ADR 0047). Every element that names a network is connected to that
  one body.
- **Place of a fault.** Where the phase meets the return side: the phase side
  (where the current leaves the phase conductors) and the return side (the
  point of the return layer it enters). The same zone solve serves every
  place.

## Context

Before this ADR the return path model had three special cases next to the
normal solve of a fault at a node:

1. **Fault at a supply grid's bus (ADR 0060).** `_grid_node_corrections`
   replaces the solve with 3·RE, where RE is the grid's neutral earth in
   parallel with the busbar electrodes at the node. Protective conductors
   leaving the bus take no share (backlog C63). A busbar electrode on the
   same network as the grid neutral is counted twice, because the grid
   neutral sits on a private copy of its network (`RB:<ekey>`, C20).
2. **The grid's exposed parts join the grid neutral earth only in TN**
   (`_grid_connections`). With a TT grid, the return layer at the grid bus is
   not joined to RB; the plain solve then gives Ik1 = 0 or a series path
   RA + RB, which is why the special case 1 is needed.
3. **Fault onto a return conductor connected at the source end only
   (ADR 0046).** A closed form `return_conductor_faults` takes the corrected
   loop at the source end A and adds the line's metallic loop. At a grid bus
   the corrected loop at A contains the grid term 3·RB, which is not on the
   path of this fault.

There are also two smaller cases: the estimate 3·RA where a zone cannot be
solved, and the shortcut for a zone without electrodes.

## Decision

### 1. Grid earthing: no special handling (owner, 2026-12-23)

- At the grid node the return layer (exposed parts, protective conductors)
  always joins the grid's neutral earth, whatever earthing system is
  declared. The TN-only condition in `_grid_connections` is removed.
- Whether an installation downstream is TN or TT is set only by each line's
  *Return conductor* option and the electrodes downstream. The declared
  system on the grid still sets the disconnection times. Rule E-23 warns
  where the declared and the worked-out systems differ.
- The grid neutral is connected to the earth network the user names, not to
  a private copy (the `copy_of` mark of C20 is removed). Within the grid's
  zone the network is one body of earth with every other element on it.
- The grid's connections still count in the grid's own zone only (the
  `local` mark of C20; owner, 2026-12-23). Many drawings put a transformer
  right at the grid bus, without the supply line. Joining the grid's earth to
  the other zones would tie the transformer's substation earth RE to the
  grid's earth, often ideal, for LV faults too: RA would become 0 and the LV
  touch voltage checks would pass on an earth that exists only because the
  supply line is not drawn (measured: IT touch voltage 102 V to 0 V in
  `cov_earth_faults`, 2.26 V to 0 V in `cov_earthing`, Ik1 of TT boards in
  `cov_earth_cases`, five projects in all). Rule E-24 warns where a grid
  reaches a transformer's HV terminal without a supply line.
- An isolated grid neutral has no connection: a fault has no earth return
  through the grid (the first fault of an IT system). This follows from the
  connections; no rule is needed.

### 2. Places of a fault

| Place | Phase side | Return side | Used for |
| --- | --- | --- | --- |
| At a node | Phase layer at the node | Return layer at the node | Every node, as before |
| At a grid bus (*grid fault place*) | Inside the utility substation: the grid source itself | Return layer at the grid bus | The grid bus results |
| At the open end of a return conductor (*open-end place*) | Phase layer at the far node | The far end of the conductor, a point of its own | Lines with the return conductor connected at the source end only |

#### 2a. Grid fault place (replaces ADR 0060 decisions 1 and 2, closes C63)

The grid stands for the utility substation. The grid's short-circuit data
(Z1, Z0) already describes the whole utility network, including its own
neutral path. A fault to the substation frame drives the current into the
return layer at the bus, through the earth, and back to that network. So
only the return layer is solved, with the phase conductors carrying no
current:

- Z_RE is the impedance from the return layer at the bus to remote earth:
  the nodal equations of the return layer alone (return conductors with
  their self impedance Z_ss, earth networks as shunts 1/R, earth links,
  the return layers of the attached zones). The grid neutral's network is
  one of these shunts.
- The correction of the zero-sequence impedance is dZ0 = 3·Z_RE, for the
  maximum and the minimum case (cold and hot conductors):

      Ik1 = √3·c·Un / |2·Z1 + Z0 + 3·Z_RE|        (Z1, Z0 from pandapower at the bus)
      UE  = Ik1·|V_bus|,  IE = Ik1·|V_bus|/RE_bus,  r = IE/Ik1

  where V_bus is the return layer voltage at the bus for a unit current,
  and RE_bus the earth resistance at the bus (the grid neutral earth in
  parallel with the busbar electrodes there). Without return conductors
  leaving the bus, Z_RE = RE_bus and the result is that of ADR 0060.
- With a protective conductor or screen connected at both ends, the
  electrodes downstream share the current: UE at the bus goes down and Ik1
  goes up (C63).
- Bus electrode on the grid neutral's network: counted once. On another
  network: in parallel. No bus electrode: RB only.
- Ideal grid neutral earth (0 Ohm): Z_RE = 0, UE = 0, IE = Ik1 (as ADR 0060
  decision 5).

The grid fault place is used for the results at the grid bus (and a busbar
drawn there), rule E-14 at the bus, the voltages passed on to LV return
conductors by an HV fault at the bus (E-15, E-22), the earthing overlay, the
coordination chart marker *If min*, and Ik max of a device with a terminal
at the bus. It is not used for the disconnection checks: the zone of a
device holds only the nodes on its load side.

**Why the phase conductors carry no current.** With two grids of 0.5 Ohm
joined by an overhead line without an earth wire, a plain two-layer solve
lets the second grid feed the fault through the phase conductor of the
line and gives 0.365 Ohm; the substation earth is 0.5 Ohm. The grid's own
data already contains the network behind the bus, so the phase side of
this place is the grid source itself.

**Known limit, kept.** Ik1 jumps between the grid bus (fault into the
substation earth) and the node just past its breaker (fault back on the PE
to the neutral, through metal; `sample` 9.56 against 15.75 kA). The two are
faults with different return paths, not a modelling error.

**Grid bus also fed by a transformer or generator (owner, 2026-12-23:
option A).** Such a node stays a normal node, as before: the grid's share
returns through metal to its neutral, so Ik1 is the metallic value and UE is
about 0. In distribution networks the customer's own sources connect behind
the utility incomer, at another node, so this happens mainly with drawing
shortcuts. The correct model (the grid's share through Z0 and Z_RE, each
other source through its own neutral) needs a loop for each source, which is
backlog C31. Recorded as backlog C76. The only test project with such a node,
`cov_generation`, has both earths at 0 Ohm, where both treatments agree.

#### 2b. Open-end place (replaces the closed form of ADR 0046 §1)

For a line whose return conductor is connected at the source end A only, a
phase can touch the conductor at the far end. The current goes out on the
phase to the far node B and back on the conductor to A.

- A separate zone model is built for each such line: the zone of the line,
  with one extra node X, the open end of the conductor. The line becomes a
  coupled section between (phase A, return A) and (phase B, return X), as if
  its conductor were connected; X has no other connection. The solve of the
  other nodes does not change, because it uses its own model.
- A unit current is injected from the return node X into the phase node B.
  The loop is Z_place = V(phase B) - V(return X). As at a node, the
  correction is the actual loop minus pandapower's loop at B
  (dZ_place = Z_place - Z_ref(B)), so the source impedances come from
  pandapower:

      I = c·U0 / |(2·Z1 + Z0)/3 at B + dZ_place|

- For a single radial feed the current in the conductor equals the phase
  current (X touches nothing else), so Z_place is the corrected loop at A
  plus the line's metallic loop: the closed form of ADR 0046. This is the
  main test.
- **Cable starting at a grid bus (owner, 2026-12-23).** The conductor joins
  the substation earth bar, where the grid neutral is. The current returns
  through metal; RB is not in the loop. The closed form took the grid term
  3·RB from the corrected loop at A, so these values go up. Overhead lines
  have no *source end only* option, so this applies only to cables.
- **Line fed from both ends (owner, 2026-12-23).** No value, as before: such
  a line has no single source end.
- The interface stays: `line_fault_ka {ekey: (max, min)}`, read by the fault
  zones, the disconnection check, the rules and the earthing results.

### 3. Zone that cannot be solved

Where the solve of a zone fails, the 3·RA estimate (`BASIS_ESTIMATE`) is
removed. The nodes get no L-G fault value, and the *L-G return path* field
gives the reason. No NaN is stored, as `max(x, nan)` could let a check pass.
The disconnection check of a device whose zone holds such a node has no Ik
min, so it cannot pass on the L-L current alone. This case occurs in no test
project.

The 3·RA correction of nodes without a voltage and of zones without a source
(`_simple_correction` without a basis) is not changed: the fault current is
NaN there (no supply), so the correction does not show. Checked in the
implementation; any change goes to the owner first.

### 4. Zone without electrodes: shortcut kept

`_zone_corrections` step 4 gives a zone with no electrode and ideal sources
no correction, without a solve. The solve gives the same values in every
test project within about 5e-16 Ohm at 50 and 60 Hz, but not in general:
two unlike parallel return routes give dZ = -0.0016 + j0.0055 Ohm, and two
ideal sources joined by a cable -0.0019 + j0.0040 Ohm, because the solve then
sees the earth coupling that pandapower's one-layer loop leaves out. Removing
the shortcut would move results; it is kept, and the difference is backlog
C77.

### 5. Transformer LV return earth (owner, 2026-12-23)

The neutral fields stay as they are. A two-winding transformer gets one new
field, *LV return earth* (`return_network`): the earth network that the LV
protective conductors join at the transformer.

- *Automatic* (default): as before (`pe_network_of`): the neutral's network
  in TN with an earthed neutral, otherwise the substation earth RE. Old
  files load with *Automatic* and give the same results.
- A network of the project list: the protective conductors join that
  network. This models the other connection options of the return conductor
  (for example a separate LV earth at the transformer).
- The field has a new permanent code. The version 2 field `pe_network`
  (development builds, ignored since ADR 0047 2c) is not reused, so a stale
  value cannot come back.
- Three-winding transformers and generators keep the automatic rule; backlog
  C78.

### 6. Neutral earthed at the main board, isolated at the transformer

No new option. The workaround stays: earth the transformer neutral, and put
the main board busbar on the same earth network. Limitation: the impedance
of the neutral conductor between transformer and main board is left out, so
Ik1 there comes out slightly high.

### 7. Rule E-19 becomes a warning (owner, 2026-12-23)

Rule E-19 warns, instead of failing, where two electrode entries are at the
same node or at nodes joined without impedance (a bus coupler, a switch).
Entries on the same earth network are not flagged: they are one body of
earth. Electrodes joined through an impedance stay modelled by earth links.

### 8. Backlog only: PEN for bus trunking

Bus trunking has only Rpe and Xp-pe, though its library already carries r_n
and x_n. Add a choice of PE or Neutral (PEN) for the CPE. The *PEN* of the
generic line is a symbol only: the calculation and E-21 ignore it. IEC LT
cables and overhead lines already support PEN. Backlog C79. Built with
[ADR 0067](0067-network-graphs-results-overlay-and-drawing-modes.md) D1.

## What this replaces

| Earlier decision | Now |
| --- | --- |
| ADR 0060 decisions 1 to 3 (3·RE at a node fed only by grids, RE from the grid's own earth and the bus electrodes) | Grid fault place (2a): the return layer solve from the bus. Decision 5 (ideal earth takes all the current) stays. Decision 4: the *L-G return path* now reads *Grid substation earth*, since the outgoing conductors take a share too (wording only) |
| ADR 0060 alternative "share the grid bus fault with earths linked through screens or PE" (C63) | Done by 2a |
| ADR 0046 §1, fault onto the conductor itself, *source end only* (closed form) | Open-end place (2b). The *load end only* part is unchanged |
| ADR 0046 alternative "model the open end as its own node" (rejected) | Taken up: with `ZoneModel` the open end is one more point |
| ADR 0047 / C20: the grid neutral on a copy of its network, counted in its own zone only, exposed parts on it in TN only | Decision 1 |
| ADR 0065 special cases: grid bus, open end, 3·RA estimate, zone without electrodes | 2a, 2b, 3 (removed); 4 (kept, reason given) |

## Expected changes

- `cov_earth_cases` B1 (grid G1, RB 0.5 Ohm, W1 leaving with its conductor
  connected): UE down and Ik1 up, from the share of W1. Before: Ik1 max
  11.85 kA, min 4.85 kA, UE 5927 V.
- `cov_earth_cases` W2 (source end only) starts at node 3 behind Q1, not
  at the grid bus, so it should not move (open-end place = closed form).
- TT-declared grids and bus electrodes on the grid neutral's network: none
  in the test projects.
- No grid neutral network is shared with another element in the test
  projects, and no grid there is TT, so decision 1 moves nothing there
  (measured after the step: no value moves at 50 and 60 Hz and with eight
  random switch states).
- Rule E-19 verdicts: Failed becomes Warning where it fires.

## Alternatives considered

- **Keep "TN joined, TT not joined" at the grid bus.** The plain solve then
  gives Ik1 = 0 (no bus electrode) or the series path RA + RB for a TT grid,
  so the special correction would have to stay. A conductor connected at the
  substation end is bonded to the substation earth in practice. Rejected.
- **Series path RA, soil, RB for a TT grid with a bus electrode on another
  network** (0.4 Ohm becoming 2.5 Ohm in the example of the earlier
  discussion). Dropped with the TN/TT condition.
- **Let the grid's connections count in every zone** (no `local` mark).
  Consistent, but with the transformer drawn at the grid bus it gives RA = 0
  on the LV side; see decision 1. Rejected (owner, 2026-12-23).
- **Keep the grid neutral on a copy of its network.** Counts a bus electrode
  on the same network twice (0.5 Ohm becoming 0.25 Ohm). Rejected.
- **Grid fault place for every grid bus, also with a local source**
  (option B). Correct, but needs a loop per source (C31). Deferred (C76).
- **Grid fault place with all current through RE when a local source is
  present** (option C). Ik1 too low, so Ik max is underestimated. Rejected.

## As built

Commits on `claude/adr-0066-fault-places`, each with the test result
checked before it:

1. Tests on the old code first (`tests/services/test_fault_places.py`,
   `tests/engine/test_returnpath_model.py`), expected values from hand
   calculations: grid's Z1 and Z0 from its data, the screen's Z_ss from its
   section, series and parallel resistances.
2. Decision 1: the grid neutral and the exposed parts at the grid node are
   on the named network itself (`_grid_connections`), still counted in the
   grid's own zone only (`local`, owner). No value moved.
3. 2a, grid fault place: `ZoneModel.return_layer_fault` and
   `ReturnPathModel._grid_fault_places`. `_grid_node_corrections` removed.
4. 2b, open-end place: `ZoneModel.open_end_correction` with `phase_joins`,
   `ReturnPathModel.open_end_corrections`, and
   `return_path_section(connected=True)` on the line classes. The closed form
   in `return_conductor_faults` removed; `line_fault_ka` keeps its form.
5. Decision 3: `BASIS_ESTIMATE` removed. An unsolved zone or grid fault place
   gives an `unsolved` entry: no L-G fields, *L-G return path* "Not solved: no
   earth fault current". `FaultZones.lg_unknown` makes Ik min unknown for a
   zone with such a node, `Disconnection.time` says "Earth fault current not
   solved: not checked", and the disconnection rule cannot pass. Decision 4:
   comment in `_zone_corrections` step 4.
6. Decisions 5 and 7: `return_network` (*LV return earth*) on two-winding
   transformers, read by `pe_network_of`; E-19 in `WARNING_RULES`, counting
   networks per group of nodes joined by switching devices
   (`topology.switched_nodes`, moved from `hvfaultchecks`). The E-19 caption
   is now "One earth electrode per node, or per group of nodes joined by
   switching devices". Grid tooltips for *Neutral earth* and *Earthing system*
   say what they now do.

The 3·RA correction of nodes without a voltage or in zones without a source
was checked as decision 3 asks: in the 21 projects, at 50 and 60 Hz and with
eight random switch states, it occurs at 42 node entries, all with no fault
current from pandapower (no supply). It reaches no result and was left as it
is.

### Measured changes

All 21 projects (`sample_files/`, `tests/projects/`) were captured before and
after each step, at 50 and 60 Hz and with eight random switch states (closed
with probability 0.85, random changeover positions). Values at 50 Hz unless
noted; the 60 Hz values move the same way.

`cov_earth_cases`: the fault at the grid bus B1 now shares its return with
W1's screen (connected at both ends) to RE of T1 (C63).

| Node | Value | Before | After (50 Hz) | After (60 Hz) |
| --- | --- | --- | --- | --- |
| B1 | Ik1 max (kA) | 11.853 | 12.734 | 12.536 |
| B1 | Ik1 min (kA) | 4.851 | 4.778 | 4.762 |
| B1 | IE (kA) | 11.853 | 10.566 | 10.656 |
| B1 | UE (V) | 5927 | 5283 | 5328 |
| B1 | r (reduction factor) | 1.000 | 0.830 | 0.850 |
| B2 | UE received (V) | 699 | 1922 | 1784 |
| B6 | UE received (V) | 1102 | 1613 | 1473 |
| B4, B5, B9 | U2 (V) | 1553 | 2162 | 2023 |
| B8 | U2 (V) | 253.2 | 259.6 | 258.2 |
| B8 | Uf (V) | 1300 | 1902 | 1765 |

The governing fault for U1/U2 and UTp at B4, B5, B8 and B9 becomes the one
at B1 (before: B2). No rule verdict moves.

Elsewhere:

- *L-G return path* at every grid bus: "Grid neutral earth" becomes "Grid
  substation earth" (all projects with a grid).
- `cov_earth_faults`, `cov_earthing`: the limit basis of U1/U2 and UTp at
  boards near a grid bus now names the grid bus fault, which passes on 0 V
  (ideal RB), instead of "No HV earth fault found". The limit, U1, U2 and the
  verdicts are unchanged.
- `cov_multisheet`, `cov_radial_lv`, `kerala_inspectorate_sample`: a new
  result *UE received* of 0 V at the grid bus (faults elsewhere pass nothing
  on to an ideal earth).
- `cov_earth_cases` W2 (source end only, behind Q1): open-end place equals
  the closed form; the 21 projects move only in the last digit (rel 4e-16).
- E-19 at T1 and T2 of `cov_earth_topology`: Failed becomes Warning (all
  variants). No E-19 verdict appears or disappears.
- Random switch states give the same kinds of change and no others.

## Verification

- Tests written on the old code first, with expected values from hand
  calculations or closed forms: grid bus without conductors (= ADR 0060),
  grid bus with a conductor and a downstream electrode, bus electrode on the
  same and on another network, TT grid, isolated neutral, radial open-end
  fault (= ADR 0046 closed form), open end at a grid bus (no RB), unsolved
  zone (no value, no pass on L-L alone).
- Capture of the 21 projects before and after each step, and a snapshot of
  the fault results, corrections and line faults at 50 and 60 Hz and with
  random switch states.
- `pixi run -e test test` at the end; baseline tests that fail only from
  the intended changes are reported, not hidden, until the owner approves.
  Results of the run are in the [validation log](../migration/validation.md).
