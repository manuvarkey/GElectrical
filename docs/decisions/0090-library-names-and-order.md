# 0090. Equipment library: names, order and load profiles

- Status: Proposed (built, waits for the owner's review). Two library load profiles corrected, no other value changes
- Date: 2026-12-26
- Related: [ADR 0088](0088-equipment-library-sources-and-user-items.md), backlog C109

## Context

Item and category names had grown file by file: some started with the maker, some with the
standard, some with a cable code. Items were in the order they were added. The Indian load
profiles were those of ECBC 2017, which ECSBC 2024 has replaced.

## Decision

### D1. Names

- Category: the type of equipment first, then maker and series or the standard, for example
  `MCCB - L&T DSINE` or `Oil 11kV/433V - IS 1180 (2021), EEL2`. At most 40 characters.
- Item: the rating first, then what tells it from its neighbours, for example `100A, gG, NH`,
  `25sq.mm, 4C, 2XWY` or `7.5kW, 4P, IE3`.
- Load profile: building, space and load, for example `Office - Building - Light`.

Only `item_name`, `item_category` and the text of `source` changed. All values that are written to
an element are the same, `designation` included. The only exceptions are
the two load profiles under *Consequences*.

### D2. Order

`tools/library/order.py` holds the order of the categories and sorts items by rating. The programs
in `tools/library/` use it, and `tests/engine/test_library_data.py` checks every file against it.

### D3. Load profile categories

- *NREL*, with the US DOE commercial reference building schedules as the named source. These are
  the same data. Laboratory, College and Courthouse are new (13 rows).
- *ECSBC 2024*: 152 rows of Tables 12.12 to 12.35 in place of the 53 rows of ECBC 2017. All 53 have
  the same values in the new code. Weekday load schedules only. The equipment schedule of the
  24-hour office stays out: it is 0 for some night hours, which looks like a mistake in the code.
- *IIIT Delhi*, *Solar* and *Miscellaneous*.

### D4. Solar profiles by climate

The shape depends on latitude, cloud and clock time. Added to the India rows are tropical,
subtropical and temperate rows, each the mean of several cities, for fixed panels facing the
equator, in solar time. `tools/library/solar_profiles.py` calculates them from NASA POWER data. The
same program gives the stored India rows within 0.01. Cities in one band differ more than the means
of the bands (Shanghai 1115, Johannesburg 1701 kWh/kWp a year), so a band is a first estimate.

### D5. Basis of load profiles

The value 1.0 of a profile does not mean the same everywhere. A column `basis` states it: connected
load, design equipment load, running hours, peak demand or panel rating. The library dialog shows it
with the way to enter the load and with the source. *Running hours* and *of peak* are also in the
name, because the name goes into the project and the report, and a wrong entry there gives a wrong
load. The project file does not store the basis.

Profiles by peak are not converted to the connected load: that needs a demand factor which the
sources do not give. The axis of the profile charts is now *Multiplier of rated power*; it said
*Diversity factor*.

### D6. NREL Stock (US)

11 profiles (owner, 2026-12-26) from ComStock 2025 release 3 and ResStock 2025 release 1, built by
`tools/library/stock_profiles.py`: homes (light, equipment, cooking, hot water, EV charging,
cooling), cooling of offices and shops, refrigeration of supermarkets. Loads other than cooling
have almost the same shape in all states, so they are one mean of four states. Cooling is of the
26 weekdays with the most cooling, for hot-dry and hot-humid places. Homes have one row for both,
because the two differ by 0.05 at most in one hour (owner). All are by peak: the data has the capacity of the cooling
equipment, but not its rated electrical power for all of it.

## Consequences

- Saved projects do not change: an element keeps the values, not the name of the library item.
- A user library item replaces a bundled item of the same category and name (ADR 0088 D6). One made
  under an old name is now shown beside the bundled item. Rename it to replace the item again.
- Two NREL lighting rows differed from the published DOE schedule and now take its values (owner,
  2026-12-26). Projects keep the profile they already hold.

  | Profile | Hours | Before | Now |
  | --- | --- | --- | --- |
  | Supermarket - Building - Light | 05; 06 and 07; 08 h | 0.05; 0.2; 0.5 | 0.6; 0.9; 0.9 |
  | | 18 and 19; 20; 21; 22 h | 0.6; 0.5; 0.2; 0.05 | 0.9; 0.9; 0.9; 0.6 |
  | Warehouse - Building - Light | 12 h | 0.8 | 0.9 |
