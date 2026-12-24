# 0072. One scale for the drawings of a report, and the earthing drawing

- Status: Requested by the owner on 2026-12-23; the details are as built, on
  `claude/determined-sagan-estw4i`
- Date: 2026-12-23
- Changed by: [ADR 0073](0073-report-drawings-at-full-size-on-their-own-paper.md) (D1)
- Changes: [ADR 0071](0071-report-schedules-drawings-and-shared-overlay-layout.md) D5 and D6

## Context

The report made each sheet as large as its page allows. The same symbol so had a
different size on every sheet, which reads as if the drawings had different
scales. The earthing overlay of the application was not in the report, because
its regions were worked out in the backend and its badges were placed in the
frontend (ADR 0071 D6).

## Decision

### D1. One scale

All drawings of a report have one scale, also those with results and with the
earthing (`reports/document/sheetsize.py`). It is the smallest of the scales that
the drawings could each have on their own page, and never above the size of the
drawing itself. A drawing that does not fit on the paper of the report at this
scale is on A3. As before, A3 is used only where a drawing would be below 70 %.

Consequence: one very large sheet makes all drawings small.

### D2. Earthing drawing

The section *Drawings* prints each sheet again with the regions of the earthing
systems, a badge at each connection to an earth network and a mark at each open
end of a protective conductor. This is an option, on by default. It comes from
the inputs and needs no analysis. The system is written at each region, so that
it can be read without colour.

### D3. One source for the application and the report

- `model/earthnetworkview.py` groups the elements into regions
  (`element_regions`); `drawing.earthing` uses it.
- `symbols/earthing.py` places the badges; `earthnetworks.overlay` returns their
  text and place, and the frontend draws them.
- The frontend keeps the theme colours, the hatch and the choice of one zone or
  network to show alone.

## Consequences

- The text of the report changes in the regression baseline: the titles and the
  legend of the earthing drawings. No calculated value changes.
