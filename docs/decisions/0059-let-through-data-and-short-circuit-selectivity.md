# 0059. Let-through data in the curve files and short-circuit selectivity

- Status: Proposed (owner design decisions of 2026-12-18; implemented on
  branch `claude/laughing-newton-zqud0r`, awaiting owner approval of the
  baseline changes)
- Date: 2026-12-18
- Related: backlog C03, [ADR 0044](0044-transformer-protection-and-core-return-x0.md)
  (HV side share of an LV earth fault),
  [ADR 0011](0011-safe-expressions.md),
  [regression baseline §6](../migration/regression-baseline.md#6-intentional-changes)

## Context

The rule *Breaker coordination with upstream* compared the whole trip curves
of a device and the device above it. Two curves that meet only in the
instantaneous zone, which is the normal case for two breakers, failed, so
the rule failed for almost every pair and said nothing about where
selectivity ends. The checks of cables against the fault current used the
trip curve down to its shortest time, which overstates the energy a
current-limiting device lets through by orders of magnitude.

Makers give the short-circuit behaviour of their devices as charts:
let-through I²t and cut-off peak against the prospective current, fuse
pre-arcing I²t, and the short-time withstand Icw. The design (owner
document *Self-contained let-through and short-circuit selectivity data*,
decisions of 2026-12-18) keeps this data with each device and uses no
maker pair tables.

## Decision

### 1. Where the data lives

A `let_through` block in the line protection curve file (`pcurve_l`) each
library row already refers to. No new field, library column, link or
refresh command. Applying a library item copies the whole file into the
element, so the block travels with it; an existing element gets it when its
library item is applied again.

```json
"let_through": {
  "version": 1,
  "source": "Catalogue, edition and page",
  "limiting": true,
  "icw": {"ka": 50, "t_s": 1},
  "ii_min": null,
  "charts": [
    {"in_a": [20, 25, 32], "un_kv": [0.38, 0.415],
     "i2t": [[1, 2500], [3, 6000]], "ipk": [[1, 1.4], [3, 2.6]],
     "i2t_prearc": null}
  ]
}
```

Units: prospective current kA rms; I²t A²s; peak kA; `icw.ka` and `ii_min`
kA rms. A `null` value is a placeholder: that quantity is treated as not
given. `ProtectionModel` keeps the block beside the curves; values without
it keep their stored form. The block is checked when a curve file is loaded
from the library (a malformed block is left out and logged) or by *Load data
from file* (the file is refused). Fuses: one chart per rating in the shared
params file, each with its pre-arcing I²t. Generic gG fuses (not from the
library) take the minimum pre-arcing I²t of the IEC 60269-1 table already in
GElectrical.

### 2. Chart choice

The chart lists the ratings it covers (`in_a`); the element's In picks it.
Voltage: a chart covering the system voltage; else the next higher one
(let-through rises with voltage); else a lower one within 5 %, marked in the
results ("400 V chart used at 415 V"). At 415 V: 380 to 415 V, then 440 V,
then 400 V. Values are interpolated on log-log axes; nothing is guessed
outside the chart points.

### 3. Selectivity (`model/selectivity.py`)

Each protection device is checked against the nearest protection device
above it that has a trip curve (a switch without curves, such as a contactor
without an overload relay, does not clear a fault, so the search goes on
above it), also through a transformer (current by the voltage ratio, I²t by
its square; for an L-G fault also by the HV side share of ADR 0044, checked
as a case of its own beside the three phase fault). One function,
`selectivity_limit(down, up, ik_max, ratio)`, returns Is with its method and
result, so that maker tables can later be looked up in front of it.

1. Ik max: the largest of the three phase and L-G maximum fault currents
   after the device, capped at its breaking capacity Isc.
2. Curves: if the clearing curve of the device reaches the tripping curve of
   the upstream device at 0.1 s or more, for fault currents up to Ik max,
   the pair is **not selective**.
3. Is from the curves is the current at which they first meet. Above it,
   the method of the upstream device:
   - fuse, **energy**: downstream operating I²t < upstream pre-arcing I²t;
   - breaker with an instantaneous trip (lower curve at 0.05 s or less),
     **peak**: downstream cut-off peak < √2 × upstream Ii min, with Ii min
     from the data or read from the lower curve (Im − 20 %);
   - breaker with `icw`, **short-time delay**: Is is at most Icw.
   Is is the largest current up to which the method holds, found by log
   steps of 5 % and then halving (the last current that holds is kept, on
   the safe side). It is searched up to the breaking capacity of the device.
4. Is ≥ Ik max is **total**; otherwise **partial**.

No 1.6 fuse ratio. A device without data, a non-limiting device and MCCBs or
ACBs without a maker chart use the curves alone, with no warning.

Results of each device with an upstream device: `sel_is_ka` (Is),
`sel_method` (Is from) and `sel_result` (Selectivity). The report has a
selectivity table, and the coordination view an Is marker on the
time-current chart. The let-through and cut-off peak charts are deferred.

### 4. Let-through tests in the existing rules

For a line whose one upstream device (at the same voltage) limits the
current, has I²t points and clears the largest fault at the start of the
line in under 0.1 s:

- *Line protection by upstream breaker*: the curve check up to the current
  where the device's clearing curve reaches 0.1 s, and below that the
  let-through I²t at the largest fault ≤ k²S² of the phase conductors
  (`phase_sc_current_rating`, which is Icw for bus trunking, so Icw² × 1 s).
- *CPE conductor sized for fault current*: let-through I²t at the largest
  L-G fault ≤ k²S² of the CPE, when the device's earth-fault curve clears it
  in under 0.1 s, in place of the clearing time.
- *Bus trunking peak withstand current > Peak fault current*: the cut-off
  peak (never above the prospective peak) when the device has cut-off
  points.

Line results where a test applies: `i2t_lt_3ph`, `i2t_lt_1ph`, `k2s2_ph`,
`k2s2_pe`, and `lt_note` for a lower voltage chart; bus trunking also
`ip_cut_ka`. The rules read these values as `p` (`selectivity.ProtectionView`),
as they read the earthing values as `g`.

### 5. Rules

| Before | After |
| --- | --- |
| *Breaker coordination with upstream* (failure) | *Selectivity with upstream device*: fails only when the curves overlap at 0.1 s or more |
| | *Partial selectivity with upstream device*: warning, Is below Ik max (Is and the method in the results) |

### 6. Generic MCB energy classes

`gelectrical/database/mcb_generic/mcb_{b,c}_class{1,2,3}.json`: the generic
B and C curves with a let-through block per EN 60898-1 energy class, one
chart per rating band (up to 16 A, above 16 A up to 32 A), I²t only. **The
values are placeholders** (`null`) until the owner enters them from the
standard; until then the files give the curves alone. They have no library
rows yet.

## Alternatives considered

- A separate `sc_data` field with a library link and a refresh command:
  rejected by the owner (one more field to keep in step; the curve file
  already travels with the element).
- New let-through rules: rejected; the tests are folded into the existing
  rules, so a failure names the rule and the results say which test failed.
- Maker selectivity tables now: deferred; `selectivity_limit` is the one
  place where a table lookup would go.

## Consequences

- One change applies without any new data: pairs whose curves overlap only
  in the instantaneous zone move from a failure to the partial selectivity
  warning, and pairs whose curves overlap only above the largest fault (or,
  across a transformer, only for the three phase case beyond Ik max) pass.
  This is the largest baseline change.
- Devices without a curve of their own (a contactor without an overload
  relay), without a protection device above them, or with no fault current
  after them, get no selectivity result. The old rule failed the first kind
  because its expression could not be evaluated and passed the second kind
  with nothing to compare. A device below such a contactor is now checked
  against the device above the contactor; the old rule failed it.
- The let-through tests of the line rules use the same nearest device as
  the curve test of the rule (no search past a switch without curves).
- Every protection device with an upstream device gets three new results;
  the report lists them and has the selectivity table.
- The library has no maker let-through data yet: the let-through tests
  change nothing until curve files carry a block.
- The short-time delay case without `icw` ("never total on the delay
  alone") is not implemented: GElectrical cannot yet tell a short-time
  delay from the curve alone. Recorded in the backlog.

## Verification

- `tests/engine/test_selectivity.py`: block validation, chart choice,
  log-log interpolation, block kept through element evaluation, generic gG
  pre-arcing I²t, k²S² of 2.5 mm² Cu PVC (82,656 A²s), one hand-worked pair
  per method (curves, not selective, peak: Is = 3.59 kA for the design's
  C16 / 250 A example, energy, energy across a transformer, short-time
  delay), the rules reading the results, the let-through tests of the line,
  CPE and bus trunking rules, the Is marker, and the generic MCB files.
- Baseline before and after values: [validation log](../migration/validation.md),
  2026-12-18 entry.
- Not done: comparison of computed Is with maker selectivity tables (no
  maker data in the library yet).
