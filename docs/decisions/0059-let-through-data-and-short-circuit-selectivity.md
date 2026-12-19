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
time-current chart.

Let-through views (`coordination.let_through_items`, `let_through_view`):
the coordination view has two more graphs, *Let-through I²t* and *Cut-off
peak*, against prospective current. They show each device's chart from its
block (I²t and cut-off peak), the fuse pre-arcing I²t, √2 × Ii min of a
breaker as the peak level above which it trips without delay, k²S² of the
phase and PE conductors of a line (Icw² × 1 s for bus trunking) and the
bus trunking Ipk, with the Is markers. Values are referred to the graph
voltage like the time-current curves; labels give the values at the
element. The curve field dialog shows the block's data (source, current
limiting, Icw, Ii min, the chart used at the element voltage) and the same
two graphs for every chart that covers the rating.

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
- Library data (current; no stored project changes, since a project keeps
  the curve data stored when the device was picked):
  - Schneider ComPacT NSX TM-D 16-250 A, NSXm TM-D 16-160 A and Micrologic
    40-630 A: I²t and cut-off peak at 400/440 V, read from the catalogue's
    vector charts (pages H-21, H-22; about 3 % on peak, 5 % on I²t), by
    `tools/standards/let_through_schneider.py`. The library rows do not
    name the frame, so ratings that fit both the NSX100/160 and the NSX250
    use the NSX250 curve (more let-through: the safe side); the source text
    says so.
  - L&T and Schneider gG fuses 16-1250 A: the IEC 60269-1 Table 6 minimum
    pre-arcing I²t, by `tools/standards/let_through_gg_fuses.py` (the
    catalogues give no I²t). Schneider gG rows now use
    `fuse_schneider/params_gG.json`, since `params.json` is shared with the
    aM rows, which Table 6 does not cover.
  - L&T fuses Type HF 2-63 A and Type HN 63-800 A: cut-off peak lines from
    the HRC fuse catalogue (pages 10 and 11, vector charts, about 3 %), by
    the same tool. Both ranges have a 63 A fuse with different lines and a
    chart is chosen by rating only, so the HN rows now use
    `fuse_lnt/params_HN.json`. The HN chart's "600 A" label is the 400 A
    line (it lies between 500 A and 315 A; there is no 600 A fuse).
  - L&T C-Power and Legrand DMX3 ACBs: Icw for 1 s at 415 V, by
    `tools/standards/let_through_acb.py`. The rows do not name the
    version but their Icu does: on the C-Power technical data sheet
    (page 6) Icw (1 s) equals Icu for every version, so the C-Power rows
    get 50, 60, 75 or 95 kA; the DMX3 2500/4000 rows (50 kA versions)
    get 50 kA and the DMX3 6300 rows 100 kA. One curve file serves a
    range, so the rows point at one copy per Icw value (`*_icw60.json`
    and so on; the original files keep the 50 kA rows). Until 2026-12-19
    every row had the lowest value, 50 kA.
  - No usable data: L&T DSINE MCCBs (no let-through charts; category A,
    no Icw); L&T and Legrand DX3 MCBs (stated as energy class 3 only, no
    I²t chart); Legrand DPX3 thermal-magnetic (no chart in the catalogues
    in hand); the DMX3 let-through chart (too small to read); the EN 60898-1
    energy class limits (not in the IS/IEC 60898-1:2002 copy; the L&T MCB
    catalogue quotes only the C curve 16-32 A, 10 kA values: class 2
    370 kA²s, class 3 110 kA²s).
  - Legrand DPX3 250, 630 and 1600 electronic (the *MP-Sg* rows): I²t
    and cut-off peak at 415 V from the technical sheets (F01362, F01959,
    F01964), read from the raster charts at 300 dpi against the drawn grid
    lines (about 3 % on peak, 5 % on I²t), by
    `tools/standards/let_through_legrand.py`. One curve per rating group
    as the sheets draw them (DPX3 250: 40-100 A and 160-250 A; DPX3 630:
    one; DPX3 1600: 500-800 A, 1000-1250 A, 1600 A). The charts are also
    used at 380-400 V (a breaker lets through no more at a lower voltage).
    DPX3 1600 Icw for 0.5 s: 10 kA up to 800 A, 15 kA up to 1250 A, 20 kA
    up to 1600 A; the DPX3 250 and 630 sheets give none. The shared
    `legrand_sg_l.json` served all three frames, so the rows now use one
    copy per frame and, for the DPX3 1600, per Icw group.
- Generic fuses (current, `Fuse.generic_let_through`, computed from the
  fields): gG as before; aM: the IEC 60269-2 Table C maximum operating
  I²t (K × In², K = 18 up to 400 V, 24 up to 500 V, 35 up to 690 V) from
  √(K × In² / 0.01 s) up to the breaking capacity. No generic circuit
  breaker data: the only standard values that would apply are the
  EN 60898-1 energy classes (see above).
- Generic aM time-current curve (current, corrected 2026-12-19 with the
  owner's approval, backlog C55): the 0.01 s point of the upper curve is
  √(K × In² / 0.01 s) with K from IEC 60269-2 Table C for the fuse's
  rated voltage (the same `am_operating_i2t` as the let-through data;
  above 690 V, where the table has no row, K = 35 as before). Before,
  Un in kV was compared with 400 V, so K was always 18. Before/after,
  100 A fuse: 400 V 4.24 kA / 4.24 kA (unchanged); 415 V 4.24 kA /
  4.90 kA; 690 V 4.24 kA / 5.92 kA. No sample or test project has a
  generic aM fuse, so no baseline value moves.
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
- Library picks: Schneider NSX TM-D 100 A at 25 kA (6.95 × 10⁵ A²s,
  15.9 kA peak), gG fuse pre-arcing I²t, L&T HF and HN cut-off lines
  (the two 63 A fuses apart), ACB Icw, no pre-arcing data for aM fuses
  and gG below 16 A, and the data tools up to date (`--check`). Generic
  aM fuse: 240,000 A²s for 100 A at 415 V from 4.90 kA; K by voltage.
- Let-through views: `test_selectivity.py` (graph items, values referred
  to the graph voltage, fuse pre-arcing level), `tests/services/test_properties.py`
  (curve field data), `modern/src/charts.spec.ts` and the e2e test
  *let-through data* in `modern/e2e/properties.spec.ts`.
- Not done: comparison of computed Is with maker selectivity tables (none
  in hand).
