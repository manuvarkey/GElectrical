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
| New: `resistance_matrix`, `set_currents`, `get_mesh`, `surface_potential_map`, `touch_voltage_map`, `step_voltage_map`, `size` and `id` of each electrode, `progress` of the calculations | None |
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

IEEE 80 Annex B with lines and 0.5 m elements: Example 1 2.645 Ohm (2.67) and
mesh voltage 965 V (984.3); Example 2 with rods 2.489 Ohm (2.52) and 712 V
(756.2).
