# 0041. Cable current ratings from the published tables

- Status: Accepted (owner, 2026-12-11: C14, C15, C01 and C05 approved);
  implemented 2026-12-11 on `feat/earthing-inputs` together with C05
  (methods F and G, sizes up to 630 mm²); baseline updated 2026-12-11 (owner approval). See the decision record at the end.
- Date: 2026-12-09
- Related: [backlog](../backlog.md) C01, C14, C15 (findings of Q01),
  [calculations audit](../audits/2026-12-06-calculations-audit.md) (H2,
  improvement 2), [ADR 0034](0034-calculation-corrections-c1-c4.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The *LV Cable (IEC)* element calculates the tabulated current-carrying
capacity from the formulae I = a·S^m of IS 732:2019 Annex U, Table 44 (the
same coefficients as IEC 60364-5-52:2001 Table C.52-1). Since Q01 the
coefficients are in `gelectrical/database/standards/current_capacity.json`,
and `tests/engine/test_standards.py` compares them with the published
current-carrying capacity tables (IS 732:2019 Tables 21 to 24 and 29 to
32, transcribed to `tests/engine/data/is732_current_capacity.json`).

Over all 868 published cells up to 300 mm² (copper and aluminium, PVC and
XLPE, two and three loaded conductors):

| Method | Cells | Formula ≠ table | Formula against table |
| --- | --- | --- | --- |
| A1, A2, C, D1, E | 620 | 1 (with 47.5 mm² for 50 mm²) | exact except Table 21 copper A1 240 mm² (320 A against 321 A) |
| B1 | 124 | 32 | up to +11.2 % (aluminium XLPE, three loaded, 300 mm²); all deviations above the table |
| B2 | 124 | 32 | −0.6 % to +6.1 % |
| D2 | 108 | 99 | −5.1 % to +10.7 % (D2 is taken as 1.1 × D1) |

Three defects follow:

1. **C14, B1 and B2 above about 120 mm²**: the tables of IS 732:2019 (from
   IEC 60364-5-52:2009) were revised for these methods, the coefficients
   were not. The formula overstates the rating, which is unsafe (loading,
   overload protection and cable sizing checks pass where they should fail).
2. **C15, 50 mm²**: Annex U says to use 47.5 mm² in the formula for 50 mm²
   cables with extruded insulation. The element uses 50 mm², about 2 % high
   at 50 mm² for every method.
3. **C01, D2**: Tables 21 to 24 give method D2 (column 8), but Table 44 has
   no coefficients for it; the element approximates D2 as 1.1 × D1.

The element only offers the standard sizes of the tables (1.5 to 300 mm²
copper, 2.5 to 300 mm² aluminium; the size is a selection list), so every
rating it calculates is a published cell.

## Proposal

### 1. Ratings from the table cells

The tabulated rating is the published cell of IS 732:2019 Tables 21 to 24
(methods A1 to D2) and 29 to 32 (method E), selected by conductor material,
insulation, number of loaded conductors (*type of cable*), method and size.
The formulae are no longer used for the rating.

- The transcribed tables move from `tests/engine/data/` to
  `gelectrical/database/standards/current_capacity_tables.json` (source,
  table and column recorded), produced by
  `tools/standards/transcribe_is732.py`.
- `current_capacity.json` (Table 44) stays as reference data: the
  conformance test keeps checking that the formulae reproduce the cells of
  A1, A2, C, D1 and E, which guards the transcription.
- Rounding: none (the cells are already rounded per Annex U).
- Everything downstream is unchanged: derating factors, the harmonic and
  neutral rules (Annex V, ADR 0040), parallel circuits, damage curves.

### 2. Sizes without a cell

Aluminium 2.5 to 10 mm² has no D2 value in Tables 21 to 24 (the column is
blank). Options for the owner:

- (a) use the D1 cell of the same size: on the safe side, since D2 is
  mostly above D1 for small sizes (copper 1.5 to 10 mm², Tables 21 to 24:
  −3.4 % to +12.1 %, one cell below; aluminium 16 mm²: D2 above D1 in all
  four tables);
- (b) no rating: the element reports the combination as not covered by the
  standard and the rules check fails the line.

Draft choice: (a), with a note on the element's calculated derating text.

### 3. Not in scope

- Methods F and G and sizes above 300 mm² (backlog C05): the tables are
  already transcribed; adding the methods is a separate change.
- AC resistance, derating factors and grouping (unchanged; they match
  Tables 33 to 39).

## Alternatives considered

- **Keep the formulae, correct the three defects** (47.5 mm² for 50 mm²,
  table cells only for B1 and B2 above 120 mm² and for D2). Same results as
  the proposal except the one A1 cell, but two sources for one quantity.
- **Refit the coefficients** for B1, B2 and D2 to the 2019 cells. Not
  published; the fitted values would be our own and need their own tests.
- **Interpolate between cells** for non-standard sizes. Not needed while the
  size is a selection list; revisit with C05.

## Consequences

Engineering results change (regression baseline §6). Cables in the
baseline projects whose tabulated rating changes:

| Project | Cable | Conductor, insulation | Loaded | Method | Size (mm²) | Before (A) | After (A) | Change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `sample.gepro` | W2 | Aluminium, XLPE | 3 | D2 | 120 | 192 | 197 | +2.6 % |
| `sample.gepro` | W4 | Aluminium, XLPE | 3 | D2 | 120 | 192 | 197 | +2.6 % |
| `kerala_inspectorate_sample` | W2 | Aluminium, PVC | 3 | D2 | 300 | 271 | 282 | +4.1 % |
| `kerala_inspectorate_sample` | W3 | Aluminium, PVC | 3 | D2 | 185 | 209 | 214 | +2.4 % |

The other 46 IEC cables of the baseline projects keep their rating (no B1
or B2 cable above 120 mm² and no 50 mm² cable whose cell differs). Loading
percentages and the line protection, loading and neutral rules of these
four cables follow; the full before/after values of the capture are
recorded in the validation log when implemented.

In user projects, B1 and B2 cables above 120 mm² lose up to 11 % of their
rating, and D2 cables change by −5 % to +11 %: some lines that passed the
loading and overload protection rules fail after the change. Release notes
state this.

## Verification

- `tests/engine/test_standards.py`: the strict expected failures of B1, B2,
  D2 and the 50 mm² element rating turn into passing tests (and are made
  normal tests); the element rating equals the published cell for every
  material, insulation, loaded conductors, method and size.
- Regression baseline: re-capture after owner approval of the values above.

## Open questions for the owner

1. Ratings from the table cells for all methods (proposal), or formulae with
   the three corrections (alternative 1)?
2. Aluminium 2.5 to 10 mm² in method D2: D1 cell (a) or not covered (b)?
3. Do it now, or together with C05 (methods F and G, sizes up to 630 mm²)?

## Decision record and implementation notes (2026-12-11)

Owner decisions (2026-12-11): C14, C15, C01 and C05 approved; the open
questions are settled as follows.

1. **Ratings from the table cells** for every method (the proposal). The
   transcribed tables are engine data
   (`gelectrical/database/standards/current_capacity_tables.json`, written
   by `tools/standards/transcribe_is732.py`), read by
   `core.standards.tabulated_capacity`. The Annex U formulae
   (`current_capacity.json`) stay as reference data for the conformance
   tests only.
2. **No rating where the table has no cell** (option b), for example
   aluminium 2.5 to 10 mm² in method D2, sizes above 300 mm² in the
   multi-core methods, or method G with two loaded conductors. Substituting
   another column (option a) would be a made-up value (AGENTS.md rule 4):
   copper D2 is below D1 in one cell. The element shows *no rating in IS 732
   for this size and method* in its derating text, its current rating is 0
   (so the loading and protection rules fail), and the new rule *Current
   rating given by IS 732 for the size and method* fails for it.
3. **Together with C05.** Laying types *Reference method F* (single-core
   cables touching in free air) and *Reference method G* (single-core
   cables spaced in free air) are added after method E; the size lists run
   to 630 mm².
   - F, two loaded conductors: Tables 29 to 32 column 4. Three loaded: flat
     touching (column 6) on perforated tray, vertical perforated tray or
     ladder, or trefoil (column 5) in the same three arrangements.
   - Grouping of F: IS 732:2019 Table 40 (circuits per tray 1 to 3, trays
     1 to 3; 1 to 2 for vertical trays where the table stops). Note 6 of
     the table (m parallel conductors count as m circuits) is left to the
     user's *number in group*, as for the other methods.
   - G: flat spaced horizontal (column 7) or vertical (column 8), three
     loaded conductors only; IS 732 gives no grouping factors for G, so it
     is one circuit (factor 1).
   - The reactance X of single-core cables stays an input (library or
     user); X0 of a core return uses the 4-core relation (ADR 0044), which
     is an approximation for single-core cables.

**Before and after** (18 baseline projects against the ADR 0044 capture):
exactly the four cables of the consequences table change rating —
`sample` W2, W4 192 → 197 A; `kerala_inspectorate_sample` W2 271 → 282 A,
W3 209 → 214 A — with their loading (for example 50.4 → 49.1 %). No rule
outcome changes; the new rating rule passes for every IEC cable.

**Tests:** `tests/engine/test_standards.py`
`test_cable_rating_is_the_published_cell` checks the element against the
transcribed cell for every material, insulation, loaded conductors,
method, arrangement and size; the 50 mm² test is a normal test; the B1, B2
and D2 formula findings stay as strict expected failures of the formula
data, which the element no longer uses.
