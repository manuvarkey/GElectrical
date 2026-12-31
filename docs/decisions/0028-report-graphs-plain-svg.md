# 0028. Report graphs as plain SVG; Matplotlib only in the legacy UI

- Status: Accepted (owner, 2026-12-01)
- Date: 2026-12-01
- Supersedes: the report-graph part of [ADR 0006](0006-charts.md)
  ("Matplotlib kept for reports"). *Changed by [ADR 0100](0100-earthing-library-as-a-dependency.md): Matplotlib is in the environments again,
  as a requirement of the `earthing` library, but not in the application*
- Related: [graphing](../architecture/graphing.md),
  [packaging](../architecture/packaging.md),
  [ADR 0010](0010-python-environment-and-sidecar.md),
  [ADR 0026](0026-owner-review-fonts-links-images.md)

## Context

Matplotlib had three costs in the headless backend and the sidecar:

- **Report graphs.** `reports.graph.GraphImage` drew each graph on a
  Matplotlib figure and saved SVG with the text converted to paths. Measured
  on Windows (2026-12-01): 0.3–1.5 s and 28–62 KB per graph. Reports draw one
  graph per data field of every element plus one per load profile, so large
  reports spent most of their time here, and WeasyPrint then parsed megabytes
  of SVG paths. Tuned Matplotlib (`svg.fonttype='none'`, no tight bounding
  box) still took about 0.23 s per graph.
- **Start-up.** pandapower's `create._utils` imports `pandapower.plotting`,
  which imports `matplotlib.pyplot` whenever Matplotlib is installed (a soft
  dependency). Blocking Matplotlib made `import pandapower` about 1–1.5 s
  faster (noisy, 3 runs each).
- **Font cache.** The settings font list used Matplotlib's font manager. Its
  first use scans every system font (the frozen sidecar rebuilt the cache on
  each start before the `MPLCONFIGDIR` fix, about 4.7 s, M5).

The report graphs need very little: one plot area, linear or logarithmic
axes, a major grid, minor ticks, a legend and four data types (profile, free
points, polygon, marker line).

Alternatives considered: tuned Matplotlib (keeps the dependency and the
start-up cost); pygal (limited layout control, extra dependency); ECharts
server-side rendering (needs Node in the headless report path); plotly with
kaleido (bundled Chromium).

## Decision

1. `gelectrical/reports/graph.py` writes the report graphs as plain SVG with
   the standard library only. The `GraphImage` interface is unchanged
   (`add_plots`, `save_image`, `get_embedded_html_image`); SVG is the only
   output format (no caller used PNG). Sizes follow the former figures
   (`figsize` pixels at 80 px per inch, drawn in points). Text stays text in
   the report graph font, which WeasyPrint resolves through the report's
   `@font-face` rules. Tick placement, number format (`{:,.6g}`), colours,
   line widths and the legend placement (the least covered of Matplotlib's
   "best" candidate positions) follow the former output.
2. `core.fonts.system_font_families()` (settings font list and font check)
   lists fontconfig's families (`FcFontList` through the fontconfig library
   that Cairo loads) instead of Matplotlib's font manager.
   `register_bundled_fonts()` no longer registers with Matplotlib (the
   `matplotlib` argument is removed).
3. Matplotlib moves to a pixi `legacy` feature (environments `legacy` and
   `test`) with the `start` and `smoke` tasks: the legacy GTK graph view
   embeds a Matplotlib GTK canvas and registers the bundled fonts with
   Matplotlib itself. The `default` and `bundle` environments no longer
   contain Matplotlib; the sidecar spec excludes it and `--check-imports`
   fails if it is imported. Package versions are unchanged (same solve
   group).
4. Dead code removed: `NetworkModel.export_element_graph_matplotlib` (no
   caller) and the unused `pandapower.networks` import.

## Consequences

- Report graphs take about 1–3 ms and 3–6 KB each (same test graphs), and
  reports no longer import a plotting library.
- Engineering results are unchanged: graphs are presentation only, and no
  baseline covers report graph output.
- In the HTML report opened in a browser, graph text uses the browser's
  fallback font when the report font is not installed (SVG images cannot
  see the page's `@font-face` rules); the PDF uses the bundled font.
- The font list may differ slightly from Matplotlib's (293 against 310
  families on the Windows development machine): fontconfig reports each
  font's English family names, the names Cairo and Pango resolve.
- `pixi run start` and `pixi run smoke` now need `-e legacy` (or `-e test`).
  Matplotlib leaves the repository with the legacy UI (M15).
- `requirements.txt` and `setup.py` keep Matplotlib: they package the legacy
  GTK application.
