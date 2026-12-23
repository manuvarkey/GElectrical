# 0069. Network graph pages from templates, and tooltips that can be pinned

- Status: Built 2026-12-23 on `claude/gifted-clarke-38c9mi`, approved by the
  owner after a review of the code of ADR 0067 and 0068
- Date: 2026-12-23
- Related: [ADR 0031](0031-report-definition-and-settings-refresh.md),
  [ADR 0067](0067-network-graphs-results-overlay-and-drawing-modes.md),
  [ADR 0068](0068-earth-graph-with-return-bars-and-dead-sections.md)

## Context

- Page, style and script of the two graph pages were Python strings, out of
  reach of a formatter, and no test ran the script.
- One module of 915 lines held the earth diagram, with a drawing function of 238
  lines. Both drawings had their own copy of the caption helpers.
- A tooltip left out every row after the 18th of a group without saying so: *UE
  permissible* of a node, the return conductor of a cable, the earthing system
  of a transformer. Without the limit it would be higher than the window.

## Decision

### D1. The page is a template, the drawing is Python

- `templates/graph/page.html` (Jinja2, autoescaped, the environment of the project
  report), `graph.css`, `earth.css` and `graph.js`. Prettier formats the style and
  the script. The page still holds all of them, so it needs no other file.
- The SVG stays in Python. Its work is geometry, which a template does not make
  simpler, and in a trial a template was about five times slower for the symbols.

### D2. Modules

| Module (`gelectrical/reports/`) | Task |
| --- | --- |
| `networkgraphs.py` | What is drawn, from the finished analysis |
| `networkchecks.py` | Connection check |
| `powerdiagram.py` | Layout and SVG of the power network |
| `earthdiagram/` | `parts`, `layout`, `canvas`, `signs`, `drawing`, `legend` of the earth network |
| `svgparts.py` | Symbols, captions and colours that both drawings use |
| `graphpage.py` | The page around a drawing |

- The layout of the earth diagram is worked out once (`earthdiagram.plan`) for
  drawing and legend.
- `PandaPowerModel` keeps the rows of its load flow network (`loadflow_buses`,
  `loadflow_rows`). The graph no longer works them out again.

### D3. Tooltip

- The page has every row. Results come before the input data.
- On hover and keyboard focus the tooltip takes at most 70 % of the window
  height. Rows that do not fit are left out from the end, with their number.
- A click or Enter pins it as a panel with every row, which scrolls. Escape or a
  click elsewhere closes it. A drag that starts on a symbol still pans.

## Alternatives considered

- **Everything in Jinja2:** see D1.
- **Graphviz or a JavaScript graph library:** one more dependency, and the two bars
  of a node in the earth graph would still need drawing code of our own.
- **No limit on the tooltip:** the end of it would be outside the window.

## Consequences

- The drawings, legends, checks and tables are the same as before. No calculated
  value changes.
- The gaps where conductors cross are found with sorted lists, so large networks
  are drawn faster.
