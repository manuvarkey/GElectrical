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
  Prefer this over typing impedances.
- Earthing (ADR 0037): `earthing_system` on grids, generators and
  transformers (`earthing_system_mv`/`_lv` on three-winding transformers;
  *Default* = project setting `default_earthing_system`); busbar
  `earthing_system` *Inherit*, `TN-C-S` (PEN split) or `TT` (own electrode,
  `r_grid` = RA); IT sources: `imd_provided`, `z_imd_ohm`, `it_c_leak_uf`.
  Circuit breakers and fuses have `circuit_type` (Auto, final,
  distribution; overrides the class of the circuit they protect) and loads
  `supply_type` (Socket outlets, Fixed equipment) for the disconnection time.
  Source `TN-C-S` is offered on grids only (utility PEN split at the
  origin); for a PEN split downstream use TN-C at the source and TN-C-S on
  the busbar.
- Load profiles (`load_profile` field of loads and static generators) are
  used by time series analysis; manage them with `edit_load_profiles`.
- Project settings (`project` `set_settings`, pages `Information`,
  `Simulation`, `Earthing`, `Reports`, `Rules Check`) hold the analysis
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
