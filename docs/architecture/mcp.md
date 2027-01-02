# MCP server

Status: **current** (implemented in M13, 2026-11-30); planned parts are marked
*later*. Navigation: [index](../README.md) · [backend](backend.md) ·
[design services](design-services.md) · [ADR 0007](../decisions/0007-mcp-server.md) ·
[ADR 0025](../decisions/0025-mcp-server-implementation.md).

The MCP server lets AI assistants inspect, build and analyse GElectrical
projects through the same application services as the desktop UI. It is an
adapter: it owns tool schemas, permissions and resources, not project state.

## 1. Patterns reused from GEstimator

GEstimator (`modern/backend/mcp_*.py`, `docs/architecture/mcp.md`) provides a
working design. Reused patterns:

| Pattern | GEstimator behaviour | GElectrical use |
| --- | --- | --- |
| Off by default | Enabled in program settings; Start/Stop in an MCP ribbon | Same |
| Local only | Binds `127.0.0.1`, bearer token, Host/Origin checks | Same |
| Access modes | Read only / Read and write | Same; file writes gated by write mode |
| Serialized execution | Every tool runs on the runtime owner thread; bounded waits | Same |
| Revision guards | Optional `if_revision`; each response returns `revision` | Same |
| Envelope | `structuredContent: {data, revision, warnings}`; compact JSON text copy; errors with `code, message, field, allowed, hint` | Same |
| Preview | Writes accept `preview: true`, rolled back | Same, via service transactions |
| Batch | Related writes in one transaction and one undo entry | Same |
| Consolidated tools | ~19 intent-level tools instead of one per method | Same discipline; schema size budget asserted by tests |
| Skills as resources | Library manifests with `SKILL.md` and references; URIs `gestimator://skills/...` | `gelectrical://skills/...` |
| Desktop sync | Desktop polls a change sequence | Replaced by pushed `changed` events ([backend](backend.md#revisions-and-change-events)) |

Difference: GEstimator implements the Streamable HTTP protocol by hand on
`http.server`. GElectrical uses the **official Python MCP SDK** (`mcp`, MIT) for
protocol handling, negotiation and transport, keeping GEstimator's
authentication, envelope and serialization rules on top of it.

## 2. Process and transport

- Code: `modern/backend/mcp/` (`server.py` listener, `tools.py` tool
  contract, `skills.py` libraries, `config.py` settings) and the desktop-only
  runtime methods `mcp.*` in `modern/backend/services/mcp.py`.
- The listener runs inside the backend process: the SDK's low-level
  `Server` with a **stateless** Streamable HTTP app and JSON responses,
  served by `uvicorn` on `127.0.0.1` (default port **8766**; GEstimator uses
  8765) from its own thread and event loop. The SDK, uvicorn and starlette
  are imported only when the listener starts.
- Sync tools run as one function on the runtime owner thread; analysis, rules
  check and exports submit owner-thread steps and wait for the job between
  them on the listener loop. Bounded waits: reads 30 s, writes 110 s; a
  timed-out call that has not started is cancelled. `run_analysis` waits up
  to `wait` seconds (default 25, maximum 100) and otherwise returns the job,
  which `get_results` with `job` polls.
- A stdio transport would require a separate process with its own project copy
  and is therefore **not** offered. A thin stdio-to-HTTP proxy may be added for
  clients without HTTP support (it holds no project state) (*later*).
- The listener generation increments on start and stop and is checked when
  queued calls reach the owner thread, so calls from a stopped listener fail
  (`listener_stopped`) and never write after a restart.
- `Runtime.close` stops the listener.

## 3. Tool surface

`tools/list` is authoritative; its contract (names, schemas) is snapshotted in
`tests/services/mcp_tools.json` with a budget of 10,800 characters of compact
JSON. Write tools are listed only in read-write access.

| Read tools | Purpose |
| --- | --- |
| `get_state` | Start-here guide, access mode, open project (path, dirty, revision, sheets with element counts, history labels, analysis summary, running jobs), skills, project epoch |
| `describe_elements` | Palette list; with `codes` (up to 10): ports and compact field schemas (`readonly`, `choices`, units, `changes_ports`) |
| `get_drawing` | Elements and wires of a sheet (default first); `geometry` adds positions, ports and points |
| `get_elements` | Field values, read-only fields, optional schemas, current results of up to 100 `uid`s |
| `get_topology` | Electrical nodes (connected element ports), unconnected ports, element references |
| `search_library` | Equipment database of an element (`uid`) or element type (`code`): categories and items, or the values of one item. The same search as the library of the app (`library.catalogue`) |
| `get_results` | Analysis summary, element and node results with one unit table (graphs on request); `job` returns a job state |
| `get_messages` | Diagnostics and rules-check messages, optional severity filter |
| `get_protection` | Evaluated protection and damage curves of up to 20 elements |
| `get_earthing_design` | Earthing layouts and electrode types; with `layout`, its content, resistances and the earth faults of the last analysis |

| Write tools | Purpose |
| --- | --- |
| `edit_drawing` | Ops in one transaction: `insert` (`x, y` or `at: {uid, port}`, insert-time `fields`, orientation, attachment port), `set_fields`, `move`, `rotate`, `delete`, `add_wire` (`points` or `from`/`to` ports), `edit_wire`, `assemble`, `ungroup`, `link_references`, `renumber`, `add_sheet`, `remove_sheet`, `reorder_sheet`, `set_sheet_fields` |
| `apply_library_item` | Copy database values into an element (or several of its type) |
| `edit_load_profiles` | Set (create or replace) and delete load profiles |
| `edit_earthing_design` | Ops on earthing layouts, each the command `earthing_design.<op>` ([ADR 0080](../decisions/0080-earthing-design-module.md)) |
| `batch` | `edit_drawing`, `apply_library_item`, `edit_load_profiles`, `edit_earthing_design`, `edit_earth_networks`, `set_project_settings` in one transaction and one undo entry; refs shared |
| `project` | `new`, `open`, `save`, `save_as`, `set_settings` |
| `history` | Undo / redo (one history shared with the desktop) |
| `run_analysis` | Analysis with optional settings and rules check |
| `run_rules_check` | Rules check on current results |
| `run_earthing_design` | Earth resistances of a layout, then the highest surface potential, touch and step voltage for its earth currents |
| `export` | `report` (folder), `drawing_pdf`, `network_json`, `network_html`, `earth_html`, `protection_settings` |
| `generate_schematic`, `run_design` | *Later* ([design services](design-services.md), M16) |

Conventions:

- Elements and sheets are addressed by `uid`; ops that create something can
  declare `ref`, and later ops of the same call use `"$ref"`.
- Numeric field values may be numbers or arithmetic strings evaluated by the
  safe evaluator.
- `add_wire` with `from`/`to` stores an orthogonal route as a plain wire;
  `get_topology` reports the resulting connectivity.
- Transaction tools (`edit_drawing`, `apply_library_item`,
  `edit_load_profiles`, `edit_earthing_design`, `batch`, `project`) accept `preview` and
  `if_revision`. Every result is `{data, revision, warnings}` (structured
  content and the same compact JSON as text); errors are `{code, message,
  field?, allowed?, hint?}` with field paths such as `ops[3].values.In`.
- Undo labels: a call that runs one command has the label of this command
  prefixed `AI: `; several are labelled by the tool
  (`AI: Change drawing (5 operations)`).

## 4. Permissions and review

- Settings (`mcp.json` in the user data directory, owner-only permissions):
  `enabled` (off by default), `access` (`read` default or `read-write`),
  `port`, connection token (created once), skill library. Port, access and
  token change only while the listener is stopped.
- Requests need `Authorization: Bearer <token>`; Host and Origin must be
  local (SDK DNS rebinding protection). The token is never logged and never
  sent in events.
- **Read only** exposes read tools. **Read and write** adds write tools.
- File operations (open, save, save_as, export) require write mode and
  absolute paths, refuse overwrites unless `overwrite` is true and refuse to
  discard unsaved changes unless `discard_changes` is true. Resources are the
  published skill snapshot; MCP cannot read arbitrary files.
- MCP cannot change its own listener configuration (the `mcp.*` methods are
  desktop-only), run shell commands or read arbitrary files.
- Every MCP transaction is tagged `source: "mcp"`; its `changed` event
  carries the undo label. The desktop lists AI changes since the last review
  in the **AI changes** tab of the bottom panel, selects their elements in
  the warning colour and lets the user undo them like any other change.
- Decided (Q14): tagging, highlighting and undo ship first.
- *Later*: *require approval* mode where MCP writes are executed as
  previews and queued as change sets that the user accepts or rejects in the
  desktop.
- Design and generation tools will return an explicit `assumptions` list and
  the standards/clauses used; the skills require assistants to state
  assumptions to the user.

## 5. Skills and resources

Engineering guidance is loaded on demand, not embedded in tool descriptions.

- Library layout follows GEstimator: bundled libraries under
  `modern/backend/data/skills/<library>/`, user libraries in the per-user data
  folder; `library.json` manifest; one folder per skill with `SKILL.md` and
  `references/*.md`.
- URIs: `gelectrical://skills/<library>/<skill>[/<path>]`.
- `get_state` lists skills with one-line descriptions; `resources/read`
  returns the content. The `shared` library, when present, is published with
  the selected one.
- Shipped in the `generic` library: `gelectrical-modelling` (with
  `references/elements`), `rules-check-interpretation` (both M13) and
  `earthing-design` (ADR 0080).

Planned skills (content to be written with references to the standards in
force; reuse GEstimator's Indian LV distribution and lightning skills where they
apply):

| Skill | Scope |
| --- | --- |
| `gelectrical-modelling` | How GElectrical elements, ports, wires, references and sheets work; modelling conventions for pandapower |
| `lv-distribution-design` | Load estimation, diversity, board schedules, feeder selection (IEC 60364 / local rules) |
| `cable-sizing` | Current-carrying capacity and derating (IEC 60364-5-52), voltage drop, fault withstand |
| `short-circuit` | IEC 60909 assumptions, max/min cases, `lv_tol_percent`, fault impedance |
| `protection-coordination` | Device selection, discrimination, damage/starting curves, disconnection times |
| `earthing-systems` | TN/TT/IT, CPE sizing, disconnection requirements |
| `rules-check-interpretation` | Meaning and remediation of each rules-check message |
| Regional libraries (for example `in`) | National regulations and practice |

## 6. Desktop synchronization

- MCP writes go through services, so the desktop receives `changed` events
  immediately and refreshes affected data.
- MCP acts on the session the desktop shows (`session.activate`).
- Desktop edits based on an older revision are rejected and retried by the user;
  MCP writes with a stale `if_revision` are rejected.
- Switching the active document or replacing it (new, open) increments the
  project epoch reported by `get_state`.
- The **Assistant** ribbon tab (the last tab) has four groups. *MCP
  server*: start/stop, the server state (a status item: a tinted read-out
  panel with a tone dot, not a button; turned off, stopped, running with
  the access and request count on separate lines, or error) and the access
  toggle (*Read only* / *Read and write*, only while stopped).
  *Connection*: *Connect* (dialog `ConnectDialog`: how assistants use the
  server in three steps, and the Claude Code command, JSON `mcpServers`
  configuration or endpoint and header to copy; the token is masked on
  screen, copies carry it) and *MCP settings*. *Skills*: the skill set (a
  ribbon choice), reload and skills folder. *Review*: AI changes.
  *MCP settings* opens the **MCP server** page of the program settings
  (`McpPanel`: enable, access, port, token, connection, skill set); its
  settings apply with the dialog's Apply (`mcp.configure`), its actions at
  once ([ADR 0031](../decisions/0031-report-definition-and-settings-refresh.md)).
  The status bar shows the access mode and request count while the server
  runs; `mcp_status` events update it without the token or project content.

## 7. Testing

- `tests/services/test_mcp.py` uses the official SDK client
  (`tests/services/mcp_client.py`) against the in-process listener: listener
  policies, token/Host/Origin, read-only access, generation, every tool,
  atomic batches, preview rollback, stale revisions, undo after an MCP call,
  `changed` events tagged `mcp`, file rules, skills, legacy handshake.
- Contract: `tools/list` snapshot (`tests/services/mcp_tools.json`) and size
  budget. Update the snapshot only after reviewing the change.
- End-to-end: `tests/services/mcp_build.py` writes the tool calls that build
  `voltage_test` in an empty project; the test runs them, analyses and
  compares with the `pf_bal` regression baseline and its rules-check messages.
- `modern/e2e/mcp.spec.ts`: the user enables and starts the server, an HTTP
  tool call edits the drawing, the desktop shows it under AI changes and one
  undo removes it.
