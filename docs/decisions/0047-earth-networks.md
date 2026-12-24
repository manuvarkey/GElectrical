# 0047. Earth networks: explicit earthing connections, earthing system derived from them

- Status: Accepted (owner, 2026-12-14; draft asked for on 2026-12-11).
  Phase 1 implemented 2026-12-11 on `claude/adr-0047-fee632` (owner chose
  phase 1 first; see [Phase 1 implementation](#phase-1-implementation)).
  Phase 2 implemented 2026-12-14 (2a–2c, and 2d: earth return of bus
  trunking; see [Phase 2 implementation](#phase-2-implementation)).
  Phase 3 in progress (see [Phase 3 implementation](#phase-3-implementation)):
  3a worked-out system and rule E-23 done 2026-12-14; C20 settled by rule
  E-24 instead of a remote grid neutral (owner, 2026-12-14); 3b
  inside-substation from networks and 3c earth links done 2026-12-15; 2e
  (generic line return conductor, backlog C28) and C23 (parallel
  elements) done 2026-12-16. Phase 4 dropped (owner, 2026-12-16):
  earthing calculations move to a separate future module (backlog E08);
  this ADR is complete once the current module is stabilised. Test coverage before phase 3 (backlog Q06) done 2026-12-14. Owner decisions of 2026-12-14 in
  [Open questions](#open-questions-for-the-owner): the declared system
  sets the disconnection times (section 4), presets per earthing system
  (section 4a), C20 in this ADR, earthing calculations from the
  `earthing` library (section 10).
- Date: 2026-12-11
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md),
  [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0043](0043-earthing-inputs-and-earth-return-path.md),
  [ADR 0045](0045-shared-substation-earth-and-stress-voltages.md),
  [ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md),
  [project format](../architecture/project-format.md)

## Context

IEC 60364-1 defines TN, TT and IT by two facts: how the source neutral is
earthed, and how the exposed parts are earthed. The program does the
reverse. The earthing system is an input (on sources, with busbar
overrides). The earth connections are then worked out from scattered
fields and rules:

- `NetworkModel.earth_entries` turns the transformer, generator, grid and
  busbar fields into three kinds of entry (neutral joined to the return
  conductors, neutral only, electrode). The kind depends on the declared
  system and on *Linked* / *Separate*.
- `substation_earth_links` and `returnpath.AttachedEarth` (ADR 0045) add
  back the fact that one RE serves both sides of a transformer.
- ADR 0046 adds one-end return conductors as special field values. It also
  finds "inside the substation" from the topology (nodes joined to the
  transformer by switchgear only). And it finds a TT board's neutral voltage
  by walking to the nearest PEN line.
- A TT board's electrode is assumed independent of every other electrode.
  Two boards are in the same earth only if a return conductor joins them.

Each new case so far has needed a new special rule. Some real arrangements
can't be entered at all:

- two boards sharing one electrode without a conductor between them;
- an LV electrode bonded to a neighbouring substation grid;
- a substation grid spread over several meshes joined by buried
  conductors;
- a generator body earthed apart from its neutral in TN (backlog E07);
- a three-winding transformer's RE at its HV node (C07).

The overlay shows declared systems, not where things are actually earthed.

## Decision

### 1. Earth network: a project-level object

An **earth network** is one body of earth electrodes that is taken as one
voltage. It is stored in a project list (`document.json`, key
`earth_networks`), not drawn on the single-line diagram:

| Field | Meaning |
| --- | --- |
| `uid` | Permanent id (referenced by elements; never reused) |
| `name` | For example `SS1 grid`, `B4 rod` |
| `r_earth` | Resistance to remote earth (Ω). 0 means an ideal earth |
| `basis` | *Entered*, or later *Earthing design* (value from a design module) |
| `notes` | Free text |

Later phases add mutual resistances and links (sections 6 and 7).

### 2. Connection points on elements

Each element connects its earthing points to an earth network, to
**None**, or (for neutrals) to *Isolated* / *Impedance*:

| Element | Points |
| --- | --- |
| Transformer, each winding | **Neutral**: network, *Isolated*, or *Impedance* (existing RN, XN) to a network. **Body** (tank and HV exposed parts of the substation): network. **LV protective conductors** at the winding's node (the LV board in the substation and the PE leaving it): network. In TN they are on the neutral's network, because the PE starts at the neutral |
| Two-winding transformer, HV side | **HV earth**: network (today RE at the HV node) |
| Generator | **Neutral** and **Body**, as a transformer winding |
| Grid | **Neutral**: network, *Solid*, *Isolated*. The upstream neutral is earthed at the grid's own source (see C20) |
| Busbar | **Exposed parts**: network, or **None**. None means they reach earth only through the protective conductors (the common case for sub-boards) |
| Line | **Return conductor**, at each end: *Connected* to the node's protective conductor, or *Open*. This replaces the four values of ADR 0043 and 0046 with one choice per end |

Protective conductors (PE, PEN, armour, screens) stay **conductors with
impedance** in the return layer. An earth network is only where the return
layer meets the soil. The two are never merged: in an LV fault the PE
carries kA, and its voltage drop is the touch voltage.

### 3. Solver

The return path model (`returnpath.py`) gets earth networks as nodes.
Each one has a shunt 1/R to remote earth, and is joined without impedance
to the return-layer nodes connected to it. Neutral connections join a
source's phase-side star point to its network.

- Zones that share an earth network are solved together. This replaces
  `AttachedEarth` and `substation_earth_links` with one general rule.
- The solve stays one matrix per group of joined zones. The number of
  networks is small, so the cost is small.
- `earth_entries`, `source_earths`, `node_electrodes` and the *Linked* /
  *Separate* branches become one function that reads the connections.

### 4. Earthing system worked out, declared system kept

For every node, the system follows from the connections:

| Neutral of the source | Exposed parts at the node | System |
| --- | --- | --- |
| On a network | Reach the neutral through protective conductors | **TN**; TN-C where N and PE are one conductor (PEN) all the way, TN-C-S where a PEN line lies upstream and N and PE run apart below it |
| On a network | Reach the neutral only through the soil (different networks, no metallic path) | **TT** |
| *Isolated* or *Impedance* | Earthed (any network, or interconnected by protective conductors) | **IT** |
| Any | Reach no earth and no neutral | **No earth return** (ADR 0043 warning) |
| Mixed (for example the exposed parts reach the neutral both metallically and through a separate network) | | The metallic path decides (TN); the extra electrode is recorded |

The **declared system** (source field, busbar override) stays. It is the
designer's intent. A new rule warns where the declared and the worked-out
system differ. That catches errors like an armour connected at both ends
into a TT board, which today is silently treated as TT. The
**disconnection times and the rule choice use the declared system**
(owner, 2026-12-14); the worked-out system only raises the mismatch
warning. Arrangements that fit no row are reported as **Non-standard** in
the same warning; their checks still follow the declared system.

### 4a. Presets from the declared system

Selecting an earthing system (on a source, or as a busbar override) is
one command (one undo entry) that adds or changes the earth networks and
connections that system implies, for example:

| Selected | Networks and connections set |
| --- | --- |
| TN-S, TN-C-S | Source neutral and LV protective conductors on one network; downstream busbars *None*; return conductors *Connected* at both ends; PEN on the lines declared TN-C |
| TT | Source neutral on its own network; each TT busbar's exposed parts on a new local network (`RA <ref>`); the return conductor into the board *Open* at the board end |
| IT | Source neutral *Isolated* (or *Impedance*); exposed parts on a network as for TT, or on the source's protective conductors where they are shared |

The user may change any network or connection afterwards. Those changes
stay until the user selects a system again, which applies the preset
again (undoable). The exact preset table is settled and tested case by
case in phase 2 (settled table: "Phase 2 implementation", 2b).

*Current, 2026-12-23:* a newly inserted element gets the preset of the system it
starts with. A source starts on *Default*, so with IT as the project default its
neutral starts *Isolated*. A value given with the insert is kept. Changing the
project default later does not change the elements already drawn; rule E-20
lists the sources that do not match.

A new three-winding transformer has one ideal RE for both secondary windings,
as its tank and neutrals stand on one substation earth (owner, 2026-12-23).
Before, it had one RE for each winding, which existing files keep. Its HV node
still has no earth connection (C07).

### 5. What becomes simpler

| Today | With earth networks |
| --- | --- |
| *Linked* / *Separate*, RE / RB fields | Neutral and body connected to the same network, or to two networks |
| `substation_earth_links`, `AttachedEarth` (ADR 0045) | Shared network |
| "Inside the substation" from switchgear-only paths (ADR 0046) | Exposed parts on the substation's network |
| TT board neutral by walking to the PEN split (ADR 0046) | Voltage of the neutral's network and conductors from the solve |
| One-end return conductors as special values | End *Connected* / *Open* |
| TT independence assumed | Visible: the board's network is or is not shared (and later coupled, section 6) |

### 6. Distributed grids and the size of the links

There is no general assumption that the links between earths have a small
impedance. It depends on the conductor's impedance compared with the
earth resistances it joins, and on whether it carries fault current:

| Case | Typical values | Treatment |
| --- | --- | --- |
| Meshed grid of one substation (50×50 m, 95 mm² Cu, R 0.5–1 Ω) | A few mΩ resistive, about 10–20 mΩ inductive across the grid, much less than R | **One network.** The grid rises almost uniformly. Touch and step voltages inside it come from the soil surface potential, which is grid design (IEEE 80, IEC 61936-1), not this model |
| LV boards with electrodes (RA 10–100 Ω) joined by PE or armour | PE tens of mΩ to about 1 Ω, much less than RA | **Separate networks joined by the conductors**, which stay in the return layer with their impedance |
| Substations joined by HV cable screens, overhead earth wires, long PEN feeders | 0.1–3 Ω/km plus tower footings, comparable to RE | **Separate networks**; the conductors are coupled sections (as today) |
| Large plant grids, global earthing systems (hundreds of m to km) | Inductive drop along the grid significant during a fault | **Several networks** joined by **earth links** (below), like a ladder |

**Earth links** (phase 3): a list of branches between two networks with a
resistance and reactance, or conductor data (material, size, length). They
stand for buried bonding conductors that are not part of any line. Merging
electrodes into one network is always the user's choice; there is no
automatic impedance threshold.

**Mutual resistance** (stated limit; phase 4 dropped, owner 2026-12-16):
electrodes within each other's area of influence are not independent. A
TT rod 5 m from a substation grid sits in its voltage rise. Every network
is taken as independent: its earth resistance is to remote earth, with no
earth-side coupling to the others. Coupling through the soil belongs to
the future earthing calculation module (backlog E08), which works out
electrodes together from their geometry. *Update 2026-12-24:* networks of one
earthing layout are now coupled through the soil
([ADR 0081](0081-soil-coupling-of-earth-networks.md)); all others stay independent.

### 7. Overlay and inspector

- An **earth network overlay**, beside the earthing system overlay: each
  network has a colour. Busbars, source neutrals and bodies are marked
  with the colour of their network. Return conductor ends that are *Open*
  are marked. The panel lists the networks with R, members and the worst
  EPR.
- The earthing system overlay shows the **worked-out** system, with
  declared/worked-out mismatches flagged.
- The inspector shows connection points as a selection of the project's
  networks, with *New network…*.

### 8. Old files

A migration (file version 2) turns today's fields into networks and
connections. Old field codes stay readable by the migration (AGENTS.md
rule 4). The first implementation phase must give **identical results**
on every baseline project.

**Reference: the last release, v1.1** (owner, 2026-12-14). Files saved by
GElectrical v1.1 (2023-10-16, `GELECTRICAL_FILE_REFERENCE_VER_0`) are the
files the migration must open, through `migrate_v0_to_v1` and then the new
step. `VER_1` (ADR 0043) was never released; it is an intermediate step of
the chain, not a compatibility reference of its own.

| Today | Earth networks |
| --- | --- |
| Transformer RE (*Electrode*, R) | Network `RE <ref>` (R); HV earth and body on it |
| Transformer RE *Ideal* | Network `RE <ref>` (0) |
| *Linked* | Neutral on the RE network |
| *Separate*, RB (*Electrode*, R or *Ideal*) | Network `RB <ref>`; neutral on it. Body and HV earth stay on RE. LV protective conductors: on RB in TN (the PE starts at the neutral; RE and RB stay apart, so an HV fault does not raise the LV neutral), on RE in TT and IT |
| Neutral *Isolated* / impedance RN, XN | Neutral *Isolated* / *Impedance* to the RE network |
| Grid *Electrode* RB / *Solid* / *Isolated* | Grid neutral as now (C20 unchanged in phase 1) |
| Generator RE / RB | As a transformer winding |
| Busbar *Local electrode* (R) | Network `RA <ref>` (R); exposed parts on it |
| Busbar *No local electrode* | Exposed parts *None* |
| Return conductor *Connected at both ends* | Both ends *Connected* |
| *Not connected* | Both ends *Open* |
| *Connected at source end only* / *load end only* (ADR 0046) | Upstream / downstream end *Connected*, the other *Open* |
| Declared system (sources, busbar overrides) | Kept as the declared system |

### 9. Phases

1. **Internal model.** Earth networks built from the existing fields;
   solver and rules read them. No input or file change. Baseline
   identical. `earth_entries`, `substation_earth_links` and
   `AttachedEarth` are retired.
2. **Inputs and file version 2.** Network list, connection fields,
   migration, inspector, earth network overlay, MCP tools and skills.
   Presets from the declared system (section 4a).
   Before phase 3 (owner, 2026-12-14): test coverage for the cases the
   phase 1 and 2 reviews found missing (backlog Q06): parallel elements
   between the same two nodes, a source out of service with earthing
   inputs, an open switch or changeover with an electrode or board beyond
   it, a changeover in position 2.
3. **Worked-out system.** Derivation (section 4), declared/worked-out
   warning, inside-substation from networks, earth links, C20 grid
   neutral (owner, 2026-12-14: C20 in phase 3; settled by the drawing and
   rule E-24, see [Phase 3 implementation](#phase-3-implementation)). Intended result
   changes, each with before/after values. Backlog C23 (parallel elements
   in the other topology queries) follows phase 3: done 2026-12-16, see
   [C23](#c23-parallel-elements-in-the-network-graph-2026-12-16).
4. **Coupling and design.** Dropped (owner, 2026-12-16). Mutual
   resistances and the earthing design on the `earthing` library
   (section 10) become a separate future module, backlog E08.

### 10. Earthing calculations: the `earthing` library

*Proposed, deferred* (owner, 2026-12-16): not part of this ADR's
implementation; carried as backlog E08 with its own ADR when started.

Earthing system calculations (electrode and grid resistance, mesh, step
and touch voltages, permissible limits) use the owner's
[`earthing`](https://github.com/manuvarkey/Earthing) library (owner,
2026-12-14), not new code in GElectrical. Changes needed for GElectrical
are made upstream; the owner allows that.

- Licence GPL-3.0, compatible with GElectrical (GPL-3.0-or-later).
  Pure Python, on PyPI (version 2.0.3 at the time of writing), depending
  on NumPy and Matplotlib, both already in the environment. Taken through
  `pixi add --pypi` like pandapower ([ADR 0015](0015-python-and-pandapower-versions.md));
  AGENTS.md lists it then.
- Covers IEEE 80, ENA EREC S34, ENA TS 41-24, IS 3043:2018 and IEEE 142
  formulae, with a validation suite against their worked examples, and a
  numerical boundary-discretisation solver (`Network`) validated against
  IEEE 80 Annex B.
- Likely upstream changes: import `matplotlib.pyplot` and the 3D toolkit
  only in the plotting functions (today at import time, which loads a
  plotting backend in the headless sidecar); stable results objects for
  the solver. The sidecar spec must include the package.

## Risks

- **Results of old files.** Mitigated by phase 1: same inputs, new model,
  identical baseline before anything else moves.
- **False precision.** Independent networks look exact but ignore
  coupling through the soil. The overlay and report must say so (a
  stated limit; coupling is left to the future module, backlog E08).
  Mutual resistances need soil data that users often do not have.
- **Ambiguous arrangements.** The derivation must be written down and
  tested case by case. *Non-standard* must not silently drop checks that
  the declared system would have run. The declared/worked-out rule
  exposes the difference.
- **Input burden.** Simple projects must stay simple. Networks are created
  automatically (one per transformer, one per busbar electrode), and
  sub-boards default to *None*.
- **Scope.** It touches persistence, element fields, the solver, the
  rules, results, reports, inspector, overlay, backend schemas and MCP
  tools: milestone-sized. Each phase ships on its own.
- **Grid neutral (C20)** is part of this ADR (owner, 2026-12-14). The
  upstream neutral is not an earth network of this project: its earth is
  at the far end of the supply line, which the user draws (rule E-24).
- **Open switching devices (backlog C24).** An open device, or the
  unselected way of a changeover, cuts the return layer as well as the
  phases, although the PE is never switched. Electrodes beyond it are
  missing from the supplied side, and a de-energised board on the same PE
  gets no fault voltage. Fixing it needs zones that follow the phase
  connections while the return layer runs through (architectural change,
  owner 2026-12-11). Decided apart, in
  [ADR 0048](0048-open-switching-devices-keep-the-pe.md).

## Alternatives considered

- **Keep inferring the connections from the declared system** and add
  rules as cases come up (status quo). Each case adds code and some cases
  cannot be entered. Rejected.
- **Earth networks as elements on the single-line diagram.** Visible, but
  it clutters the diagram and mixes earth geometry with the power
  circuit. Rejected in favour of a project list plus overlay.
- **Merge electrodes automatically below an impedance threshold.** It
  hides a modelling decision that depends on the fault (current in the
  conductor or not). Rejected; merging is explicit.
- **Drop the declared system.** It loses the designer's intent and the
  check against it. Rejected; both are kept.

## Open questions for the owner

1. Phase 1 first, with the existing inputs, or straight to phase 2?
   **Answered 2026-12-11: phase 1 first** (owner).
2. Should the earth network list be per project only, or also offered as
   a library for repeated sites? **Answered 2026-12-14: per project only,
   no library for now** (owner).
3. Worked-out system for the disconnection times from phase 3, or only a
   warning until the owner accepts the derivation table? **Answered
   2026-12-14: neither: the declared system always sets the disconnection
   times; mismatches raise a warning; selecting a system applies its
   network preset, which the user may then change** (owner; sections 4,
   4a).
4. Mutual resistance: entered values only, or also the ρ/(2π·d) estimate
   from a distance? **Answered 2026-12-14: entered values only** (owner).
5. C20 (grid neutral earth) together with this ADR, or separately?
   **Answered 2026-12-14: in this ADR, phase 3**, with the other intended
   result changes (owner). Revised the same day (owner): no remote grid
   neutral model and no extra input. Drawing the supply cable or overhead
   line between the grid and the transformer already models it; rule E-24
   warns where it is not drawn.
6. Return conductor choice on the generic line (backlog C28)? **Answered
   2026-12-14** (owner): the bus trunking split of section 2d. Phase
   conductor z = Z1, return conductor z = (Z0n − Z1)/3. One new input,
   the distance from the phases to the return conductor (mm), default 0,
   which keeps today's PHASE section. Not connected or one end only: an
   EARTH section from Z0g. The choice is shown only when the distance is
   above 0 and Re(Z0n − Z1) is above 0. Parallel lines divide the
   impedances. Revised 2026-12-16 (owner): Z0g, the zero sequence with
   the return conductor alone, takes the place of Z0n, which stays for
   the load flow; the earth return is worked out from the distance.
   Implemented, see
   [2e](#2e-return-conductor-of-the-generic-line).
7. Report text of the line earth resistivity (backlog C26)? **Answered
   2026-12-14** (owner): print the value used, and mark it as the project
   value when the line's own input is 0. Implemented 2026-12-15.

## Phase 1 implementation

Current (2026-12-11). No input or file change. No result change on the
baseline projects; the parallel-element fix below changes results where
two elements share a node pair.

- `gelectrical/model/earthnetworks.py` (headless): `EarthNetwork` (uid,
  name, `r_earth`, basis, notes), `EarthConnection` (network, kind
  *neutral* or *body*, node, element, winding suffix) and `EarthModel`.
  `build_earth_model(network, default_system)` turns the existing inputs
  into networks by the table of section 8, with one difference kept from the old model:
  *Separate* in TN puts the LV protective conductors on RB (the PE
  starts at the neutral); RE holds the tank and the HV earth only. This is
  the section 8 migration as corrected on 2026-12-11 (owner approval):
  the tank and the LV protective conductors are separate points, so the
  phase 2 migration keeps these results.
- `returnpath.py`: earth networks are nodes of the solve (`ZoneEarth`).
  Each has a shunt 1/R (an ideal network is the 0 V reference) and is
  joined without impedance to the return layer of the nodes whose bodies
  are on it and to the phase side of the sources whose neutral is on it.
  Bonded means neutral and body on the same network. Zones whose bodies
  share a non-ideal network are solved together (`zone_groups`,
  `zone_earth_of`); this replaces `AttachedEarth`, `substation_links`,
  `linked_zone_groups`, `attached_earth`, `zone_sources` and
  `_return_earths`. RA (`electrode_resistances`) and the IT second fault
  read the same model.
- `NetworkModel.earth_entries`, `node_electrodes`, `source_earths`,
  `substation_earth_links` and `winding_system` are removed. Rule E-19
  counts electrode entries from `EarthModel.entries()`.
- Elements out of service drop out of the earth model completely
  (`EarthModel.in_service_view`; owner decision 2026-12-11, option B):
  their neutral, exposed-parts and HV earth connections all go, as their
  line sections do. Rule E-19 counts in-service elements only.
- Earth zones, their sources and their branches are read from the element
  list (`NetworkModel.element_in_service`, `in_service_keys`), not the
  network graph. The graph keeps one edge per node pair, so a second
  transformer or line between the same two nodes was lost: its neutral
  earth and its return conductor (owner approved the fix 2026-12-11). A
  changeover switch joins its common terminal to the terminal of its
  position, as its pandapower model does (the graph joined all three).
  Before/after on a constructed network (grid; T1 and T2 in parallel, TN,
  *Separate*, RE 2 Ω, RB 5 Ω each; cable without return conductor to a
  board with RA 10 Ω): LV source earth 5 → 2.5 Ω, RA at the LV board
  5 → 2.5 Ω, dz0 at the far board 45 → 37.5 Ω (3·(10 + RB)). With *Linked*
  transformers the solve does not move (both RE meet at the HV node
  either way); the earth resistance reported at the LV node does (2 → 1 Ω,
  used for the earth current). No baseline project has two elements on
  one node pair or a source out of service.
- A grid's connections count in its own zone only (C20 unchanged).
- Tests: `tests/engine/test_earth_networks.py` (building, zone grouping,
  parallel transformers and cables, elements out of service, entries,
  solving with networks, two boards sharing one electrode); regression
  baseline identical
  ([validation log](../migration/validation.md)).

## Phase 2 implementation

Current (2026-12-14), in progress. Phase 2 is done in three steps:
**2a** engine, file version 2 and migration (done, below); **2b** backend
commands, presets (section 4a), MCP tools, network editor (done, below);
**2c** earth network overlay (done, below).

### 2a: engine, file version 2, migration

No intended result change: every calculated value of the baseline
projects is unchanged (power flow, short circuit, results, node results,
topology, curves). Stored fields, the undo records and the report field
rows change (validation log, 2026-12-14).

- **Project list.** `ProjectModel.earth_networks`: `{uid: {name, r_earth,
  basis, notes}}`, stored in `document.json` as `proj_earth_networks` (a
  list in order; the section 1 key name `earth_networks` takes the `proj_`
  prefix of the other project keys). Uids are `N1`, `N2`, ...: one above
  the highest in use, so a file migrates to the same list every time.
- **Connection fields** (text fields holding a network uid, empty for
  none; their selection list is the project list, as for load profiles):
  each transformer and generator winding has `neutral_network`,
  `pe_network` (exposed parts and protective conductors at its node; no
  longer used since 2c, see below) and `body_network` (the substation earth RE: transformer tank and HV exposed
  parts, generator frame; suffix `_mv`/`_lv` on three-winding
  transformers). A busbar has `earth_network`. `neutral_body`, `re_earth`,
  `re_ohm`, `rb_earth`, `rb_ohm`, `earth_electrode` and `r_electrode` are
  removed (read by the migration only). *Linked* is now "neutral and body
  on the same network".
- **Body of generators and three-winding transformers** counts only where
  it is also the PE network, as in phase 1 (their separate body earth is
  E07 and C07). A two-winding transformer's body network is its HV earth.
- **Grids** keep `neutral_earthing` and `rb_ohm` until C20 (phase 3).
- **Return conductors** keep `return_conductor`: its four values already
  are the per-end choice of section 2 (both ends, none, source end, load
  end), so a second encoding would add a migration and no information.
- **Migration** `migrate_v1_to_v2` (files of versions 0 and 1) applies the
  section 8 table with the 2026-12-11 correction through
  `earthnetworks.v1_networks`; `finish_v0_to_v1` moves version 0 source
  busbar electrodes onto the source's RE network.
- **New and pasted elements** (`ProjectModel.assign_element_networks`,
  called by the drawing in the insert transaction): a new source winding
  gets the version 1 defaults (one ideal RE that the neutral and the PE are
  on); a copy gets copies of its networks (same resistance), shared as in
  the original, so copying a board does not join it to the original's
  electrode. Networks no element uses stay in the list until removed.
- **Backend:** `earthnetworks.get` (list with the connected elements) and
  `earthnetworks.set` (replace the list; connections to a removed network
  are cleared; one undo entry). Snapshots, undo and save carry the list.
- **Report:** a network field prints the network's name and resistance.
- **Open for 2b** (done, below): presets, networks in clipboard text,
  warnings, MCP tools.

### 2b: presets, clipboard, warnings, MCP, editor

No calculated value changes on the baseline projects (no preset runs on
load). Owner review of 2026-12-14 applied (below).

- **Presets** (`earthnetworks.preset_values`, applied by
  `ProjectModel.apply_earthing_preset` in the same command as the field
  change, one undo entry). They run when `drawing.set_fields` changes an
  `earthing_system` field. A selection changes **only the element it is
  made on** (owner, 2026-12-14): its own fields, plus a new electrode of
  its own. A new project default changes no element; the rules check
  reports what no longer fits. A value given in the same `set_fields`
  call wins over the preset.

  | Selected | Neutral earthing | Networks |
  | --- | --- | --- |
  | TN-S, TN-C, TN-C-S (source) | *Isolated* becomes *Solid* | a neutral on no network goes onto the body network (the PE starts at the neutral; since 2c there is no `pe_network` to set) |
  | TT (source) | *Isolated* becomes *Solid* | unchanged: the neutral may share the substation earth RE (TT-a) or have its own (TT-b), IEC 60364-4-44 442 |
  | IT (source) | *Solid* becomes *Isolated*; *Impedance* stays | unchanged |
  | TT (busbar) | | own electrode `RA <ref>` of 10 Ω if the busbar has none |
  | TN-C-S, *Inherit* (busbar) | | unchanged (an extra electrode in TN is allowed) |
  | *Default* | as the project default | as the project default |

  Left out (backlog C27): return conductors of the line into a TT board,
  PEN on TN-C lines, presets for a system given at insert.
- **Default electrode resistance.** An electrode the program adds (the TT
  busbar preset, a pasted network found in no list, a new network in the
  editor or through MCP without a value) is 10 Ω
  (`constants.EARTH_ELECTRODE_DEFAULT_OHM`), for the user to correct
  (owner, 2026-12-14: no "not given" state, so the calculations have no
  special case). Every network has a resistance; 0 is an ideal earth.
- **Grid neutral on a network** (owner, 2026-12-14). The grid's
  *Electrode* option and its `rb_ohm` field are replaced by
  `neutral_network`, as for transformers: `neutral_earthing` is *Isolated*
  or *Solid*. The migration (`v1_networks`, and `migrate_v2_grids` for
  version 2 files saved before this change) gives each grid a network
  `RB <ref>`: ideal for *Solid* and *Isolated*, RB for *Electrode* (which
  becomes *Solid*). Until C20 (phase 3) the grid's connection still counts
  in its own zone only and on a network of its own: the listed network
  gives the resistance, and the grid is not joined to other elements that
  name the same network. Results are unchanged.
- **Clipboard.** Copied text carries the records of the networks the
  elements use (`earth_networks` in the payload, validated on paste).
  Network uids are numbered per project, so a paste copies these records,
  not the target's networks of the same uid. Only a paste copies
  networks: an element inserted with a network already chosen keeps it.
- **Warning** (rules check, listed elements): "Earthed neutral not
  connected to an earth electrode" (a source with an earthed neutral and
  no `neutral_network`).
- **Undo fix.** `earthnetworks.set` cleared the connections to a removed
  network outside the undo record; `ProjectModel.modify_earth_networks`
  now clears and restores them.
- **Editor.** *Settings › Earth networks* and an edit button beside every
  earth field of the inspector open the earth network editor (name,
  resistance, notes, number of connected elements; Apply is one undo
  entry), as the load profile editor does for load profiles. The field
  schema marks these fields with `project_list: "earth_networks"`, so the
  interface keeps no list of field codes.
- **MCP.** `get_topology` lists the earth networks with their members; the
  `batch` tool `edit_earth_networks` {set, delete} changes the list, and a
  new network's `ref` may be given as "$ref" in a network field of a later
  `insert` or `set_fields`. No standalone tools: the tools list stays
  within its size budget.
- **Cable return conductor list** (owner, 2026-12-14): *Connected at both
  ends* (the default), *at source end only*, *at load end only*, and the
  uncommon *Not connected* last.

### 2c: earth networks in the earthing overlay

- **Query.** `earthnetworks.overlay` returns the networks with their
  members, the connection points in use per element and the return
  conductor ends that are not connected, from the inputs only, like
  `drawing.earthing`. A field that does not apply (the neutral earth of an
  isolated neutral) gives no mark.
- **Open ends.** The source end of a line is the end towards the supply
  (`get_upstream_nodes`); a line with no path to a source gets no open-end
  mark, because its source end is not known.
- **One overlay** (owner, 2026-12-14). A first version had a separate
  *Earth networks* overlay with a colour per network; the owner asked for
  one simple view instead. The *Earthing* overlay loads the systems and
  the networks together, and its panel lists the zones and then the
  networks (resistance, member count) with a button to the network editor.
  Each connection point has a badge beside its element: its standard
  designation on a filled block, then its network ("RB | RB T1"; **RB**
  system earth at a source neutral, **RE** substation earth at a source
  body or an HV busbar, **RA** installation earth at an LV busbar, by the
  zone's source voltage; *E* when that voltage is unknown; three-winding
  transformers add *MV*/*LV*), so the networks read without colour. The
  backend gives the designation and the text size; the badges use the
  drawing font at the element text size (Drawing Font setting); the themed
  tooltip adds the resistance. A row shows that item alone, without
  changing the selection:
  - a zone hides the other zones, and the badges and the network list keep
    only the networks of that zone;
  - a network hides the zones and keeps only its badges, in the selection
    colour.

  Clicking the row again, *Show all* (panel header) or Escape shows
  everything. Return conductor ends that are open get a ring with a cross,
  except while a network is shown alone. The panel has a fixed width and
  room for its scroll bar, so it does not move when a row is clicked.
- **Two earth terminals per winding** (owner, 2026-12-14). A transformer
  or generator has a neutral terminal and a body (tank, frame) terminal,
  not a protective conductor terminal. The field `pe_network` is removed:
  where the protective conductors at a winding's node are earthed follows
  from the earthing system (`earthnetworks.pe_network_of`): on the
  neutral's network in TN with an earthed neutral (the PE starts at the
  neutral), otherwise on the body network (the LV exposed parts of the
  substation, IEC 60364-4-44 442). This is the rule the version 1
  migration and the presets already stored, so migrated files and the
  regression projects keep their results. A version 2 file saved with a
  different `pe_network` (possible only with development builds; no
  release wrote version 2) is read with the rule instead; the stored value
  is ignored. A TT or IT installation further down has its own
  electrodes on its busbars. The TN preset now puts a neutral on no
  network onto the body network.
- **Worst EPR per network** (C29, 2026-12-16): `earthnetworks.overlay`
  also returns `epr`, the highest earth potential rise of each network
  from the last completed analysis, marked `stale` after an edit. A
  network takes the highest UE (fault at the node or at other nodes) of
  the nodes that its exposed parts are on, or that its neutral alone is
  on; a grid's copy of its network (C20) counts for the listed network.
  Networks reached only through earth links, or only at IT nodes, get no
  value. The panel shows it as *UE max* under the network's row.
- **Not done:** the return conductor choice on all line types (backlog C28; for bus trunking see
  [2d](#2d-earth-return-of-bus-trunking)).

### 2d: earth return of bus trunking

Proposed and approved by the owner 2026-12-14; implemented the same day
(*current*), see *Implementation* at the end of this section.
Part of backlog C28.

**Problem.** Bus trunking has no return conductor choice. Its fault loop
is placed between the phase nodes and its two return ends are joined
without impedance (`Line.return_path_section`, section type PHASE). So no
part of an earth fault current returns through the ground, the protective
conductor (PE) has no voltage drop of its own in the return path solve,
and "Not connected" or "Connected at one end only" cannot be modelled.
The coupled model the other lines use (`returnpath.section_from_loop`)
needs the phase conductor size and the distance from the phase to the
return conductor; bus trunking data has neither.

**Inputs.** Generic data, as makers publish it for bus trunking to
IEC 61439-6; nothing that names a make, a material or a PE variant:

| Field | Code | Status | Purpose |
| --- | --- | --- | --- |
| R, X | `r_ohm_per_km`, `x_ohm_per_km` | existing | Phase conductor |
| Rpe | `r_pe_ohm_per_km` | existing | PE resistance, whatever it is made of: the enclosure, a separate bar, or both in parallel (the maker's published value) |
| Xp-pe | `x_p_pe_ohm_per_km` | existing | Phase to PE loop reactance; the PE's own reactance is Xp-pe − X |
| Earth resistivity | project setting | existing | The project value (bus trunking runs inside a building and has no value of its own) |
| **Width W** | `width_mm` | new, mm, default 0 | Outside width of the trunking |
| **Height H** | `height_mm` | new, mm, default 0 | Outside height of the trunking |

W and H give the size of the trunking, which fixes how strongly a current
in the ground couples with its conductors. No material field and no PE
variant field are needed: the enclosure material and an extra PE bar are
already in the published Rpe and Xp-pe. A PE variant is a different
library row or different values, not a different model. No zero-sequence
fields are added, as no other line type has them.

**Model.** Per km, Carson's equations with an earth return (ADR 0038),
split so that the metallic loop stays exactly the published loop:

- distance from the conductors to the return conductor: the radius of a
  circle with the trunking's perimeter, d = (W + H)/π;
- conductor to return coupling: z_cs = Re + jω·2·10⁻⁴·ln(De/d), with
  Re and De from `earth_resistance_per_km` and `earth_return_depth` (the
  same as for cables and overhead lines);
- phase: z_cc = z_cs + (R + jX);
- PE: z_ss = z_cs + (Rpe + j(Xp-pe − X));
- check: z_cc − 2·z_cs + z_ss = (R + Rpe) + j·Xp-pe, the published loop.

Resistances are taken at the temperature the fault loop already uses for
the case (maximum or minimum current); Re does not change with
temperature. The split needs no conductor sizes because the catalogue
gives the phase and PE impedances separately. d only needs to be
approximate: a 20 % error in d changes the reactance of z_cs by about
0.011 Ω/km, under 2 % of it.

Example, 50 Hz, ρ = 100 Ω·m (Re = 0.049 Ω/km, De = 931 m), Ω/km:

| Product (published values) | W × H, mm | d, mm | z_cs | z_cc | z_ss | Loop |
| --- | --- | --- | --- | --- | --- | --- |
| 630 A Al, PE = enclosure (R 0.084, X 0.023, Rpe 0.125, Xp-pe 0.10) | 130 × 130 | 82.8 | 0.049 + j0.586 | 0.133 + j0.609 | 0.174 + j0.663 | 0.209 + j0.100 |
| Same, extra Cu PE bar (Rpe 0.036) | 130 × 130 | 82.8 | 0.049 + j0.586 | 0.133 + j0.609 | 0.085 + j0.663 | 0.120 + j0.100 |
| 160 A Al (R 0.665, X 0.26, Rpe 0.341, Xp-pe 0.48) | 75 × 196 | 86.3 | 0.049 + j0.584 | 0.714 + j0.844 | 0.390 + j0.804 | 1.006 + j0.480 |

**Return conductor choice.** With W and H both above 0, bus trunking gets
the existing `return_conductor` field of the other lines: *Connected at
both ends* (default), *Connected at source end only*, *Connected at load
end only*, *Not connected*. The return path section is then COUPLED, or
EARTH when not connected at both ends, as for cables (ADR 0046 for one
end only). With W or H at 0 the field is not shown and the trunking keeps
today's model (PHASE, connected at both ends): no guessed dimensions.
When the PE is not connected at both ends, the zero sequence for
pandapower is the earth return one, Z0 = 3·z_cc − 2·Z1 per km, from the
same split (the loop identity Z_loop = (2·Z1 + Z0)/3); the metallic values
are kept for a fault onto a PE connected at one end (`metallic_values`,
ADR 0046).

**Library.** `line_busbar.csv` gets two columns, `width_mm` and
`height_mm`. Rows are filled only from published data the owner confirms;
other rows stay 0 and keep today's model. Rows for other PE versions
(an extra Cu or Al bar) may be added as data, with their own Rpe and
Icw PE.

**Old files and results.** The new fields default to 0, so old files
load unchanged and keep today's results. That includes the regression
projects with bus trunking (`sample_files/sample.gepro`,
`tests/projects/cov_radial_lv.gepro`); the baseline is expected to stay
identical. No file version change: new fields with a default that keeps
the old behaviour (compatibility policy). Results move only for trunking
with W and H set:

- *Connected at both ends*, no electrodes on the way: the fault loop and
  the fault currents do not move (the split keeps the loop).
- With earth networks at both ends: part of the earth fault current
  returns through the ground, so the earth potential rise and touch
  voltages at the boards, and the earth current, change; the PE now has
  its own voltage drop in the return path solve.
- Not connected, or one end only: newly possible; the fault returns
  through the earth networks.

**Limits** (to be listed in the report assumptions):

- Fixed published impedances: a steel enclosure's impedance changes with
  the fault current (saturation); not modelled.
- Current through supports, hangers and building steel to earth is not
  modelled; the trunking is taken as insulated from earth along its
  length.
- One PE reactance per product: some catalogues publish one value for all
  PE versions.
- Zero sequence phase to PE: the model uses Z0 = Z1 + 3·Z_PE, which gives
  the maker's published fault loop exactly. The same catalogue's
  zero-sequence table does not follow any one rule: fitted as
  R0 = R20 + 3·k·RPE, k runs from 1.34 (SCP Al 630 A) down to 0.68
  (SCP Cu 2500 A), and the reactance factor from 0.91 to 3.16. A magnetic
  steel factor such as the 1.1 used for steel wire armour (IEE Guidance
  Note 6, 6.3; ERA report on armoured cables with external CPCs) cannot
  explain this, as it would be above 1 and the same for every rating, and
  would count steel twice: the published RPE and XPE are measured values
  that already include it. The zero-sequence table is not used (owner
  check, 2026-12-14).

**Before/after values for approval, before merging:** the regression
baseline (expected identical) and a constructed case: 630 A Al trunking,
100 m, TN-S, RB 1 Ω, a board with RA 10 Ω on its own earth network,
ρ = 100 Ω·m; earth fault at the board for each return conductor choice:
fault current, earth current, EPR and touch voltage at the board, with W
and H at 0 (today) and at 130 × 130 mm.

**Implementation** (*current*, 2026-12-14):

- `returnpath.earth_coupling_per_km` and `section_from_split`;
  `BusTrunking` gets `width_mm`, `height_mm` and `return_conductor` (shown
  once W and H are above 0), `has_dimensions`, `return_distance_mm`,
  `return_bonding`, `earth_return` and `return_path_section`. The earth
  return zero sequence (r0g, x0g) and `metallic_values` follow the return
  conductor choice; they are recalculated when the project settings
  change.
- Library: columns `width_mm`, `height_mm`, filled from the maker's
  catalogue the owner supplied (Legrand busbar catalogue, pages 70 and
  131–132): Medium Rating Al 160–315 A and Cu 250–400 A 75 × 196,
  Al 400–1000 A and Cu 630–1000 A 135 × 196; SCP Al 630–4000 A and SCP Cu
  800–5000 A 130 × 130 to 130 × 480 as published. SCP Al 5000 A and SCP Cu
  6300 A have no published dimensions (transport-only versions) and stay 0.
- Tooltips: *Xp-pe* is the phase to PE loop reactance (it read
  "inductance of the PE").
- Regression baseline: results identical within tolerance on all 18
  projects. The two projects with bus trunking (`sample.gepro`,
  `cov_radial_lv.gepro`) store the three new fields and their reports
  list *Width W* and *Height H* (0 mm), so `model.json`, `d8.json`,
  `undo.json` and `report.txt` change there (baseline updated with the
  owner's approval, 2026-12-14).

Before/after, constructed case: 630 A Al trunking (R 0.084, X 0.023,
Rpe 0.125, Xp-pe 0.10 Ω/km), 100 m, TN-S, RB 1 Ω, board with RA 10 Ω on
its own network, ρ = 100 Ω·m, 50 Hz; source loop 0.0017 + j0.0102 Ω,
c·U0 = 1.05 × 240 V; earth fault at the board, maximum case:

| Case | Section | Fault loop, Ω | Fault current | Earth current | Board earth to remote earth | Source earth |
| --- | --- | --- | --- | --- | --- | --- |
| W, H = 0 (before, and still without dimensions) | PHASE | 0.0209 + j0.0100 | 8300 A | 0 A | 0 V | 0 V |
| 130 × 130, connected at both ends | COUPLED | 0.0209 + j0.0100 | 8305 A | 11.1 A | 110.7 V | 11.1 V |
| 130 × 130, connected at one end only (either) | EARTH | 11.013 + j0.061 | 22.8 A | 22.8 A | 228.4 V | 22.8 V |
| 130 × 130, not connected | EARTH | 11.013 + j0.061 | 22.8 A | 22.8 A | 228.4 V | 22.8 V |

Connected at both ends, the fault current does not move (+0.06 %); the
board earth now rises by the share of the PE drop that the ground path
takes, where before the PE had no drop in the return path solve.
Earth return zero sequence for this product: r0g 0.232, x0g 1.781 Ω/km
(PE as return: 0.459, 0.254).

### 2e: return conductor of the generic line

Owner decision 2026-12-14 (open question 6), revised 2026-12-16 (owner):
Z0g, not Z0n, is the return conductor's loop. Implemented 2026-12-16
(*current*). Backlog C28.

**Problem.** The generic line (`element_line`) has no return conductor
data. It counts as a metallic return without earth coupling (PHASE), so
no earth fault current returns through the ground along it, and a supply
drawn as a generic line behaves like the grid at the transformer
terminal (rule E-24).

**Convention.** As on the other line types:

- Z0n (R0n, X0n): neutral return, for the load flow only. Never used for
  earth faults.
- Z0g (R0g, X0g): the zero sequence with the return conductor alone
  (armour, screens or PE in the cable), no earth path. The earth path is
  added from a new input, the distance D from the phases to the return
  conductor (`return_distance_mm`, mm, default 0 = not known). Where Z0g
  already includes the earth path, D stays 0, or the ground would be
  counted twice.

**Model.**

| Return conductor | Section | Earth fault zero sequence given to pandapower |
| --- | --- | --- |
| D = 0, or R0g ≤ R (choice not shown) | PHASE from Z0g, as before | Z0g, as before |
| Connected at both ends | COUPLED: return conductor z = (Z0g − Z1)/3 and the earth path in parallel, coupled through Z_cs at D; the return path model solves the two together | Z0g (the reference the return path model corrects) |
| Not connected, load end only | EARTH | Earth return Z0 = Z1 + 3·Z_cs(D), worked out; the entered Z0g is kept |
| Source end only | EARTH; a fault onto the conductor uses the loop from Z0g (ADR 0046) | Earth return, as above |

- Z1 + 3·Z_cs(D) is the earth return zero sequence of a three-phase line
  (Carson, IEC 60909-2) with D in place of the phase spacing; D enters a
  logarithm, so an approximate value is enough. Bus trunking (2d) uses the
  same expression. It follows the project frequency and the line's earth
  resistivity, and is shown read only (*R0/X0 earth return
  (calculated)*) where it is used.
- *Load end only* behaves as *Not connected* for every earth fault: no
  calculation looks at a fault onto the conductor at that end. *Source
  end only* adds the fault onto the conductor at the load end (ADR 0046).
- Parallel lines divide all three impedances of the section; resistances
  at the temperature of the case, as `loop_impedance`.

**Library.** `line.csv` gets the column `return_distance_mm`: the mean
radius of the armour of the 54 armoured 11/22/33 kV cables (A2XFY,
IS 7098-2), (overall diameter − 2 × outer sheath − strip)/2 from the
catalogue geometry already in `source/line.ods` (Havells cable catalogue
2016, as ADR 0035 M9): 29.2 to 49.6 mm. Their R0g already is the armour
return (R1 + 3 × 1.1 × R_armour). Other rows: 0.

**Implementation.** `Line.add_return_conductor_fields` (generic line
only), `has_return_data`, `earth_fault_z0`, `earth_return_z0_per_km`,
`return_split_per_km`, `return_path_section`, `return_bonding`,
`earth_return`, `update_return_fields`, `project_settings_changed`;
`loop_impedance` and the earth fault power model use `earth_fault_z0`.
`_project_value` moves from `BusTrunking` to `Line`. Tooltips for the new
fields, and R0n/R0g tooltips state the convention.

**Before/after.** No value moves on the baseline projects: every generic
line there has D = 0 and *Connected at both ends*. The generic line in
`cov_radial_lv` stores the new fields, so `model.json`, `d8.json`,
`undo.json` and `report.txt` change there (baseline updated with the
owner's approval, 2026-12-16). Constructed case, the C20 project with the supply drawn as a
2 km generic line from the library (3x240 A2XFY, 11 kV, in ground:
R 0.162, X 0.10, R0g 1.0216, X0g 0.30 Ω/km, D 37.26 mm; grid RB 10 Ω,
T1 RE 1 Ω), earth fault at the T1 HV terminal:

| Armour | Fault current | Current through RE | EPR at T1 | E-24 |
| --- | --- | --- | --- | --- |
| D = 0 (before) | 6.35 kA | 0 | 0 V | warning |
| Connected at both ends | 6.52 kA | 0.33 kA | 326 V | none |
| Not connected | 0.60 kA | 0.60 kA | 603 V | none |

With the armour connected, the earth path in parallel lowers the loop a
little and takes 5 % of the fault current.

## Phase 3 implementation

### 3a: worked-out system and rule E-23 (2026-12-14)

- `returnpath.worked_out_systems` gives TN or TT for each node of a zone
  with an earthed source neutral. The zone's return layer is joined by
  every metallic section (COUPLED, PHASE, ZERO, BOND: open devices keep
  the PE, ADR 0048), and each node's exposed parts are joined to the
  networks they are on. A node whose part holds a source neutral's
  network is TN; one whose part holds only other networks is TT; a
  metallic path decides over an extra electrode (section 4).
- Rule E-23 (warning) lists the busbars at LV nodes where the declared
  family differs: *Declared TT, but the protective conductors join the
  exposed parts here to the source neutral* (E23_TN), *Declared TN, but
  the exposed parts here reach the source neutral only through the
  ground* (E23_TT). Left out: IT (E-20 checks its neutral earthing), nodes
  above LV, and source terminal nodes, whose LV exposed parts may share
  the neutral's earth in any system (IEC 60364-4-44 442; a TT transformer
  board with *Linked* earths is not a mismatch). TN-C against TN-S is left
  to E-21. *Non-standard* arrangements (section 4) are not reported yet.
- The earth resistance of the source neutral does not change the result:
  TN or TT depends only on which conductors join the exposed parts to the
  neutral (test with RB 0 and 100 Ω).
- Before/after: no calculated value moves. E-23 fires on none of the
  baseline or sample projects (none declares a system that its
  connections contradict); stored files unchanged.

### C20: supply grid drawn inside the substation, rule E-24 (2026-12-14)

A grid drawn at a transformer's HV terminal puts its neutral earth (RB)
on the same node as the substation. In TN the exposed parts are on RB
too, so an HV earth fault there returns to the neutral without crossing
the ground: RE carries nothing, EPR is 0, and E-14, E-15 and E-22 pass
trivially. The physical model is the supply cable or overhead line
between the grid and the transformer: the grid's RB is then at its far
end, and the fault current splits between the line's screen or earth
wire and RE → ground → RB. No extra input is needed (owner, 2026-12-14),
since that split is the data of the line.

Check of the line path (G1 with RB 10 Ω, 11 kV, T1 with RE 1 Ω, earth
fault at the T1 HV terminal, 2 km):

| Supply drawn as | Fault current | Current through RE | EPR at T1 |
| --- | --- | --- | --- |
| Grid at the T1 HV terminal | 26.9 kA | 0 | 0 V |
| Overhead line, earth return | 0.56 kA | 0.56 kA | 562 V |
| Cable, single cores with screens, trefoil | 3.79 kA | 0.16 kA | 161 V |
| Generic line (no return conductor data) | 13.5 kA | 0 | 0 V |

The generic line counts as a metallic return without earth coupling
(PHASE) until backlog C28, so it behaves like the grid drawn at the
terminal.

Rule E-24 (warning, `returnpath.grids_inside_substations`) lists the
transformers whose HV terminal (above LV) reaches the earthed neutral of
a supply grid only through sections without earth coupling (switching
devices and PHASE lines). An isolated grid neutral, and a grid reached
through a line with earth coupling (COUPLED or EARTH), do not fire.

Before/after: no calculated value moves; the rules output gains the E-24
warning on the projects that draw the grid at the transformer:
cov_earth_topology (T1, T2, T3, T5, T6), cov_earthing (T1, T2, T3),
cov_multisheet (T1), cov_radial_lv (T1), edge/unusual_values (T1).
Every other stored file is unchanged.

### 3b: inside the substation from the earth networks (2026-12-15)

Rule E-15 (Uf on TN boards from an HV earth fault) checks the TN boards
outside the substation; equipment inside stands on RE and is covered by
E-14. ADR 0046 found "inside" from the topology only: the nodes joined to
the transformer's LV node by switching devices (no line). Now
(`earthingrules._substation_nodes`) a node is inside when its exposed
parts are on the substation earth RE (the winding's body network), or it
is joined to such a node, or to the winding's node, by switching devices
only. A board fed by a line is inside when the user puts its exposed
parts on RE: one network means one equipotential earth grid (section 6).
A board with its own electrode, or with none, stays outside.

Before/after: E-15 identical on every sample and test project (none puts
a line-fed board on RE). Constructed case: 11 kV earth-return overhead
line, 2 km, grid RB 1 Ω; T1 TN-S *Linked*, RE 1 Ω; board B2 fed by a
95 mm² cable, 30 m:

| B2 exposed parts | E-15 before | E-15 after | E-14 at T1 |
| --- | --- | --- | --- |
| Own electrode RA 10 Ω | B2 and T1: Uf 1720 V, limit 76 V | unchanged | 1721 V |
| On RE | B2 and T1: Uf 1853 V, limit 76 V | no entry (inside the substation) | 1853 V |

### 3c: earth links (2026-12-15)

Owner approval 2026-12-15. A project list `earth_links` (`{uid: {name, a,
b, r_ohm, x_ohm, notes}}`, uids `L1`, `L2`, ...), stored as the additive
key `proj_earth_links` (no file version change; written only when there
is a link). R and X are entered; conductor data (material, size, length)
may follow later.

- **Model:** `EarthModel.links`. A link is a branch between the two
  network nodes of the return path model (`ZoneEarth.links`), in the
  fault solve, RA (`return_impedances`), the parts with no earth return
  and the floating-part tie. A network that only a link reaches (a rung
  between two grids) stays in the analysis.
- **Zones:** zones whose networks are joined by links are solved with
  each other's return layer attached, as for a shared network
  (`zone_groups`, `EarthModel.link_groups`). A link to an ideal network
  joins no zones: the ideal network is the 0 V reference.
- **Worked-out system (E-23):** a link is a conductor, so it joins its
  networks metallically. A TT board whose electrode is linked to the
  source neutral's network works out as TN.
- **No impedance:** refused ("use one network"), since one network is the
  model of two electrodes joined without impedance (section 6).
- **Links to a grid's neutral network** have no effect: the grid's
  neutral earth counts in its own zone only (C20, rule E-24).
- **Editing:** a second table in the earth networks dialog;
  `earthnetworks.set` takes `links` with the networks (one command, one
  undo entry), `earthnetworks.links` lists them; MCP `get_topology`
  returns `earth_links` and the `batch` tool `edit_earth_networks` takes
  `links {set, delete}`. Removing a network removes its links.

Before/after: no value moves until a link is entered (no project has
one). Constructed cases (the 3b project: 11 kV earth-return overhead
line, grid RB 1 Ω, T1 TN-S *Linked* RE 1 Ω, B2 fed by a 95 mm² cable,
30 m, RA 10 Ω), link RA B2 to RE T1 of 0.5 + j0.1 Ω:

| Case | Value | Without link | With link |
| --- | --- | --- | --- |
| B2 TN (cable with PE) | E-15 Uf at B2 | 1719.5 V | 1719.4 V |
| | EPR for a fault at B2 | 74.9 V | 73.4 V |
| | Earth fault current at B2 | 11.72 kA | 11.77 kA |
| B2 TT (cable without PE) | RA at B2 | 10 Ω | 1.31 Ω |
| | RA at B1 and T1 HV | 1.0 Ω | 0.91 Ω |
| | E-22 U2 at B2 (limit 1440 V) | 2093 V, failed | 322 V, passed |
| | E-23 | none | Declared TT, but works out as TN |

With a PE the link is in parallel with it and changes little. Without
one, the link brings B2's enclosures up with RE in an HV fault, so the
stress voltage across the board's insulation falls, and the board is no
longer TT: E-23 says so.

### C23: parallel elements in the network graph (2026-12-16)

Owner decision 2026-12-16: a multigraph rather than a rule warning, as
the more general model. pandapower keeps each element between the same
two buses (checked: two lines or two transformers give the same load
flow, unbalanced load flow and short-circuit results as one element with
*parallel* = 2), so only the graph queries lost the second element.

- `NetworkModel.graph` is an `nx.MultiGraph` with one edge per element
  and node pair, keyed by the element key (`add_element_edge`,
  `edge_elements`).
- The in-service graph removes only the edge of the line or source out of
  service or the open switching device; before, it removed the node pair,
  so an open bypass switch across a breaker cut everything downstream and
  the protection checks there were skipped.
- The upstream and downstream element searches walk node paths on a
  simple-graph view of the multigraph (`node_graph`, cached per graph)
  and look at every element between each pair of nodes on the path, so
  each element in parallel is found. Walking edge paths instead
  (`nx.all_simple_edge_paths`) multiplies the paths by two at each pair
  of parallel elements: with 14 such pairs in series one search took
  1.6 s instead of 1 ms (found in the stabilisation review; a regression
  test with 20 pairs in series runs in milliseconds).
- `zone_graph` cuts only the transformer edges; the PEN search of rule
  E-22 (`_neutral_node`) and the switched-node search of the substation
  (`_switched_nodes`) look at every element between two nodes. The v1
  file migration reads the in-service windings from the graph edges, so
  a transformer drawn in parallel with another now counts there too.

Before/after: on the baseline projects only `cov_earth_topology` has
elements in parallel (T1/T2, W1/W2). Its `topology.json` lists the two
extra edges and names both elements in the upstream and downstream
searches; no rule result and no calculated value moves (baseline
updated with the owner's approval, 2026-12-16). Constructed
cases (tests in `tests/engine/test_earthing.py`): parallel cables both
found, one of two parallel cables out of service, an open bypass switch
across a breaker, a transformer and a line on the same nodes in either
drawing order. All four fail on the old graph.

## Consequences

- One general earthing model replaces the special cases of ADRs 0043,
  0045 and 0046 listed in section 5.
- New file version with a migration; old field codes kept readable.
- Rules E-15 and E-22 read networks instead of topology heuristics. A new
  declared/worked-out rule.
- A base for an earthing design module on the `earthing` library.
