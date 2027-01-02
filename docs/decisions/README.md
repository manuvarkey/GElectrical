# Architecture decision records

Navigation: [documentation index](../README.md) · [risks and owner decisions](../migration/risks-and-decisions.md).

Each significant decision has one record. Records are numbered, never
renumbered and never deleted. A changed decision gets a new record that
supersedes the old one; the old record's status is updated to point to it.

Statuses: **Proposed** (recommended, awaiting owner approval or PoC evidence),
**Accepted in direction** (approach approved; details may change with PoC
evidence, recorded in the same ADR), **Accepted**, **Superseded by NNNN**, **Rejected**.

| No. | Decision | Status |
| --- | --- | --- |
| [0001](0001-headless-backend-authority.md) | Headless Python backend is the authoritative owner of project state | Accepted |
| [0002](0002-frontend-stack.md) | Tauri 2 + Vue 3 + TypeScript + Vite + Quasar frontend | Accepted |
| [0003](0003-backend-transport.md) | Multiplexed JSON Lines transport with events and analysis jobs | Accepted in direction (M4 details) |
| [0004](0004-canonical-schematic-model.md) | Canonical schematic data and coordinate connectivity stay in Python | Accepted in direction (M7 details) |
| [0005](0005-schematic-library.md) | Schematic rendering library: maxGraph vs custom SVG | Accepted (custom SVG, 2026-11-29) |
| [0006](0006-charts.md) | Apache ECharts for interactive graphs; Matplotlib kept for reports | Accepted (ECharts, 2026-11-29); report-graph part superseded by 0028 |
| [0007](0007-mcp-server.md) | MCP server with the official Python SDK, in-process, local HTTP | Accepted |
| [0008](0008-project-format-compatibility.md) | `.gepro` compatibility policy and stable identifiers | Accepted |
| [0009](0009-undo-transactions.md) | Snapshot-based command transactions for undo/redo | Accepted |
| [0010](0010-python-environment-and-sidecar.md) | pixi environment and PyInstaller onedir sidecar | Accepted (measurements in M5) |
| [0011](0011-safe-expressions.md) | Safe expression evaluation replaces `eval`, Mako and pickle | Accepted |
| [0012](0012-engineering-ui-package.md) | EngineeringUI package `@kavilgroup/engineering-ui`, MIT, subpath exports | Accepted |
| [0013](0013-licensing.md) | Distribute under GPL-3.0-or-later; align headers | Accepted |
| [0014](0014-legacy-gtk-location.md) | Legacy GTK UI moves to `gelectrical/gtk/` and retires at parity | Superseded by 0030 |
| [0015](0015-python-and-pandapower-versions.md) | Python 3.14 with Numba; latest pandapower from PyPI through pixi | Accepted |
| [0016](0016-weasyprint-windows-executable.md) | WeasyPrint executable on Windows; one pinned version everywhere | Accepted |
| [0017](0017-frontend-workspace-build.md) | Frontend workspace resolution, EngineeringUI build and toolchain pins | Accepted (owner, 2026-12-08; implemented in M6) |
| [0018](0018-headless-engine-split.md) | Headless engine split: model notifications, symbol layers, text backends | Accepted (owner, 2026-12-08; implemented in M2) |
| [0019](0019-service-layer-implementation.md) | Service layer: snapshot documents with sharing, legacy labels, analysis on copies | Accepted (owner, 2026-12-08; implemented in M4) |
| [0020](0020-sidecar-shell-and-lifecycle.md) | Sidecar launch order, start-up start, no-orphan lifecycle, report PDF adapter, M5 PoC shell | Accepted (owner, 2026-12-08; implemented in M5) |
| [0021](0021-desktop-vertical-slice.md) | Desktop vertical slice: scenes from Python, one session per document, recent files, browser bridge, native integration | Accepted (owner, 2026-12-08; implemented in M9) |
| [0022](0022-schematic-editing.md) | Schematic editing: intents and commands, floating scene from Python, interaction parity and recorded changes, clipboard, field editing before M11 | Accepted (owner, 2026-12-08; implemented in M10) |
| [0023](0023-properties-settings-protection.md) | Properties, settings, databases, load profiles and protection: schema-driven inspector, multiple selection, dialogs committing like the legacy ones, coordination from the engine data set, fonts and theme | Accepted (owner, 2026-12-08; implemented in M11) |
| [0024](0024-analysis-results-reports.md) | Analysis settings, results, messages and outputs: settings dialog storing the values, rules check as its own command, export folder in the job, result graphs, message targets in the warning colour, clear and print, output parity evidence | Accepted (owner, 2026-12-08; implemented in M12) |
| [0025](0025-mcp-server-implementation.md) | MCP server: SDK low-level server on stateless local HTTP in the backend, owner-thread tools with listener generation, eighteen intent-level tools in one transaction per call, skills as resources, AI changes review | Accepted (owner, 2026-12-08; implemented in M13) |
| [0026](0026-owner-review-fonts-links-images.md) | Bundled osifont and Iosevka registered per process, font chooser, link dialog with the drawing, selection list images | Accepted |
| [0027](0027-distribution.md) | Distribution: version 2.0.0, release workflow, `.gepro` association, AppImage without the sidecar in linuxdeploy, Snap from the `.deb`, Flatpak with the sidecar archive, `open_local`, no splash screen | Proposed |
| [0028](0028-report-graphs-plain-svg.md) | Report graphs as plain SVG; Matplotlib only in the legacy UI | Accepted (owner, 2026-12-01) |
| [0029](0029-header-bar-and-graph-views.md) | Header bar (GEstimator title bar) and graph view improvements | Accepted (owner, 2026-12-08) |
| [0030](0030-gtk-retirement.md) | Retire the legacy GTK application: headless baseline, `archive/gtk` branch, legacy UI, tests and packaging removed | Accepted (owner, 2026-12-04) |
| [0031](0031-report-definition-and-settings-refresh.md) | Report definition (`proj_report`), report package and settings dialog with preview; settings dialogs with page rail, search and defaults; no dropdown animation | Accepted (owner, 2026-12-08) |
| [0032](0032-report-font-boq-tables-and-number-format.md) | Report text and graph fonts, BOQ tables and ordered columns (catalogue after GEstimator), fixed-decimal right-aligned BOQ numbers, nodes without results left out, units with values, grey graph grid, no logo in the report form | Accepted (owner, 2026-12-08) |
| [0033](0033-iec60909-voltage-factors.md) | IEC 60909 voltage factors of the line-to-ground calculation follow pandapower (IEC 60909-0:2016) | Accepted (owner, 2026-12-06) |
| [0034](0034-calculation-corrections-c1-c4.md) | Calculation corrections C1–C4: motor input power and rated current, cable resistance at 20 °C for short circuit, soil thermal resistivity factors | Accepted (owner, 2026-12-06) |
| [0035](0035-calculation-corrections-high-medium-low.md) | Calculation corrections H1, H3, H4, H6, M1, M8–M14, L1–L3, L5, L6, L8 of the 2026-12-06 audit | Accepted (owner, 2026-12-06) |
| [0036](0036-transformer-system-voltage-and-voltage-drop.md) | Transformer system voltage apart from the rated voltage, IS 1180 library (all ratings and levels, 11/22/33 kV), voltage drop from the origin of each voltage level | Accepted (owner, 2026-12-06) |
| [0037](0037-earthing-systems-and-disconnection-times.md) | Earthing systems on sources with busbar override (TN-S, TN-C, TN-C-S, TT, IT), disconnection times per circuit (IEC 60364-4-41 Table 41.1; `max_disc_time` only above 1 kV), IT first-fault check, earthing rules E-01 to E-13 | Accepted (owner, 2026-12-08); §11 superseded by 0038 |
| [0038](0038-earth-fault-return-path-and-epr.md) | Earth-fault return path for LV and MV: metallic return (PE, PEN, screen, armour) in parallel with earth, ladder network of earth grids replacing the series `3·r_grid`, EPR and touch voltage rules (IEC 61936-1, IEC 60364-4-44 §442), MV screen data from the Havells catalogue | Accepted (owner, 2026-12-08); LV step implemented 2026-12-08, MV step 2026-12-09 |
| [0039](0039-it-second-fault.md) | IT second fault (IEC 60364-4-41 §411.6.4): exposed-part arrangement from the return-path data, *Neutral distributed* on IT sources, rules E-17 and E-18 | Accepted (owner, 2026-12-08); implemented 2026-12-09 |
| [0040](0040-neutral-current-and-overload.md) | Neutral current from the asymmetric power flow and neutral overload rule (fail); neutral-to-earth voltage recorded as a limit | Accepted (owner, 2026-12-08); implemented 2026-12-08 |
| [0041](0041-cable-current-ratings-from-published-tables.md) | Cable current ratings from the published IS 732:2019 table cells instead of the Annex U formulae (B1/B2 above 120 mm², 50 mm², D2) | Proposed |
| [0042](0042-earth-electrode-resistance-ra.md) | One definition of the earth electrode resistance RA: electrodes joined by metallic return conductors, in parallel | Accepted (owner, 2026-12-10); implemented 2026-12-10 |
| [0043](0043-earthing-inputs-and-earth-return-path.md) | Earthing inputs: RE, RB, RA names; busbar electrode choice; neutral earthing of grids, transformers and generators; one return conductor field for lines; no earth-fault current where the return reaches no earth; file version 1 migration | Accepted (owner, 2026-12-10); implemented 2026-12-10, baseline updated 2026-12-11 |
| [0044](0044-transformer-protection-and-core-return-x0.md) | Transformer through-fault curves (IEEE C57.109), HV side share of an LV earth fault (Dyn 1/√3) in the protection rule and coordination view, X0 of a return in one cable core | Accepted (owner, 2026-12-11); implemented 2026-12-11 |
| [0045](0045-shared-substation-earth-and-stress-voltages.md) | One substation earth RE shared by the HV and LV zones in the return path model; E-15 fault voltage from the model (no 0.5 factor); stress voltages U1, U2 (rule E-22) | Accepted (owner, 2026-12-14); implemented 2026-12-11 (backlog E07, C18) |
| [0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md) | Return conductors connected at the source or load end only (fault onto the conductor in the line check); E-22 on TT boards fed from TN; E-15 on each TN board, no fallback to RE; HV fault voltages paired with their own clearing time | Accepted (owner, 2026-12-14); implemented 2026-12-11 |
| [0047](0047-earth-networks.md) | Earth networks: project-level earths with R to remote earth; neutrals, bodies, busbars and conductor ends connect to them; earthing system worked out from the connections, declared system kept; distributed grids, earth links, mutual resistance; phased with an identical-baseline first phase | Accepted (owner, 2026-12-14); phase 1 (internal model, identical results) implemented 2026-12-11; phases 2–4 open |
| [0048](0048-open-switching-devices-keep-the-pe.md) | Open switching devices keep the protective conductor: return layers joined, phases open; de-energised boards attached to the supplied zone; IT second fault on the earth network model; return path code cleanup | Accepted (owner, 2026-12-14); implemented 2026-12-13, baseline updated 2026-12-13 (owner approval) |
| [0049](0049-parallel-circuits-share-the-earth-path.md) | Parallel circuits share the earth path: coupling between circuits from a new spacing input; earth return lines get it in Z0; rule E-25 lists parallel lines without spacing | Accepted (owner, 2026-12-16); implemented 2026-12-16, baseline updated 2026-12-16 (owner approval) |
| [0050](0050-new-cable-defaults-and-project-earthing-data.md) | New cable defaults (armoured XLPE, method D2, armour as protective conductor) and the earthing data of the sample and test projects (RE, RB, spacing, protective cores) | Accepted (owner, 2026-12-16); implemented 2026-12-16, baseline updated 2026-12-16 (owner approval) |
| [0051](0051-motors-as-impedances-in-the-short-circuit.md) | Motors as impedances in the short circuit (IEC 60909-0 3.8): pandapower motor element in place of a current source | Accepted (owner, 2026-12-16); implemented 2026-12-16, baseline updated 2026-12-16 (owner approval) |
| [0052](0052-rcd-at-the-source-end-for-tt-boards-fed-from-tn.md) | RCD at the source end for TT boards fed from TN: warning E-26; the protective conductor joining the TT board is already listed by E-23 | Accepted (scope: owner, 2026-12-16); implemented 2026-12-16, no baseline change |
| [0053](0053-neutral-of-changeovers-and-four-pole-devices.md) | Neutral of changeovers and four-pole devices: warning rule E-27 and four-pole changeovers by default; neutral layer left in the backlog | Accepted (2026-12-17) |
| [0054](0054-desktop-window-styles.md) | Desktop window styles: Adwaita, Breeze and Fluent token sets beside the default style, "Match the desktop" by default; schematic and chart colours unchanged | Proposed (2026-12-18, evaluation) |
| [0055](0055-changeover-switch-arrangements.md) | Changeover switch arrangements: the two-supply arrangement is the existing *Model 2*, now chosen at insert and explained; no new element code, no result change | Accepted (2026-12-18; baseline updated 2026-12-18, wording only) |
| [0056](0056-line-data-temperature-armour-return-and-defaults.md) | Line data: temperature of the R values of the generic line, armour return (factor 3) and armour rating of the IS 7098-2 library cables, library temperatures and materials, real-cable defaults, multicore cable capacitance; migration of stored lines | Accepted (2026-12-18) |
| [0057](0057-baseline-wording-split.md) | Regression baseline: values and wording apart; wording (captions, units, tooltips, rule messages, report text with the same numbers) accepted with one command, no ADR | Accepted (2026-12-18, owner request) |
| [0058](0058-hv-fault-voltages-on-every-lv-board.md) | HV earth fault voltages on every LV board: Uf and the stress voltage (U1, U2) from one calculation, the neutral against the enclosure voltage, on every LV busbar fed from a transformer with an HV earth fault result | Implemented by 0062 with amendments (2026-12-21) |
| [0059](0059-let-through-data-and-short-circuit-selectivity.md) | Let-through data in the curve files (`let_through` block of `pcurve_l`), short-circuit selectivity (Is from curves, energy, peak or Icw; total or partial; *Selectivity with upstream device* and the partial warning), let-through tests in the line, CPE and bus trunking rules, Is marker; addendum: prospective limits, Ik max/min, fuse I²t, MCB energy classes | Accepted (2026-12-21) |
| [0060](0060-grid-node-earthing.md) | Grid node earthing: a fault at the grid bus returns through the grid's own neutral earth (Z0 + 3·RE) whatever earthing system the grid sets downstream | Accepted (2026-12-21) |
| [0061](0061-rule-ids-and-groups.md) | Rule IDs by group (L, T, P, V, E), standard clause on its own line, rule groups switched per run, CPE captions naming the case | Accepted (2026-12-21) |
| [0062](0062-earth-fault-result-placement-and-categories.md) | UE permissible = UTp on HV buses (E-14); UE, IE, r on HV buses only; U1 on substation busbars, U2/Uf on other LV busbars; E-28 on busbars; result categories in the inspector | Accepted (2026-12-21), amended by 0064 |
| [0063](0063-bus-trunking-r-temperature-and-element-defaults.md) | Bus trunking R at 40 °C converted to 20 °C, library material and temperature columns; stored library trunking read as 40 °C; defaults of new elements (bus trunking, grid R/X min, static generator k) | Accepted (2026-12-21) |
| [0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md) | Fault duration tF and its basis with each permissible value; grid earth fault clearing time (3 s new, not given in stored grids); disconnection time of lines and loads; U1 on the LV nodes of the substation, not the transformer; result categories reviewed (*Ratings*) | Accepted (2026-12-21) |
| [0065](0065-network-lookup-and-calculation-structure.md) | Structure of network lookups (`NetworkTopology`), fault currents and device duty, return path model as objects, migration registry, named rule inputs, analysis context, split of the earthing, HV fault voltage and selectivity modules; result-changing questions listed apart | Plan agreed 2026-12-21; stages 1 to 5, D1, D2 and D3 implemented |
| [0066](0066-fault-places-and-grid-earthing.md) | Places of an earth fault (node, grid bus, open end of a return conductor) on one zone solve; grid return layer always on the grid neutral earth, no network copy; no value where a zone cannot be solved; transformer *LV return earth*; E-19 a warning | Accepted (2026-12-23) |
| [0067](0067-network-graphs-results-overlay-and-drawing-modes.md) | Graphs of the power and earth networks; results overlay with limits; a drag picks up and a click drops; mode panel over the drawing; neutral as PEN on the generic line and bus trunking | Built (2026-12-23) |
| [0068](0068-earth-graph-with-return-bars-and-dead-sections.md) | Earth graph with a phase bar and a return conductor bar per node; connection check in place of the element graph; a section behind an open switch takes the voltage of the network | Built |
| [0069](0069-network-graph-pages-templates-and-pinned-tooltips.md) | Network graph pages from Jinja2 templates, drawing code in smaller modules; tooltips with every value, pinned by a click | Built |
| [0070](0070-report-content-model-sections-and-typed-rule-results.md) | Report content model (typed blocks), section registry, read-only context, preview as a job, tolerant report definition, typed rule results, rules check and summary sections | Accepted (owner, 2026-12-23); built |
| [0071](0071-report-schedules-drawings-and-shared-overlay-layout.md) | Report schedules, drawings, earthing networks and a bill of quantities by type | Accepted |
| [0072](0072-one-scale-of-report-drawings-and-earthing-drawing.md) | One scale for the drawings of a report, and the earthing drawing | Requested by the owner; as built |
| [0073](0073-report-drawings-at-full-size-on-their-own-paper.md) | Report drawings at full size on the paper of their sheet, report text in the frame, numbered titles; option: report paper, only drawings too large for it reduced | Requested by the owner; as built |
| [0074](0074-generic-gg-fuse-curves-by-monotone-interpolation.md) | Generic gG fuse curves through the IEC 60269-1 gates by PCHIP (log I from log t) in place of straight lines | Built (2026-12-23), baseline updated 2026-12-24 |
| [0075](0075-combined-protection-coordination-view.md) | Combined coordination view: time, I²t and peak on one current axis for a whole supply path, strips with the engine's verdicts, fault ranges, staged plan | Accepted (2026-12-23), stages 1 to 4 built |
| [0076](0076-selectivity-for-earth-faults.md) | Selectivity for earth faults with ground releases, shown as results before it becomes a rule | Accepted (2026-12-23), built 2026-12-24 |
| [0077](0077-line-rule-beyond-the-damage-curve.md) | Rule L-04 is not checked beyond the end of the damage curve without let-through data | Accepted (2026-12-24), built |
| [0078](0078-protection-coordination-in-the-report.md) | Protection coordination in the PDF report, one figure for each upper device | Accepted (2026-12-24), built |
| [0079](0079-maker-selectivity-tables.md) | Selectivity tables of the makers looked up before the calculation; library curves keep the name of their file; Legrand DPX3 over DX3 supplied | Built (2026-12-24), values for review |
| [0080](0080-earthing-design-module.md) | Earthing design module: layouts, data of design modules, locked earth networks, local copy of the `earthing` library, line sources, touch and step voltage | Accepted (owner, 2026-12-24) |
| [0081](0081-soil-coupling-of-earth-networks.md) | Soil coupling of the earth networks of a layout in the network analysis: full resistance matrix in the return path model | Accepted (2026-12-24), changes results of projects with an earthing layout |
| [0082](0082-touch-voltage-basis-of-rule-e-14.md) | Touch voltage basis of each earth network for rule E-14: UE, the earthing layout, or stated measures | **Proposed** (2026-12-25), not built |
| [0083](0083-report-tab-and-separate-exports.md) | Report tab with preview and settings, one export command for each output, no export in the analysis run | Accepted (owner, 2026-12-24), built |
| [0084](0084-generator-earth-faults-and-neutral-impedance.md) | Generator earth faults: X0 and R0 inputs, neutral impedance, one earthed neutral in a synchronised group, library of DG sets and alternators | Accepted, built (2026-12-25) |
| [0085](0085-reusable-blocks.md) | Reusable blocks: library of element groups with variants, bundled and of the user; a paste keeps no earth network | Accepted, built (2026-12-24); block ratings open for owner review |
| [0086](0086-multiphase-zone-solver.md) | Multiphase zone solver (L1, L2, L3, N, PE, earth) beside pandapower; single-phase circuits and transformer | Accepted in direction (owner, 2026-12-26), stages 1 to 4 built, values approved (owner, 2026-12-27); stage 5 (single-phase transformer) built, accepted (owner, 2026-12-28) |
| [0087](0087-analysis-layers.md) | Layers of the analysis: elements, engines, studies and results | Accepted in direction (owner, 2026-12-26), built |
| [0088](0088-equipment-library-sources-and-user-items.md) | Equipment library: source of every row, motor power factor from IS 12615, new equipment, user items added to the bundled ones | Accepted (2026-12-26), built |
| [0089](0089-earthing-design-display.md) | Earthing design: muted outlines with symbols, plain outlines, lighter map colours, touch voltage of outlines without the map, current density as a result, results panel in sections, voltages along a line | Accepted (2026-12-26), built |
| [0090](0090-library-names-and-order.md) | Equipment library: names that start with the rating, one order, load profiles of ECSBC 2024, solar profiles by climate, basis of load profiles, US building stock | Accepted (2026-12-26), built |
| [0091](0091-each-fault-with-the-curve-that-detects-it.md) | Each type of fault is checked with the curve that detects it: P-01 and P-02 for faults to earth; L-09 for the heating of the conductors by L-L and L-N, which must be large enough to trip the device; L-N in the transformer rules; conventional times of breakers | Accepted (owner, 2026-12-27 and 2026-12-28), built |
| [0092](0092-line-checks-rccb-neutral-and-missing-rating.md) | Line checks: breaker above an RCCB, largest L-N with a reduced neutral, missing short-time current rating | Accepted (owner, 2026-12-27), built |
| [0093](0093-cable-damage-curve-beyond-5-s.md) | Study: damage curve of cables beyond 5 s stays (1 h at 1.45 Iz); L-04 checks overload by the two numbers of IEC 60364-4-43 433.1 and short circuits between the smallest and the largest fault | Accepted (owner, 2026-12-28), built |
| [0094](0094-networks-supplied-only-by-generators.md) | Networks supplied only by generators: reference and load sharing, sustained fault current, trip time, supply cases | Accepted in direction (owner, 2026-12-29), stages 1 and 2 built |
| [0095](0095-transformer-taps-in-the-load-flow.md) | Transformer taps have an effect in the load flow again; an on-load tap changer controls the supplied side | Accepted |
| [0096](0096-voltage-limits-at-loads-and-final-tap-position.md) | Rule V-11 with voltage limits at loads (project settings); the results show the tap position that an on-load tap changer ends at | Accepted |
| [0097](0097-first-release-clears-an-earth-fault.md) | An earth fault is cleared by the first release of a device to trip, in all checks | Accepted in direction (owner, 2026-12-30), built; the new values wait for approval |
| [0098](0098-supply-configurations.md) | Supply configurations: several sources, switched or in parallel | Parts 1 and 2 built, part 3 deferred |
| [0099](0099-results-that-could-be-wrong.md) | Corrections of results that could be wrong | Accepted |
| [0100](0100-earthing-library-as-a-dependency.md) | The `earthing` library as a dependency in place of the local copy, shortest piece of thick pipes | Accepted |
| [0102](0102-earthing-soil-in-two-layers.md) | Earthing design: soil in two layers, drawing field of the property inspector, size limit by the number of images | Accepted |
| [0103](0103-earthing-soil-measurements.md) | Earthing design: soil measurements with four pins, table field of the property inspector | Accepted |
| [0104](0104-earthing-backfill.md) | Earthing design: backfill around electrodes, check of concrete, plates in both soil layers | Accepted |
| [0105](0105-current-density-at-the-metal-and-in-the-soil.md) | Earthing design: one check of the current density, at the metal and at the edge of the soil; 40 A/m² for faults that are not cleared; the standard is an input (IS 3043, ENA EREC S34, IEEE 142) | Accepted |
| [0106](0106-rated-current-of-a-circuit-with-an-rccb.md) | An RCCB does not start or end a circuit: the rated current and the disconnection time limit follow from the breaker or fuse above it, up to the next transformer | Accepted |
| [0107](0107-devices-without-a-usable-trip-curve.md) | A breaker or fuse without a usable trip curve is passed over, and the checks use the next device above. Without any curve above they fail. Rule P-06 lists such devices | Accepted |
| [0108](0108-earthing-system-of-the-supply-in-service.md) | The earthing system of a place is that of the source that supplies it in the present switch position; places without a supply belong to a supply beside them | Accepted |
| [0109](0109-undo-by-snapshots-only.md) | Undo by snapshots only: the engine has no undo code, and each command gives its label itself; replaces point 2 of ADR 0019 | Accepted |

## Template

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Superseded by NNNN | Rejected
- Date: YYYY-MM-DD
- Related: links

## Context
## Decision
## Alternatives considered
## Consequences
## Verification
```
