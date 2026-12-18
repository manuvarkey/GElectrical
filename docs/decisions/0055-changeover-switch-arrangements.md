# 0055. Changeover switch arrangements

- Status: Proposed (2026-12-18)
- Date: 2026-12-18
- Related: [ADR 0053](0053-neutral-of-changeovers-and-four-pole-devices.md),
  [project format](../architecture/project-format.md#4-compatibility-policy-current),
  backlog Q06

## Context

The changeover switch (`element_co_switch`, `gelectrical/elementmodel/switch.py`
class `ChangeOver`) is placed from the palette as one supply above and two
outgoing ways below. The usual use of a changeover is the other way round:
two supplies (mains and generator, two transformers) above and one outgoing
circuit below, the switch selecting the supply. The owner asked for that
reverse arrangement.

A study of the current code found that the reverse arrangement already
exists:

- The field `model` (caption *Model*, values *Model 1* and *Model 2*, no
  tooltip) chooses the symbol. *Model 1* draws the common terminal at the top
  (port 0 at (3, 0)) and the two ways below (ports 1 and 2 at (1, 6) and
  (5, 6)). *Model 2* draws the two ways at the top (ports 1 and 2 at (1, 0)
  and (5, 0)) and the common terminal below (port 0 at (3, 6)).
- In both, port 0 is the common terminal. The pandapower model is two bus
  switches, port 0 to port 1 (closed in position 1) and port 0 to port 2
  (closed in position 2); `NetworkModel.element_links` joins the common
  node to the selected way and keeps the other way as an open link with the
  PE running through (ADR 0048); `parallel_source_groups` and E-27
  (`bonded_source_ties`, ADR 0053) work on the nodes, not on the drawing.
  Nothing in connectivity, the earthing model or the rules check assumes
  which side of a changeover is upstream: the direction comes from the
  network graph.
- `tests/projects/cov_earth_topology.gepro` already has a *Model 2*
  changeover (K1, position 2), so the regression baseline covers it.

What is missing is that a user can find it: the choice is hidden behind
"Model 1 / Model 2" in the properties, it is not offered when placing, and
nothing explains it.

## Decision

1. **No new element code and no new field.** The reverse arrangement stays
   `element_co_switch` with `model` = *Model 2*. Field values *Model 1* and
   *Model 2* keep their stored text and meaning (compatibility policy items
   4 and 5), so every existing `.gepro` loads unchanged and no migration is
   needed.
2. **Chosen at insert (pending owner approval).** `model` should be an
   insert-time field (`status_floating`, B03): the insert form would offer it
   while placing, and the floating symbol would show the chosen arrangement
   before the click, as busbars do with their port counts. The regression
   baseline stores each field's flags in `model.json`, so this one flag
   changes `fields/model/status_floating` of the changeovers in
   `cov_advanced` and `cov_earth_topology` (no result moves). It is left
   out until the owner approves that baseline update; it is one argument
   in `ChangeOver.__init__`.
3. **Plain words.** The field `model` keeps its caption *Model* (the report
   prints element captions, and the regression baseline holds that text) and
   gets a tooltip that names both arrangements ("one supply above, switched to one
   of two outgoing circuits below"; "two supplies above, either one switched
   to the outgoing circuit below"). `position` gets a tooltip (1: left way,
   2: right way). The palette tooltip says which field sets the
   arrangement. Captions and tooltips are not stored in project files.
4. The default for a new changeover stays *Model 1*, so new projects and
   scripts (MCP `insert` without fields) behave as before.

## Alternatives considered

- **A second element code** (for example `element_co_switch_2in`) with its
  own palette entry. Rejected: it duplicates the class and every place that
  names `element_co_switch` (`element_links`, E-27, `parallel_source_groups`,
  rules-table scope), and the new code would be permanent. It would also
  give two ways to draw the same device.
- **A second palette entry that places `element_co_switch` with *Model 2*
  preset.** Needs palette presets in the registry, catalogue DTO and
  frontend for one element. The insert-time field gives the same result with
  the existing mechanism.
- **Rename the stored values** to descriptive text. Needs a file version
  step and migration for a display-only gain; the tooltip carries the
  explanation instead.

## Consequences

- No engineering result changes: the power model, links and rules do not
  read `model`, and the stored values are unchanged.
- Reports are unchanged. A clearer caption (*Arrangement*) was tried and
  left out: it changes the element tables of the report text in the
  regression baseline (`cov_advanced`, `cov_earth_topology`), which needs
  owner approval.
- Changing the arrangement of a placed changeover moves its ports (as
  before); wires stay where they were and must be reconnected. Choosing the
  arrangement at insert (decision 2) would avoid this.

## Verification

- `tests/engine/test_changeover.py`: port positions of both arrangements,
  the closed switch joins port 0 to the selected way in both, and the
  `model` tooltip names both arrangements.
- `pixi run -e test test`: regression baseline unchanged (it includes the
  *Model 2* changeover K1 of `cov_earth_topology`).
