# Project format (`.gepro`)

Status: sections 1–3 describe the **current** file format (first written by
the legacy GTK application, read and written by `gelectrical/persistence/`
since M2); section 4 is the **current** compatibility policy
([ADR 0008](../decisions/0008-project-format-compatibility.md), accepted
2026-11-26); sections 5–6 are current in the application services since M4. The GTK application was retired in M15
([ADR 0030](../decisions/0030-gtk-retirement.md)); notes about it below are historical. Navigation: [index](../README.md) · [backend](backend.md)
· [ADR 0008](../decisions/0008-project-format-compatibility.md).

## 1. Container (current)

A `.gepro` file is a ZIP archive (written by `MainWindow.on_save` in the legacy
application, now by `gelectrical/persistence/gepro.py`):

| Member | Content |
| --- | --- |
| `document.json` | `_file_version`, `_files` (ordered member list), `proj_drawing_names`, `proj_fields`, `proj_earth_networks` (version 2) |
| `proj_drawing_page_<N>.json` | One per sheet, `N` from 0 |
| `proj_loadprofiles.json` | Load profile dictionary |

`_file_version` is `constants.PROJECT_FILE_VER = "GELECTRICAL_FILE_REFERENCE_VER_2"`
(since 2026-12-14, [ADR 0047](../decisions/0047-earth-networks.md) phase 2;
`VER_1` since 2026-12-10, [ADR 0043](../decisions/0043-earthing-inputs-and-earth-return-path.md)).
`VER_0` (release v1.1) and `VER_1` files are read and migrated on load
(section 4.1); loading rejects other values. JSON is written with `indent=2`, without an
explicit encoding argument to `json.dumps` (ASCII escapes are used).

## 2. Documents (current)

### `document.json`

```json
{
  "_file_version": "GELECTRICAL_FILE_REFERENCE_VER_2",
  "_files": ["proj_drawing_page_0.json", "proj_drawing_page_1.json", "proj_loadprofiles.json"],
  "proj_drawing_names": ["proj_drawing_page_0.json", "proj_drawing_page_1.json"],
  "proj_fields": {
    "Information": {"project_name": {"value": "PROJECT", "type": "str"}, "...": {}},
    "Simulation": {"...": {}},
    "Earthing": {"...": {}},
    "Rules Check": {"...": {}}
  },
  "proj_earth_networks": [
    {"uid": "N1", "name": "RE T1", "r_earth": 1.0, "basis": "Entered", "notes": ""}
  ]
}
```

`r_earth` is in Ω: 0 is an ideal earth. Clipboard text and blocks carry no
earth networks: pasted elements are connected to none
([ADR 0085](../decisions/0085-reusable-blocks.md)). Reusable blocks are files of
their own (`gelectrical-block`, JSON, ADR 0085 D3), not part of a project.

Only `value` and `type` are stored per field (`misc.get_fields_trunc`). On load,
`misc.update_fields_dict` copies values onto the current default definitions
**only when the key exists and the type matches**; unknown keys are ignored and
missing keys keep defaults. This is the de facto migration mechanism. A stored
setting that no longer exists is left out (`export_results`, unused since
[ADR 0083](../decisions/0083-report-tab-and-separate-exports.md)).

### Drawing page

```json
["DrawingModel", {
  "fields": {"name": {"value": "Sheet 1", "type": "str"}, "page_size": {"value": "A3", "type": "str"}, "...": {}},
  "elements": [
    {"code": "element_busbar", "x": 152.0, "y": 432.0, "orientation": "vertical",
     "ports": [[17, 0], [1, 4], [17, 4], [33, 4]],
     "fields": {"ref": {"value": "B1", "type": "str"}, "...": {}}},
    {"code": "element_wire", "x": 160.0, "y": 512.0, "orientation": "vertical",
     "ports": [[0.0, 0.0], [0.0, 4.0]], "points": [[160.0, 512.0], [160.0, 544.0]], "fields": {}},
    {"code": "element_assembly", "x": 142, "y": 374, "orientation": "vertical", "ports": [[0, 0]],
     "element_rect_width": 350, "element_rect_height": 149,
     "children_codes": [[0, 4], [0, 5], [0, 16]], "fields": {"...": {}}}
  ]
}]
```

- Coordinates are drawing units (points at 100 % zoom). Port offsets are in grid
  multiples of `misc.M = 8` units; the snap grid is `GRID_WIDTH = 16` units.
- Element identity is the index in `elements`. Assemblies reference children by
  `[page, index]`.
- `element_display_node` overlay elements are never saved.
- Protection and damage curve fields (`pcurve_l`, `pcurve_g`, `dcurve`) store
  complete curve definitions, including **expression strings**, in the field
  value (several kilobytes per breaker).
- A line protection curve (`pcurve_l`) may also hold a `let_through` block,
  the maker's short-circuit data of the device (let-through I²t, cut-off peak,
  fuse pre-arcing I²t, Icw, Ii min; [ADR 0059](../decisions/0059-let-through-data-and-short-circuit-selectivity.md)).
  It comes with the library curve file and is kept as it is; a value without
  it is a device without data. Format in `gelectrical/core/shortcircuitdata.py`.
- A `pcurve_l` applied from the library also holds `library`, the name of its curve
  file (`mcb_legrand/params_c.json`), by which the makers' selectivity tables know the device
  ([ADR 0079](../decisions/0079-maker-selectivity-tables.md)). Additive: without it no table is used.
- Cross-sheet connectivity is defined by equal `ref` values on
  `element_reference`/`element_reference_box` elements.

### `proj_loadprofiles.json`

`{"load_prof_1": ["Flat", [{"mode": 1, "title": "Default", "xval": [0, 23], "yval": [1, 1]}]], ...}`
— key → `[title, [graph models]]`; `mode` uses `GRAPH_DATATYPE_*`.

## 3. Load and save behaviour (current)

- Sheets are loaded in `_files` order, filtered by the `proj_drawing_page_`
  prefix (not by `proj_drawing_names`).
- Each element is instantiated from the registry by `code`, then `set_model`
  copies values with `model_loading = True` and calls `set_model_cleanup()`
  (usually `calculate_parameters()`).
- Derived field state (selection lists, enabled flags) is recomputed, not read.
- The legacy GTK app overwrote the target file directly. The services
  (M4) save atomically, see section 6.

## 4. Compatibility policy (current)

1. **Every existing `.gepro` must open** in the modern application and produce
   the same canonical model and engineering results (see
   [regression baseline](../migration/regression-baseline.md)), where those
   results were right. A result that was wrong may change to the right one
   on load, through a migration, with an ADR and before/after values (owner,
   2026-12-18).
2. **Additive changes keep the current file version.** New optional keys
   (for example element `uid`) may be written without a version bump when the
   loader treats a missing key as its default and files without the key load
   with identical results. `test_saved_file_opens_in_legacy_loader_with_same_model`
   in `tests/services/test_services.py` checks that a saved file reloads to
   the same model as the original.
3. **Breaking changes require a new version** (the next is
   `GELECTRICAL_FILE_REFERENCE_VER_2`), a migration function in
   `gelectrical/persistence/migrations.py` (as `migrate_v0_to_v1`, section 4.1),
   tests on all sample files and an ADR. Old versions stay loadable indefinitely.
   The reference for migrations is the last release, v1.1 (2023-10-16,
   `VER_0`; owner, 2026-12-14): files saved by a released version must
   open. `VER_1` and later versions written only by development builds are
   steps of the migration chain, not references of their own.
4. Element `code`s are permanent. A renamed class keeps its `code`; a retired
   element keeps a loader that maps it to a replacement with documented semantics.
5. Field codes and value semantics are permanent. A changed meaning requires a
   new field code plus migration.
6. Migration and backward compatibility code lives only in the loader
   (`gelectrical/persistence/`; owner, 2026-12-26). Its function
   `current_form` takes stored data of any version, of a file or a block, and
   returns the current form. Elements, the project model, solvers, rules, services and UI know only the current
   form: no version checks and no stand-ins for old fields there.
7. Unknown element codes or fields are preserved on round trip where possible
   and reported, never silently dropped.

### 4.1 Migrations (current)

| From | To | Where | What changes |
| --- | --- | --- | --- |
| `VER_0` | `VER_1` | `gelectrical/persistence/migrations.py` | Earthing inputs ([ADR 0043](../decisions/0043-earthing-inputs-and-earth-return-path.md) section 7): busbar `r_grid` becomes `earth_electrode`/`r_electrode`; grid `r_b` becomes `neutral_earthing`/`rb_ohm`; sources get `neutral_earthing`, `neutral_body`, `re_earth`/`re_ohm`, `rb_earth`/`rb_ohm`; a busbar electrode at a source node moves to the source (RE, or grid RB); cables get `return_conductor`; custom line `cpe` values *Neutral (PEN)* / *None (earth return)* and `bonding` dropped |

| `VER_1` | `VER_2` | `gelectrical/persistence/migrations.py` | Earth networks ([ADR 0047](../decisions/0047-earth-networks.md) section 8): `document.json` gets `proj_earth_networks`, a list of `{uid, name, r_earth, basis, notes}` (uids `N1`, `N2`, ... in page and element order). Each transformer and generator winding gets a network `RE <ref>` (from `re_earth`/`re_ohm`) and, if *Separate*, `RB <ref>`; its fields `neutral_network` and `body_network` (suffix `_mv`/`_lv` on three-winding transformers) name them. Where its protective conductors are earthed follows from the earthing system (TN: the neutral's network; otherwise RE); a stored `pe_network` (development builds of version 2) is ignored. A busbar *Local electrode* becomes a network `RA <ref>` named by `earth_network`. A grid gets a network `RB <ref>` named by `neutral_network` (ideal; RB for *Electrode*, which becomes *Solid*; also run on version 2 files whose grids still have `rb_ohm`). `neutral_body`, `re_earth`, `re_ohm`, `rb_earth`, `rb_ohm` and `earth_electrode`, `r_electrode` are removed |

| any | `VER_2` | `gelectrical/persistence/migrations.py` `migrate_line_data` for every version | Line data ([ADR 0056](../decisions/0056-line-data-temperature-armour-return-and-defaults.md)): a generic line (`element_line`) without a field added or given a new default there gets its earlier value (`r_temp_degree` 20, `return_distance_mm` 0, the earlier defaults); a generic line that still holds an IS 7098-2 A2XFY library cable with the old values gets the corrected armour return (R0n, R0g), armour rating, `r_temp_degree` 90, 90/250 °C, Al, XLPE/EPR and C0 = C. A cable drawn as *Line (Custom Geometry)* that still has the 70/200 degC of a bare conductor gets the temperatures of its insulation ([ADR 0099](../decisions/0099-results-that-could-be-wrong.md)). A *Cable (IEC)* gets the present texts of two choices: soil thermal resistivity 0.8 becomes 0.7 ([ADR 0034](../decisions/0034-calculation-corrections-c1-c4.md)), and `>8` circuits in a group becomes 9, except for the single layers that still have `>8`. Works from the stored values, so current files are unchanged |

| any | `VER_2` | `gelectrical/persistence/migrations.py` `migrate_element_defaults` for every version | *Phase* of the single phase loads, motors and static generators ([ADR 0086](../decisions/0086-multiphase-zone-solver.md) D5): the default is now *As circuit*, so an element stored without the field gets *A*, the default it was saved with. The new field *Circuit phases* needs no migration: a missing one is *Inherit*, which gives three phases. A transformer stored without its system voltages gets them from its rated voltages. The element `element_transformer_1ph` (stage 5) is new and needs no migration: older versions of the program cannot read a file that has it |

| any | `VER_2` | `gelectrical/persistence/migrations.py` `migrate_load_profiles` for every version | An element whose `load_profile` is no profile of the project gets the first one of the list: the value 0 of generators and motors in older files, or the name of a deleted profile. The first one was used for them before, so the results stay |

The chain runs on load, in the order of `current_form`: `migrate_v0_to_v1`
rewrites the stored element fields of a `VER_0` file, and `migrate_v1_to_v2`
turns the earthing inputs of `VER_0` and `VER_1` files into networks. Then
`migrate_line_data`, `migrate_element_defaults`, `migrate_earthing_design` and
`migrate_load_profiles` run on every file. Last, `finish_v0_to_v1` moves source busbar electrodes of a
`VER_0` file (the source's RE network takes the resistance). It needs the nodes
of the network, so it loads the data, which has the current form by then, into
a project of its own; its changes go into the stored data. `load_stored` in
`persistence/gepro.py` then gives the result to the project. Saving writes `VER_2`, the format of the next
release; versions step from release to release, so development changes
before that release join the chain without a new version (owner,
2026-12-18).

## 5. Additive keys (current since M4)

| Key | Location | Purpose |
| --- | --- | --- |
| `uid` | each element, each drawing page object | Stable identity for commands, MCP and the frontend |
| `children_uids` | `element_assembly` | Robust assembly membership; `children_codes` kept for legacy readers |
| `app` | `document.json` | `{"name": "GElectrical", "version": "...", "saved_by": "modern"}` provenance |
| `proj_earth_links` | `document.json` | Earth links between earth networks ([ADR 0047](../decisions/0047-earth-networks.md) phase 3c): a list of `{uid, name, a, b, r_ohm, x_ohm, notes}`, `a` and `b` network uids, impedance in Ω (never 0). Written only when there is a link; a missing key is no link. A link whose networks are not listed, that joins a network to itself or has no impedance is left out on load |
| `proj_report` | `document.json` | Report definition (cover fields, paper, ordered sections; [ADR 0031](../decisions/0031-report-definition-and-settings-refresh.md); report `font`, `graph_font`, and `tables` and `options` of a section, [ADR 0032](../decisions/0032-report-font-boq-tables-and-number-format.md), [ADR 0071](../decisions/0071-report-schedules-drawings-and-shared-overlay-layout.md)). Written only when it differs from the default report, then in full; a missing section is added at its place in the default order. One that cannot be read gives the default report and is kept as stored until the user changes the report settings. The field page `Reports` of older files is ignored |

*Additive member (current, [ADR 0080](../decisions/0080-earthing-design-module.md)):*
`proj_design_<module>.json`, one for each design module that has data:
`{"module", "schema", "data"}`. The first is `proj_design_earthing.json`, with
`data` `{"layouts": [...]}`; its records are described and checked in
`gelectrical/design/earthing/layout.py`. Earth currents of a layout are numbers
(A), or `[re, im]` when they were taken from a fault; `fault` then names it, with its
duration `t_s` and `basis`. An outline without a network is isolated metal or only for reference (`isolated`); a file
without this key gets the default of its kind. The soil of a layout (`soil`) is `Project value`, `Own value` (`rho`) or `Two layers` (`rho_upper`,
`rho_lower`, `layer_depth`; [ADR 0102](../decisions/0102-earthing-soil-in-two-layers.md)); a file without these gets their defaults, and its results do not change.
`measurements` of a layout holds the readings of its soil (`values`, `readings`, `used`;
[ADR 0103](../decisions/0103-earthing-soil-measurements.md)); a file without it has none, and a reading that is not valid is left out.
With two soil layers `layers` of the solution holds the current and surface of each electrode in each layer; without it the solution is out of date
([ADR 0102](../decisions/0102-earthing-soil-in-two-layers.md) D3). The schema is 2 since the backfill of electrodes
([ADR 0104](../decisions/0104-earthing-backfill.md)): `backfill` (`None`, `Bentonite`, `Concrete`, `Own value`), `bentonite_rho`, `concrete_rho`, `backfill_rho` (Ω·m, 0 is not given),
`hole_diameter`, `trench_width`, `trench_height` (mm), `pit_width`, `pit_height`, `pit_thickness` (m). `alone` of the solution holds the resistance of each electrode with backfill as if it were the
only one, with and without it. `density_limit` is the standard of the current density (`IS 3043`, `ENA EREC S34`, `IEEE 142`;
[ADR 0105](../decisions/0105-current-density-at-the-metal-and-in-the-soil.md) D7); a layout without it gets `ENA EREC S34` with the limits of ENA TS 41-24, else `IS 3043` (`migrate_earthing_design`). A file of schema 1 has no backfill, and its results stay valid. A file without designs has no such
member. A member of an unknown module or of a newer schema is kept as stored.
Program versions before the module ignore the members and drop them on save.

*Additive fields (current):* the project field `drawing_field_logo`
(Information page, type `image`: an embedded PNG, JPEG, GIF, WebP or safe
SVG `data:` URL up to 384 KiB, checked by `gelectrical/core/logo.py`) holds
the logo of the report cover; the program *Defaults* page has the same
field for new projects. Files without it load with no logo; older versions
ignore it.

*Current (M4):* the services write the first three keys
(`modern/backend/document.py`, `storage_model`); files without them get new
`uid`s on open. The legacy GTK app (retired in M15) ignored them and dropped them when it saved.
`tests/services/test_services.py` checks that a saved file reloads to the
same model as the original.

*Additive key (current, ADR 0059):* `let_through` inside a `pcurve_l` field
value. Written only when the curve file had it; older versions keep it in the
stored value without using it, and files without it load as before.

Curve definitions stay embedded in element fields (owner decision Q8,
2026-11-26). They are evaluated with the safe evaluator from M3
([ADR 0011](../decisions/0011-safe-expressions.md)).

## 6. Save procedure (current in the services since M4)

1. Serialize all members in memory and validate the result by re-reading it.
2. Write to a temporary file in the target directory, flush and `fsync`.
3. Keep the previous file as `<name>.gepro.bak` (configurable count).
4. Atomically replace the target (`os.replace`).
5. Write JSON as UTF-8 with explicit `encoding='utf-8'` when reading/writing
   member streams.
6. Report failures without modifying the existing file.

*Current (M4):* `persistence.write_gepro(..., atomic=True, backup=True)`
implements steps 1–6 with one backup (`<name>.gepro.bak`); the legacy GTK
save (retired in M15) wrote in place.

Recovery checkpoints (autosave of the working document to the user data
directory) follow GEstimator's model and are planned in milestone M9.
