# 0073. Report drawings at full size on the paper of their sheet

- Status: Requested by the owner on 2026-12-24; as built on `report-drawings-full-size`
- Date: 2026-12-24
- Changes: [ADR 0072](0072-one-scale-of-report-drawings-and-earthing-drawing.md) D1,
  [ADR 0071](0071-report-schedules-drawings-and-shared-overlay-layout.md) D5

## Context

ADR 0072 gave all drawings of a report one scale: the smallest at which each
fits on the paper of the report, or on A3. The engineer already chose a paper
size and orientation for each sheet, and the report chose again. A3 sheets came
out at 46 % on A4 and 75 % on A3, and one large sheet made every drawing small.
A test render (2026-12-24) showed that a sheet can be printed at its own size,
with the report text in its frame.

## Decision

### D1. Full size, on the paper of the sheet

Each drawing is printed at 1:1 on a page of the sheet's own size and
orientation, custom sizes included (`reports/document/sheetsize.py`). The page
margins are the sheet's frame, read from its template, so the drawing area of
the sheet is the content of the page. A symbol has the same size on every
drawing, and the same size as when the sheet is printed from the application.
The pages of text keep the paper of the report.

### D2. The report text in the frame

- The reference grid, the border lines and the title block are not printed.
  The corners of the drawing area are marked with lines of 19 mm (3/4 inch).
- The top strip of the frame holds the title of the drawing; the bottom strip
  holds the footer of the report and the page number.
- The legend, the note and the drawing number and revision of the sheet are in a
  box of the size of the title block, where the title block is. It has no
  border, as it is always in a free place of the drawing (D4).
- The section title is not printed on drawing pages. It stays in the contents
  and the PDF bookmarks.

### D3. Numbered titles

The title of a drawing ends with the position of its sheet and the number of
sheets, as "Earthing - Main board (2/3)". The number is the same in every set of
drawings and matches the sheet number in the title block. A set leaves out a
sheet with nothing to show, so a gap tells that this sheet has none.

### D4. The box never hides the drawing

The box is placed in the title block area when no element, label or badge is
there. Otherwise it goes to the free place nearest to it in the drawing area.
With no free place, or when its text would not fit, the legend is printed on the
page after the drawing, and the title of the drawing says so.

### D5. Elements outside the frame

A drawing with elements, labels or badges outside the drawing area of its sheet
is reduced, alone, until everything fits. Its title gives the scale. Nothing is
cut off.

### D6. Option: the report paper

The sections *Drawings* and *Results on drawings* have the option *Paper of the
drawings*: the paper of each sheet (default, D1) or the report paper. On the
report paper each drawing is on a page in the orientation of its sheet, with the
margins of the sheet's frame, so that the heading and the footer stay as far from
the edge as on a full size page. A drawing whose drawing area fits on that page
stays at full size; only a larger one is reduced, alone, until it fits. One scale
for all was tried first: it made drawings that fit smaller, and an A4 sheet on A4
too narrow for its legend box, so it was dropped at the owner's review. The title
does not give the scale. The legend box and its text keep their size; the box
stays within the drawing area, and goes beside or below it only when the area has
no free place. D4 and D5 apply as on the paper of the sheet.

## Consequences

- One PDF can have pages of several sizes. For a report on one paper size the
  user chooses the report paper (D6).
- The stylesheet is made after the sections, as it has one page style for each
  size of sheet in the report.
- There is no separate report check: D4 and D5 are stated on the drawing page,
  in the PDF and in the preview.
- The report text in the regression baseline changes: the numbers in the titles
  and the drawing number and revision in the box. No calculated value changes.
