# 0005. Schematic rendering library: maxGraph vs custom SVG

- Status: Accepted — **custom SVG**, approved by the owner 2026-11-29 after testing both prototypes (decision rule accepted 2026-11-26)
- Date: 2026-11-26 (outcome and acceptance 2026-11-29)
- Related: [schematic editor §4 and §7](../architecture/schematic-editor.md#4-requirements-and-evaluation), [ADR 0004](0004-canonical-schematic-model.md), [validation log](../migration/validation.md)

## Context

The brief prefers maxGraph, subject to a prototype showing compatibility with
GElectrical's requirements. Alternatives are SVG.js or a custom SVG
implementation. GElectrical drawings are modest in size (tens to hundreds of
elements per sheet today) but must support precise coordinates, coordinate-based
junctions, adjustable busbars, title blocks and analysis overlays.

## Decision rule (accepted 2026-11-26)

Build both prototypes against the same fixtures and commands in M7. Choose
maxGraph if it passes every *must* criterion (connectivity, coordinate and
symbol fidelity, licence/maintenance) and is not worse on interaction
completeness, performance and code clarity; otherwise choose custom SVG with
EngineeringUI drawing utilities (SVG.js optional).

## Decision (accepted 2026-11-29)

**Custom SVG** (Vue-rendered SVG with `@kavilgroup/engineering-ui/drawing`
utilities; SVG.js not needed). maxGraph passes the *must* criteria but is
worse on performance (criterion 5, by more than an order of magnitude on the
1,000-element sheet), needs adapter overrides of its grid, selection and
event behaviour (criterion 6) and offers no per-element accessibility
(criterion 7). By the rule above, custom SVG is chosen. The owner tested
both prototypes and approved custom SVG on 2026-11-29, as the more flexible
choice for the long term.

The maxGraph prototype was removed after the approval; the measurements below
were taken while both existed (branch `feat/m7-schematic-editor-poc` before
the removal). The SVG prototype, the stub command recorder and the scripted
scenario are described in [schematic editor §7](../architecture/schematic-editor.md#7-m7-proof-of-concept-historical).

### Selection criteria with measurements

Measured with `tools/schematic_poc_bench.mjs` (removed on 2026-12-23 with the
proof of concept; last in commit `5ed7096`) on the production build
(`vite preview`), headless Chromium 158 (Playwright 1.65), AMD Ryzen 7 7445HS,
14 GiB, Linux. "Synthetic" is a sheet of 1,000 catalogue elements (with
labels) and 1,000 wires of two segments (2,000 segments).

| # | Criterion | Weight | maxGraph 0.25.1 | Custom SVG |
| --- | --- | --- | --- | --- |
| 1 | Connectivity fidelity | must | **Pass.** Same 12 commands and same resulting geometry as SVG for the scripted scenario (after the overrides in row 4); replayed through the services, connectivity equals the legacy engine (`test_schematic_replay.py`). Needs maxGraph's connection model switched off (`setConnectable(false)`, wires as terminal-less edges) | **Pass** (same commands, same replay) |
| 2 | Coordinate fidelity | must | **Pass.** Cell geometry read back equals the fixture for all 27 elements; no command on load | **Pass.** Rendered transforms equal the fixture; no command on load |
| 3 | Symbol fidelity | must | **Pass** for content: all element types render from the same scene; paths re-issued through the canvas API (parser for the scene path subset), colours resolved to literal values (maxGraph writes presentation attributes, so theme variables need a repaint), labels placed by text box (approximate ascent) | **Pass.** Scene paths inserted verbatim; the scene SVG rasterises like the Cairo renderer on every sheet of the 11 sample and coverage projects (`test_symbol_scene.py`, rsvg-convert, labels excluded) |
| 4 | Interaction completeness | high | Insert with R/C, wire drawing (port or double-click finish), junction display, click/toggle/box select, move, rotate, delete, zoom/pan, keyboard. Needed: `snapDelta` override (maxGraph snaps the dragged cell's bounds to the grid, which moved a breaker 40 instead of 32 units and put its ports off grid), `selectRegion` override (maxGraph selects contained cells; legacy selects touching), double click through maxGraph's event (native one is swallowed), frame cell made event-transparent (otherwise the rubber band and double click never start on the page), preview cells need their own non-pickable shape classes (the `pointerEvents` style only applies to swimlanes; otherwise the wire preview under the pointer swallows the finishing double click). Previews are temporary model cells | Same feature set with EngineeringUI utilities; no workarounds. Not prototyped in either: wire point editing, assemblies creation, copy/paste, busbar resize, overlays |
| 5 | Performance (synthetic) | high | Pan/zoom frame median **717 ms** (p95 883 ms; 645 ms script per view change: maxGraph repaints every cell on scale or translate; zoomed in 600 ms); selection of all 2,000 items 168 ms (**over** the 100 ms target), one item 114 ms; initial load 1.19 s (**over** 1 s) | Pan/zoom frame median **33 ms** (p95 50 ms; under 1 ms script; one transform attribute) — **over** the 16 ms target, see below; selection all 67 ms, one 67 ms; initial load 0.22 s |
| 6 | Code size and clarity | medium | About 560 lines component + 150 lines shapes + 31 lines path parser; five library overrides found one by one through failing scenario runs; cells mirror scene data | 567 lines component (about 210 of them CSS) + 33 lines layer renderer; uses 237 lines of reusable EngineeringUI drawing utilities |
| 7 | Accessibility | medium | Keyboard via the host element only; no names or roles per element (cells are anonymous SVG groups) | Elements are list items with accessible names (type and labels) and `aria-selected`; Tab/Shift+Tab move through elements, arrows move the selection |
| 8 | Maintenance and licence | must | **Pass.** Apache-2.0, releases about monthly in 2025–2026 (0.25.2 on 2026-11-20), still 0.x (API changes between minors) | **Pass** (own code, MIT utilities) |
| - | Security (rule 6, ADR 0011) | - | The bundle contains direct `eval` (`internal/utils.js` `doEval`), reached by XML codecs, stencil XML, popup-menu and toolbar codecs, and by `GraphView` when an edge style or perimeter name is not registered. Not reachable from our adapter's data, but a library path from style strings to code execution | No dynamic code |
| 9 | Bundle size | low | 540 kB minified, **128 kB gzip** | 16 kB minified, **5 kB gzip** |

Frame times: with nothing changing, the same headless browser delivers
frames every 16.7 ms (idle baseline in the run). The custom SVG candidate
needs two frames per view change on the synthetic sheet (33 ms median,
under 1 ms of script: the cost is style and paint of about 20,000 SVG nodes
in headless software rendering), so it **misses the 16 ms target** at 1,000
elements in this setting, while meeting it on the sample sheet sizes used
today. maxGraph needs 36–45 frames per view change. Follow-up for M9/M10:
measure headed on the target laptops (GPU rasterisation), and if needed pan
and zoom through a composited layer during the gesture and cull off-screen
elements.

## Alternatives considered

maxGraph (`@maxgraph/core`, Apache-2.0); custom Vue SVG; SVG.js (MIT); Konva or
canvas-based libraries (rejected: canvas loses SVG symbol editability and crisp
vector output at fractional scaling).

## Consequences

- The schematic editor is a Vue SVG component in `modern/src/` on top of
  `@kavilgroup/engineering-ui/drawing`; generic interaction pieces (viewport
  handling, rubber band, drag preview) move into EngineeringUI as components
  with stories when M10 needs them.
- `@maxgraph/core` and `modern/src/schematic/maxgraph/` were removed on
  2026-11-29 after the approval; no `eval` from a diagram library enters the
  bundle.
- The scene format (`gelectrical/symbols/scene.py`) becomes the backend's
  `drawing.scene` query in M9; the stub backend is removed then.
- Large-sheet performance relies on one viewport transform and memoised
  element groups; sheets far above 1,000 elements may need culling of
  off-screen elements (not needed for today's projects).

## Verification

Filled selection-criteria table above. Evidence: `tests/engine/test_symbol_scene.py`,
`tests/services/test_schematic_replay.py`, `modern/src/schematic/schematic.spec.ts`,
`packages/engineering-ui/tests/drawing.spec.ts`, and the
`tools/schematic_poc_bench.mjs` output recorded in the
[validation log](../migration/validation.md) M7 entry.
