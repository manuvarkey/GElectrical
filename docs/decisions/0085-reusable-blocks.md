# 0085. Reusable blocks of elements

- Status: Built on a branch (2026-12-24), scope and paste rules set by the
  owner 2026-12-24; the values of the bundled blocks are open for owner review
- Date: 2026-12-24
- Related: [ADR 0011](0011-safe-expressions.md) (clipboard payload),
  [ADR 0022](0022-schematic-editing.md) (floating scene, paste),
  [ADR 0047](0047-earth-networks.md) (earth networks; D5 replaces its copies of
  networks on paste), backlog C66

## Context

Users draw the same groups again and again: a transformer incomer, a motor
starter, a distribution board. The owner asked for blocks in the bundled library
and in the user library, which the user can add and delete. After insertion the
elements are normal elements. Assemblies inside blocks must work.

Copy and paste gives most of it. Trials found these gaps in it:

| No. | Found in copy and paste | Now |
| --- | --- | --- |
| F1 | A pasted assembly had no children until the next drawing change; saving at that moment lost the grouping | Fixed: children are set in the paste itself |
| F2 | Copying an assembly frame alone copies an empty frame | Fixed for blocks (D4); open for ordinary copy |
| F3 | Elements that shared an earth network got separate copies of it | D5: no earth connection after a paste |
| F4 | A load profile key missing in the target project was pasted as it was | D5: reset to the default profile |
| F5 | References are kept, and *New elements only* does not renumber them | Blocks: reset to `Q?` (D5). Unchanged for paste |
| F6 | Held at the first port of the first element | Blocks: D6. Unchanged for paste |
| F7 | Pasted elements do not go through the migrations (C66) | Blocks: migrated when read. Open for paste |

## Decision

### D1. A block is a stored copy, not a new element type

No new element code and no change to the `.gepro` format. Placing a block makes
ordinary elements that keep no link to it.

### D2. Two libraries

| Library | Folder | User may |
| --- | --- | --- |
| Bundled | `gelectrical/database/blocks/` | Place |
| User | `<user data>/database/blocks/` | Add, place, delete |

### D3. File format

One UTF-8 JSON file for each block, named by its id:

```json
{"format": "gelectrical-block", "version": 1,
 "name": "SPN DB, 4 way", "category": "Distribution boards",
 "description": "", "file_version": "GELECTRICAL_FILE_REFERENCE_VER_2",
 "content": {"format": "gelectrical-elements", "version": 1,
             "elements": [], "assemblies": {}}}
```

`content` is the clipboard payload, so there is one validator and one way in.
The migrations of element data run when a block is read. A file of another
version, with unknown elements or damaged is listed with the reason and does not
hide the others. An id is a plain file name and cannot lead out of the folder.
Files are written atomically.

`file_version` must be the current project version. The next version of the
project format has to add its migration of blocks (`READABLE_VERSIONS` in
`persistence/blocks.py`).

### D4. Assemblies

- Selecting a frame takes in all its elements, and the wires that run between
  them (an assembly does not list its wires).
- Membership is stored as positions in the block. Placing sets the new children
  in the same transaction.

### D5. What a paste and a block do with project data

Owner decision of 2026-12-24: nothing is added to the target project.

| Data | Paste and block |
| --- | --- |
| Earth networks | **Every** connection to an earth network is removed. The user connects the copies; the rules check lists earthed neutrals without an earth electrode (E-29) |
| Load profile | Kept if the project has the key, else the default profile. A key that exists but is another profile there cannot be detected |

Blocks only: references go back to `Q?`, so that *Renumber, New elements only*
numbers them, and cross references are refused, as two copies with one reference
would be joined electrically. Results are never stored.

### D6. Snap point

The first element is the one with the topmost, then leftmost first port. `C`
changes the port, as for a paste.

### D7. Services

`blocks.list`, `blocks.get` (clipboard text), `blocks.save` and `blocks.delete`
are queries: they change library files, not the project, so they add no undo
entry (as `protection.export_settings`). Placing uses `drawing.floating_scene`
and `drawing.paste`; there is no second insert command.

### D8. User interface

*Blocks* tab in the left panel, with one search over two parts: *My blocks* on
top, marked with the accent colour and open at first, then *Standard blocks*.
Click to place; delete, with a question, for the user's own blocks only. *Save as
block* on the Home tab opens a dialog for name, category and description.

### D9. Bundled blocks

`tools/build_blocks.py` draws the 10 blocks with their 90 variants with the
service commands (`pixi run build-blocks`); a test compares the files with its
output.

| Category | Blocks and options |
| --- | --- |
| Distribution boards | 1 phase DB (ways, RCCB); 3 phase DB, normal (ways, common RCCB); 3 phase DB, phase segregated with a single phase RCCB for each phase (ways). 4, 6, 8 or 12 ways, for each phase in a 3 phase DB |
| Supplies and main boards | Transformer incomer 250 to 2500 kVA, generator incomer 125 to 1000 kVA, mains/DG changeover 100 to 630 A, bus coupler 400 to 2500 A |
| Outgoing circuits | Feeder 32 to 400 A, direct on line motor 2.2 to 75 kW, capacitor bank 25 to 100 kVAr |

Ratings have every step of the R10 series (IEC 60059) in these ranges (owner,
2026-12-24): 1, 1.25, 1.6, 2, 2.5, 3.15, 4, 5, 6.3, 8 and their multiples of ten.
Exceptions:

- Breakers have 320 A and 3200 A for the steps 315 and 3150, as in the breaker
  list of the program.
- There is no 800 kVA transformer: the IS 1180 table of the program has none.
- Motors have their standard powers, and breaking capacities the usual classes of
  the makers. Neither is an R10 series.

Vertical DBs were removed again (owner, 2026-12-24). The ways of a board are
80 pt apart, main busbars have the program's own bay width (96 pt). A test
checks in every block that no device or wire reaches into the label of another
device, also with a long reference (`A10-Q100`).

The numbers of ways follow published ranges:
[Eaton Memshield 3](https://www.eaton.com/ng/en-gb/catalog/low-voltage-power-distribution-controls-systems/memshield-3-mcb-distribution-board.html),
[ABB](https://library.e.abb.com/public/c792c755802e447497e02ec78aca7041/Distribution16%20v.02.pdf),
[Legrand Ekinox3](https://www.legrand.co.in/ecatalogue/qrcode/ekinox3-etpn-dbs).
The circuit types are the usual ones of LV design programs; the exact list of
Ecodial could not be confirmed. No maker's source was found for a board with one
RCCB for each phase; its arrangement is an assumption.

The devices are generic. These values are choices, to be checked by the user:

- Outgoing 16 A, incomer 40 A (1 phase) and 63 A (3 phase); RCCB 30 mA.
- MCB and RCCB 10 kA, MCCB 36 kA, ACB 50 or 65 kA.
- Generator X''d 0.12 pu and X0 0.05 pu, the presets of the program
  ([ADR 0084](0084-generator-earth-faults-and-neutral-impedance.md)).
- Overload relay class 20, the lowest class that the starting current of the
  library motors does not trip (rule V-03).
- Cables: smallest size for the breaker rating at the preset laying and 100 m.

With a 7 kA supply the rules check still reports items on some blocks, for the
user to settle with real data: disconnection time and protective conductor at
100 m, let-through energy of small cables behind generic breakers, and
selectivity between MCBs in a board. The engine needs an external grid, so a
generator incomer alone cannot be analysed.

### D10. Variants

Owner, 2026-12-24. A file may have two more entries:

```json
"family": "1 phase DB", "options": {"Ways": "8", "RCCB": "30 mA"}
```

- Files with the same library, category, family and option names are the
  variants of one block. The options are labels: their values **select a file**,
  whose elements are placed as they are. An option never changes an element.
- Only variants that exist can be selected. Another value for one option keeps
  as many of the other options as it can.
- Both libraries use the pattern. The application only reads it: a user saves
  each variant as a block and adds the two entries to the files. Files of saved
  blocks are named after the block (`site-board-3f2a.json`) and have these
  entries on lines of their own on top.
- A file with wrong entries, or with the options of another file, is listed with
  the reason and cannot be placed until it is corrected.
- *Delete* removes one file: the variant being placed, else the one that a
  click would place. The question names its options.

### D11. Size of the implementation

Reviewed on 2026-12-24 for a simpler way. All rules about files, families and
content are in `persistence/blocks.py`; `blocks.list` gives finished blocks with
their variants, so the frontend groups nothing. The frontend part is in
`useBlocks.ts` and two components. Every other module has only the connection
that any new panel or command needs. Placing uses the paste as it is.

Not simplified, with the reason:

- The search for the wires of an assembly (`with_children`): without it a group
  saved by its frame would lose its connections.
- The migrations when a block is read: without them an old block would take new
  preset values, and so other results.

## Alternatives considered

- **One file with all variants of a family.** Large, and hard to edit by hand.
- **Drawing boards from entered values.** Any number of ways, but the drawing
  code moves into the application, and users cannot define their own. Can be
  added later behind the same options.

- **A group element with one symbol and hidden contents.** Needs ports,
  connectivity, results and undo inside elements, and a file format change.
- **Blocks linked to their copies.** An edit in the library would change
  finished projects and their results.
- **Blocks stored in the project file.** Does not help the next project.
- **Copying earth networks and load profiles with the block.** Rejected by the
  owner: a paste adds nothing to the project.

## Consequences

- An ordinary copy within one project loses its earth connections too.
- Rename, rotation, blocks over several sheets and an MCP operation are left
  out.
- No result of an existing project changes.

## Verification

See the [validation log](../migration/validation.md), 2026-12-24.
