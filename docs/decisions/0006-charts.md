# 0006. Apache ECharts for interactive graphs; Matplotlib kept for reports

- Status: Accepted — approved by the owner 2026-11-29 on the M8 evidence (direction accepted 2026-11-26).
  The report-graph part is superseded by [ADR 0028](0028-report-graphs-plain-svg.md) (plain SVG, 2026-12-01)
- Date: 2026-11-26 (acceptance 2026-11-29)
- Related: [graphing](../architecture/graphing.md)

## Context

Interactive graphs (load profile editor, protection coordination, result
graphs) use Matplotlib embedded in GTK. Reports embed Matplotlib SVG images.

## Decision

- Interactive graphs use Apache ECharts (Apache-2.0) through EngineeringUI
  `charts/` wrappers. Curve evaluation and validation stay in Python.
- Report graphs keep Matplotlib with the `Agg` backend (moved out of the GTK
  module) until ECharts SVG output is shown to be equivalent for reports.

## Alternatives considered

- *Plotly.js* (MIT): strong log-axis support but heavier bundle and less
  flexible custom drawing for bands.
- *uPlot* (MIT): fast for time series but limited log-log banding and editing.
- *Custom D3/SVG*: maximum control, more code.

## Consequences

Two chart technologies coexist temporarily (ECharts in UI, Matplotlib in
reports). Styling roles must map to both from the same tokens.

## Verification

M8 capability table: log-log axes, polygon bands with hatching, draggable
points, large series, SVG export, themes.

## M8 evidence (2026-11-29)

Built on engine fixtures (four coordination cases equal to the legacy GTK
view, 16 load profiles, six result series): `EuiLogLogPlot`,
`EuiCurveEditor`, `EuiSeriesChart` and the `EuiChart` adapter in
`@kavilgroup/engineering-ui/charts` with ECharts 6.1.0 (Apache-2.0; zrender
BSD-3-Clause). Every row of the capability table was verified; details and
limits in [graphing §7](../architecture/graphing.md#7-m8-proof-of-concept-current).

| Measure (headless Chromium 158, Ryzen 7 7445HS) | Result |
| --- | --- |
| Coordination plot, first render (sample / 25 / 50 devices) | 15.8 / 14.7 / 18.6 ms |
| Zoom step (coordination / 50 devices) | 13.2 / 15.8 ms |
| Selection highlight update | 10 ms |
| 10 × 8,760-point series, first render / zoom step | 33.8 / 11.4 ms |
| SVG export (SSR) of the sample plot | 10 ms, 97 kB (10 kB gzip) |
| `charts` subpath, minified / gzip (with ECharts; components alone) | 888 / 256 kB; 40 / 13 kB |

Confirmed:

- ECharts for interactive graphs, wrapped by EngineeringUI; bands as
  `custom` series with decal hatching; log-axis minor grid drawn as mark
  lines (ECharts ticks log axes at decades only); zoom limited to one decade.
- Python keeps curve evaluation, scaling and validation
  (`gelectrical/model/coordination.py` builds the data set; the editor only
  snaps and clamps).
- Report graphs **stay on Matplotlib**: the ECharts SVG export shows the same
  content, but static output needs its own legend layout and a WeasyPrint font
  check before a switch (M12 may revisit).
