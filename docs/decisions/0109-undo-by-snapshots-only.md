# 0109. Undo by snapshots only

- Status: Accepted (owner, 2027-01-02); the changed labels of AI changes (point 4) wait for approval
- Date: 2027-01-02
- Related: [ADR 0009](0009-undo-transactions.md), [ADR 0019](0019-service-layer-implementation.md) (replaces its point 2),
  [evaluation of the code structure](../audits/2027-01-01-code-structure.md) question 4

## Context

The application undoes a command by restoring a snapshot of the project (ADR 0009). The engine still had the undo of the
GTK application: each method that changes the project was a generator with a second half that reverses it. Since GTK
was retired, no user ran these second halves. The services used the generators for one thing only, the label of a command.

So each change had to be written twice, and the second half was seen by tests only. It had a known fault that no user
could meet: undoing the deletion of the first element put it at the end of the sheet.

## Decision

1. **The engine only changes the project.** Its methods are plain methods. The undo stack, `@undoable`, `group` and the
   recording of labels are removed.
2. **The service command is the unit of undo**: one transaction, one undo entry, one revision, one change event. Nothing
   changes here.
3. **The command gives its label.** A fixed label stands in `@command(name, label='...')`. A label that names an element
   or a number is set by the command in `ctx.label`.
4. **Labels of AI changes.** An MCP call that runs one command has the label of this command, with `AI: ` in front. A call
   that runs several has the label of the tool, as before.

## Alternatives considered

- *Keep both*: two ways to undo, of which one is never used.
- *Engine methods return a label*: the engine would still hold texts that only the history shows.

## Consequences

- All labels of the desktop are the same as before. Of the MCP calls, those with one operation that had no label in the
  engine now name the change, for example `AI: Rotate element` in place of `AI: Edit drawing (1 operations)`.
- Code that uses the engine without the services (tools, tests) has no undo.

## Verification

`tests/services/test_undo_labels.py` (label, one entry, stored document, undo and redo of each command),
`test_undo_of_every_part.py` (each stored part, and undo of all and redo of all steps on the baseline projects).
Comparison with the code before: [validation log](../migration/validation.md), entry of 2027-01-02.
