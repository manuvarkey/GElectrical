# Backend protocol and services

Status: **current** (milestone M4, 2026-11-27). Design and rationale:
[backend architecture](backend.md) sections 3–8,
[ADR 0003](../decisions/0003-backend-transport.md),
[ADR 0008](../decisions/0008-project-format-compatibility.md),
[ADR 0009](../decisions/0009-undo-transactions.md),
[ADR 0019](../decisions/0019-service-layer-implementation.md).
Navigation: [index](../README.md) · [architecture overview](../../ARCHITECTURE.md).

The headless backend lives in `modern/backend/` and imports the engine
(`gelectrical`), never GTK. The Tauri shell and the Vue app use it since M9
(through the sidecar, or the Vite dev bridge in a browser,
[ADR 0021](../decisions/0021-desktop-vertical-slice.md)); the MCP server
(M13) will use the same methods.

```bash
pixi run backend                         # python -m modern.backend (JSON Lines on stdin/stdout)
pixi run python -m modern.backend --print-methods
pixi run python -m modern.backend --write-schemas modern/backend/schemas
pixi run -e test test-services           # service, undo-label, baseline and protocol tests
```

## 1. Process and transport

- One request per line on stdin, one response or event per line on stdout,
  UTF-8 JSON. Diagnostics go to stderr and to
  `<user data>/logs/gelectrical-backend.log` (rotating, feature A22;
  `--no-log-file` disables it). File descriptor 1 is redirected to stderr at
  start-up, so library prints (pandapower diagnostics) never reach the
  protocol stream.
- Requests are queued to the **owner thread** as they arrive; several may be
  outstanding and responses can arrive out of order. Match them by `id`.
- `shutdown` answers `true` and exits; end of input also exits. Pending
  requests are answered first.
- `GELECTRICAL_USER_DATA_DIR` overrides the user data directory (program
  settings `settings.ini`, user library `database/`, logs).

## 2. Envelope

| Message | Shape |
| --- | --- |
| Request | `{"id": "r-17", "session": "main", "method": "drawing.move", "params": {...}}` (`session` optional: the active session) |
| Response | `{"id": "r-17", "result": ...}` |
| Error | `{"id": "r-17", "error": {"code", "message", "field"?, "details"?}}` (`id` is `null` when the request id could not be read) |
| Event | `{"event": "changed" \| "progress" \| "job_finished" \| "session_closed" \| "mcp_status", ...}` (no `id`) |

Error codes: `INVALID_REQUEST` (malformed request, unknown method or
parameter, wrong parameter type), `VALIDATION_ERROR` (well-formed but not
allowed, for example a read-only field or a value outside a selection
list), `NOT_FOUND`, `STALE_REVISION`, `CONFLICT`, `FILE_ERROR`, `JOB_ERROR`,
`CANCELLED`, `BACKEND_ERROR` (unexpected failure; details in the log).

Limits: 2,000,000 characters per line, 100 characters per id, 10,000 items
per array or object, nesting depth 64, 32 sessions.

JSON Schemas of the envelope and DTOs are in
[`modern/backend/schemas/`](../../modern/backend/schemas/) (generated from
`modern/backend/schemas.py`; `tests/services/test_schemas.py` checks that
they are current and that service output conforms). Non-finite floats are
sent as `null`.

## 3. Sessions, revisions and commands

- The runtime starts with session `main` holding a new project.
  `session.create`, `session.activate`, `session.close` and `session.list`
  manage further documents; sessions share nothing.
- Elements and sheets are addressed by `uid` (UUID4). Files keep positional
  references and gain additive `uid` keys on sheets and elements,
  `children_uids` on assemblies and an `app` provenance key in
  `document.json` (ADR 0008; file version unchanged). Files without `uid`s
  get new ones on open.
- **Commands** (kind `command` below) follow the contract of
  [backend §5](backend.md#command-contract): validation before any change,
  one transaction, one history entry, `revision + 1`, a `changed` event, full
  rollback on failure. Generic parameters: `preview` (run, report, roll back)
  and `if_revision` (`STALE_REVISION` when the session moved on). Result:
  `{"value", "changes", "label", "revision", "preview"}`. A command that
  changes nothing records nothing (`label: null`).
- `changed` event: `{"event": "changed", "session", "revision", "changes":
  [{"kind", "uids"?}], "source", "dirty", "label"?}` with kinds `document`,
  `project`, `loadprofiles`, `sheet`, `sheet_removed`, `element_added`,
  `element`, `element_removed`, `analysis`, `saved`. `source` is `desktop`
  or `mcp` (M13: MCP tools call the same services with `source="mcp"`);
  `label` is the undo label of a command, undo or redo (`AI: ...` for MCP
  commands).
- `mcp_status` event (M13): the MCP listener state of `mcp.status` without
  the connection token, sent on start, stop, settings changes and after each
  MCP tool call.
- `history.undo` / `history.redo` restore snapshots (ADR 0009; default 200
  entries). `project.new` and `project.open` clear the history, as today.
- `project.save` / `project.save_as` write atomically (temporary file,
  re-read check, `fsync`, `os.replace`) and keep the previous file as
  `<name>.gepro.bak`. A failed save leaves the file untouched.
- Numeric field values may be sent as numbers or as arithmetic text, which
  is evaluated by `core.expressions.evaluate_numeric` (ADR 0011).

## 4. Analysis and exports (jobs)

`analysis.start` returns `{"job", "status": "queued", ...}` at once. The job
runs the legacy pipeline on a copy of the committed snapshot on the job
thread; `progress` events report `stage` (`prepare`, `base_model`,
`power_model`, `diagnostics`, `powerflow`, `sc_sym`, `sc_gf`, `results`,
`rules_check`) and `fraction`; `job_finished` reports `status` (`finished`,
`failed` with a `JOB_ERROR`, `cancelled`). Cancellation is cooperative
between stages. Results are stored per session with their revision and are
reported `stale` after any change. Optional `settings` are first saved into
the project's Simulation settings, as the legacy analysis dialog does (owner
decision 2026-11-27); when they change this is one undo entry `Update
analysis settings` and the run uses the new revision. The live document never receives node display
elements (E09 *Changed*): `analysis.results` returns result fields per
element `uid`, a node overlay (node key `N[uid:port|...]`, members, port
positions, results), diagnostics and rules-check messages with `uids`.
A result graph of a time series has `statistics`, the minimum, mean and
maximum of each curve as numbers; the text in its `value` is for display only.

Exports are jobs too and never change the project. Analysis-based exports
need current results. A run writes no files: each output has its own export,
and `export.all` writes all of them into a folder
([ADR 0083](../decisions/0083-report-tab-and-separate-exports.md)).

### Scenes and recent projects (M9)

- `drawing.scene(sheet, results?)` returns the sheet as display data in the
  M7 scene format (`gelectrical/symbols/scene.py`: symbol paths, laid-out
  labels, frame, junctions, `stroke_widths`) with element ids equal to uids.
  With `results: true`, `overlay` lists the node display elements of the
  analysed copy (ids are node keys, as in `analysis.results`) while the
  results are current, otherwise `null`.
- `project.open` and `project.save_as` put the file first in the recent
  projects list (`recent.json` in the user data directory, 10 entries).
  `recent.list` reports `{path, name, exists}`; `recent.remove` drops one.

### Editing helpers (M10)

- `drawing.floating_scene(sheet, code | text, orientation?, attachment_port?, fields?)`
  returns what an insert (`code`) or a paste (`text`) would place: scene
  entries with the attachment port at (0, 0), built with the engine's
  `ElementGroup` like the legacy floating model, `port_count`, `rotatable`
  (single element) and, for `code`, the new element's `values` and
  `field_schema` (insert-time properties are the fields with `floating`).
  It changes nothing.
- With `fields`, `drawing.insert` updates the element's symbol before the
  attachment port is taken, so a busbar's port count from `n_top`/`n_btm`
  is placed as previewed (ADR 0022). `drawing.paste` accepts `orientation`.
- `catalog.icons` returns the palette icons (SVG text by file name).

## 5. Undo labels (legacy action → service command)

Each command gives its label itself: a fixed one in
`@command(name, label='...')`, one that names a field or a number by
setting `ctx.label` ([ADR 0109](../decisions/0109-undo-by-snapshots-only.md)).
A label is a verb and what it changes, in the words of the screens: the caption
of a field, *sheet*, the names of buttons. It has no indexes and no
coordinates. `common.change_label` and `common.elements_text` make the texts
that depend on the change. `tests/services/test_undo_labels.py` checks the
label, one entry, the resulting document (equal to that of the engine
methods), undo and redo. An MCP call with one command shows its label with
`AI: ` in front.

| Action | Service command | Undo label |
| --- | --- | --- |
| Edit a property | `drawing.set_fields` (one field) | `Change <caption> of <element name>`, `Change <caption> of <n> elements` |
| Edit several properties at once | `drawing.set_fields` (several fields) | `Change <n> fields of <element name>`, `Change <n> fields of <n> elements` |
| Insert from palette | `drawing.insert` | `Insert element` |
| Paste, place a block | `drawing.paste` | `Insert element`, `Insert <n> elements` |
| Delete | `drawing.delete` | `Delete element`, `Delete <n> elements` |
| Move | `drawing.move` | `Move element`, `Move <n> elements` |
| Rotate | `drawing.rotate` | `Rotate element` |
| Draw or change a wire | `drawing.add_wire`, `drawing.edit_wire` | `Draw wire`, `Change wire` |
| Group, also into an existing group | `drawing.assemble` | `Group elements` |
| Ungroup | `drawing.ungroup` | `Ungroup elements` |
| Renumber | `drawing.renumber` | `Renumber elements` |
| Link references | `drawing.link_references` | `Link references` |
| New / delete / reorder sheet | `drawing.add_sheet`, `drawing.remove_sheet`, `drawing.reorder_sheet` | `Add sheet`, `Delete sheet`, `Move sheet` |
| Sheet properties | `drawing.set_sheet_fields` | `Change <caption> of sheet`, `Change <n> fields of sheet` |
| Project, report, analysis settings | `project.set_settings`, `report.set_definition`, `analysis.start` | `Change project settings`, `Change report settings`, `Change analysis settings` |
| Load profiles, earth networks | `loadprofiles.set`, `earthnetworks.set` | `Change load profiles`, `Change earth networks` |
| Load values from database | `library.apply` | `Load from database` |
| Protection or damage curve | `protection.set_parameters`, `protection.load_curve_file` | `Change <caption of the curve> of <element name>` |
| Earthing layouts | `earthing_design.add_layout`, `remove_layout`, `set_layout` | `Add earthing layout`, `Delete earthing layout`, `Change earthing layout` |
| Electrodes, outlines and lines | `earthing_design.add`, `set`, `delete`, `move`, `copy` | `Add to earthing layout`, `Change earthing layout`, `Delete from earthing layout`, `Move in earthing layout`, `Copy in earthing layout` |
| Earth networks of a layout | `earthing_design.add_network`, `remove_network` | `Add earth network to layout`, `Remove earth network from layout` |
| Soil measurements, currents of a fault | `earthing_design.set_measurements`, `use_measurements`, `use_fault` | `Change soil measurements`, `Use soil measurements`, `Use earth currents of a fault` |
| Calculate a layout | `earthing_design.solve` | `Calculate earth resistances of <layout name>` |
| AI call with several operations | MCP | `AI: Change drawing (<n> operations)`, also `earthing layout` or `project` |

Fields that follow from a change (an earthing preset, the line data of a new
type) do not count in the label: it names what the user changed.

Differences from the legacy application (move and clear results approved by
the owner 2026-11-27, [ADR 0019](../decisions/0019-service-layer-implementation.md)):

- **Move:** the legacy drag deletes one element and re-inserts a copy at the
  end of the list (two entries). `drawing.move` moves elements in place, keeps
  their order and identity and is one entry; moving an assembly moves its
  children.
- **New commands:** `drawing.rotate`, `drawing.edit_wire`, and several fields
  in one `drawing.set_fields` or `drawing.set_sheet_fields`.
- **No-op commands** record no entry (the legacy stack records one).
- **Clear results** is not a document change in the services (results are
  not in the document), so it has no undo entry.
- **Analysis settings** passed to `analysis.start` are saved with the undo
  entry `Change analysis settings` (the legacy dialog wrote them without an
  undo entry).
- **Undo of a delete** restores elements at their positions; the legacy undo
  of deleting element 0 re-appends it at the end of the list.

## 6. Methods

Generated from the service registry
(`python -m modern.backend --print-methods`); kinds: `query` (read-only),
`command` (contract above), `session` (session-level actions and jobs),
`runtime` (no session).

<!-- BEGIN GENERATED METHOD TABLE -->
| Method | Kind | Parameters | Summary |
| --- | --- | --- | --- |
| `analysis.cancel` | session | `job` | Cancel a job (between stages) |
| `analysis.clear` | session | - | Clear stored results (not a document change; nothing to undo) |
| `analysis.job` | session | `job` | State of a job (with its result once finished) |
| `analysis.overlay` | query | - | Results that can be shown over the drawing (ADR 0067), each with the limit it is judged by. |
| `analysis.results` | query | `uids?`, `nodes?` | Result fields per element uid, node overlay, diagnostics and rules messages |
| `analysis.rules_check` | session | - | Run the electrical rules check on the stored results (job) |
| `analysis.settings` | query | - | Values of the analysis settings dialog (E01): the project's Simulation settings and the power flow methods |
| `analysis.start` | session | `settings?`, `rules_check?` | Start an analysis job; returns the job id at once. |
| `analysis.status` | query | - | Summary of the stored results (``null`` if none) and running jobs |
| `blocks.delete` | query | `id` | Delete a block of the user library. Elements placed from it stay |
| `blocks.get` | query | `source`, `id` | Clipboard text of a block, to be placed with ``drawing.paste`` |
| `blocks.list` | query | - | Blocks of the user (``source`` user), then the bundled ones, by category and name. The options of the ``variants`` of a block select one, whose ``id`` is used by the other methods; ``error`` says why a file cannot be used |
| `blocks.save` | query | `uids`, `name`, `category`, `description?` | Save elements of one sheet as a block of the user library; an assembly brings its elements. The project is not changed |
| `catalog.element_type` | runtime | `code` | One element type with field schemas and ports |
| `catalog.element_types` | runtime | `advanced?` | Placeable element types in palette order (advanced elements on request) |
| `catalog.icons` | runtime | - | SVG text of the palette icons by file name (``icon`` of an element type) |
| `catalog.images` | runtime | `names` | SVG text of selection list images (``selection_images`` of field schemas) by file name; unknown names are left out |
| `drawing.add_sheet` | command | `copy_from?`, `preview?`, `if_revision?` | Append a sheet; fields copied from ``copy_from`` (default: first sheet) |
| `drawing.add_wire` | command | `sheet`, `points`, `preview?`, `if_revision?` | Add a wire; points snap to nearby ports, otherwise to the grid |
| `drawing.assemble` | command | `uids`, `preview?`, `if_revision?` | Group elements of one sheet into an assembly (an assembly in the selection is extended) |
| `drawing.connectivity` | query | - | Electrical nodes as sets of (element uid, port) with port positions |
| `drawing.copy` | query | `uids` | Clipboard text (versioned JSON) of elements of one sheet |
| `drawing.delete` | command | `uids`, `preview?`, `if_revision?` | Delete elements |
| `drawing.earthing` | query | - | Earthing systems of the document from the topology only, without an analysis (ADR 0037). |
| `drawing.edit_wire` | command | `uid`, `points`, `preview?`, `if_revision?` | Replace the points of a wire |
| `drawing.element` | query | `uid` | One element with values, field schemas and derived field state |
| `drawing.floating_scene` | query | `sheet`, `code?`, `text?`, `orientation?`, `attachment_port?`, `fields?` | Scene of the element (``code``) or clipboard elements (``text``) about to be inserted, with the attachment port at (0, 0), as the legacy floating model (preview only; nothing changes). For ``code``, ``values`` and ``field_schema`` are the new element's fields (insert-time properties) |
| `drawing.hit_test` | query | `sheet`, `x`, `y`, `size?` | Element and port around a drawing coordinate (selection helper) |
| `drawing.insert` | command | `sheet`, `code`, `x`, `y`, `orientation?`, `attachment_port?`, `fields?`, `preview?`, `if_revision?` | Insert an element; its attachment port goes to (x, y), snapped to a nearby port or the grid. A source starts with the neutral earthing its earthing system needs, unless ``fields`` gives one |
| `drawing.link_references` | command | `uid`, `targets`, `copy_titles?`, `preview?`, `if_revision?` | Link a cross-reference element with reference elements on other sheets |
| `drawing.move` | command | `uids`, `dx`, `dy`, `preview?`, `if_revision?` | Move elements by (dx, dy) in place; moving an assembly moves its children |
| `drawing.paste` | command | `sheet`, `text`, `x`, `y`, `orientation?`, `attachment_port?`, `preview?`, `if_revision?` | Insert elements from clipboard text (validated JSON, never executed) |
| `drawing.remove_sheet` | command | `sheet`, `preview?`, `if_revision?` | Remove a sheet (not the first one, as in the legacy app) |
| `drawing.renumber` | command | `mode`, `uids?`, `preview?`, `if_revision?` | Renumber element references: All, New elements only, Selected elements only |
| `drawing.reorder_sheet` | command | `sheet`, `index`, `preview?`, `if_revision?` | Move a sheet to a new position |
| `drawing.rotate` | command | `uid`, `preview?`, `if_revision?` | Toggle orientation of a placed element about its first port |
| `drawing.scene` | query | `sheet`, `results?` | Vector scene of a sheet for display: symbol paths, laid-out labels, frame and junctions (``results`` adds the node markers of current analysis results) |
| `drawing.selection` | query | `uids` | Common properties of several elements of one type (legacy multiple selection): the first element's field schemas and values; ``mixed`` lists the fields whose values differ (shown as multiple values). ``common`` is false when the elements differ in type or include a wire. |
| `drawing.set_fields` | command | `uids`, `values`, `preview?`, `if_revision?` | Set field values of one element or of several elements of one type |
| `drawing.set_sheet_fields` | command | `sheet`, `values`, `preview?`, `if_revision?` | Set sheet fields (name, page size, title block) |
| `drawing.sheet` | query | `sheet`, `detail?` | Sheet fields, page size and elements (``detail`` adds field schemas) |
| `drawing.sheets` | query | - | Sheets in order |
| `drawing.ungroup` | command | `uid`, `preview?`, `if_revision?` | Remove an assembly; its children stay |
| `earthing_design.add` | command | `layout`, `electrodes?`, `outlines?`, `lines?`, `preview?`, `if_revision?` | Add electrodes ``{type, network, values, points}``, outlines ``{kind, name, network, isolated, points}`` and lines of the voltages along them ``{name, points}`` (two points, A and B); returns their uids |
| `earthing_design.add_layout` | command | `name?`, `copy_from?`, `preview?`, `if_revision?` | Add a layout and return its uid. A copy has the electrodes and outlines of ``copy_from`` on new earth networks, because an earth network is in one layout only |
| `earthing_design.add_network` | command | `layout`, `network`, `preview?`, `if_revision?` | Add an earth network of the project to a layout. Its resistance is then worked out by the layout |
| `earthing_design.copy` | command | `layout`, `uids`, `dx`, `dy`, `network?`, `preview?`, `if_revision?` | Copy electrodes, outlines and lines by (dx, dy) in metres, optionally to another earth network of the layout; returns the new uids |
| `earthing_design.delete` | command | `layout`, `uids`, `preview?`, `if_revision?` | Delete electrodes, outlines and lines |
| `earthing_design.faults` | query | `layout` | Earth faults of the last analysis with the currents that the earth networks of the layout lead into the soil, the worst first: the highest earth potential rise against the permissible touch voltage for the time the fault lasts (``duration``, ``basis``). ``voltages`` are worked out with the resistances of the layout, so they include the effect of the networks on each other (None before the calculation). ``density``: highest average current density of an electrode ``{value, limit, ok}`` (A/m²), None if the calculation is not up to date. ``worse_density``: node of a fault above the limit of the current density, and further above it than the chosen fault of the layout, or None |
| `earthing_design.layout` | query | `layout` | One layout with its electrodes and their shapes, outlines, earth networks, result and limits |
| `earthing_design.layouts` | query | - | Layouts of the project in order, and the earth networks that can still be added to one |
| `earthing_design.map` | session | `layout`, `kind`, `currents?`, `network?` | Surface potential, touch or step voltage over the plan (job), for ``currents`` ``{network uid: A}`` or those of the layout. The result has ``values`` as Base64 of little-endian float32 rows from y0 upwards, NaN where there is no value; ``bands`` and ``lines`` with SVG paths (mm, y upwards), where the path of a band covers the higher bands too; and ``outlines``, the highest touch voltage ``{outline uid: {value, at, metal, ok}}`` with the voltage of the metal |
| `earthing_design.mesh` | session | `layout` | The elements of a solved layout for the 3D view, as pieces of the electrodes, from memory (error if the solution is no longer there): ``loc`` (middle), ``kind`` (plate, strip or round), ``along`` and ``across`` (vectors of the sides), ``radius`` (of a round piece), ``network`` and ``electrode``. For the currents of the layout, or None: ``current`` (A) and ``density`` (A/m²) of each element, ``bands`` (colours of the density) and ``electrode_currents`` ``{electrode uid: A}``. ``backfill`` marks pieces of the edge of a backfill, where the current enters the soil: these are not metal |
| `earthing_design.move` | command | `layout`, `uids`, `dx`, `dy`, `preview?`, `if_revision?` | Move electrodes, outlines and lines by (dx, dy) in metres |
| `earthing_design.outlines` | session | `layout` | Highest touch voltage of each outline that is checked, for the earth currents of the layout (job), without a map: ``outlines`` ``{outline uid: {value, at, metal, ok}}`` as in ``earthing_design.map`` for the touch voltage, and ``limit``. The values are those of the touch voltage map |
| `earthing_design.profile` | session | `layout`, `start`, `end` | Voltages along the straight line from ``start`` to ``end`` (``[x, y]`` in m) for the earth currents of the layout (job): ``distance``, ``potential``, ``touch`` and ``step`` (V) at points about 0.1 m apart, ``network`` (the earth network whose touch voltage is given: the one with the highest voltage), ``limits`` ``{touch, step}``, and ``start`` and ``end`` |
| `earthing_design.remove_layout` | command | `layout`, `preview?`, `if_revision?` | Remove a layout. Its earth networks stay in the project with their last resistance |
| `earthing_design.remove_network` | command | `layout`, `network`, `preview?`, `if_revision?` | Take an earth network and its electrodes out of a layout. The network stays in the project with its last resistance |
| `earthing_design.set` | command | `layout`, `uids`, `changes`, `preview?`, `if_revision?` | Change electrodes, outlines or lines: ``values`` (electrodes), ``network``, ``points``, ``kind`` and ``isolated`` (outlines), and ``name`` (outlines and lines). An outline without a network is checked as metal without a connection to earth if ``isolated`` is true, and is only for reference if not |
| `earthing_design.set_layout` | command | `layout`, `values?`, `currents?`, `preview?`, `if_revision?` | Change the name, soil or design data of a layout, or the earth currents ``{network uid: A}`` (typed: no longer those of a fault) |
| `earthing_design.set_measurements` | command | `layout`, `values?`, `readings?`, `preview?`, `if_revision?` | Change the soil measurements with four pins of a layout. ``values``: ``reading`` (Resistance or Resistivity, what the instrument shows) and ``pin_depth`` (m). ``readings``: all of them, ``[{use, spacing, resistance}]`` or ``[{use, spacing, resistivity}]``. The soil of the layout does not change. With several wrong readings the error has ``details.errors`` ``{path: message}`` |
| `earthing_design.shape` | query | `type`, `values?` | Checked values and shape of an electrode that is about to be placed, at its x and y (nothing changes). An electrode that is drawn point by point has no shape yet |
| `earthing_design.solve` | session | `layout` | Work out the earth resistances of a layout (job; result: ``applied``, false if the layout changed meanwhile). The resistances are written into the earth networks of the project |
| `earthing_design.types` | query | - | Electrode types with their fields and default values, and the kinds of outline |
| `earthing_design.use_fault` | command | `layout`, `node`, `preview?`, `if_revision?` | Take the earth currents and the duration of a fault of the last analysis (``node`` from earthing_design.faults). They stay as they are until this is called again |
| `earthing_design.use_measurements` | command | `layout`, `preview?`, `if_revision?` | Set the soil of a layout to the two layers found from its soil measurements |
| `earthnetworks.couplings` | query | - | Pairs of earth networks that act on each other through the soil, from the earthing layouts (read only): ``[{a, b, r_ohm, layout}]`` with the transfer resistance and the name of the layout. The network analysis uses them (ADR 0081) |
| `earthnetworks.get` | query | - | Earth networks of the project, each with the elements connected to it |
| `earthnetworks.links` | query | - | Earth links between the networks of the project (conductors that belong to no line) |
| `earthnetworks.overlay` | query | - | Earth networks for the earthing overlay (ADR 0047 §7), from the inputs, with the worst earth potential rise of the last analysis. |
| `earthnetworks.set` | command | `networks`, `links?`, `preview?`, `if_revision?` | Replace the earth network list and, if given, the earth link list. Element connections to a network that is left out are cleared (set to none), and so are links to it. |
| `export.all` | session | `folder` | Export everything to a folder (job): power and earth network graphs, pandapower JSON, report (HTML, CSS, PDF) and drawing PDF. The result has the ``path`` of the folder and the ``files`` written |
| `export.chart_pdf` | session | `path`, `svg` | Write a graph view to a vector PDF (job). ``svg`` is the SVG document of the graph as drawn by the desktop app (light theme, full range); its size is the page size |
| `export.drawing_pdf` | session | `path`, `with_results?` | Export all sheets to a vector PDF (job) |
| `export.earth_html` | session | `path` | Export the graph of the earth network (protective conductors, neutral points, earth networks and their impedances) as HTML (job) |
| `export.network_html` | session | `path` | Export the graph of the pandapower network with its tables as HTML (job) |
| `export.network_json` | session | `path` | Export the pandapower network to JSON (job) |
| `export.print_pdf` | session | `with_results?` | Drawing PDF for printing (F02 Changed: print through the system PDF viewer). Writes ``<temp>/gelectrical-print/<project>.pdf`` (job); the result ``path`` is opened by the shell |
| `export.report` | session | `folder` | Export the project report (report.html, report.css, report.pdf) to a folder (job) |
| `export.report_html` | session | `path` | Export the project report as one HTML file with its stylesheet inside (job) |
| `export.report_pdf` | session | `path` | Export the project report as one PDF file (job) |
| `history.redo` | session | - | Redo the last undone command |
| `history.state` | query | - | Undo/redo availability and labels |
| `history.undo` | session | - | Undo the last command (one entry per command) |
| `library.apply` | command | `uid`, `category`, `item`, `uids?`, `preview?`, `if_revision?` | Load the values of a database item into the element (one undo entry). ``uids`` applies it to several elements of the element's type at once (legacy multiple selection). |
| `library.catalogue` | query | `uid?`, `code?`, `search?` | Categories and item names of the database of an element (``uid``) or element type (``code``). ``search``: every word must be in the category or the item, in any order, without regard to capitals. 6a does not find 16A |
| `library.item` | query | `category`, `item`, `uid?`, `code?` | Text values of one item in the database of an element (``uid``) or element type (``code``) |
| `loadprofiles.get` | query | - | Load profiles of the project |
| `loadprofiles.library` | query | - | Load profiles of the equipment library (``load_profiles.csv``, with those of the user library) as ``[{category, item, profile: [title, graphs], basis, basis_help, source}]``. ``profile`` has the form the legacy editor adds; ``basis`` says what the value 1.0 stands for (empty when not known) |
| `loadprofiles.set` | command | `profiles`, `preview?`, `if_revision?` | Replace all load profiles. Elements whose profile is left out get the first one of the list |
| `mcp.configure` | runtime | `values` | Change MCP settings (``enabled``, ``port``, ``access`` read/read-write, ``token``, ``regenerate_token``, ``skill_library``); port, access and token only while stopped |
| `mcp.open_skills_folder` | runtime | - | Create the user skill library folder and return its path (the shell opens it) |
| `mcp.refresh_skills` | runtime | - | Reload the bundled and user skill libraries |
| `mcp.start` | runtime | - | Start the local MCP listener (needs ``enabled``) |
| `mcp.status` | runtime | - | MCP server state and settings: running, enabled, port, URL, access mode, connection token, request count, last tool, skill libraries and the tools of the access mode |
| `mcp.stop` | runtime | - | Stop the MCP listener; queued assistant requests are refused |
| `project.new` | session | - | Replace the document with a new project (history cleared, not undoable) |
| `project.open` | session | `path` | Open a ``.gepro`` file into this session (history cleared). ``warning`` names the devices whose stored trip curve differs from the library, or is null |
| `project.save` | session | - | Save to the current file (atomic, previous file kept as ``.bak``) |
| `project.save_as` | session | `path` | Save to a new file (``.gepro`` added when missing) |
| `project.set_settings` | command | `values?`, `report?`, `preview?`, `if_revision?` | Change project settings (``{page: {code: value}}``) and, with ``report`` (a report definition as in ``report.set_definition``), the report settings; one undo entry |
| `project.settings` | query | - | Project settings pages (Information, Simulation, Earthing, Rules Check) |
| `project.state` | query | - | Session state: path, revision, dirty flag, history, sheets, analysis |
| `protection.coordination` | query | `uids`, `base?` | Coordination view of a selection (legacy order): line and ground graphs (items with role, element uid and curve) and one tab per curve model with the element's curve fields and the model parameters; ``labels`` names each element and node by uid (reference and type). Result node keys (``N[...]``) in ``uids`` add the node's short circuit currents (symmetrical and line to ground, minimum and maximum) from the current analysis; their items carry the node key as ``uid``, and ``hidden`` is true for the node markers other than its largest and smallest current (shown at first). ``base`` is the voltage (kV) the curves are referred to: one of the ``voltages`` of the answer, ``common`` for the one most elements have, or None for the highest. ``base_kv`` is the one used. ``base_curves_kv`` refers the currents of ``protection.study`` to it: current x ``vn_curves_kv`` / ``base_curves_kv``. |
| `protection.curve_field` | query | `uid`, `curve` | A curve field of the properties pane (legacy data field view): the stored curve, its parameter fields (``hidden``: the fields that a choice hides), whether a data file may replace it and, for the line protection curve, its short-circuit data (``let_through``: rows of facts and let-through graphs, or null) |
| `protection.curves` | query | `uids` | Evaluated protection and damage curves (unscaled) of elements |
| `protection.export_settings` | query | `uids`, `path` | Write the coordination fields and parameters of a selection to a spreadsheet (legacy *Export settings*); ``written`` is false when there is nothing to save |
| `protection.load_curve_file` | command | `uid`, `curve`, `path`, `preview?`, `if_revision?` | Load a protection or damage curve from a JSON data file into an editable curve field (legacy *Load data from file*; the data is checked, never run) |
| `protection.path` | query | `uid` | The elements to study together with an element (ADR 0075): the devices above that clear a fault on it, the next device below, and the lines, transformers and motors between them, from the supply down, as ``uids`` |
| `protection.set_parameters` | command | `uid`, `curve`, `parameters`, `preview?`, `if_revision?` | Change parameters of an element's protection or damage curve (one undo entry) |
| `protection.study` | query | `uids` | Checks between the selected elements (ADR 0075): selectivity of devices, also for earth faults (ADR 0076), protection of lines, transformers and motors, and inrush and starting. |
| `recent.list` | runtime | - | Recently opened or saved projects, newest first (``exists`` is false for moved or deleted files) |
| `recent.remove` | runtime | `path` | Remove a project from the recent projects list |
| `report.definition` | query | - | Report definition (cover fields, paper, ordered sections), section kinds and limits |
| `report.preview` | session | `definition?` | Render the report as one self-contained HTML document (job; the result is ``{html, results}``). A definition not yet applied may be given; a new preview cancels the one that waits. |
| `report.set_definition` | command | `definition`, `preview?`, `if_revision?` | Change the report definition, one undo entry |
| `runtime.info` | runtime | - | Backend version, component versions, limits, events and the method list |
| `session.activate` | runtime | `session` | Mark the session the desktop shows (MCP acts on it) |
| `session.close` | runtime | `session` | Close a document session (unsaved changes are discarded) |
| `session.create` | runtime | `session?` | Open a new document session with a new project |
| `session.list` | runtime | - | Open document sessions and the active one |
| `settings.get` | runtime | - | Program settings pages with field schemas and values |
| `settings.set` | runtime | `values` | Change program settings (``{page: {code: value}}``; not undoable, like the legacy dialog) |
| `settings.set_view` | runtime | `values` | Save window view state such as panel widths and dialog sizes (``{key: size or [width, height]}`` in pixels; null removes a key) |
<!-- END GENERATED METHOD TABLE -->
