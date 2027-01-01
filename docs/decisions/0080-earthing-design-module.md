# 0080. Earthing design module and design workbenches

- Status: Accepted (owner, 2026-12-24: plan reviewed, "proceed"); being built on
  `claude/nice-bell-kz9rdk`
- Date: 2026-12-24
- Related: [plan](../architecture/earthing-design.md),
  [ADR 0047](0047-earth-networks.md) (earth networks),
  [ADR 0008](0008-project-format-compatibility.md),
  [design services](../architecture/design-services.md), backlog E08
- Numbers 0074 to 0079 are left for the coordination work on another branch.

## Context

ADR 0047 left the calculation of earth resistances to a separate module on the
owner's `earthing` library (backlog E08). It is the first *design* module: it
needs a drawing of its own, its own data in the project file, and a workspace
other than the single-line diagram. More such modules will follow.

## Decision

### D1. Terms

A **layout** is one site plan that is solved as one problem. It holds
**earth networks** of the project (ADR 0047, meaning unchanged), each with
**electrodes**, and **outlines** of buildings, equipment and fences. An earth
network is in at most one layout.

A layout is for one group of earths that affect each other through the soil, drawn
**to scale** at their real distances (owner, 2026-12-25). The transfer
resistances and the coupling in the network analysis (ADR 0081) depend on these
distances. There is no switch for a layout that is not to scale; unrelated earths belong
in separate layouts. A layout may still be drawn for the resistance alone, without
outlines, so a layout does not prove that all metal has been checked.

### D2. Data of design modules

`ProjectModel.designs` holds `{module: {schema, data}}`
(`gelectrical/design/registry.py`). Each module has its own member
`proj_design_<module>.json`, written only when it has data. The file version
does not change. Data of an unknown module or a newer schema is kept and
written back, and cannot be edited. Undo, saving and change events (kind
`design`) are the same for every module.

A change of design data keeps the analysis results current, because the
analysis does not read it. A new earth resistance does make them out of date.

### D3. Earth resistances come from the layout

- An earth network in a layout is locked: the backend refuses to change its
  resistance or to delete it.
- A finished solve writes the resistances with the basis *Earthing design*, as
  one undo entry (owner, 2026-12-24). If the layout changed during the
  calculation, nothing is written.
- Only the resistance matrix is stored, with a hash of the geometry and soil.
  A different hash means that the result is out of date.
- Out of the layout, a network keeps its last value with the basis *Entered*.

### D4. Library

*Replaced by [ADR 0100](0100-earthing-library-as-a-dependency.md) (2026-12-31): the package `earthing` 3.0.0 from PyPI.*

A local copy of `earthing` 2.0.3 in `gelectrical/vendor/earthing/`, changed
there and upstreamed later (owner, 2026-12-24). This replaces the package from
PyPI of ADR 0047 section 10. Its README lists the changes. Its validation
cases run with the test suite (`tests/earthing_validation/`).

### D5. Method

- Uniform soil, and each earth network at one voltage (owner, 2026-12-24:
  accepted for the first release). Two-layer soil comes later.
- Strips and rods are **line sources**, not the library's discs. With discs the
  resistance of a rod depends on the element size without settling: +31 % to
  0 % for a 16 mm rod, up to +24 % for a 100 mm rod with *smaller* elements.
  With lines it stays within about 2 % of the published formulas at any size
  from 1 m to 0.05 m. The default element size is 0.5 m.
- **Element size** (2026-12-24): a value of the layout, 0.5 m. An electrode without its own
  value gets at least about 10 elements along it (a plate or mesh: along the shorter side), so
  a short one gets smaller elements. There is no project setting: with this rule there is
  little reason to change the value. Deviation of the resistance from one with much
  smaller elements:

  | Electrode | 0.5 m only | With the rule |
  | --- | --- | --- |
  | Rod 1.2 m | +4.3 % | +1.1 % |
  | Rod 3 m | +1.4 % | +0.9 % |
  | Plate 0.3 m x 0.3 m | +3.4 % | +0.3 % |
  | Plate 1.2 m x 0.6 m | +8.3 % | +0.1 % |
  | Strip 2 m | +2.4 % | +1.1 % |
  | Mesh 10 m x 10 m | 0.0 % | 0.0 % |

  The library's validation notes ask for rod elements of 3 to 4 diameters and strip elements of
  4 to 8 widths. That holds for discs only; line sources do not need it. For plates, which
  stay discs, they ask for a fifth of the side or less, and the rule keeps to that. For a mesh,
  touch and step voltages change by about 1 % or less from 0.5 m to 0.1 m.
  A piece of a thick rod or conductor is at least 1.5 times its radius long
  ([ADR 0100](0100-earthing-library-as-a-dependency.md)).
- Every solve is repeated with elements twice as long. A change of more than
  3 % gives a warning.
- Maps are for earth currents of one fault, by superposition. The currents
  are typed, or taken from a line-to-earth fault of the last analysis with their
  angles. For this the return path model also gives the current from each earth
  network into the soil. It is an extra output; no existing result changes.

### D6. Touch voltage

It is shown within 1 m of outlines that are connected to an earth network, or
inside an *area to check*. Without such an outline it is shown everywhere,
against a chosen earth network, and the interface says so.

**Metal without a connection to earth** (owner, 2026-12-25). Before, an outline without an earth
network was left out of the check with no message. Now it is one of two:

- *Isolated metal*, the default of a fence and of equipment: the touch voltage is checked within
  1 m of it. The metal carries no current in total, so its voltage is taken as the average of the
  surface potential along the outline.
- *Not metal*, the default of a building: only for reference.

It does not change the resistances or the currents. If no outline is connected to an earth network,
the touch voltage is still shown everywhere, and isolated metal is checked as well. Equipment
that is isolated metal gives a warning, because electrical equipment must be earthed: a fault inside it can put
a much higher voltage on it.

Deviation of the average from a model with each post as an electrode 0.6 m deep
(uniform soil; the first three rows are the owner's test project, fault at Q1, T1):

| Metal | Its voltage | Highest touch voltage |
| --- | --- | --- |
| Fence, posts every 2.5 m | +1 % | +4 % |
| Fence, posts every 5 m | +7 % | +14 % |
| Equipment 2 m x 2 m on four feet | 0 % | +8 % |
| Fence 1 m outside a mesh 10 m x 10 m, posts every 3 m | +3 % | **-4 %** |
| Fence 2 m / 5 m outside it | 0 % / 0 % | +2 % / +7 % |
| Straight fence 20 m long, 2 m from the mesh | +5 % | +1 % |
| Fence that leads 30 m away from the mesh | -10 % | +12 % |
| Fence 1 m outside a mesh 30 m x 30 m with rods | 0 % | +4 % |

So the touch voltage was up to 14 % high and up to 4 % low. A result just below
the limit needs the exact model.

It is an estimate, for metal that is connected over its whole length and stands on the ground at regular
distances. For a fence with insulated sections, draw one outline for each. For an exact
value give the metal an earth network of its own, with its posts as rods.
Not covered: the voltage between two metal parts within reach of one person.

Limits: IS 3043 / IEC 61936-1 (UTp, already in the engine), IEEE 80 for 50 kg
and 70 kg with a surface layer, and ENA TS 41-24. UTp is a voltage across the
body while the map is the voltage without a person, so that comparison is on
the safe side.

**Fault duration** (owner, 2026-12-24): a layout with a chosen fault uses the time in which the
protection clears that fault, the same time as the checks E-14, E-15 and E-22 use
(`HvFaultStudy.fault_time`). If two of them use different devices for a fault, the longer time counts.
*Fault duration from: Value entered here* overrides it. Without a chosen fault the entered
value is used, 0.5 s by default. Before, the entered value was always used: 199 V in place of
76 V for a fault of 5 s in the owner's test project.

- The time is stored with the fault, as the currents are. If the present analysis has another
  one, the layout and the report say so.
- The list of faults has the worst first: UE against the permissible touch voltage for the time
  of each fault, not the highest voltage.
- IEEE 80 has no limit for more than 3 s, because its body current formula is from tests of
  0.03 s to 3 s. A longer fault gets no limit, and the interface and the report say why.

### D7. Current density of the electrodes

*Replaced by [ADR 0105](0105-current-density-at-the-metal-and-in-the-soil.md) (proposed): also at the metal in backfill, and a limit for faults that are not cleared.*

(Owner, 2026-12-25.) Above a limit the soil at an electrode dries out during the fault, and its
resistance rises.

- **Limit** for the soil resistivity and the fault duration of the layout: IS 3043:2018 clause 15.3 b),
  7.57e3/√(ρt) A/m². With the ENA limits it is ENA EREC S34 formula C2, which is 0.3 % higher. A fault that no
  protection clears has no limit, because the formula is for faults of limited duration, and the
  interface and the report say so.
- **Compared value**: the current of an electrode divided by its surface, because the formula is for this
  average. The surface is the round surface of a rod or round conductor, and both
  faces of a strip or plate, without ends and edges.
- The highest value of an element is shown too, without a limit. Current crowds at the ends and
  edges, and this value depends on the element size.
- It is worked out from the shares of the electrodes that are stored with the solution. The values of the
  elements need the solution in memory.
- Only the chosen fault is checked. If another fault of the analysis is above the limit and further
  above it than the chosen one, the *Results* panel names it.

The 3D view draws each element as the piece of the electrode it stands for (a rectangle of a strip or
plate, a round piece of a rod), not as the disc or line source of the calculation. The pieces
do not overlap, and their surface is that of the density. Colours are A/m², not A for each element, which was
larger for a longer element.

### D8. Workbench

The *Design* ribbon tab opens the workbench of the design module. The other
drawing tabs return to the single-line diagram. The document rail, bottom
panel, undo and status bar are shared.

The 3D view is drawn on a plain canvas and not with Three.js, as the plan had
proposed: the scene is simple, there is no new dependency, and WebGL in WebKitGTK
is no longer a risk.

*After the owner's review (2026-12-24):*

- The colour bands and contour lines are **shapes worked out in Python**
  (`contourpy`, BSD licence, already a dependency of Matplotlib), drawn as they are by
  the plan and the report. They were an image before.
- The summary is a panel over the drawing, as in the schematic. The *Results* tab has the
  results of the selected electrode, outline or earth network.
- Outlines are told apart by symbol, hatching and colour, the same in the plan, the
  3D view and the report. *Replaced by [ADR 0089](0089-earthing-design-display.md) (2026-12-26): a
  muted line with the symbol of the kind, a fence with marks of its posts.*
- A current that flows back out of the soil is negative. For a fault the sign is that of the
  part in phase with the fault current.
- When a calculation makes the analysis results out of date, the program asks whether to run
  the analysis, and then takes the currents of the chosen fault again.

### D8. Report

A section kind `earthing_design`, left out when the project has no layout, so
existing reports do not change. Results that are out of date are not printed.

## Not decided here

- Coupling between earth networks in the main analysis (phase B8). It changes
  results, so it has its own [ADR 0081](0081-soil-coupling-of-earth-networks.md)
  (accepted and built later).

## Alternatives considered

- **One generic key in `document.json`** for all design data: every change
  rewrites one large member, and an unknown module is harder to keep apart.
- **Store the element currents**: megabytes in each file for something worked
  out again in seconds.
- **Keep discs and choose the element size from the conductor**: the best size
  differs by type and diameter, and is very small for thin rods.

## Verification

`tests/engine/test_earthing_library.py`, `tests/engine/test_returnpath_model.py`
(currents of each earth network), `tests/services/test_earthing_design_service.py`,
`modern/e2e/earthing-design.spec.ts`. Until ADR 0100 also the validation cases of
the library (231 cases: 217 passed, 14 informational).
