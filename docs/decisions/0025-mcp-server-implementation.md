# 0025. MCP server: SDK listener in the backend, intent-level tools, AI changes review

- Status: Accepted (owner, 2026-12-08; implemented in M13, 2026-11-30)
- Date: 2026-11-30
- Related: [MCP](../architecture/mcp.md),
  [backend protocol](../architecture/backend-protocol.md),
  [ADR 0001](0001-headless-backend-authority.md),
  [ADR 0007](0007-mcp-server.md),
  [ADR 0009](0009-undo-transactions.md),
  [ADR 0019](0019-service-layer-implementation.md),
  [risks and decisions](../migration/risks-and-decisions.md) (R13, Q14)

## Context

Milestone M13 adds the MCP server planned in ADR 0007: AI assistants inspect,
edit and analyse the project open in the desktop through the same service
methods as the desktop, with permissions, skills as resources, an MCP ribbon
and settings, and an AI changes panel. ADR 0007 fixed the official Python SDK,
the in-process local HTTP listener and GEstimator's policies; it left the
transport details, the tool set and the desktop review open. The SDK on
conda-forge is version 2 (`mcp` 2.3.0), whose low-level server API differs
from the version 1 examples.

## Decision

1. **SDK low-level server, stateless Streamable HTTP with JSON responses,
   served by uvicorn on a thread.** `modern/backend/mcp/server.py` builds an
   `mcp.server.lowlevel.Server` with `tools/list`, `tools/call`,
   `resources/list` and `resources/read` handlers and serves
   `streamable_http_app(stateless_http=True, json_response=True)` on
   `127.0.0.1` with uvicorn on its own thread and event loop. Stateless mode
   suits the design: the project state is in the runtime, not in MCP
   sessions, and every request carries its own context. The SDK's DNS
   rebinding protection checks Host and Origin; a small ASGI wrapper checks
   `Authorization: Bearer <token>` with a constant-time comparison before the
   SDK sees the request. Both the 2026 discovery handshake and the legacy
   `initialize` handshake work (tested).
2. **The SDK is imported only when the listener starts.** `mcp`, `uvicorn`,
   `starlette` and `pydantic` are dependencies of the backend (pixi,
   conda-forge) and of the sidecar, but `python -m modern.backend` starts
   without loading them.
3. **Configuration outside the legacy program settings.** `mcp.json` in the
   user data directory (owner-only permissions) keeps `enabled` (default
   false), `port` (default 8766; GEstimator uses 8765), `access` (`read`
   default, or `read-write`), the connection token (created once, kept so
   assistant configurations survive restarts) and the skill library. The
   legacy settings file stays readable by the GTK app. Port, access and token
   change only while the listener is stopped. The desktop controls the
   listener with runtime methods `mcp.status`, `mcp.configure`, `mcp.start`,
   `mcp.stop`, `mcp.refresh_skills` and `mcp.open_skills_folder`; no MCP tool
   can reach them.
4. **Every tool runs on the runtime owner thread.** A sync tool is one
   function run through `Runtime.run_on_owner`; analysis, rules check and
   exports are coroutines that submit owner-thread steps and wait for the job
   between them, so a wait never blocks the owner thread. Each owner-thread
   step checks the listener generation (incremented on start and stop): calls
   queued by a stopped listener fail with `listener_stopped`. Bounded waits:
   30 s for reads, 110 s for writes; a timed-out call that has not started is
   cancelled.
5. **Eighteen intent-level tools.** Read: `get_state`, `describe_elements`,
   `get_drawing`, `get_elements`, `get_topology`, `search_library`,
   `get_results`, `get_messages`, `get_protection`. Write (read-write access
   only): `edit_drawing`, `apply_library_item`, `edit_load_profiles`,
   `batch`, `project`, `history`, `run_analysis`, `run_rules_check`,
   `export`. `generate_schematic` and `run_design` wait for the design
   services (M16). Tools translate arguments and call service methods; no
   engineering rule is restated (rule 1). Results are compact views of the
   service DTOs (field values, compact field schemas with `readonly`,
   `choices` and units, result values with one unit table).
6. **One transaction per write call.** `edit_drawing`, `apply_library_item`,
   `edit_load_profiles`, `project` `set_settings` and `batch` run in one
   `Session.execute` with `source="mcp"`: nested service commands join it, so
   a call is one undo entry, one revision and one `changed` event, and any
   failing op rolls everything back. `preview` returns the change set and
   rolls back; `if_revision` rejects stale writes. Ops may declare `ref`
   labels; later ops of the same call (also across `batch` tools) use
   `"$label"`. `insert` accepts `at: {uid, port}`; `add_wire` accepts
   `from`/`to` ports and stores an orthogonal route as a plain wire. Error
   fields name the op (`ops[3].values.In`).
7. **Undo labels and events.** A call that recorded one engine action keeps
   its legacy label, prefixed `AI: `; a call with several actions is labelled
   by the tool (`AI: Edit drawing (5 operations)`). The `changed` event gains
   an optional `label` (commands, undo, redo) and `source` is passed through
   `project.new`, `project.open` and saves. Analysis started by MCP stores
   its settings with the legacy label *Update analysis settings*.
8. **File safety.** File tools need read-write access and absolute paths;
   `save_as` and `export` refuse existing files unless `overwrite` is true;
   `new` and `open` refuse to discard unsaved changes unless
   `discard_changes` is true. MCP cannot read arbitrary files: resources are
   the published skill snapshot, never file system paths.
9. **Envelope and errors** as GEstimator: `structuredContent` is `{data,
   revision, warnings}` and the text content is the same compact JSON; errors
   are `{code, message, field?, allowed?, hint?}` with a one-line text form
   for text-only clients. Service error codes map to snake case
   (`stale_revision`, `validation_error`, ...).
10. **Skills as resources.** GEstimator's library format (manifest, one
    folder per skill, `SKILL.md` with front matter, `references/`), bundled
    in `modern/backend/data/skills/` and user libraries in
    `<user data>/mcp/skills/`. URIs `gelectrical://skills/<library>/<skill>[/<path>]`.
    The `generic` library ships `gelectrical-modelling` (with an element
    reference) and `rules-check-interpretation`. `get_state` lists the skills
    for clients without resource support.
11. **Desktop review (Q14: tagging, highlighting, undo first).** The
    Assistant ribbon tab starts and stops the server and opens the MCP
    settings dialog (enable, access, port, token with copy of a client
    configuration, skill library). `changed` events with `source="mcp"` are
    listed per document in an *AI changes* tab of the bottom panel (newest
    first, with the elements); selecting an entry selects its elements in the
    warning colour; *Mark as reviewed* clears the list; each entry is an
    ordinary undo step. The status bar shows the access mode and request
    count while the server runs. The approval mode stays a later option.

## Alternatives considered

- *Stateful Streamable HTTP sessions*: no benefit (no per-session state),
  more memory and idle-session handling.
- *SDK OAuth/token-verifier middleware*: built for OAuth resource servers;
  a local bearer token is simpler and matches GEstimator.
- *MCP settings in the legacy `settings.ini`*: would add pages the GTK app
  shows and could break its loader; a separate file keeps both apps working.
- *One tool per service method*: ~70 tools would exceed the schema budget
  and make assistants choose between near-duplicates.

## Consequences

- The backend gains `modern/backend/mcp/` and the runtime method group
  `mcp.*`; `Runtime.close` stops the listener.
- The `tools/list` contract is snapshotted in `tests/services/mcp_tools.json`
  with a size budget (9,000 characters, compact JSON); changing a tool needs
  a reviewed snapshot update.
- The sidecar bundles the SDK, uvicorn and the skills data; its size grows
  (recorded in the validation log).
- Element and field codes become part of an external contract, which rule 4
  already makes permanent.

## Verification

`tests/services/test_mcp.py` (official SDK client against the in-process
listener): listener policies, token/Host/Origin, read-only access, listener
generation, `tools/list` snapshot and budget, every tool, atomic and preview
transactions, stale revisions, one undo entry, `changed` events tagged
`mcp`, batch with shared refs, file rules, skills, legacy handshake, and an
assistant script that rebuilds `voltage_test` from an empty project and
reproduces its `pf_bal` regression baseline and rules-check messages.
`modern/src/App.spec.ts` and `modern/e2e/mcp.spec.ts` cover the ribbon,
dialog, AI changes panel and an HTTP tool call seen by the desktop.
