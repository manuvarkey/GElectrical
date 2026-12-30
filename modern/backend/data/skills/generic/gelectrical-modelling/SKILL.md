---
name: gelectrical-modelling
description: Read before editing. How GElectrical elements, ports, wires, sheets, references and fields form the pandapower network, with an edit recipe.
---

# GElectrical modelling

GElectrical draws a single-line diagram on one or more sheets. The analysis
builds a pandapower network from the drawing: every **electrical node** (a set
of connected element ports) becomes a bus; each element maps to pandapower
elements. You never create buses yourself.

## Connectivity

- Every element has **ports** (`describe_elements` with `codes` lists their
  offsets in drawing units for the vertical orientation; `get_drawing` with
  `geometry=true` lists global positions).
- Ports connect when they **coincide** or when a **wire** joins them.
  `edit_drawing` `insert` puts the element's attachment port (default port 0)
  at `x, y` and snaps it to an existing port nearby; use
  `at: {uid, port}` to attach to a known port exactly.
- `add_wire` with `from: {uid, port}` and `to: {uid, port}` draws an
  orthogonal wire between two ports. Wires are plain drawing elements.
- After edits, call `get_topology`: `unconnected_ports` should be empty except
  for intentional open ends, and each node should contain the expected members.
- **Cross references** (`element_reference`, `element_reference_box`)
  connect parts of the network across sheets: place one on each sheet and link
  them with the `link_references` op.
- **Assemblies** (`assemble`) group elements visually (panels, enclosures);
  they do not change connectivity.

## Typical radial LV structure

`element_grid` (or `element_transformer` fed by a grid, or a generator) →
protective device (`element_circuitbreaker`, `element_fuse`) → cable
(`element_line_cable`, `element_line`) → `element_busbar` → outgoing devices
and cables → loads (`element_load`, `element_single_phase_load`, motors).
Vertical elements have their input port at the top (port 0) and output at the
bottom. A busbar has `n_top` incoming and `n_btm` outgoing ports
(`changes_ports`: set them in the insert `fields` so the attachment port is
right).

## Fields

- Field values are set with insert `fields` or `set_fields {uids, values}`.
  `describe_elements` / `get_elements schema=true` give caption, type, unit,
  `choices` and `readonly`. Read-only fields are derived and are rejected.
- Units are in the field code: `length_km`, `sn_kva`, `p_kw`, `vn_kv`,
  `s_sc_max_mva`, `r_ohm_per_km`, `In` (A), `Isc` (kA). Numeric values may
  be numbers or arithmetic strings such as `"2*0.075"`.
- `ref` is the element reference shown on the drawing (for example `Q1`,
  `W3`); the `renumber` op assigns them.
- Equipment databases: `search_library` (by `uid` or element `code`) then
  `apply_library_item` copies cable, breaker, fuse, transformer and motor data.
  Prefer this over typing impedances. A library cable also changes `laying_type` if
  the present method does not suit it (`laying_methods` of the item, the first one is
  taken), so set the method that you want after that, and read back `max_i_ka`.
- Single-phase circuits: set `circuit_phases` (`A`, `B`, `C`, `A-B`, `B-C`,
  `C-A`) on the first device or line of the circuit, usually its SP, SPN or DP
  breaker. Everything below inherits it, and single-phase loads with `phase`
  *As circuit* follow. Spread the circuits over the phases. Without it, the
  load is divided over three phases or has no phase (rules V-05, V-08).
- Isolating and control transformers with one phase: `element_transformer_1ph`.
  Its primary follows the circuit above (`phase` *As circuit*). The circuit behind
  has *Two wires*: use single-phase loads with `phase` *As circuit* there, no
  other source, and no second single-phase transformer.
- Earthing (ADR 0037): `earthing_system` on grids, generators and
  transformers (`earthing_system_mv`/`_lv` on three-winding transformers;
  *Default* = project setting `default_earthing_system`); busbar
  `earthing_system` *Inherit*, `TN-C-S` (PEN split) or `TT`; IT sources:
  `imd_provided`, `z_imd_ohm`, `it_c_leak_uf`.
- Earth electrodes and neutral earthing (ADR 0043, 0047): electrodes are
  *earth networks*, a project list (listed by `get_topology`, edited with
  the `batch` tool `edit_earth_networks` {set: [{uid|ref, name, r_earth,
  notes}], delete: [uid]}; `r_earth` is the resistance to remote earth in
  Ohm, 0 = ideal earth, 10 if a new network gives none; a new network's
  `ref` is used as "$ref" in a network field of a later `insert` or
  `set_fields` in the same batch; `links` {set: [{uid?, a, b, r_ohm,
  x_ohm, name, notes}], delete: [uid]} adds or changes *earth links*,
  buried conductors between two networks that belong to no line, with an
  impedance in Ohm, never 0: for no impedance use one network; listed by
  `get_topology` as `earth_links`). `soil_couplings` there lists the networks
  that act on each other through the soil, with their transfer resistance; it
  comes from the earthing layouts and is read only. Elements
  connect to a network by its uid: busbar `earth_network` (its exposed
  parts; empty = earthed only through the protective conductors; RA at LV,
  RE above 1 kV); transformer and generator windings `neutral_network`
  and `body_network` (substation earth RE: tank and HV exposed parts,
  for a two-winding transformer also the HV earth), suffix `_mv`/`_lv` on
  three-winding transformers. `neutral_earthing` is *Isolated*, *Solid* or,
  on two-winding transformers, *Impedance* (`rn_ohm`, `xn_ohm`). Neutral on
  the RE network = *linked* (arrangement a); on its own network RB =
  separate (b). The protective conductors at the winding follow the
  system: on the neutral's network in TN, else on RE. Grids:
  `neutral_earthing` (*Isolated*, *Solid*) and `neutral_network` (RB; ideal
  for a neutral earthed at many points; counts in the grid's own zone only). A new
  element gets its own ideal RE; a copy gets copies of its networks (from
  another project too). Changing `earthing_system` with `set_fields`
  applies its preset in the same undo step: TN and TT earth an *Isolated*
  neutral (*Solid*), IT isolates a *Solid* one, TN puts a neutral on no
  network onto RE, a busbar set to `TT` gets its own electrode `RA <ref>`
  of 10 Ohm (enter the real RA); values given in the same `set_fields` win.
  Only that element changes (a new project default changes none). Two
  elements share an electrode by naming the same network. Enter each
  electrode once per node. Lines: IEC cable and custom cables `return_conductor` (*Connected at
  both ends*; *Not connected*: earth return; *Connected at source end only*
  or *load end only*: earth return for faults at the nodes, and a fault onto
  the conductor returns to its connected end). For a TT board fed from a TN
  board, connect the armour at the source end only and insulate it from the
  TT enclosure, or at the load end only with an RCD at the cable's source
  end. Bus trunking offers `return_conductor` once `width_mm` and
  `height_mm` are set. For TN-C set `cpe` of the generic line or bus trunking
  to `Neutral (PEN)`: the earth fault current then returns through the
  neutral (R0n/X0n, or Rn/Xn of the trunking). The generic line (`element_line`) offers it once
  `return_distance_mm` (D, phases to return conductor) is above 0 and R0g
  is above R. Its R0g/X0g are the loop with the return conductor alone
  (R0n/X0n: with the neutral as return, for the load flow and a PEN); D adds the earth path, and with the
  conductor not connected at both ends the earth return is worked out
  from D. With D = 0 it has no earth coupling. A line with `parallel` > 1
  has `circuit_spacing_m` (m, neighbouring circuits side by side): the
  circuits share the earth path, and their coupling through it is counted
  only when the spacing is given (0: left out, rule E-25 warns). Custom overhead lines with a
  neutral `cpe` (*Neutral (PEN)* or *None (earth return)*). A node whose
  return conductors reach no electrode and no source has no earth return
  path: its L-G current is 0. A zone fed only by isolated neutrals (IT
  first fault) also has L-G current 0 (*Isolated neutral*). RA is the
  impedance from the exposed parts at a node to earth through the return
  conductors and electrodes.
  Circuit breakers and fuses have `circuit_type` (Auto, final,
  distribution; overrides the class of the circuit they protect) and loads
  `supply_type` (Socket outlets, Fixed equipment) for the disconnection time.
  Source `TN-C-S` is offered on grids only (utility PEN split at the
  origin); for a PEN split downstream use TN-C at the source and TN-C-S on
  the busbar.
- Generators (`element_generator`): beside a grid each gives `p_mw` at the
  voltage `vm_pu`. Where no grid is connected, the largest holds the voltage,
  all share the load by `sn_mva`, and `p_mw` has no effect. A static generator
  (inverter) cannot supply a network alone.
  The smallest faults need `ik_lowest`, the lowest point of the short circuit
  curve in the alternator's data sheet (x rated current), and only for a set
  with excitation support. It is not in the library: ask the user, never guess
  it. At 0 the rules that need it are *Not checked* where only generators feed
  the fault.
- Load profiles (`load_profile` field of loads and static generators) are
  used by time series analysis; manage them with `edit_load_profiles`.
- Project settings (`project` `set_settings`, pages `Information`,
  `Simulation`, `Earthing`, `Rules Check`) hold the analysis
  options, LV voltage tolerance (`lv_tol_percent`), grid frequency, fault
  impedance, the earthing defaults and disconnection times, and rules check
  limits.

## Edit recipe

1. `get_state`; note `revision`. `describe_elements` for the element types you
   need.
2. One `edit_drawing` call per logical change, with `ref` labels for new
   elements and `"$label"` in later ops. Pass `if_revision`. Use
   `preview=true` when unsure.
3. `get_topology` and `get_elements` to verify connectivity and values.
4. `run_analysis` (`settings` such as `{"diagnostics": true, "powerflow": true,
   "sc_sym": true, "sc_gf": true}` and `rules_check: true` for a full check).
   Results are computed on a copy; the drawing does not change.
5. Read `get_messages`; fix errors before trusting results. Results become
   `stale` after any edit.
6. Tell the user what you changed and which assumptions you made. Save only
   when the user asks (`project` `save`).

See `references/elements` for the element codes.
