---
name: earthing-design
description: Earthing layouts - electrodes, earth resistances, touch and step voltages (edit_earthing_design, run_earthing_design).
---

# Earthing design

A **layout** is one site plan, calculated as one problem: a group of earths that
affect each other through the soil, drawn to scale at their real distances. Put
unrelated earths in separate layouts, also when only their resistance is needed,
because the network analysis uses the coupling between the earths of one layout. It holds **earth
networks** of the project (each is one body of connected electrodes at one
voltage), their **electrodes** and **outlines** of buildings, equipment,
fences and areas to check.

## Steps

1. `get_earthing_design` without a layout: the layouts, earth networks that
   can be added, and the electrode types with their fields, units and default
   values.
2. Agree the inputs with the user: soil resistivity, fault duration, which limits
   apply. Do not assume a soil resistivity; ask for a measured value. `soil` of the
   layout chooses it: `Project value` (settings page `Earthing`), `Own value` (`rho`),
   or `Two layers` (`rho_upper`, `rho_lower` in Ω·m, `layer_depth` in m).
   With readings of a four-pin (Wenner) test, `set_measurements` stores them and `get_earthing_design`
   gives the two layers found (`measurements`: `soil`, `largest` difference in %, `messages`).
   `use_measurements` then takes them as the soil. Give the user the largest difference and the
   messages; different soils can fit the same readings, so do not call a fit good.
   Ask also which **backfill** is around the electrodes. `backfill` of an electrode is `None`, `Bentonite`, `Concrete`
   or `Own value`, with its resistivity (`bentonite_rho`, `concrete_rho`, `backfill_rho`) and its size: `hole_diameter` of a rod,
   `trench_width` and `trench_height` of a strip or mesh (mm), `pit_width`, `pit_height`, `pit_thickness` of a plate (m).
   The given values are typical ones: use those of the material that is bought.
3. `edit_earthing_design`: `add_layout`, `add_network`, `add` electrodes and
   outlines, `set_layout`. Give `ref` to new objects and use `"$ref"` later in
   the same call. In `batch`, a network made by `edit_earth_networks` can be
   used in the same way.
4. `run_earthing_design`. The resistances go to the earth networks of the
   project as one undo step.
5. Earth currents: `run_analysis` with `sc_gf`, then `get_earthing_design` with
   the layout lists `faults` (highest earth potential rise first); take one with
   `use_fault`, or type known values with `set_layout` `currents`. Then
   `run_earthing_design` again for the highest touch and step voltage.
6. Compare `voltages` with their `limit` and report the place of the highest
   value (`at`).

## Rules

- Lengths are in metres, conductor widths and diameters in millimetres. `x` is to
  the right, `y` upwards on the plan, depth positive downwards.
- Strips have `points`; the other electrodes have `x` and `y`.
- Current into the soil is positive, current back into the earth network negative.
- All currents of a layout must be from the **same fault**. Do not combine the
  highest values of different faults.
- `use_fault` takes the currents and the duration of the fault (`duration` of the
  layout: the time in which the protection clears it, and which device). The
  limits are for this time. For another time set `fault_time_from` to `Value
  entered here` and `fault_time` in s, and tell the user. Without a fault,
  `fault_time` is used. A limit of null has its reason in `limits.note`.
- The faults are listed with the worst first, for its voltage and duration.
- `result.density` is the average current density of the electrodes (A/m²) against the `limit` above which the soil or the
  backfill dries out during the fault. `checks` has for each electrode every place that is judged (`where`), the worst first;
  the worst of all is in `electrode`, `where`, `value` and `limit`, and `over` lists the electrodes above the limit.
  With backfill or concrete the places are the metal and the edge of the backfill, each with the resistivity of the material
  there. With two soil layers each layer is judged by itself. A part shorter than 1 m is judged together with what is next to
  it, up to 1 m: this length is a choice of the program, not of a standard.
  For a fault that no protection clears the limit is 40 A/m², for a current that flows for long (`note`).
  The layout value `density_limit` sets the standard: `IS 3043` (default), `ENA EREC S34` or `IEEE 142`. IEEE 142 allows about five
  times as much in soil and only prevents steam at the rods; do not choose it to pass the check without asking the user.
  The result is for the chosen fault only: with `faults.worse_density` check that fault as well.
- `alone` of an electrode is its resistance in Ω with and without backfill as if it were the only one;
  the effect on the whole layout is smaller.
- Read `warnings` of the layout: an electrode exactly on another one has no effect, and some backfill cannot be calculated.
- An earth network is in one layout only. In a layout its resistance is
  calculated, so `edit_earth_networks` cannot change it.
- The touch voltage is worked out within 1 m of outlines that have a `network`,
  and inside outlines of the kind `area`. Connect the outline of each exposed
  metal part to its earth network. Without any, `everywhere` is true and the value is
  for the whole plan, which is far too high for a design check.
- An outline without a `network` is checked as metal without a connection to earth if
  `isolated` is true (default of `fence` and `equipment`), and is only for reference if
  false. Its voltage is the average of the ground along it, an estimate: the touch
  voltage can be about 5 % low or 15 % high, so do not pass a value close to the limit. Ask the
  user whether a fence is connected. Electrical equipment must have a `network`.
- `voltages` cover the outlines that are drawn. Do not call a design safe if
  exposed metal may be missing from the layout.
- A new resistance makes the analysis results out of date, and changes the fault
  currents. Repeat steps 4 and 5 until they agree.

## Limits of the method - tell the user

- Uniform soil, or two level layers for one layout. The limits of IEEE 80 use the upper
  layer, on which people stand. Line impedances always use the project value.
- With two layers the largest number of elements is smaller (the error message says how many).
- The resistance of a plate in a pit can be up to 6 % too low if the backfill conducts better than the soil. That of a
  trench which reaches both soil layers can be about 10 % too low. Keep a margin.
- Backfill is calculated with a constant resistivity. Bentonite that dries out conducts worse.
- Each earth network is at one voltage: no voltage drop along its conductors.
- The network analysis uses the transfer resistances between the earth networks of
  one layout (`soil_couplings` of `get_topology`). Networks in different layouts are
  independent of each other, so put earths that are close together in one layout.
- With IS 3043 / IEC 61936-1 there is a limit for the touch voltage only. The
  calculated value is the voltage without a person, which is higher than that
  across the body, so the comparison is on the safe side.
- `check` in the result is the change of the resistance with elements twice as
  long. When `check_ok` is false, use a smaller `element_size`.
