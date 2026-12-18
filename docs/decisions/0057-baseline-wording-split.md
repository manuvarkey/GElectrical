# 0057. Regression baseline: values and wording apart

- Status: Accepted (2026-12-18, owner request)
- Date: 2026-12-18
- Related: [regression baseline](../migration/regression-baseline.md)
  sections 6 and 6.2, [testing](../testing.md)

## Context

The regression baseline (`tests/baseline/`) stores, besides every
calculated value, the words around them: field and result captions, units
of display, rule messages, undo labels and the report text. All of it was
compared exactly, and every difference needed the route of section 6: an
ADR, a before/after table of values and owner approval.

For a caption fix that route is heavy and says nothing: there are no
values to put in the table. Caption, unit and tooltip work therefore
collected as "pending baseline updates" (section 6.1), and while one was
pending, the baseline tests of every project failed, so a real value change
in the same projects would not have stood out.

## Decision

1. **Two kinds of baseline data.** *Wording* is what the user reads but no
   calculation uses: the JSON keys `caption`, `tooltip` and `unit`, the
   editor flag `status_floating`, the `message` of `rules.json`, the
   `label` of `undo.json`, and report text whose numbers are the same and
   in the same order. Everything else, every number and every structure
   included, is *values and structure*.
2. **Two tests.** `test_project_matches_baseline` checks values and
   structure, with the tolerances of section 3, and its failures still need
   section 6. `test_project_wording_matches_baseline` checks wording.
3. **Wording is accepted with one command, no ADR.**
   `pixi run -e test baseline-accept-wording --reason "..."`
   (`tools/baseline/accept_wording.py`) copies only wording leaves from a
   fresh capture into `tests/baseline/` and records the reason in
   `tests/baseline/wording-log.md`. It never writes a number or a
   structure, and it does not touch drawings.
4. **The list of wording keys is fixed here.** Adding a key to it needs
   an ADR, because a key on that list is no longer guarded by the values
   route.

## Consequences

- Caption, unit, tooltip and message fixes go into the baseline in the
  same commit as the code, reviewed as text; the values test stays green
  and keeps its meaning.
- A unit label counts as wording because values are compared on their
  own: a unit fixed without changing the value is a label fix, and a value
  that is rescaled together with its unit still fails the values test.
- Report text with a changed number, a selection value, a reordered rule
  list and any drawing pixel change remain value changes.
- Section 6.1's pending updates that only change wording can be applied
  with the tool.
