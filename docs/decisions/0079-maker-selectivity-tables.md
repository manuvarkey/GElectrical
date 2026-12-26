# 0079. Selectivity tables of the makers

- Status: Built 2026-12-24 (backlog C52, started by the owner). Open for the owner: the points
  under *For review*
- Date: 2026-12-24
- Related: backlog C52, C54; [ADR 0059](0059-let-through-data-and-short-circuit-selectivity.md),
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) P10,
  [ADR 0076](0076-selectivity-for-earth-faults.md)

## Context

Two breakers mostly overlap in the instantaneous zone. Above that, ADR 0059 finds Is from
let-through data, and without such data Is stays at the instantaneous trip of the upper breaker:
800 A for a 32 A MCB below a 100 A MCCB. Makers test such pairs and print the limit (4 kA here).
IEC 60947-2 Annex A takes selectivity in this zone from tests of the maker, not from the curves.

## Decision

### D1. Tables as files of the library

`gelectrical/database/selectivity/`: `tables.json` lists the tables with document, voltage,
curve files, breaking capacity of the lower series and the settings they need. Each table is
one CSV file in the layout of the print, so that it can be compared with the page. A cell is Is in
kA, `T` (up to the breaking capacity of the lower device) or empty (no value given). The format is
described in `model/selectivitytables.py`.

### D2. How a device is known

A curve applied from the library keeps the name of its curve file (`library` in the value of
`pcurve_l`, additive). Only the files supplied with the application give it: a file of the user
library (ADR 0088) may have the same name for another device. The file, the rating and the
breaking capacity together name the device. The names of type and trip unit are not used, as they
can be edited. A project saved before this
has no such key: its results do not change until a library item is applied again, as with
the let-through data.

### D3. Order of the check

1. Curves that overlap at 0.1 s or more: *Not selective*, also with a table. Legrand asks for
   this check of the curves where the settings are not the largest ones (guide EXB15015, page 8).
2. A table with the pair: Is is its value, also where the curves or the let-through data give
   another one, higher or lower.
3. Else the steps of ADR 0059. Icw of the upper breaker stays a limit in all cases.

The strips of the coordination view and the line part of the earth fault check (ADR 0076) use
the same values. *Is from* names the document: *Maker selectivity table, Legrand F01591EN/02*.

### D4. When a table is not used

- A transformer lies between the devices.
- The system voltage is more than 5 % above that of the table (the rule of the let-through
  charts; 400 V used at 415 V is noted in the result).
- The breaking capacity of the lower device is not that of the series.
- A pickup setting of the upper device is below its largest value. The makers give the limits
  for the largest ones. The result then says why the table is not used. The thermal setting
  Ir of a thermal-magnetic device is left to step 1.

### D5. Tables supplied

| Upper device | Lower device | Source |
| --- | --- | --- |
| Legrand DPX³ 160, 16 to 160 A | Legrand DX³ 6000 A / 10 kA, B, C and D, 6 to 63 A | F01591EN/02 (20/09/2018) page 41 |
| Legrand DPX³ 250, 100 to 250 A, thermal-magnetic and Sg | the same | page 43 |

The sheet F01298EN/03 (20/03/2019) has the same values. Later editions no longer print the tables.
One cell differs from the sheet: 125 A over 40 A, B and C curve, is `T` there, and 6 kA (C curve)
in the guide EXB15015 of October 2026. The lower value is used, for both curves.

## Results that change

Only pairs of these devices with the library item applied from now on. No project of the
regression baseline has one, so no baseline value moves. The 374 pairs with a cell, at a fault of
10 kA and 415 V, with the largest pickup settings:

| Before | After | Pairs |
| --- | --- | --- |
| Partial (Is from the curves) | Total | 242 |
| Partial (Is from the curves) | Partial, higher Is | 93 |
| Not selective | Not selective | 39 |

Examples: DPX³ 160 100 A over DX³ C32, Is 0.80 to 4.00 kA; 125 A over C40, 1.00 to 6.00 kA;
160 A over C32, 1.28 to 10.0 kA. Without the table no pair gets an Is above its cell (a first
part of C54, for the curve method).

## For review

- The 39 pairs above have a limit in the table, but the curves of the library overlap at 0.1 s
  or more (for example 63 A over C40, 3 kA in the table). They stay *Not selective*, the safe side.
- The values are of 2018, and one cell was lowered since. Legrand gives present values in its
  *XLPro³ Selectivity and Backup* tool. The cells next to that one (125 A over 25 A and 32 A, B and
  C curve, `T`) should be compared with it first.

## Alternatives considered

- **Device known by type, trip unit and rating:** works for old projects, but these are free text
  in an element with *Custom* on.
- **Tables in the element, like the let-through block:** a table belongs to two devices.
- **The higher of table and calculation:** the test of the maker counts more than a calculation.
- **Classes for the methods (ADR 0065 P10):** still not needed. Each method is a function that
  returns a `Method`: its name, where it starts and whether it holds at a current.

## Structure of the check (2026-12-26)

After review by the owner the check of two devices was put in one place, without a change of
results. `selectivity.PairCheck` finds the start of the overlap and the method once, for both Is and
the strips. The earth fault check uses the same `line_status` and `Method`. The pairs of a network
moved to `model/networkselectivity.py`, and a table is a `SelectivityTable`.

## Consequences

- A new table needs a CSV file and an entry in `tables.json`. A test checks that its curve
  files, ratings and breaking capacity are those of library rows.
- Not supplied: Schneider (download refused, no document in hand) and L&T; DMX³ over DPX³ and DX³
  (catalogue page 233, all `T`, but for *protection unit properly adjusted* without values);
  fuse over MCB (the sheet does not name the fuses). Tables for back-up protection
  (cascading) look alike and must not be used.
