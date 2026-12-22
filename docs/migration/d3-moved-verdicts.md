# Verdicts moved by *Not checked* (ADR 0065 D3)

Navigation: [validation log](validation.md) · [ADR 0065](../decisions/0065-network-lookup-and-calculation-structure.md#d3-as-built)

*Current, 2026-12-23.* Every rules check verdict that moved when missing
data started to give *Not checked* instead of *Failed*, element by element.
The rules check of the 21 projects was captured on `master` and on the
branch `claude/adr-0065-stage-5-rules`: 50 and 60 Hz, balanced and three
phase power flow with the stored switch states, and three phase power flow
with 8 random switch states (seeds 1 to 8; each switch closed with
probability 0.85, changeover switches on a random side). That is 20 runs per
project, 420 runs in all. Where the analysis stops, the rules check runs
without results, as in the application.

All 395 moves are from *Failed* to *Not checked*. No verdict moved in any
other way: none to or from *Passed*, none to or from *Warnings*, and no
message text changed except by the new group. "3ph" is three phase power
flow, "bal" balanced. The regression baseline (`tests/baseline/`) holds
the stored switch states; only `cov_advanced` (P-02 X10, balanced) and
`cov_multisheet` (P-01 W13) differ there.

| Project | Rule | Elements | Missing data shown | Runs |
| --- | --- | --- | --- | --- |
| cov_advanced | L-02 | W1, W2, W7 | % Loading | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_advanced | L-03 | W1, W2, W7 | % P Loss | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_advanced | L-04 | W1 | analysis results of Q1 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_advanced | L-04 | W2 | analysis results of Q2 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | L-04 | W7 | analysis results of Q7 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | L-05 | W7 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | L-05 | W2 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | L-05 | W1 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_advanced | L-06 | W7 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | L-06 | W2 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | L-06 | W1 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_advanced | P-01 | W7 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | P-01 | W2 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | P-01 | W1 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_advanced | P-02 | M9, X10 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_advanced | P-02 | X7 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | P-02 | X2 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_advanced | P-02 | X1 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_advanced | P-02 | X10 | short circuit results at X10 | stored (50 Hz bal, 60 Hz bal) — 2 of 20 runs |
| cov_advanced | P-03 | K9, Q1, Q2, Q3, Q4, Q5, Q7, Q8 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_advanced | V-01 | M9, X1, X2, X6, X7, X10 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_advanced | V-02 | M9 | analysis results of Q8 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_advanced | V-03 | M9 | analysis results of Q8 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_earth_cases | L-02 | W1, W2, W3, W4, W5, W8, W9 | % Loading | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | L-03 | W1, W2, W3, W4, W5, W8, W9 | % P Loss | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | L-04 | W2 | analysis results of Q1 | random seeds 5 — 2 of 20 runs |
| cov_earth_cases | L-04 | W3 | analysis results of Q3 | random seeds 2, 8 — 4 of 20 runs |
| cov_earth_cases | L-04 | W4 | analysis results of Q5 | random seeds 2, 8 — 4 of 20 runs |
| cov_earth_cases | L-04 | W5 | analysis results of Q7 | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | L-04 | W9 | analysis results of Q9 | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_cases | L-05 | W5 | analysis results at the source end | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | L-05 | W3, W4 | analysis results at the source end | random seeds 2, 8 — 4 of 20 runs |
| cov_earth_cases | L-05 | W2 | analysis results at the source end | random seeds 5 — 2 of 20 runs |
| cov_earth_cases | L-05 | W9 | analysis results at the source end | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_cases | L-06 | W5 | analysis results at the load end | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | L-06 | W3, W4 | analysis results at the load end | random seeds 2, 8 — 4 of 20 runs |
| cov_earth_cases | L-06 | W2 | analysis results at the load end | random seeds 5 — 2 of 20 runs |
| cov_earth_cases | L-06 | W9 | analysis results at the load end | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_cases | P-01 | W5 | short circuit results | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | P-01 | W3, W4 | short circuit results | random seeds 2, 8 — 4 of 20 runs |
| cov_earth_cases | P-01 | W2 | short circuit results | random seeds 5 — 2 of 20 runs |
| cov_earth_cases | P-01 | W9 | short circuit results | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_cases | P-02 | X3 | short circuit results | random seeds 2 — 2 of 20 runs |
| cov_earth_cases | P-02 | X2, X4 | short circuit results | random seeds 2, 8 — 4 of 20 runs |
| cov_earth_cases | P-02 | X1 | short circuit results | random seeds 5 — 2 of 20 runs |
| cov_earth_cases | P-02 | X5 | short circuit results | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_cases | P-03 | Q1, Q2, Q3, Q4, Q5, Q6, Q7, Q8, Q9 | analysis results at the load end | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | T-01 | T1, T2 | % Loading | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_cases | V-01 | X1, X2, X3, X4, X5 | analysis results at the source end | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_earth_faults | L-02 | W1, W2, W3, W4, W5, W6, W7, W8, W9, W10 | % Loading | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-03 | W1, W2, W3, W4, W5, W6, W7, W8, W9, W10 | % P Loss | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-04 | W1 | analysis results of Q1 | random seeds 4, 5, 8 — 6 of 20 runs |
| cov_earth_faults | L-04 | W5 | analysis results of Q10 | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-04 | W6 | analysis results of Q12 | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-04 | W7 | analysis results of Q14 | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-04 | W8 | analysis results of Q15 | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-04 | W9 | analysis results of Q16 | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_faults | L-04 | W10 | analysis results of Q17 | random seeds 4, 5, 8 — 6 of 20 runs |
| cov_earth_faults | L-04 | W2 | analysis results of Q2 | random seeds 4, 5 — 4 of 20 runs |
| cov_earth_faults | L-04 | W3 | analysis results of Q4 | random seeds 2, 4, 8 — 6 of 20 runs |
| cov_earth_faults | L-04 | W4 | analysis results of Q7 | random seeds 2, 5 — 4 of 20 runs |
| cov_earth_faults | L-05 | W5, W6, W7, W8 | analysis results at the source end | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-05 | W3 | analysis results at the source end | random seeds 2, 4, 8 — 6 of 20 runs |
| cov_earth_faults | L-05 | W4 | analysis results at the source end | random seeds 2, 5 — 4 of 20 runs |
| cov_earth_faults | L-05 | W2 | analysis results at the source end | random seeds 4, 5 — 4 of 20 runs |
| cov_earth_faults | L-05 | W1, W10 | analysis results at the source end | random seeds 4, 5, 8 — 6 of 20 runs |
| cov_earth_faults | L-05 | W9 | analysis results at the source end | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_faults | L-06 | W5, W6, W7, W8 | analysis results at the load end | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | L-06 | W3 | analysis results at the load end | random seeds 2, 4, 8 — 6 of 20 runs |
| cov_earth_faults | L-06 | W4 | analysis results at the load end | random seeds 2, 5 — 4 of 20 runs |
| cov_earth_faults | L-06 | W2 | analysis results at the load end | random seeds 4, 5 — 4 of 20 runs |
| cov_earth_faults | L-06 | W1, W10 | analysis results at the load end | random seeds 4, 5, 8 — 6 of 20 runs |
| cov_earth_faults | L-06 | W9 | analysis results at the load end | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_faults | P-01 | W5, W6, W7, W8 | short circuit results | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | P-01 | W3 | short circuit results | random seeds 2, 4, 8 — 6 of 20 runs |
| cov_earth_faults | P-01 | W4 | short circuit results | random seeds 2, 5 — 4 of 20 runs |
| cov_earth_faults | P-01 | W2 | short circuit results | random seeds 4, 5 — 4 of 20 runs |
| cov_earth_faults | P-01 | W1, W10 | short circuit results | random seeds 4, 5, 8 — 6 of 20 runs |
| cov_earth_faults | P-01 | W9 | short circuit results | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_faults | P-02 | X4 | short circuit results | random seeds 2 — 2 of 20 runs |
| cov_earth_faults | P-02 | X6, X7, X8 | short circuit results | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | P-02 | X3, X5 | short circuit results | random seeds 2, 4, 8 — 6 of 20 runs |
| cov_earth_faults | P-02 | X2 | short circuit results | random seeds 4, 5 — 4 of 20 runs |
| cov_earth_faults | P-02 | X1, X10 | short circuit results | random seeds 4, 5, 8 — 6 of 20 runs |
| cov_earth_faults | P-02 | X9 | short circuit results | random seeds 5, 8 — 4 of 20 runs |
| cov_earth_faults | P-03 | Q1, Q2, Q3, Q4, Q5, Q6, Q7, Q8, Q9, Q10, Q11, Q12, Q13, Q14, Q15, Q16, Q17 | analysis results at the load end | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | T-01 | T1, T2, T4, T7, T10, T12 | % Loading | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earth_faults | V-01 | X1, X2, X3, X4, X5, X6, X7, X8, X9, X10 | analysis results at the source end | random seeds 2, 4, 5, 8 — 8 of 20 runs |
| cov_earthing | L-02 | W1, W2, W3, W4, W5, W6, W7 | % Loading | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-03 | W1, W2, W3, W4, W5, W6, W7 | % P Loss | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-04 | W3 | analysis results of Q3 | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-04 | W4 | analysis results of Q4 | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-04 | W5 | analysis results of Q6 | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-04 | W6 | analysis results of Q7 | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-04 | W7 | analysis results of Q8 | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-05 | W3, W4, W5, W6, W7 | analysis results at the source end | random seeds 2 — 2 of 20 runs |
| cov_earthing | L-06 | W3, W4, W5, W6, W7 | analysis results at the load end | random seeds 2 — 2 of 20 runs |
| cov_earthing | P-01 | W3, W4, W5, W6, W7 | short circuit results | random seeds 2 — 2 of 20 runs |
| cov_earthing | P-02 | X2, X3, X4, X5, X6 | short circuit results | random seeds 2 — 2 of 20 runs |
| cov_earthing | P-03 | Q1, Q2, Q3, Q4, Q5, Q6, Q7, Q8 | analysis results at the load end | random seeds 2 — 2 of 20 runs |
| cov_earthing | T-01 | T1, T2, T3 | % Loading | random seeds 2 — 2 of 20 runs |
| cov_earthing | V-01 | X1, X2, X3, X4, X5, X6 | analysis results at the source end | random seeds 2 — 2 of 20 runs |
| cov_impedance | V-01 | X1, X2 | analysis results at the source end | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| cov_multisheet | L-02 | W1, W2, W12, W13, W14, W21 | % Loading | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_multisheet | L-03 | W1, W2, W12, W13, W14, W21 | % P Loss | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_multisheet | L-04 | W1 | analysis results of Q1 | random seeds 5 — 2 of 20 runs |
| cov_multisheet | L-04 | W2, W21 | analysis results of Q2 | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | L-05 | W1 | analysis results at the source end | random seeds 5 — 2 of 20 runs |
| cov_multisheet | L-05 | W2, W21 | analysis results at the source end | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | L-06 | W1 | analysis results at the load end | random seeds 5 — 2 of 20 runs |
| cov_multisheet | L-06 | W2, W21 | analysis results at the load end | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | P-01 | W1 | short circuit results | random seeds 5 — 2 of 20 runs |
| cov_multisheet | P-01 | W2, W21 | short circuit results | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | P-01 | W13 | short circuit results at the load end of W13 | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 3, 4, 6, 7 — 14 of 20 runs |
| cov_multisheet | P-02 | X1, X22 | short circuit results | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | P-02 | X23 | short circuit results | random seeds 8 — 2 of 20 runs |
| cov_multisheet | P-03 | Q0, Q1, Q2, Q11, Q12, Q13, Q22, Q23 | analysis results at the load end | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_multisheet | T-01 | T1 | % Loading | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_multisheet | T-02 | T1 | analysis results of Q0 | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | T-03 | T1 | analysis results of Q0 | random seeds 5, 8 — 4 of 20 runs |
| cov_multisheet | V-01 | X1, X12, X13, X14, X22, X23 | analysis results at the source end | random seeds 2, 5, 8 — 6 of 20 runs |
| cov_radial_lv | L-02 | W1, W2, W3, W4, W5, W6 | % Loading | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_radial_lv | L-03 | W1, W2, W3, W4, W5, W6 | % P Loss | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_radial_lv | L-04 | W1 | analysis results of Q1 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_radial_lv | L-04 | W2 | analysis results of Q2 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_radial_lv | L-04 | W3 | analysis results of Q3 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | L-04 | W5 | analysis results of Q5 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | L-04 | W6 | analysis results of Q6 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_radial_lv | L-05 | W1 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_radial_lv | L-05 | W2 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_radial_lv | L-05 | W3, W5 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | L-05 | W6 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_radial_lv | L-06 | W1 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_radial_lv | L-06 | W2 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_radial_lv | L-06 | W3, W5 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | L-06 | W6 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_radial_lv | L-08 | W3 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | P-01 | W1 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_radial_lv | P-01 | W2 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_radial_lv | P-01 | W3, W5 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | P-01 | W6 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_radial_lv | P-02 | X1 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7 — 14 of 20 runs |
| cov_radial_lv | P-02 | X2 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 5, 6, 7, 8 — 16 of 20 runs |
| cov_radial_lv | P-02 | X3, X5 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 4, 6, 7, 8 — 14 of 20 runs |
| cov_radial_lv | P-02 | M6 | short circuit results | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_radial_lv | P-03 | K4, Q1, Q2, Q3, Q5, Q6 | analysis results at the load end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_radial_lv | T-01 | T1 | % Loading | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_radial_lv | V-01 | M4, M6, X1, X2, X3, X5 | analysis results at the source end | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 18 of 20 runs |
| cov_radial_lv | V-02 | M6 | analysis results of Q6 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_radial_lv | V-03 | M6 | analysis results of Q6 | stored (50 Hz 3ph, 60 Hz 3ph); random seeds 1, 3, 5, 6, 7 — 12 of 20 runs |
| cov_trafo3w | V-01 | X1, X3 | analysis results at the source end | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| cov_xward | P-02 | X2 | short circuit results | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 3, 4, 5, 6, 7 — 16 of 20 runs |
| cov_xward | P-03 | Q1, Q2 | analysis results at the load end | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| cov_xward | V-01 | X2 | analysis results at the source end | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| edge__islanded | L-02 | W1, W2 | % Loading | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| edge__islanded | L-03 | W1, W2 | % P Loss | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| edge__islanded | V-01 | X1, X2, X3 | analysis results at the source end | stored (50 Hz 3ph, 50 Hz bal, 60 Hz 3ph, 60 Hz bal); random seeds 1, 2, 3, 4, 5, 6, 7, 8 — 20 of 20 runs |
| sample__sample | L-02 | W1, W2, W3, W4, W5 | % Loading | random seeds 2, 8 — 4 of 20 runs |
| sample__sample | L-03 | W1, W2, W3, W4, W5 | % P Loss | random seeds 2, 8 — 4 of 20 runs |
| sample__sample | L-04 | W5 | analysis results of Q1 | random seeds 8 — 2 of 20 runs |
| sample__sample | L-05 | W5 | analysis results at the source end | random seeds 8 — 2 of 20 runs |
| sample__sample | L-06 | W5 | analysis results at the load end | random seeds 8 — 2 of 20 runs |
| sample__sample | L-08 | W5 | analysis results at the source end | random seeds 8 — 2 of 20 runs |
| sample__sample | P-01 | W5 | short circuit results | random seeds 8 — 2 of 20 runs |
| sample__sample | P-03 | A2-K1, A1-Q1, A1-Q2, A1-Q3, A1-Q4, A2-Q1, Q1 | analysis results at the load end | random seeds 2, 8 — 4 of 20 runs |
| sample__sample | T-01 | T1 | % Loading | random seeds 2, 8 — 4 of 20 runs |
| sample__sample | T-02 | T1 | analysis results of Q1 | random seeds 8 — 2 of 20 runs |
| sample__sample | T-03 | T1 | analysis results of Q1 | random seeds 8 — 2 of 20 runs |
| sample__sample | V-01 | M1, X1, X2 | analysis results at the source end | random seeds 2, 8 — 4 of 20 runs |
