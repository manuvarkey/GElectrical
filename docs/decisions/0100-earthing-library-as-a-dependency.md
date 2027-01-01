# 0100. The `earthing` library as a dependency

- Status: Built 2026-12-31 on `claude/earthing-library-3`. Moved results approved by the owner the same day
- Date: 2026-12-31
- Related: replaces D4 of [ADR 0080](0080-earthing-design-module.md) (local copy) and adds to its D5 (element size) and D6 (isolated metal).
  [ADR 0015](0015-python-and-pandapower-versions.md), [ADR 0028](0028-report-graphs-plain-svg.md)

No new inputs, functions or interface. The new functions of the library (two soil layers, soil measurements, backfill) are not used. Two soil layers followed with [ADR 0102](0102-earthing-soil-in-two-layers.md).

## 1. Decision

`earthing` 3.0.0 comes from PyPI, and the copy in `gelectrical/vendor/` and its validation cases in `tests/earthing_validation/` are deleted.
3.0.0 has every change of the copy. The version is pinned, as a new one can move results.

| Change of the copy | In 3.0.0 |
| --- | --- |
| Pieces that lie on each other are counted once | Same rule |
| Distance to a disc from its normal, mirrored normal of the image | Same |
| At least one piece for each dimension | Same |
| Potential at the row's piece for the current of the column's piece | Same |
| `ElectrodesTouchError`, `ValueError` for a solution that is not physical | Same. The error class is documented, but not in `__all__` |
| Matplotlib only in the plotting functions, `points_in_polygon` | Same |
| `resistance_matrix`, `set_currents`, `surface_potential_map` and `_points`, `touch_voltage_map`, `step_voltage_map`, `size`, `id` | Same |
| `get_mesh` | Without `normal`, `area` and `radius`, which GElectrical does not use. With `surface`, which it now uses |
| Line sources, `generate_model_fast(lines=True)` | The default of `generate_model` |
| Calculation in blocks | One piece at a time. See section 4 |

### Version 3.1.0 (2026-12-31)

The pinned version is now 3.1.0. It adds `resistance_rod_backfill` and `max_current_concrete`, and lists `ElectrodesTouchError` in `__all__`. The code of the
calculation is the same. 12 layouts were compared bit by bit (1212 arrays: resistances, currents, densities, limits, maps, voltages along a line): no difference.

Stored solutions stay valid. This is on purpose: the version is stored with a solution, but does not decide whether it is out of date, and the hash of the geometry does not contain it.
A later version that moves results has to make the solutions out of date in the hash, as the shortest piece did (section 3).

### Version 3.2.0 (2026-12-31)

The pinned version is now 3.2.0. `current_density()` now also gives the current and the surface in each soil layer, which GElectrical uses for the limit of the current density
([ADR 0102](0102-earthing-soil-in-two-layers.md) D3). Backfill around plates and plates in both soil layers are also new; GElectrical does not use them yet.

19 layouts (16 in uniform soil, 3 in two layers) were compared at full precision: 361 arrays of resistances, currents, densities, limits, maps and voltages along a line.

- 14 layouts without plates: no difference in any bit.
- 5 layouts with plates: the resistances differ by up to 6e-16 and the other results by up to 6e-15 of their value (the check with larger elements by up to 2e-13), because the places of the elements are added up in another order.

**Announced change: strips with short elements.** Up to 3.1.0, elements shorter than about 0.35 of the width of the strip counted as lying on each other, and some were left out.
A strip of 3 m x 1 m with elements of 0.3 m gives 18.00 Ohm with 3.1.0 and 16.96 Ohm with 3.2.0. GElectrical cannot reach this: its shortest piece is 1.5 times the radius of the conductor that stands for
the strip (section 3), 0.375 of the width, also if a smaller size is entered. With that size both versions give 17.0951 Ohm. So stored solutions stay valid, and the hash of the geometry does not change.

### Version 3.3.0 (2027-01-01)

The pinned version is now 3.3.0. It is faster in soil with two layers: the potential of the distant mirror images of an element is read from a table of distances, in place of a sum at each point.
`step_voltage_map()` also takes a surface potential that is already known.

35 layouts (10 in uniform soil, 25 in two layers; rods, strips, plates and grids, with and without backfill) were compared at full precision, 1111 arrays:

- Uniform soil: resistances, currents and current densities have no difference in any bit. The maps and the voltages along a line differ by rounding only (less than 1e-14 of the highest value).
- Two layers: resistances and voltages of the earth networks move by at most 0.002 %, current densities of the electrodes by 0.004 %, and the highest values of the maps by 0.007 %. No point of a map
  moves by more than 0.008 % of the highest value.

These changes are far below the accuracy of the calculation, so stored solutions stay valid and the hash of the geometry does not change.

**One surface potential for the report.** `voltagemaps.report_maps` works out the surface potential once, one step beyond the map, and uses it for all three maps.
The spacing of the points is the same as before, so the step voltage has the same values. On the screen each map is a job of its own and still works out its own potential.
Times are in the [validation log](../migration/validation.md).

## 2. Matplotlib

The package requires Matplotlib, but loads it only for its plots. GElectrical does not use them.

- **Application:** the sidecar spec leaves Matplotlib out, and `--check-imports` fails if it is loaded. The built sidecar has no file of it.
- **Development and test environments** now contain it (7 packages with `earthing`, about 40 MB). pandapower loads it if it is installed, which adds 0.2 to 0.3 s to its import.
  The backend starts as fast as before, as it loads pandapower later in the background.
- It comes from conda-forge, as it is compiled. All other packages keep their versions.

This part of ADR 0028 (no Matplotlib in the environments) therefore no longer holds. It holds again when the library makes Matplotlib an optional extra (backlog C175).

## 3. Results that move

The library alone moves nothing: 32 designs agree to 2.3e-12. Two changes in GElectrical move results. Values are in the [validation log](../migration/validation.md).

**Shortest piece.** Pieces shorter than the radius count as lying on each other, so of a short thick pipe up to 60 % of the surface was left out. Its resistance was up to 12 % too low,
and its highest current density up to 6 times too high. A piece is now at least 1.5 times the radius long, also where a smaller size is entered.
The resistance is then 0.2 to 3 % above an independent calculation. Only rods and pipes shorter than about 7.5 diameters, and strips shorter than about 4 widths, are concerned.
A stored solution with such an electrode counts as out of date and has to be calculated again. All other stored solutions stay valid.

**Isolated metal.** Its voltage is the average along the outline from `isolated_metal_voltage` of the library. Before, it was interpolated between the points of the map. It moves by at most 0.3 %, and is nearer to the settled value in each case.
The highest touch voltage at such metal moves by at most 1.4 %, up or down.

**Element size stays in GElectrical.** The library now also uses at least 10 pieces (`min_pieces`), but this rule is not used, because GElectrical gives each electrode its own size:

- the check with pieces twice as long needs sizes that follow the check;
- the library counts 10 pieces for each side of a strip drawn point by point, and GElectrical for the whole strip. A ring with 180 sides would have 1800 pieces in place of 180, for a resistance that differs by 0.01 %;
- the size is part of the hash of a stored solution. With the other rule all stored solutions would be out of date.

## 4. Time and limit

The limit of 12000 pieces stays. No layout has more pieces than before, so none reaches it now that did not before.

| Mesh 60 m x 60 m | Calculation | Map of 21000 points |
| --- | --- | --- |
| 2976 pieces | 1.8 s, now 2.0 s | 0.7 s, now 1.7 s |
| 6848 pieces, longer than deep | 9.0 s, now 12.3 s | 18.3 s, now 5.7 s |
| 11080 pieces | 23 s, now 31 s | 2.1 s, now 7.0 s |

The memory is the same (2.0 GB at 11080 pieces). The library reports each piece, so `Job.report` sends progress in whole percents only.

## 5. Accuracy against IEEE 80

The validation cases of the copy used discs, but GElectrical uses lines. With lines the resistance agrees with Annex B within 1.2 %, but the touch voltage at the centre of the corner mesh
is below the published values: 6.4 % (example 1), 8.2 % (example 2) and 10.4 % (example 3). This is not new, and the copy gives the same values.
An independent solution of example 1 gave 921.5 V, as the lines do (ADR 0080 work, 2026-12-24), against 984.3 V in the standard.

## 6. Tests

The library has its own tests and validation cases. GElectrical keeps `tests/engine/test_earthing_library.py`: layouts against the rod and strip formulas and IEEE 80 examples 1 and 2,
thick pipes against the independent calculation, and what the design module needs from the library.

## Alternatives considered

- **A new copy of 3.0.0.** No Matplotlib in the environments, but 3000 lines of foreign code, and changes that can drift apart again.
- **Leave Matplotlib out of the environments.** An override in `pixi.toml` with a condition that is never true leaves it out,
  but pixi (0.85 and 0.87) then takes its own lock file as out of date (`pixi lock --check`), so every build stops. Tried 2026-12-31.
- **Shortest piece of 2 radii, as `min_pieces` of the library.** Up to 4.8 % above the independent calculation.
