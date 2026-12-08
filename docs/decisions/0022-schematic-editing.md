# 0022. Schematic editing in the desktop app

- Status: Accepted (owner, 2026-12-08; implemented in M10, 2026-11-30; owner
  choices of 2026-11-30 below)
- Date: 2026-11-30
- Related: [schematic editor](../architecture/schematic-editor.md),
  [frontend](../architecture/frontend.md),
  [backend protocol](../architecture/backend-protocol.md),
  [ADR 0005](0005-schematic-library.md), [ADR 0019](0019-service-layer-implementation.md),
  [ADR 0021](0021-desktop-vertical-slice.md)

## Context

Milestone M10 turns the read-only schematic view of M9 into the editor:
feature rows B01–B25, A14 and A16 of the
[feature inventory](../migration/feature-inventory.md). The backend already
had the editing commands (M4), each one transaction, one undo entry with the
legacy label, one revision and one `changed` event. Open points were how the
pointer preview of an element is drawn without geometry in TypeScript, where
insert-time properties live, how the clipboard reaches the operating system,
which legacy interactions to keep as they are, and how the edits are shown to
give the legacy connectivity.

## Decision

1. **The view emits intents, a composable sends commands.**
   `SchematicView.vue` turns pointer and key input into intents (place,
   wire, move, delete, rotate) and keeps transient state only (tool, rubber
   band, drag ghost, wire preview). `useEditor.ts` sends each intent as one
   backend command with `if_revision` from the cached revision; the scene
   reloaded on the `changed` event is the committed result. `STALE_REVISION`
   reloads the document and asks the user to retry. The reload replaces the
   shown scene only when the new one has arrived and an older reload never
   overwrites a newer one, so the editor stays mounted across edits.
2. **Preview from Python: `drawing.floating_scene`.** A new query returns
   the scene of the element (palette code with optional insert-time fields)
   or clipboard elements about to be placed, with the attachment port at
   (0, 0), built with the engine's `ElementGroup` exactly as the legacy
   floating model (rotation for single elements, attachment port cycling,
   port count). The frontend translates it to the snapped pointer. It
   changes nothing (the drawing's element counter is restored).
3. **Insert-time properties update the symbol at once.** With `fields`,
   `drawing.insert` and `drawing.floating_scene` call the element's
   `update_symbol()` and anchor the floating model on the updated ports, as
   the legacy insert view effectively did by redrawing the floating model
   after each edit. Without fields the legacy calls are unchanged.
   `drawing.paste` gains `orientation` (R while a pasted single element
   floats, as in the legacy app).
4. **Display snapping equals backend snapping.** The point sent with a
   command is the one the user saw: the first port inside the 16-unit pick
   box in element order (`rect_contains_point`), else the grid point. The
   backend snaps again with the same engine rules, so the result equals the
   preview (M7 note). Drags send grid-multiple deltas.
5. **Interaction parity with recorded exceptions.** Kept from
   `gtk/view/drawing.py`: a click on a highlighted port starts a wire; wire
   clicks add grid points, a click on a port or a double or middle click
   finishes, right click or Escape cancels; Shift+click while placing places
   another; a click on empty space deselects, and with nothing selected it
   starts the two-click box selection; box selection selects touching
   elements; R/C while placing; Ctrl+scroll zooms in 0.2 steps within
   0.4–2.6; dragging moves the dragged element only (owner decision Q6,
   confirmed 2026-11-30; moving an assembly moves its children, ADR 0019).
   Changed (listed in the inventory): the drag moves in place (one entry
   `Move element(s)`, ADR 0019); a click selects the topmost element and an
   assembly is picked by its frame (the legacy click toggled every element
   under the point, assembly and child together); box selection also works
   by dragging; plain wheel scrolls and the view is kept per sheet in
   memory; Shift+arrows move the selection and R rotates a selected element
   (M4 commands); the second click of a double click that finishes a wire on
   a port does not start a zero-length wire (legacy did).
6. **Ctrl+N stays New project; New sheet is Ctrl+Shift+N** (owner choice
   2026-11-30). The legacy app used Ctrl+N for a new sheet; the shortcuts
   window says so.
7. **Field editing before M11.** The inspector edits the selected element's
   fields, the insert-time fields (`floating`) of the element being placed
   and, with nothing selected, the active sheet's fields and title block,
   with the existing EngineeringUI property inspector and the commands
   `drawing.set_fields` / `drawing.set_sheet_fields` (owner choice
   2026-11-30). Values are sent as typed; Python validates (arithmetic
   entry, selection lists) and rejected values keep the typed text with the
   backend message. Graph and table editors, database values, multi-selection
   editing and the project settings dialog stay in M11 (C01–C10, A10).
8. **Clipboard through the operating system.** The text is the versioned
   JSON payload of `drawing.copy`; the shell only moves it, with
   `tauri-plugin-clipboard-manager` (MIT/Apache-2.0, permissions
   `allow-read-text` and `allow-write-text` only) in the desktop app and
   `navigator.clipboard` in a browser, keeping the last copy in memory when
   the browser refuses access (owner choice 2026-11-30). Paste creates the
   floating model; invalid text is refused by Python (`No valid data in
   clipboard`).
9. **Palette from the catalogue.** Element types, groups and tooltips come
   from `catalog.element_types`; the legacy SVG icons from the new runtime
   method `catalog.icons` (shown as `data:` images, never inlined as
   markup). Advanced elements follow the program setting
   `Interface.advanced_mode` (A14), which the palette can change.
10. **Link dialog lists references.** The legacy *Link* dialog showed the
    drawings of every sheet to pick cross-reference elements; the new one
    lists the cross-reference elements of each sheet with check boxes (the
    same targets, `drawing.link_references`).
11. **Acceptance evidence.** Playwright workflows (`modern/e2e/editing.spec.ts`)
    check each row against `drawing.sheet` and the undo label and count after
    every action. The scripted sequence on `sample.gepro` records the
    commands the shell sends; they must equal
    `tests/schematic/m10_scenario.json`, which
    `tests/services/test_schematic_replay.py` replays through the services
    and through the legacy engine driven like the GTK view, comparing
    connectivity. `GELECTRICAL_UPDATE_SCENARIO=1` rewrites the scenario
    after an intended interaction change.
12. **Scope.** B26 (selection highlighting by messages) stays in M12, its
    inventory target; message selection itself works since M9.

## Alternatives considered

- *Symbol geometry in TypeScript for the preview* (the M7 stub): duplicates
  engine geometry (rule 1).
- *`drawing.insert` with `preview: true` for the preview*: runs a whole
  command with snapshot and rollback on every R or C and returns no scene.
- *Moving the selection by drag*: an enhancement after M15 or behind an
  option (owner decision Q6).
- *Keeping Ctrl+N as New sheet*: conflicts with the document rail's New
  project (M9) and the platform convention.
- *A generic palette component in EngineeringUI now*: the palette is a
  simple grouped list; it moves to the library when a second application
  needs it.

## Consequences

The editor depends on one extra query per placement change (pointer moves
need none). Ctrl+W and Ctrl+N are browser shortcuts: in a browser session
(dev bridge, Playwright) use the ribbon; the desktop window receives them.
The committed scenario must be regenerated when the scripted interaction or
the command parameters change, and the replay then re-checks connectivity.

## Verification

- `tests/services/test_services.py`: floating scene equals the inserted or
  pasted element translated to the click (four code/orientation/port cases,
  busbar insert-time ports), validation, icons.
- `tests/services/test_schematic_replay.py`: the M10 scenario gives the
  legacy connectivity (21 nodes, a T-connection of three new elements).
- `modern/e2e/editing.spec.ts` (7 workflows) and `modern/src/schematic/tools.spec.ts`,
  `modern/src/App.spec.ts` (Vitest).
- Evidence in the [validation log](../migration/validation.md) M10 entry.
