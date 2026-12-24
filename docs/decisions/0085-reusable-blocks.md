# 0085. Reusable blocks of elements

- Status: Proposed (2026-12-24); not built. Scope set by the owner
  2026-12-24, see [Owner decisions](#owner-decisions) for the open points
- Date: 2026-12-24
- Related: [ADR 0011](0011-safe-expressions.md) (clipboard payload),
  [ADR 0022](0022-schematic-editing.md) (floating scene, paste),
  [ADR 0047](0047-earth-networks.md) (earth networks), backlog C66

## Context

Users draw the same groups again and again: a transformer incomer, a
generator with its breaker and cable, a distribution board. Copy and paste
does this within a session, but nothing keeps such a group for later projects.

The owner asked (2026-12-24) for blocks in the bundled library and in the user
library, which the user can add and delete. After insertion the elements are
normal elements. Assemblies inside blocks must work.

Copy and paste already gives most of it: `drawing.copy` writes a validated JSON
payload (`model/clipboard.py`), `drawing.floating_scene` previews it and
`drawing.paste` inserts it as one undo entry. Trials on the current code
(2026-12-24) found these gaps:

| No. | Found in copy and paste today | Effect |
| --- | --- | --- |
| F1 | After a paste, the pasted assembly has no children until the next drawing change. Saving at that moment stores an empty list | **The grouping is lost in the saved file** |
| F2 | Copying an assembly frame without its children copies an empty frame | A block of an assembly would be empty |
| F3 | Two pasted elements that shared one earth network each get their own copy (`assign_networks` works per element) | Different earthing, so different earth fault results |
| F4 | Only the key of a load profile travels (`load_prof_1`). In another project the key may be missing or be another profile | Wrong or missing profile |
| F5 | References are kept, and *New elements only* renumbering does not see them as new | Duplicate references |
| F6 | The snap point is the first port of the first element selected. For an assembly this is the corner of its frame | Awkward placement |
| F7 | Pasted elements do not go through the migrations (C66) | An old block could load with changed defaults |

## Decision

### D1. A block is a stored copy, not a new element type

No new element code, no change to the engine models and none to the `.gepro`
format. Inserting makes ordinary elements with their own uids. They keep no
link to the block: changing or deleting a block never changes a project.

### D2. Two libraries

| Library | Folder | User may |
| --- | --- | --- |
| Bundled | `gelectrical/database/blocks/` (in the sidecar already, as part of `gelectrical/database`) | Insert |
| User | `<user data>/database/blocks/` | Add, insert, rename, delete |

Both are listed together and marked with their source. A user block may have
the name of a bundled one. To change a bundled block, insert it, edit the
elements and save them as a user block.

### D3. File format

One UTF-8 JSON file for each block. The file name is the id (a generated id for
user blocks), never the name typed by the user.

```json
{"format": "gelectrical-block", "version": 1,
 "name": "Generator incomer", "category": "Sources", "description": "",
 "file_version": "GELECTRICAL_FILE_REFERENCE_VER_2",
 "content": {"format": "gelectrical-elements", "version": 1,
             "elements": [], "assemblies": {}, "earth_networks": {},
             "earth_links": {}, "load_profiles": {}}}
```

- `content` is the clipboard payload, so there is one format, one validator and
  one insert path. `earth_links` and `load_profiles` are new optional keys.
- `file_version` selects the migrations. They run on a copy of the content at
  insertion; the file is not rewritten.
- Files are data only: size limits, known element codes, no execution (rule 7).
  A file that cannot be read is listed as unusable with the reason, and does
  not hide the others.
- Writes are atomic (temporary file, then replace).

### D4. Assemblies

1. **Saving.** Selecting an assembly takes in all its children, even if only
   its frame is selected. A child selected without its frame is saved as a
   plain element.
2. **Stored form.** Membership is the position within the block
   (`assemblies`). The sheet positions in `children_codes` mean nothing outside
   the source sheet and are stored empty.
3. **Insertion.** Each assembly gets a new identity and its new children in the
   same transaction (fixes F1). Members are complete at once for saving,
   reports, renumbering, moving and ungrouping.
4. **Several assemblies** in one block are allowed, also with loose elements
   beside them. An assembly within an assembly is kept if the source has one.
5. **Numbering.** An inserted assembly is `A?` and its children `G?`, `Q?`.
   *Renumber, New elements only* then gives `A2`, `A2-G1`, `A2-Q1` (checked).
6. **Undo** removes frame, children, networks and profiles in one step.

### D5. What insertion does with project data

| Data | Rule |
| --- | --- |
| References | Reset to the start value of the element type (`Q?`). Names, ratings and texts are kept |
| Load profiles | A project profile with the same title and data is used. Otherwise the block's profile is added under a free key |
| Earth networks | Always new networks, one for each network of the block, so elements that shared an electrode still do (fixes F3). Named after the original and the block. A message lists them, and the user can connect the elements to an existing network in the inspector |
| Earth links | Copied where both networks are in the block |
| Protection curves | Already embedded in the fields |
| Cross references between sheets | Not allowed in a block: saving is refused and names the elements, as an equal reference would join copies electrically |
| Results | Not stored |

Earth networks are never joined to existing ones automatically. A wrong shared
electrode changes earth fault results without any visible sign.

### D6. Snap point

The first element of the block is the one with the topmost, then leftmost port,
never an assembly frame. `C` cycles through the other ports, as for a paste.
Blocks are not rotated, as pasted groups are not today.

### D7. Services

| Method | Kind | Purpose |
| --- | --- | --- |
| `blocks.list` | query | Blocks of both libraries: id, source, name, category, description, element count, error |
| `blocks.scene` | query | Vector scene for the preview |
| `blocks.save` | query | Save the elements `uids` of a sheet as a user block |
| `blocks.update` | query | Name, category and description of a user block |
| `blocks.delete` | query | Delete a user block |
| `drawing.insert_block` | command | Insert at a point: one transaction, undo entry and revision |

The library methods change files and not the project, so they add no undo entry
or revision, as `protection.export_settings` does. The file handling is in a new
engine module `gelectrical/persistence/blocks.py`, without backend code.
`drawing.insert_block` and `drawing.paste` share one insert function.

### D8. User interface

- *Save as block…* in the menu and the context menu of a selection. The dialog
  asks for name, category (with suggestions) and description, and shows a
  preview.
- The palette gets a *Blocks* part below the elements, by category, with the
  same search. Click or drag to place, as for an element.
- A user block has *Rename…* and *Delete…* in its context menu, also by
  keyboard. Delete asks first, as it cannot be undone. A bundled block has
  neither.

## Work plan

Each phase is a set of commits that passes its own checks.

| Phase | Content | Done when |
| --- | --- | --- |
| 0. Paste repairs | F1 (membership at once) as a commit of its own, so it can go to `master` early. Then F3 and F4 in the shared insert function, if decision 1 is yes | Save and reopen right after a paste keeps the assembly; undo and redo exact |
| 1. Engine | `persistence/blocks.py`: read, validate, write, list, delete. Block content from a selection, with D4, D5, D6. Migrations on content | Engine tests below |
| 2. Services | Methods of D7, schemas, generated method table | Service tests below |
| 3. Interface | Palette part, save dialog, rename, delete, preview | Component and end-to-end tests, both themes, keyboard |
| 4. Bundled blocks | Blocks of decision 2, each checked by a load and analysis test | Owner has reviewed the values |
| 5. Finish | User manual, [project format](../architecture/project-format.md), protocol, frontend and MCP documents, validation log | Merge steps below |

An MCP operation `insert_block` in `edit_drawing` is a small addition after
phase 2. It changes `tests/services/mcp_tools.json`, so it is done last.

### Tests

- **Same result:** draw a feeder, analyse it, save it as a block, insert it in a
  new project with the same settings and analyse again. All results are equal.
  Once with a shared earth electrode and once with an own load profile.
- **Assemblies:** frame only selected; children only; two assemblies with loose
  elements; an assembly in an assembly; insert twice; save and reopen at once;
  undo and redo; ungroup, move, delete and renumber after insertion.
- **Project data:** profile key taken by another profile; networks and links;
  undo restores the network and profile lists.
- **Files:** broken JSON, unknown element code, wrong version, too large, ids
  such as `../x`, a name with special characters, read-only folder, bundled
  block not deletable.
- **Old blocks:** a block without a field whose default changed gets the earlier
  value (as C66 describes for paste).

### Branch and merge

The work stays on its own branch while other tasks run.

- Files likely to conflict: `services/drawing.py`, `model/drawing.py`,
  `earthnetworks.py`, `useEditor.ts`, `PalettePanel.vue`. New code goes into new
  modules to keep the changes there small.
- Left to the end, after merging `master`: the ADR number and index, backlog
  rows, the generated method table and schemas, and `mcp_tools.json`.
- **Baseline:** no result should change, since loading and analysing existing
  projects is not touched. The branch does not update `tests/baseline/`. After
  the merge the baseline is run once more. A difference is investigated, and
  accepted only with the owner's approval.

## Owner decisions

1. **Ordinary paste.** Should F3 and F4 also be corrected for copy and paste?
   Recommended: yes. Pasted elements that shared an electrode then keep sharing
   one. Saved projects do not change, only later pastes.
2. **Bundled blocks.** Which ones ship, and with what ratings? Recommended:
   build the blocks in the application, for the owner to review; until then the
   bundled list is empty. Values are not invented (rule 1).

## Alternatives considered

- **A group element with one symbol and hidden contents.** Needs ports,
  connectivity, results and undo inside elements, and a file format change.
- **Blocks linked to their copies.** An edit in the library would change
  finished projects and their results.
- **Blocks stored in the project file.** Changes the format and does not help
  the next project.
- **Whole projects as templates.** Do not cover parts of a sheet.

## Consequences

- Most of the work is shared with paste, and repairs it.
- A saved block does not follow later improvements of its source.
- Rotation, blocks over several sheets, inputs asked at insertion, and import
  and export in the interface are left out. Block files can be copied between
  user folders.

## Verification

Not built. The findings F1 to F6 were measured with a script on the backend
runtime on 2026-12-24; F7 is from the backlog.
