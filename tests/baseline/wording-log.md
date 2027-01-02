# Baseline wording updates

Wording-only baseline updates made with `tools/baseline/accept_wording.py` (regression-baseline.md section 6.2). No engineering value changes in these updates.

## 2026-12-18: Pending update of section 6.1: changeover caption Arrangement and insert-time field (ADR 0055), Simulation captions, result units of line Q and unbalanced P

94 files in 21 projects: cov_advanced, cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_generation, cov_impedance, cov_multisheet, cov_radial_lv, cov_static_generation, cov_trafo3w, cov_xward, edge__empty, edge__islanded, edge__many_sheets, edge__missing_loadprofile, edge__unconnected, edge__unusual_values, sample__kerala_inspectorate_sample, sample__sample, sample__voltage_test

## 2026-12-23: ADR 0066: L-G return path reads 'Grid substation earth' in the report text (no number moved)

4 files in 4 projects: cov_advanced, edge__many_sheets, edge__unconnected, sample__voltage_test

## 2026-12-23: P-03 caption: device breaking capacity > maximum fault current (it said the opposite of the check)

54 files in 10 projects: cov_advanced, cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_generation, cov_multisheet, cov_radial_lv, cov_static_generation, sample__sample

## 2026-12-27: New caption of rule L-09, which now also checks the larger L-N faults with a reduced neutral (ADR 0092, owner approved 2026-12-27)

62 files in 10 projects: cov_advanced, cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_generation, cov_multisheet, cov_radial_lv, cov_static_generation, sample__sample. The lists of passed rules were changed by hand (the tool does not read them), the caption only

## 2026-12-28: Ward equivalents stop the unbalanced calculation, the note said that they are left out (owner approved 2026-12-28)

Taken in with the update of the baseline for ADR 0091 and C123: `report.txt` of cov_neutral_currents, sample__sample, sample__voltage_test

## 2026-12-29: Title of rule V-08 names the overhead line with one phase and neutral (owner approved 2026-12-29)

12 files in 2 projects: sample__sample, sample__voltage_test. The report texts of these two projects, and `rules.json` and `report.txt` of cov_neutral_currents and cov_two_wire, were copied from the capture (the tool does not change the lists of passed rules)

## 2027-01-01: Units with their symbols (backlog C186)

226 files in 24 projects: cov_advanced, cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_generation, cov_generator_supply, cov_impedance, cov_multisheet, cov_neutral_currents, cov_radial_lv, cov_static_generation, cov_trafo3w, cov_two_wire, cov_xward, edge__empty, edge__islanded, edge__many_sheets, edge__missing_loadprofile, edge__unconnected, edge__unusual_values, sample__kerala_inspectorate_sample, sample__sample, sample__voltage_test

## 2027-01-01: Note below the selectivity table: I²t is without the DC part (C182)

8 files in 8 projects: cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_multisheet, cov_neutral_currents, cov_two_wire, sample__sample

## 2027-01-01: Time series caption "% Loading (max) (max)" becomes "% Loading (max)": a word stood twice (owner approved)

24 files in 18 projects: cov_advanced, cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_generation, cov_generator_supply, cov_multisheet, cov_radial_lv, cov_static_generation, cov_two_wire, edge__islanded, edge__many_sheets, edge__missing_loadprofile, edge__unconnected, sample__kerala_inspectorate_sample, sample__sample, sample__voltage_test

## 2027-01-01: Time series caption "% Loading (max) (max)" becomes "% Loading (max)", edge__unusual_values: missed in the entry above (owner approved)

1 files in 1 projects: edge__unusual_values

## 2027-01-02: Typing errors in two captions: Tripping class, Document Status

24 files in 24 projects: cov_advanced, cov_earth_cases, cov_earth_faults, cov_earth_topology, cov_earthing, cov_generation, cov_generator_supply, cov_impedance, cov_multisheet, cov_neutral_currents, cov_radial_lv, cov_static_generation, cov_trafo3w, cov_two_wire, cov_xward, edge__empty, edge__islanded, edge__many_sheets, edge__missing_loadprofile, edge__unconnected, edge__unusual_values, sample__kerala_inspectorate_sample, sample__sample, sample__voltage_test
