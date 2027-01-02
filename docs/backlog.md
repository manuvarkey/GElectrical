# Pending work backlog

Navigation: [documentation index](README.md) · [roadmap](roadmap.md)
· [decisions](decisions/README.md) · [calculations audit](audits/2026-12-06-calculations-audit.md)

*Current* as of 2026-12-31. This page lists open work. Finished and dropped items are in the
[table at the end](#finished-and-dropped); their full text is in the git history of this page
(2026-12-30). An item here does not authorize implementation: start one when the owner asks for it.
 Engineering result changes follow
[regression baseline §6](migration/regression-baseline.md#6-intentional-changes)
(before/after values, owner approval).

Update this page when an item starts, finishes or changes scope; record the
evidence in the [validation log](migration/validation.md).

## Current order: stabilise and simplify (owner, 2026-12-30)

*Current.* No new features until step 4 is done, except step 3b, which the owner added. A new finding goes into the list below, and is built now only if a result is wrong.

| Step | Work | Items |
| --- | --- | --- |
| 1 | **Built and merged 2026-12-30.** Devices and lines with a supply on both sides, with one list of the parts of the network and their sources ([ADR 0098](decisions/0098-supply-configurations.md) parts 1 and 2) | C155, C83, C165 |
| 2 | **Built 2026-12-30, merged 2026-12-31** ([ADR 0099](decisions/0099-results-that-could-be-wrong.md)). Other results that can be wrong | C169, C40, C101, C96. A message in place of an unreliable result: C36, C37, C38, C99, C125. Library items of 110 kV and above are taken out: C86, C108, C162 |
| 3 | **Built and merged 2026-12-31.** Simplify the code. No result moves ([validation log](migration/validation.md)) | C166, C159 and other tools without a use, functions that are hard to read, this page reduced to what is open |
| 3a | **Built 2026-12-31** ([ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md)). Instantaneous trip current of the Legrand DPX3 1600 with electronic release, wrong in the library, and a check of the other electronic Legrand breakers | C177 (found to be no error), library data. Open from the check: C180, C183, C184, C187 to C189 |
| 3b | **Done: built and approved by the owner.** New earthing inputs: two-layer soil ([ADR 0102](decisions/0102-earthing-soil-in-two-layers.md)), soil measurements ([ADR 0103](decisions/0103-earthing-soil-measurements.md)), backfill ([ADR 0104](decisions/0104-earthing-backfill.md), approved 2027-01-01) | The inputs of E08 |
| 4 | Release close-out. **On hold: starts only when the owner says so**, as the owner first reviews and adds items | R01 to R03. Signing and stores (R04) wait until the owner calls the application stable |

**Deferred:** saved supply configurations and their report (C178), the fault current field of inverters (C179), stages 3 and 5 of [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) (C100 and C99),
new rules and studies (C13, C128, C133, Q03), more library data (C102 to C104, C109), and refinements that are on the safe side already (C171 to C173).

## Results

Values that are missing, or that a better model would change. The text says where the present value is not on the safe side.

| ID | Item | Decision |
| --- | --- | --- |
| C04 | Capacitance of IEC cables (*Line (IEC Cable)*) is 0, as the library mostly has none. Their charging current is missing, and the first fault current of an IT system rests on the leakage capacitance that the user enters. | [ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md) |
| C07 | Three-winding transformers have no zero sequence data (vk0, vector group), so earth faults below them are not modelled. The earth resistance RE of such a transformer is not placed at its HV node either (from E07). |  |
| C17 | Neutral impedance (RN, XN) of three-winding transformers. Generators have it. | [ADR 0043](decisions/0043-earthing-inputs-and-earth-return-path.md), [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md) |
| C19 | Earth faults in isolated and impedance earthed systems from the short circuit run itself, with the line and leakage capacitances as zero sequence data, in place of a sum of the capacitances. Changes IT and isolated MV results. | [ADR 0043](decisions/0043-earthing-inputs-and-earth-return-path.md) |
| C21 | The coordination chart marks the HV share of an LV earth fault with the factor of one transformer only. Behind a second Dyn stage the marker is too low. Rules, selectivity and times are right. | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C25 | The separate neutral of TN-S as a layer of its own in the return path, needed only where a three-pole device joins the neutrals of two sources. Rule E-27 warns there. Low priority (owner, 2026-12-17). | [ADR 0053](decisions/0053-neutral-of-changeovers-and-four-pole-devices.md) |
| C43 | Steel armour counts with 1.1 times its DC resistance and no reactance of its own, so earth fault currents come out somewhat high, which is not on the safe side. Needs published data, or the ERA method. |  |
| C44 | The capacitance of screened custom cables uses the diameter of the bare conductor, not that over the conductor screen, and is about 10 % low. | [ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md) |
| C56 | The largest peak current below 4.5 kA uses values of IEC 60947-1 Table 16 from a secondary source. Check them against the standard. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C57 | An MV system earthed through an impedance is taken as high impedance for the smallest fault current of a device. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C68 | Rules E-17 and E-18 (second fault of an IT system) show no disconnection time. | [ADR 0064](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md) |
| C71 | Selectivity across a Dyn transformer does not check the L-L fault, for which the HV device sees 2/√3 of the referred current. A pair shown as selective may not be (not on the safe side). Low priority (owner, 2026-12-23). | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C76 | Earth fault at the node of a grid that a transformer or generator also feeds: the share of the grid is taken to return through metal, so the earth potential rise there is about 0. Low priority. | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) |
| C87 | Voltage unbalance in a time series with unbalanced power flow is not calculated. | [ADR 0071](decisions/0071-report-schedules-drawings-and-shared-overlay-layout.md) |
| C99 | Unbalanced power flow of a network that only generators feed (stage 5). Deferred by the owner. A message says that it is not calculated. | [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md), [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C100 | Generators without excitation support: the decay of their fault current (stage 3). The rules are *Not checked* where it matters. Deferred by the owner. | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C126 | Power flow with an interrupted neutral: the voltages that the loads get. Needs loads as impedances. Today a message names the loads, and nothing is calculated. | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C134 | Single-phase transformers have no damage and no inrush curve, so T-02 and T-03 are *Not checked*. Needs a source for units up to 10 kVA. | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C135 | Single-phase transformers in parallel, one behind another, or with another source behind are not calculated. A message says so. | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C136 | No peak current behind a single-phase transformer, so L-08 is *Not checked* there. | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C140 | Unbalanced power flow: pandapower can end its passes too early, for example with loads and generators at one node that add up to exactly 0. The check of the power finds two of the three cases and a message says so. In the third, an unbalanced load only at the node of the grid, the voltage there is off by about (V0 + V2)². | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C148 | On-load tap changer: an input for the set point of the voltage. | [ADR 0096](decisions/0096-voltage-limits-at-loads-and-final-tap-position.md) |
| C171 | Trip time with the sustained current of a generator from the time it flows. The checks use the lowest current for the whole fault, which is on the safe side. | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C198 | Several fields of an element in one command (`drawing.set_fields`, mostly from the assistant over MCP; the property inspector sends one at a time): a value that fits only before or after the choice of another field is refused in one order and accepted in the other. In a few cases another value is taken without a message: a cable set to 1.5 mm² and then to aluminium gets 2.5 mm². The fields do not say which one depends on which, so the solution of the curve parameters cannot be used. |  |
| C172 | Exact L-L and L-G faults of a generator beside a grid or another set. The smallest faults are up to 14 % too low and the largest up to 21 % too high, both on the safe side. | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C174 | Devices fed from both sides: the smallest earth fault from each side, selectivity for earth faults, and the part of each incoming breaker are not worked out. No rule passes wrongly, but P-01 and P-02 can fail without need. | [ADR 0098](decisions/0098-supply-configurations.md) |
| C193 | The search for the breaker or fuse above goes through a transformer. A low voltage circuit without any device of its own takes its rated current, and a circuit type set by hand, from the device on the high voltage side. Its disconnection time limit can then be too long or too short. | [ADR 0106](decisions/0106-rated-current-of-a-circuit-with-an-rccb.md) |

## Robustness

Inputs, messages and builds that should behave better. No calculated value is wrong.

| ID | Item | Decision |
| --- | --- | --- |
| C12 | Nominal voltage 0.415 kV of a new busbar: check it against IS 1180 and IEC 60038. |  |
| C41 | Bus trunking from the library does not set its start and end temperature (155 °C is the default). | [ADR 0063](decisions/0063-bus-trunking-r-temperature-and-element-defaults.md) |
| C46 | Elements pasted from the clipboard of an earlier version do not go through the migrations of a project file. A generic line or bus trunking without *Temperature of R values* then takes the present default; a transformer without system voltages and the old texts 0.8 and >8 of an IEC cable are not converted either. Only text copied with an earlier development build and pasted in a later one is concerned; released versions had another clipboard format. Left as it is: the text has no file version, so the migration would have to assume one. Joined with C66. | [ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md), [ADR 0063](decisions/0063-bus-trunking-r-temperature-and-element-defaults.md) |
| C65 | Custom line: the default rating of 0.1 kA for 50 mm² aluminium has no published source (IS 398 or maker data). | [ADR 0063](decisions/0063-bus-trunking-r-temperature-and-element-defaults.md) |
| C88 | Linux package: with an older GLib in the operating system the build takes a mixed set of libraries, and makes no PDF. The build stops with a message. Set `LD_LIBRARY_PATH` to the bundle environment in `modern/bundle_backend.py`. |  |
| C106 | Default tap limits of a transformer are -2 to +4. IS 1180 has +5 to -10 %. Decide the default. | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) |
| C107 | No warning where transformers with different phase shifts run in parallel, or where the shift of a transformer does not fit its vector group. Joined with C111. | [ADR 0087](decisions/0087-analysis-layers.md), [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) |
| C129 | Parallel cables are taken to share the current equally, which holds only for equal cables that are laid alike. Nothing in the program says so. | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C168 | A bare conductor of the library that is applied to a custom line set to a cable type keeps that type and is calculated as a cable. | [ADR 0050](decisions/0050-new-cable-defaults-and-project-earthing-data.md) |
| C173 | *Ik min* of a device and in the reports does not say that it is too high where the lowest current of a generator is missing. The node says it. | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| Q05 | Warnings for inputs outside the usual range, for example uk below the minimum of IEC 60076-5. |  |
| Q06 | Test projects for cases that no project covers: a source out of service with earthing inputs, an open switch with a board beyond it, a changeover in position 2, and let-through data on both sides of a transformer. Joined with C93. | [ADR 0047](decisions/0047-earth-networks.md), [ADR 0075](decisions/0075-combined-protection-coordination-view.md) |
| C176 | Earthing design: for a rod or pipe about 2 to 6 times as long as wide, the change with elements twice as long is 3 to 10 %, so the message *Use a smaller element size* appears, but a smaller size changes nothing. The resistance itself is within 3 %. Small, as such pipes are rare. | [ADR 0100](decisions/0100-earthing-library-as-a-dependency.md) |
| C175 | Leave Matplotlib out of the development environments too (owner, 2026-12-31). The package `earthing` (3.0.0 and 3.1.0) requires it. An override in `pixi.toml` was tried, but pixi then rejects its own lock file. Needs an optional extra in the library, or a corrected pixi. The application does not contain it. | [ADR 0100](decisions/0100-earthing-library-as-a-dependency.md) |
| C196 | One report when a project opens, in place of single messages: migrations that were done, data that could not be read, and library curves that differ. Later and optional (owner, 2027-01-01). | [ADR 0107](decisions/0107-devices-without-a-usable-trip-curve.md) |
| C199 | Overview of the code for readers, after steps 4 and 5 of the structure work and the removal of the undo code of `@undoable`: take the overview of the code study (branch `claude/architecture-study`, `docs/study/`) into `docs/architecture/`. Layers, module list, reading order, glossary, the 8 to 10 main class and sequence diagrams, and short data flow tables with units. No line numbers, no findings and no separate `docs/study` folder. One line in `AGENTS.md`: who changes the structure updates the diagram in the same change. A small test that the files and classes named in the diagrams exist (owner, 2027-01-02). |  |
| E08 | Earthing design module. Done: two-layer soil, soil measurements, backfill and the current density of the electrodes ([ADR 0102](decisions/0102-earthing-soil-in-two-layers.md), [ADR 0103](decisions/0103-earthing-soil-measurements.md), [ADR 0104](decisions/0104-earthing-backfill.md)). Known limits of backfill, for the library: a plate in a pit can come out up to 6 % too low, a trench through both soil layers about 10 % too low, and an electrode of the same earth network inside a backfill up to about 10 % too high. Still open: these limits, the points of strips and outlines as a table field, voltage drop along conductors, a regression project with a layout, and a try in the packaged application. | [ADR 0080](decisions/0080-earthing-design-module.md), [ADR 0081](decisions/0081-soil-coupling-of-earth-networks.md) |

## Rules and studies wanted later

New work. It starts only when the owner asks for it.

| ID | Item | Decision |
| --- | --- | --- |
| C03 | Selectivity: tolerance bands of the MCB and MCCB curves (2.55 In; ±20 % on the magnetic release). | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md), [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C11 | Limits of the voltage drop by use: lighting or other, public or private supply (IEC 60364-5-52 Annex G). |  |
| C13 | Arc flash (IEEE 1584-2018), voltage dip of a motor start, capacitor and harmonic studies. |  |
| C50 | Upstream breaker with a short-time delay and no Icw: warn, and never report total selectivity on the delay alone. The data must first mark the delay. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C52 | Maker selectivity tables: the owner checks the values (of 2018) and the 39 pairs that stay *Not selective*. | [ADR 0079](decisions/0079-maker-selectivity-tables.md) |
| C64 | Reports list the results of an element without the category headings of the inspector. | [ADR 0062](decisions/0062-earth-fault-result-placement-and-categories.md) |
| C94 | A rule for the selectivity of earth faults, after a review by the owner. | [ADR 0076](decisions/0076-selectivity-for-earth-faults.md) |
| C128 | Overcurrent detection in the neutral where IEC 60364-4-43 431.2 needs it. The owner first decides which edition applies (2008 or 2023). Needs an input on the device. | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C133 | Checks of medical IT systems (IEC 60364-7-710). Needs the text of the standard. | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C137 | An input that a line is protected against overload by another device, or needs no such protection (IEC 60364-4-43 433.2, 433.3). Without it L-04 can fail without need. | [ADR 0093](decisions/0093-cable-damage-curve-beyond-5-s.md) |
| C178 | Saved supply configurations and their report. Deferred by the owner. | [ADR 0098](decisions/0098-supply-configurations.md) |
| C179 | Fault current of inverters. Deferred by the owner; today a message says that it is not calculated. | [ADR 0098](decisions/0098-supply-configurations.md) |
| E09 | Touch voltage basis of rule E-14. The decision is written and *proposed*. | [ADR 0082](decisions/0082-touch-voltage-basis-of-rule-e-14.md) |
| Q03 | Rules I_B ≤ I_n ≤ I_z, loading and ratings of busbars and trunking, Icw ≥ I_th, adiabatic checks at both ends of a cable. Joined with C09. |  |
| Q04 | Report appendix with the assumptions: voltage factors, temperatures, X0/X1, reduction factors. The earthing assumptions are in the report. |  |

## Library data

Mostly waits for data sheets of the makers.

| ID | Item | Decision |
| --- | --- | --- |
| C16 | gG fuse curves of Schneider and L&T outside the gates of IEC 60269-1 by more than 3 % (list in `test_library_gg_fuse_curves_against_gates`). Check the curves of the maker. |  |
| C42 | Cables NAYY, NA2XS2Y and N2XS(FL)2Y have no 1 s ratings and no distance to the screen, so the short circuit check has nothing to compare. |  |
| C49 | Let-through data for Legrand DPX3 thermal-magnetic, L&T DSINE, L&T and Legrand MCBs, Schneider ACBs and MCBs. The catalogues at hand have no charts. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C54 | Check of the calculated Is from energy and peak against published tables, after C49. The curve method is checked against 374 Legrand pairs. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C59 | aM fuses have no generic I²t values, as the standard gives none. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C102 | DG sets without a published alternator sheet: several Kirloskar and Cummins sets, and those of 3.3, 6.6 and 11 kV. Stamford should confirm X'd and X''d of S1L2-N and X0 of S5L1D-E4, S6L1D-E4 and HCI544C to F. The full list is in the git history of this page (2026-12-30). | [ADR 0084](decisions/0084-generator-earth-faults-and-neutral-impedance.md) |
| C103 | Equipment without verified data: soft starters, solar inverters, ABB and Siemens breaker curves, aR and gR fuses, K-1 transformers, 33/11 kV transformers of 16 and 20 MVA, three-phase medical transformers. | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) |
| C104 | AAAC conductors: need an aluminium alloy with a source for its data, then IS 398 (Part 4). | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) |
| C109 | Library rows with *edition not recorded* or *origin not recorded*: compare them with the catalogues. | [ADR 0088](decisions/0088-equipment-library-sources-and-user-items.md) |
| C180 | Fixed instantaneous trip of the electronic Legrand DPX3 250: the library has 4 kA. Sheet F01362EN/07 gives 3 kA (S2) and 5 kA (Sg) in the text, and its curve drops between 3 and 4 kA. Ask Legrand. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C187 | Selectivity just below the instantaneous trip current of the upper breaker: the DC peak of the fault can trip it, although the trip curves show selectivity. The curves are tested without asymmetry (IEC 60947-2 8.3.3.1.2). Known limit, not built. | [ADR 0059 B3](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C188 | Schneider ComPacT NSX with Micrologic: the user guide DOCA0188EN-03 contradicts itself. The trip curves show less than 10 ms from 30 x In on, the chart of the reflex tripping up to about 15 ms there. The library follows the trip curves. Ask Schneider. | [ADR 0059 B4](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C189 | A breaker that clears within half a cycle and has no let-through data, such as most miniature circuit breakers, is checked with I² x 0.01 s. This leaves out the DC part of the fault current, on the unsafe side by up to three times. With it, many lines with a miniature circuit breaker fail or cannot be checked without the maker's let-through energy. Trial: 126 library breakers, 58 verdicts of the test projects become Not checked. Plan: the rule together with the data of C191 (makers' charts found for 34 breakers, and the generic class 3 breakers of `mcb_generic/` as library rows), no new input. | [ADR 0059 B2](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C191 | Evaluation of the breaker library as a whole, one task after the base is stable (owner, 2027-01-01): breaking capacity by voltage and standard (example: Schneider iC60a has 10 kA in the library, the maker's sheets give 6 kA and 4.5 kA at 400 V), product ranges sold in India (such as Acti9 xC60, 10 kA), missing let-through data, curves without a recorded source. Sources found so far: [breakers without let-through data](audits/2027-01-01-breakers-without-let-through-data.md). Includes C180, C183, C184, C188 and C189. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C183 | Electronic Legrand DPX3 set to the *High* selectivity position: the sheets show about 0.06 s above the instantaneous trip current. The library has only the *Low* position (0.01 s), so the cable check of a breaker set to *High* is on the unsafe side. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C184 | Long-time delay settings of the electronic Legrand DPX3: the sheets of the DPX3 630 and 1600 also have 25 s; the sheet of the DPX3 250 has only 3 to 15 s, the library offers 20 and 30 s too. | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |

## Release

Step 4 of the current order, on hold until the owner says so.

| ID | Item | Decision |
| --- | --- | --- |
| R01 | User manual for the new user interface (Sphinx pages in `docs/`). |  |
| R02 | Release notes with every *Changed* row of the [feature inventory](migration/feature-inventory.md), and the sign-off of M15 by the owner. |  |
| R03 | Checks of the packaged application: opening by drag and drop (A03), a clean machine, and whether "Windows pending" in ADRs 0020 and 0021 is still open. | [ADR 0020](decisions/0020-sidecar-shell-and-lifecycle.md), [ADR 0021](decisions/0021-desktop-vertical-slice.md) |
| R04 | Distribution (M14): signing of the Windows installer, Flathub, Snap store, clean machines for `.deb` and AppImage, and the approvals of the ADR. Waits until the owner calls the application stable. | [ADR 0027](decisions/0027-distribution.md) |

## Finished and dropped

| ID | Item | Decision or date |
| --- | --- | --- |
| S01 | Earthing rules as expression rules | 2026-12-10 |
| S02 | Return path zones from `NetworkModel` | 2026-12-10 |
| S03 | One step for the short-circuit earthing results | 2026-12-10 |
| S04 | Grid and generator anchors at their own node | 2026-12-10 |
| S05 | Fault protection model of a device | 2026-12-10 |
| S06 | One definition of the electrode resistance RA | [ADR 0042](decisions/0042-earth-electrode-resistance-ra.md) |
| B01 | Branch `feat/earthing-systems` closed | 2026-12-10 |
| E01 | Neutral current and overload rule | [ADR 0040](decisions/0040-neutral-current-and-overload.md) |
| E02 | Earth fault return path, LV | [ADR 0038](decisions/0038-earth-fault-return-path-and-epr.md) |
| E03 | Earth fault return path, MV, and earth potential rise | [ADR 0038](decisions/0038-earth-fault-return-path-and-epr.md) |
| E04 | Screen data of MV cables | 2026-12-17 |
| E05 | Second fault of an IT system | [ADR 0039](decisions/0039-it-second-fault.md) |
| E06 | Earthing inputs, nodes without an earth return path | [ADR 0043](decisions/0043-earthing-inputs-and-earth-return-path.md) |
| E07 | Stress voltages with separate earths (rest: C07) | [ADR 0045](decisions/0045-shared-substation-earth-and-stress-voltages.md) |
| C01 | Reduction for laying method D2 | [ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md) |
| C02 | X0 of a return in the neutral or a core | [ADR 0044](decisions/0044-transformer-protection-and-core-return-x0.md) |
| C05 | Cable methods F and G, sizes 400 to 630 mm² | [ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md) |
| C06 | AC resistance of cables: not required (owner) | 2026-12-11 |
| C08 | Thermal equivalent current I_th and the DC component | Dropped by the owner, 2026-12-31. Only the DC part in the heating of conductors below 0.1 s came back with C182 ([ADR 0059 B2](decisions/0059-let-through-data-and-short-circuit-selectivity.md)) |
| C09 | Ratings of busbars: joined with Q03 | 2026-12-31 |
| C10 | Transformer protection with the Dyn earth fault share | [ADR 0044](decisions/0044-transformer-protection-and-core-return-x0.md) |
| C14 | Current ratings of methods B1 and B2 | [ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md) |
| C15 | 50 mm² in the current rating formula | [ADR 0041](decisions/0041-cable-current-ratings-from-published-tables.md) |
| C18 | Fault voltage of E-15 from the coupled zones | [ADR 0045](decisions/0045-shared-substation-earth-and-stress-voltages.md) |
| C20 | Neutral earth of a grid at a transformer | [ADR 0047](decisions/0047-earth-networks.md) |
| C22 | TT board fed from TN: the remaining checks | [ADR 0052](decisions/0052-rcd-at-the-source-end-for-tt-boards-fed-from-tn.md) |
| C23 | Parallel elements in topology queries | [ADR 0047](decisions/0047-earth-networks.md) |
| C24 | Open switching devices and the protective conductor | [ADR 0048](decisions/0048-open-switching-devices-keep-the-pe.md) |
| C26 | Report text of the line *Earth resistivity* | 2026-12-15 |
| C27 | Earthing presets left out: dropped | [ADR 0047](decisions/0047-earth-networks.md) |
| C28 | Return conductor choice on every line type | [ADR 0047](decisions/0047-earth-networks.md) |
| C29 | Overlay of the earth networks | [ADR 0047](decisions/0047-earth-networks.md) |
| C30 | Parallel circuits on the return path | [ADR 0049](decisions/0049-parallel-circuits-share-the-earth-path.md) |
| C31 | Zones with several sources | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C33 | Overhead lines with an earth wire earthed at every tower. Known limit: the earth potential rise of a station comes out too high | Dropped by the owner, 2026-12-31 |
| C34 | Motors in the short circuit | [ADR 0051](decisions/0051-motors-as-impedances-in-the-short-circuit.md) |
| C35 | Common correction factor K_S of power station units. Known limit: generator and transformer are corrected separately | Dropped by the owner, 2026-12-31 |
| C36 | Elements the unbalanced power flow does not support: message | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C37 | On-load tap changer in unbalanced runs and time series: message | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C38 | Diversity in networks that are not radial: message | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C39 | Data of an 11 kV cable | [ADR 0056](decisions/0056-line-data-temperature-armour-return-and-defaults.md) |
| C40 | Custom cables start with sensible values | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C45 | X0 of the A2XFY cables. Known limit: 3·X1 is a rule of thumb; the geometry gives about 0.13 in place of 0.3 Ohm/km | Dropped by the owner, 2026-12-31 |
| C47 | HV earth fault voltages on every LV board | [ADR 0062](decisions/0062-earth-fault-result-placement-and-categories.md) |
| C48 | Energy classes of MCBs: replaced by C62 | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C51 | Let-through graphs in the coordination view and report | [ADR 0078](decisions/0078-protection-coordination-in-the-report.md) |
| C53 | Let-through tests behind parallel devices, or behind a transformer from the device. Known limit: the curves alone are used | Dropped by the owner, 2026-12-31 |
| C55 | Generic aM fuse curve | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C58 | Fuse under fuse | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C60 | Pre-arcing I²t from the cut-off chart | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C61 | No estimated operating I²t | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C62 | MCB energy class 3 limits | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C63 | Earth fault at the node of a grid | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) |
| C66 | Pasted elements: joined with C46 | 2026-12-31 |
| C67 | Baseline of ADRs 0060 to 0063 | 2026-12-21 |
| C69 | Trip current referred through a transformer | [ADR 0064](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md) |
| C70 | E-15 and E-22 without a busbar | [ADR 0064](decisions/0064-fault-durations-grid-clearing-time-and-disconnection-time.md) |
| C72 | L-04 behind a transformer | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C73 | Earth fault curve used for an L-L fault | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C74 | Derived I²t at 60 Hz | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C75 | E-19 with the project default | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C77 | Earth coupling of a zone without electrodes and with one source. Known limit: some mΩ in constructed cases | Dropped by the owner, 2026-12-31 |
| C78 | *LV return earth* for three-winding transformers and generators. Known limit: they follow the automatic rule | Dropped by the owner, 2026-12-31 |
| C79 | Neutral as CPE of bus trunking and generic lines | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) |
| C80 | Grid earthing without special handling | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) |
| C81 | LV return earth of a transformer | [ADR 0066](decisions/0066-fault-places-and-grid-earthing.md) |
| C82 | *Not checked* for missing data | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C83 | Lines with a supply on both sides | [ADR 0098](decisions/0098-supply-configurations.md) |
| C84 | Wording of P-03 and *Disconnection time* | [ADR 0065](decisions/0065-network-lookup-and-calculation-structure.md) |
| C85 | Earth networks of new sources | [ADR 0047](decisions/0047-earth-networks.md) |
| C86 | Overhead lines of 220 and 380 kV: taken out | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C89 | Is marker in the coordination view | [ADR 0075](decisions/0075-combined-protection-coordination-view.md) |
| C90 | Prospective peak line at the HV voltage | [ADR 0075](decisions/0075-combined-protection-coordination-view.md) |
| C91 | Generic gG fuse curves | [ADR 0074](decisions/0074-generic-gg-fuse-curves-by-monotone-interpolation.md) |
| C92 | Combined coordination view | [ADR 0075](decisions/0075-combined-protection-coordination-view.md) |
| C93 | Test project with let-through data: joined with Q06 | 2026-12-31 |
| C95 | L-04 beyond the damage curve | [ADR 0077](decisions/0077-line-rule-beyond-the-damage-curve.md) |
| C96 | Search for Is without steps | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C97 | Report line of the drawing size in CI | 2026-12-24 |
| C98 | Networks that only generators supply | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C101 | Transformer with an isolated neutral beside an earthed source | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C105 | Single-phase transformer | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C108 | Library transformers of 110 kV and above: taken out | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C110 | K-factor of a transformer | Dropped by the owner, 2026-12-31 |
| C111 | Phase shift and vector group: joined with C107 | 2026-12-31 |
| C112 | Diversity of asymmetric loads | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C113 | V-08 of a custom line with a neutral | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C114 | Largest fault between phase and neutral | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C115 | IT second fault without a conductor to the source | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C116 | Circuit between two phases | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C117 | Transformer protection from the HV side | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C118 | Fault between phase and neutral in three phase circuits | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C119 | Fault current below the start of a damage curve | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C120 | L-04 below an RCCB | [ADR 0092](decisions/0092-line-checks-rccb-neutral-and-missing-rating.md) |
| C121 | Largest fault with a smaller neutral | [ADR 0092](decisions/0092-line-checks-rccb-neutral-and-missing-rating.md) |
| C122 | Line without a short-time rating | [ADR 0092](decisions/0092-line-checks-rccb-neutral-and-missing-rating.md) |
| C123 | Power of a grid with loads at its node | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C124 | *Asynchronous Motor* in the unbalanced power flow (element removed 2026-12-31, C166) | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C125 | `cov_advanced` in the unbalanced power flow: message | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C127 | Table of the analysis options in the manual | 2026-12-28 |
| C130 | Faults just above Iz | [ADR 0091](decisions/0091-each-fault-with-the-curve-that-detects-it.md) |
| C131 | Trip times below 0.1 ms | [ADR 0093](decisions/0093-cable-damage-curve-beyond-5-s.md) |
| C132 | Damage curve of lines and overload | [ADR 0093](decisions/0093-cable-damage-curve-beyond-5-s.md) |
| C138 | Diversity and the demand factor | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C139 | Diversity on the primary side of a transformer | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C141 | Unbalanced power flow with X0/X1 of a grid other than 1 | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C142 | Unbalanced power flow: a shunt at the node of a grid beside a load from phase to neutral. Known limit: no result, and a message says how to avoid it | Dropped by the owner, 2026-12-31 |
| C143 | Unbalanced power flow: a capacitor in star (pandapower) or between the phases (zone solver). Known limit: voltages within 0.2 %, currents within 2.5 % | Dropped by the owner, 2026-12-31 |
| C144 | No private functions of pandapower | [ADR 0086](decisions/0086-multiphase-zone-solver.md) |
| C145 | Messages of the network diagnostics | 2026-12-29 |
| C146 | Transformer taps in the load flow | [ADR 0095](decisions/0095-transformer-taps-in-the-load-flow.md) |
| C147 | Rules in parts without a supply | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C149 | Rule for the voltage at a load | [ADR 0096](decisions/0096-voltage-limits-at-loads-and-final-tap-position.md) |
| C150 | Short circuit rules in parts without a supply | 2026-12-30 |
| C151 | Parts that only inverters feed | 2026-12-30 |
| C152 | Devices above in parts without a supply | 2026-12-30 |
| C153 | Nominal voltage of parts without a supply | [ADR 0094](decisions/0094-networks-supplied-only-by-generators.md) |
| C154 | Earth fault release that is switched off | 2026-12-30 |
| C155 | Devices with a supply on both sides (rest: C174) | [ADR 0098](decisions/0098-supply-configurations.md) |
| C156 | Changeover way that is not selected | 2026-12-30 |
| C157 | Report with a new solar inverter | 2026-12-30 |
| C158 | Protective conductor of cables in conduit | 2026-12-30 |
| C159 | Tool `build_projects.py` removed | 2026-12-31 |
| C160 | Impedance out of service | 2026-12-30 |
| C161 | Laying method of library cables | [ADR 0050](decisions/0050-new-cable-defaults-and-project-earthing-data.md) |
| C162 | Library transformers of 110 to 380 kV: taken out | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C163 | First release that clears an earth fault | [ADR 0097](decisions/0097-first-release-clears-an-earth-fault.md) |
| C164 | Which elements are switching devices | 2026-12-30 |
| C165 | Which places have a supply | [ADR 0098](decisions/0098-supply-configurations.md) |
| C166 | Double answers joined, class `Motor` removed | 2026-12-31 |
| C167 | Rating of small aluminium cables in the ground | 2026-12-30 |
| C169 | IT second fault with both faults below one device | [ADR 0099](decisions/0099-results-that-could-be-wrong.md) |
| C170 | Times above the last current of a trip curve | 2026-12-30 |
| C177 | Icw time against the short-time delay of the breaker: no error, as the Icw test covers the longest delay setting | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C181 | Electronic Legrand DPX3 with short-time delay 0: 0.07 s as in the sheets, used as the longest time | [ADR 0059](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C182 | Cable check of a breaker with a short delay: let-through data only within half a cycle, and the DC part of the fault current below 0.1 s | [ADR 0059 B1 to B4](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C185 | Faster maps of the voltages in soil with two layers, with version 3.3 of the library `earthing` | [ADR 0100](decisions/0100-earthing-library-as-a-dependency.md) |
| C190 | Prospective peak: √2 was in it twice with the factor n, and the report now uses the peak factor of the fault | [ADR 0059 A1](decisions/0059-let-through-data-and-short-circuit-selectivity.md) |
| C192 | Higher limit of the elements in two soil layers: 1,500,000 images in place of 500,000. Points closer than 0.5 m for the maps of large sites are not wanted (owner, 2027-01-01) | [ADR 0102 D6](decisions/0102-earthing-soil-in-two-layers.md) |
| C194, C195 | Trip curves that are missing or have an error: the checks use the next device above, and rule P-06 lists the device | [ADR 0107](decisions/0107-devices-without-a-usable-trip-curve.md) |
| C197 | A source out of service on a supplied part no longer counts for the insulation monitor (E-12), the leakage capacitance and the neutral earthing above 1 kV | [ADR 0108](decisions/0108-earthing-system-of-the-supply-in-service.md) |
| C186 | Units with their symbols in the application and the reports | 2026-12-31 |
| Q01 | Data tables with their sources | 2026-12-09 |
| Q02 | Tests against worked examples of the standards | 2026-12-09 |
| R05 | Milestone table of the roadmap | 2026-12-14 |
| R06 | Review of the sample and test projects | [ADR 0050](decisions/0050-new-cable-defaults-and-project-earthing-data.md) |
