# Local copy of `earthing`

Copy of [manuvarkey/Earthing](https://github.com/manuvarkey/Earthing) 2.0.3,
commit `97a468d3b1b03a76f30f6436d70d017886f708d4`, with changes that go back
to that project later (owner, 2026-12-24). Licence GPL-3.0 (`LICENSE`).

It stays one file, and knows nothing of GElectrical, so upstreaming is a copy
of `__init__.py`. Its validation cases are in `tests/earthing_validation/`:

```bash
pixi run -e test python tests/earthing_validation/run_validation.py
```

## Changes from 2.0.3

Existing functions keep their arguments and results, except where marked.

| Change | Effect on results |
| --- | --- |
| Elements that lie on each other (crossing strips) are counted once. Before, the equations could be singular and return any value without an error | Wrong values become right; others unchanged |
| Distance to a disc uses the dot product with its normal, and the image of a disc has the mirrored normal | Plates not parallel to an axis, and sloping rods |
| At least one element for each electrode dimension | Short electrodes, which failed before |
| Matrix rows: potential at the row's element for the current of the column's element (they were swapped) | Step voltages of two validation grids change by 0.03 % or less |
| Strips or rods of two subnets that touch raise `ElectrodesTouchError`; a solution that is not physical raises `ValueError` | An error in place of a wrong value |
| Matplotlib is imported in the plotting functions only; `points_in_polygon` replaces its point test | None |
| New: `resistance_matrix`, `set_currents`, `get_mesh`, `surface_potential_map`, `surface_potential_points`, `touch_voltage_map`, `step_voltage_map`, `size` and `id` of each electrode, `progress` of the calculations | None |
| New option `generate_model_fast(lines=True)`: strips and rods as line sources (below) | None by default |
| `generate_model_fast` and `solve_surface_potential_fast` work in blocks | None (faster, less memory) |

## Line sources

With discs (the default, as in 2.0.3) the resistance does not settle as the
elements get smaller. It is best for rod elements about as long as the
circumference of the rod. GElectrical uses line sources, which settle.
Deviation from the IEEE 80 rod formula (100 Ohm.m, 3 m rod, top at the
surface), 2026-12-24:

| Rod diameter | Method | 0.5 m | 0.25 m | 0.1 m | 0.05 m |
| --- | --- | --- | --- | --- | --- |
| 16 mm | Discs | +31.5 % | +13.2 % | +1.9 % | +0.1 % |
| 16 mm | Lines | +0.1 % | -0.3 % | -0.6 % | -0.7 % |
| 100 mm | Discs | +2.0 % | +0.9 % | +8.1 % | +22.2 % |
| 100 mm | Lines | -0.2 % | -0.9 % | -1.6 % | 0.0 % |

### Speed and accuracy against 2.0.3

`generate_model_fast` of the published 2.0.3 package (discs) and `lines=True` of this
copy, on the same machine with 4 cores (2026-12-24). Time is building and solving
the equations once. The deviation is from the settled result, which lines reach
with small elements.

| Case | Method | Elements | Time | Memory | Resistance | Touch voltage |
| --- | --- | --- | --- | --- | --- | --- |
| Rod 3 m, 16 mm | 2.0.3, 0.056 m | 53 | < 0.01 s | 1 MB | +1.0 % | +1.5 % |
| | 2.0.3, 0.02 m | 150 | 0.01 s | 1 MB | +5.1 % | +7.0 % |
| | Lines, 0.3 m | 10 | < 0.01 s | 1 MB | +1.0 % | +1.6 % |
| Mesh 10 m x 10 m, 5 rods | 2.0.3, 0.5 m | 150 | 0.01 s | 1 MB | +5.7 % | +19.8 % |
| | 2.0.3, 0.056 m | 1333 | 0.29 s | 34 MB | -0.2 % | -1.1 % |
| | Lines, 0.5 m, rods 0.3 m | 170 | 0.01 s | 3 MB | 0.0 % | 0.0 % |
| IEEE 80 Example 2 | 2.0.3, 0.5 m | 3380 | 2.3 s | 189 MB | +4.2 % | +32.5 % |
| | 2.0.3, 0.2 m | 8440 | 12.3 s | 1.1 GB | +1.2 % | +9.4 % |
| | Lines, 0.5 m | 3380 | 1.5 s | 264 MB | 0.0 % | 0.0 % |
| | Lines, 1 m, rods 0.75 m | 1740 | 0.5 s | 186 MB | 0.0 % | -0.1 % |

With the same number of elements both take about the same time. Lines need far
fewer elements for the same accuracy, and smaller elements do not make the result worse.

### IEEE 80 Annex B

With lines and 0.5 m elements, against the published values:

| Example | Resistance | Touch, mesh centre | Touch, worst in mesh |
| --- | --- | --- | --- |
| 1: no rods | 2.645 Ohm (2.67, -0.9 %) | 921 V (984.3, -6.4 %) | 965 V |
| 2: 20 rods | 2.489 Ohm (2.52, -1.2 %) | 694 V (756.2, -8.2 %) | 712 V |

With 1 m and 0.3 m elements the values are the same within 0.1 %. The published
touch voltages are higher because the published resistances are: the touch
voltage is a small difference of two large voltages, so 1 % of the resistance is
about 5 % of it. An independent solution of Example 1 (thin wires of 10 mm, energy
method, no code of this library; 2026-12-24) gives 2.6455 Ohm and 921.5 V. That
method cannot give a resistance below the true one, so 2.67 Ohm is slightly high
for this conductor. With discs of 0.2 m the example is within 1 % of the
published values.
