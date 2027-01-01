# 0059. Let-through data in the curve files and short-circuit selectivity

- Status: Accepted (2026-12-21; owner design decisions of 2026-12-18 and
  the addendum of 2026-12-21; baseline update approved by the owner
  2026-12-21 and applied). Addendum B of 2026-12-31 changes the time limits
  of §3 and §4 (accepted by the owner on 2026-12-31)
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
   - breaker with an instantaneous trip (lower curve at half a
     cycle or less, B3), **peak**: downstream cut-off peak < √2 × upstream Ii min, with Ii min
     from the data or read from the lower curve (Im − 20 %);
   - breaker with `icw`, **short-time delay**: Is is at most Icw.
   Is is the largest current up to which the method holds, found by log
   steps of 5 % and then halving (the last current that holds is kept, on
   the safe side). It is searched up to the breaking capacity of the device.
4. Is ≥ Ik max is **total**; otherwise **partial**.

The time of the Icw is not compared with the delay of the breaker (current,
checked 2026-12-31, backlog C177: no error). IS/IEC 60947-2 8.3.6.4 tests
the closed breaker at Icw for the longest available setting of its short-time
delay, and it must then break that current. An Icw stated for 0.5 s therefore
covers every setting of a breaker whose longest delay is 0.5 s, such as the
Legrand DPX3 1600.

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
line within half a cycle (B1; until 2026-12-31 in under 0.1 s):

- *Line protection by upstream breaker*: the curve check up to the current
  where the device's clearing curve reaches half a cycle, and below that the
  let-through I²t at the largest fault ≤ k²S² of the phase conductors
  (`phase_sc_current_rating`, which is Icw for bus trunking, so Icw² × 1 s).
- *CPE conductor sized for fault current*: let-through I²t at the largest
  L-G fault ≤ k²S² of the CPE, when the device's earth-fault curve clears it
  within half a cycle, in place of the clearing time.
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

## Addendum 2026-12-21: prospective limits, zone fault currents, fuse limits and MCB classes

Owner decisions of 2026-12-21 (current; implemented on the same branch,
baseline not updated until the owner approves it).

### A1. Prospective (non-limiting) reference

- A device cannot let through more than the fault itself. The prospective
  values are: peak n·Ik (until 2027-01-01 n·√2·Ik, which had √2 twice) with n from IEC 60947-2 Table 2 (ratio of
  making to breaking capacity by current), and I²t = Ik² × 0.01 s.
- They are drawn as a dotted reference line on the let-through energy and
  cut-off peak graphs (coordination view and curve field dialog), and the
  selectivity table of the report gives them at the largest fault after
  each device. *Since 2027-01-01* the peak in the table uses κ of the fault, like the
  checks below, and n only where κ is not known. The graph has no single fault, so its line uses n.
- In the checks every let-through value is clamped to min(chart,
  prospective). *Since 2026-12-31 the I²t of this limit has the DC part of the
  fault in it (B1).* The peak uses κ of the short-circuit result at the node
  (κ = ip / (√2 · I"k3) of the three phase maximum case) instead of n;
  where the node has no peak result, the largest peak there can be is used (κ = 2; until
  2027-01-01 n). Clamped: the downstream
  device's I²t and peak in the energy and peak methods, the I²t of the
  line let-through tests (phase and protective conductor), and the cut-off
  peak of the bus trunking test (which was already limited to the
  prospective peak).

### A2. Ik max and Ik min of each protection device

- Each protection device with fault results gets two results: **Ik max**,
  the largest fault at its terminals (three phase or L-G maximum), and
  **Ik min**, the lowest fault in its zone: from the device down to the far
  ends of its zone, which ends at the next downstream protection device
  with a trip curve, a transformer or a load.
- Ik min is the lowest fault that can occur for the earthing at each node:
  TN and TT min(L-L, L-G); IT, 3-wire feeders and MV with high-impedance
  earthing L-L. The L-L minimum comes from a new pandapower run (fault
  `2ph`, minimum case), kept as the node result *Isc (L-L, min)*.
  - 3-wire feeder: a node reached through a cable with neither a
    protective conductor nor a neutral (CPE *None*, neutral size 0).
  - MV with high-impedance earthing: a node above 1 kV whose source
    winding neutral is earthed through an impedance or isolated.
- Selectivity compares Is with the downstream device's own Ik max (capped
  at its breaking capacity, as before). The disconnection time rules of
  lines and loads read Ik min from the row of the upstream device (a fault
  onto a line's own return conductor, ADR 0046, still counts where it is
  lower).

### A3. Fuse under fuse

- A fuse below a fuse is selective when the downstream fuse's operating
  I²t is below the upstream fuse's pre-arcing I²t (both referred to one
  voltage). This is the energy method of §3, unchanged: selective while
  the downstream I²t(I) stays below the upstream `i2t_prearc`. As the
  downstream device a fuse's I²t(I) is its maximum operating I²t (A4); a
  breaker's is its chart value.

### A4. Fuse pre-arcing and operating I²t (generic chart values)

Owner addendum of 2026-12-21, replacing the first form of this item (a
separate standards file per fuse system and a `fuse_system` key): generic
fields only, no special fields or special-cased device types.

- A let-through chart carries two generic scalars per rating:
  `i2t_prearc`, the minimum pre-arcing I²t, and `i2t_operating`, the
  maximum operating I²t (A²s). Both are taken as constant over the
  current-limiting range: from the start of the cut-off chart (where there
  is none, from where Ik² × 0.01 s reaches the value) up to the breaking
  capacity. Without a breaking capacity the operating value is not used.
- Values: IS 13703 (Part 2/Sec 2):1993 = IEC 60269-2-1:1987, Section I
  Table H (fuses with blade contacts, system A: L&T Type HN,
  `fuse_lnt/params_HN.json`) and Section III (cylindrical fuses, system F:
  L&T Type HF, `fuse_lnt/params.json`), which refers to Section I. Tested
  at 1.1 × Un/√3; gG only (the standard has no aM data, so aM stays
  without values). Each file records the source. Table H replaces the IEC
  60269-1 Table 6 pre-arcing minimum in these two files; the Schneider gG
  rows keep Table 6.

  | In (A) | min pre-arc (A²s) | max operating (A²s) | In (A) | min pre-arc (A²s) | max operating (A²s) |
  | --- | --- | --- | --- | --- | --- |
  | 2 | 0.67 | 16.4 | 80 | 13,700 | 36,000 |
  | 4 | 4.90 | 67.6 | 100 | 21,200 | 64,000 |
  | 6 | 16.4 | 193.6 | 125 | 36,000 | 104,000 |
  | 8 | 40 | 390 | 160 | 64,000 | 185,000 |
  | 10 | 67.6 | 640 | 200 | 104,000 | 302,000 |
  | 12 | 130 | 820 | 250 | 185,000 | 557,000 |
  | 16 | 291 | 1,210 | 315 | 302,000 | 900,000 |
  | 20 | 640 | 2,500 | 400 | 557,000 | 1,600,000 |
  | 25 | 1,210 | 4,000 | 500 | 900,000 | 2,700,000 |
  | 32 | 2,500 | 5,750 | 630 | 1,600,000 | 5,470,000 |
  | 40 | 4,000 | 9,000 | 800 | 2,700,000 | 10,000,000 |
  | 50 | 5,750 | 13,700 | 1000 | 5,470,000 | 17,400,000 |
  | 63 | 9,000 | 21,200 | 1250 | 10,000,000 | 33,100,000 |

- Known limitation: IS 13703-2-2 Table E gives a lower minimum pre-arcing
  I²t (16 to 200 A, 15 % to 80 % below Table H) for a circuit-breaker
  downstream of a gG fuse. It is not used, to keep the fields generic, so
  breaker-under-fuse results for 16 to 200 A gG fuses can be optimistic.

### A5. Pre-arcing I²t derived from the cut-off chart

- Where a fuse has a cut-off peak chart but no `i2t_prearc`, the
  pre-arcing I²t is derived at run time with the sine
  rise of IEC 60269-1 Annex C: Ic = Ips·√2·sin(ω·ts) gives the pre-arcing
  time ts at each chart point, and I²t = 2·Ips²·∫0..ts sin²(ωt) dt =
  2·Ips²·(ts/2 − sin(2ω·ts)/(4ω)).
- Only chart points with ts from 1 ms to 5 ms are used (the range where the
  sine rise holds); the pre-arcing I²t is the lowest of them, the safe side
  for the upstream fuse. Points below 1 ms keep the value at 1 ms, so they
  do not lower it. With no point in the range there is no value and the
  curves are used.
- Derived data is never written to files. Results that use it say so
  (*Is from*: "Energy, pre-arcing I²t derived from the cut-off chart"), and
  the coordination view marks its level line as derived.

### A6. No estimated operating I²t

- A fuse with neither an I²t chart nor `i2t_operating` has no operating
  I²t, and the selectivity falls back to the curves. Nothing
  estimates it from the pre-arcing I²t or the curves. (The generic aM fuse
  keeps the IEC 60269-2 Table C maximum operating I²t: a standard limit,
  not an estimate.)

### A7. MCB energy class 3 (EN 60898-1, from the BEAMA guide)

- Maximum let-through I²t in A²s of class 3 (BEAMA guide to low voltage
  circuit-breakers 3.4.9 and 3.4.10, from EN 60898-1), rows by rated
  short-circuit capacity Icn, columns by rated current:

  | Type | Icn (A) | ≤ 16 A | 20-32 A | 40 A | 50-63 A |
  | --- | --- | --- | --- | --- | --- |
  | B | 3000 | 15000 | 18000 | 21600 | 28000 |
  | B | 4500 | 25000 | 32000 | 38400 | 48000 |
  | B | 6000 | 35000 | 45000 | 54000 | 65000 |
  | B | 10000 | 70000 | 90000 | 108000 | 135000 |
  | C | 3000 | 17000 | 20000 | 24000 | 30000 |
  | C | 4500 | 28000 | 37000 | 45000 | 55000 |
  | C | 6000 | 40000 | 52000 | 63000 | 75000 |
  | C | 10000 | 80000 | 100000 | 120000 | 145000 |

- Each row limits a breaker of that Icn up to its Icn: the MCB uses the
  flat value of its own Icn row (its *Isc* field) at every prospective
  current up to Icn. No interpolation across rows, and no value for an Icn
  that is not a row.
- Format: the chart points of §1 are values against prospective current,
  so they cannot express "the row of the breaker's own Icn, flat up to
  Icn" (the class files of §6 put the Icn rows on the current axis, which
  log-log interpolation then joins). A new chart key `i2t_max_by_icn`
  (`[[Icn kA, A²s], ...]`) holds the rows; the row equal to the element's
  Icn gives a flat I²t up to Icn.
- Class 1: no let-through data (the class files have no charts). Class 2:
  placeholder (`null`) rows. Class 3: the table above, in
  `mcb_generic/mcb_{b,c}_class3.json`, and in the curve files of the L&T
  and Legrand DX3 B and C MCBs, which the catalogues state as class 3.

### A8. Open points for the owner

- IEC 60947-2 Table 2 n factor below 4.5 kA: the table starts at 4.5 kA;
  below it the values of IEC 60947-1 Table 16 are used (1.41 up to 1.5 kA,
  1.42 up to 3 kA, 1.47 up to 4.5 kA). Values taken from a secondary
  source (Schneider FAQ FA22993); the standard text was not in hand.
- "MV with high-impedance earthing": the model has *Impedance* neutral
  earthing without a value class, so every impedance-earthed MV neutral
  counts as high impedance. A low-resistance earthed MV system (L-G
  current of hundreds of amperes) then also uses L-L.
- I²t clamp to Ik² × 0.01 s in the conductor tests: a device that does not
  limit and clears in more than 10 ms lets through more than Ik² × 0.01 s,
  so for the conductor tests the clamp can be on the unsafe side where a
  chart point lies above it.
- The zone of a device ends at a transformer, so an HV device's Ik min
  leaves out faults on the LV side.
- MCB energy class: Icn not equal to a row (for example 15 kA) gives no
  value, and the curves are used.
- The Schneider NH gG rows (`fuse_schneider/params_gG.json`) are system A
  too, but only the L&T files were named: they keep the Table 6 pre-arcing
  I²t and have no operating I²t.
- Table H was tested at 1.1 × Un/√3; the charts carry no voltage
  (`un_kv` null), so the values are used at any system voltage.
- A 3-wire feeder marks only the far node of the cable; nodes further
  down (fed through 4-wire cables below it) keep the L-L and L-G minimum.

### A9. Implementation notes (2026-12-21, current)

- `model/shortcircuitdata.py`: `n_factor`, `prospective_peak_ka`,
  `prospective_i2t`; `ShortCircuitData` takes the breaking capacity
  (*Isc*), whether the device is a fuse (only a fuse gets a derived
  pre-arcing I²t) and the frequency, and gives `i2t_limited`,
  `ipk_limited`, `i2t_source` (`chart`, `class`, `operating`) and
  `prearc_source` (`chart`, `derived`). A flat class or operating I²t is
  limited to Ik² × 0.01 s like every other value; it is drawn from where
  the two meet.
- The peak method: above the instantaneous pickup Ii the prospective peak
  (κ ≥ 1) is above √2 × Ii, so the limit to the prospective peak never
  moves Is there; only a cut-off chart does. The limit matters for the
  energy method and the conductor tests.
- `model/faultzones.py` (split from `selectivity.py` by
  [ADR 0065](0065-network-lookup-and-calculation-structure.md) stage 3):
  results `ik_max_ka` (*Ik max*) and `ik_min_ka`
  (*Ik min*) on every protection device with fault results. The zones are
  the parts of the network cut at transformers and at the protection
  devices that have a trip curve (a switch without curves does not end a
  zone). Ik max is the largest of the three phase and L-G maximum at any
  terminal of the device; selectivity uses those (each part referred on
  its own across a transformer, as before).
- The disconnection rules of lines and loads read `p.ik_min_ka`: the Ik
  min of the upstream device; where that device is across a transformer
  (its zone does not reach the element), the lowest fault at the element's
  own nodes by the same earthing rule.
- New node result `ikss_ka_2ph_min` (*Isc (L-L, min)*) from pandapower
  (`fault='2ph'`, `case='min'`); on the sample project it is √3/2 of the
  three phase minimum at every node.
- Report: the selectivity table has *Ik max*, *Ik min*, *Prospective peak*
  and *Prospective I²t* columns (the last two at Ik max, with n).
- MCB class files are written by `tools/standards/let_through_mcb_class.py`;
  the Legrand DX3 80-125 A file (`params_c_2.json`) is outside the table
  (up to 63 A) and has no class data.

## Addendum 2026-12-31: half a cycle, and the DC part of the fault current

*Current (backlog C182), accepted by the owner on 2026-12-31.* A breaker with a short delay, such as
the electronic Legrand DPX3 with delay 0 (up to 0.084 s), passed the cable
check with its let-through chart, although the chart holds only for a trip
without delay.

### B1. Which data describes a device

A device limits the current only if it clears the fault within half a cycle.
The longest time of its trip curve at the fault current decides:

| Longest clearing time t | Heating of the conductors |
| --- | --- |
| up to 0.01 s | the maker's let-through I²t, not above what the fault carries in half a cycle |
| above 0.01 s, below 0.1 s | I² × (t + t_dc), see B2 |
| 0.1 s and above | I² × t (as before) |

0.1 s is the limit of IEC 60364-4-43 434.5.2. Half a cycle is one constant,
`HALF_CYCLE` in `shortcircuitdata.py`: 0.01 s, where the curves of the makers
end. `protectionduty.limits_current` is the one place that says if a device
limits a current. The cable checks, the peak check of bus trunking, the
selectivity check and the coordination view ask it. Where it is false, bus
trunking is checked with the peak of the fault itself, and the selectivity
limit is that of the trip curves.

Beyond the end of the damage curve of a cable (0.01 s) L-04 needs let-through
data ([ADR 0077](0077-line-rule-beyond-the-damage-curve.md)). This now
holds only for a device that limits the current. A slower one fails there, as
I² × t is above k²S² for certain.

The maker's I²t has the DC part of the fault in it. So the most that the fault
can carry in half a cycle is I² × (0.01 s + t_dc), with κ as in B2
(`shortcircuitdata.prospective_i2t`). The limit was I² × 0.01 s before, which
cut the DC part off again: the chart of the Schneider NSX gives 11.6 ms at
5 kA. If κ is not known, the largest DC part is taken (I² × 0.03 s), not the
factor n of IEC 60947-2: n is a value for tests, and κ can be larger. The
line in the let-through graph is this largest value, as it is drawn without
a fault. The report still gives Ik max² × 0.01 s and says that the DC part
is left out.

A limit of 0.06 s was proposed first and dropped by the owner: it was fitted
to the library data.

### B2. The DC part of the fault current

IEC 60909-0 takes the DC part into the heating with the factor m. Written as
a time that is added to the clearing time:

    t_dc = (exp(4 f t ln(κ − 1)) − 1) / (2 f ln(κ − 1))

- It counts only for the heating of the phase, neutral and protective
  conductors of lines (rules L-04, L-05, L-06, L-09), not for trip curves,
  settings, disconnection times or selectivity. Bus trunking is a line too.
- κ is that of the largest three phase fault (ip / (√2 Ik3)), the larger of
  the two ends of the line. IEC 60909-0 permits it for the other types of
  fault. Smaller faults lie behind more resistance, where κ is smaller, so
  this is the safe side.
- κ of 1: no DC part. κ of 2, the largest there can be: 2 t.
- κ not known (behind a single-phase transformer there is no three phase
  fault): the largest DC part is tried. If the line withstands this too, it
  passes, else the rule is *Not checked*.
- Up to half a cycle nothing is added. A breaker without a chart is then
  checked with I² × 0.01 s, as before. This leaves out the DC part (backlog
  C189, waits for the owner).
- On a sloping part of a trip curve the DC part is looked at where it starts
  and ends to count (0.1 s and half a cycle). Between the two the heat can be
  up to 8.5 % higher, for a κ of 1.89 and one slope. No library curve has
  such a part, and up to a κ of 1.5 there is no error.

**Fuses.** Nothing is added to the time of a fuse. The short times of a fuse
curve are virtual times, I²t / I² (IEC 60050-441-18-37), so they have the DC
part in them. Also, a fuse melts by the same heat as the conductor. The
catalogues of the library fuses do not state how their times are defined
(ABB CEF: *pre-arcing times*; the editions of the L&T and Schneider ones are
not recorded). ABB (MV fuses technical guide) uses such a time, I²t / I², from 1 to
100 ms, and Siemens states it for its own curves. It is a property of a fuse
curve (`protectionduty.has_virtual_times`), for all makes.

### B3. Selectivity

A breaker has an instantaneous trip if its lower curve comes down to half a
cycle. Before, the limit was 0.05 s, which has no basis in a standard. The
margin of 2 % below the instantaneous trip current is gone: the search finds
the points of the curves themselves (backlog C96). Only the 10⁻⁶ by which it
looks beside a point is left.

Known limit (backlog C187): just below its instantaneous trip current, the DC
peak of a fault can trip the upper breaker, although the curves show
selectivity.

### B4. Trip curve of the Schneider NSX Micrologic

The library curve stayed at 0.055 s up to the breaking capacity, so the chart
would never be used. The user guide DOCA0188EN-03 (pages 173 and 175, all
ratings) shows the reflex tripping from 30 × In on: *t < 10 ms*. The upper
curve now drops to 0.01 s there. The 0.055 s below it are kept; the guide
gives 50 ms as the longest breaking time (page 67). Existing projects keep
their copy of the curve until the device is chosen from the library again.

The same guide has a chart of the reflex tripping (page 177) with longer
times: 10 ms is reached at about 10 kA (NSX100 and 160), 12 kA (NSX250),
33 kA (NSX400) and 43 kA (NSX630). The trip curve is followed, as the
energy chart of the maker holds for these currents too (backlog C188).

All other library breakers with a chart come down to 0.01 s.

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
  - Fixed instantaneous trip Ii of the same breakers (current, corrected
    2026-12-31): 5 kA for every rating of the DPX3 630 (F01959EN/04
    page 19; section 7 of that sheet lists the values of the DPX3 1600
    instead), 15 kA for the DPX3 1600 up to 1250 A and 20 kA at 1600 A
    (F01964EN/02 pages 4 to 6 and 19), tolerance 20 %. Until then the
    library chose Ii by the rated current alone: 4 kA for the 250 A
    breaker of the DPX3 630, 5 kA for the 500 and 630 A and 20 kA for the
    800 to 1250 A breakers of the DPX3 1600. The DPX3 250 keeps 4 kA: its
    sheet F01362EN/07 contradicts itself (backlog C180). The Ii settings
    of the DMX3 agree with F02194EN/04. Existing projects keep their copy
    of the curve until the device is chosen from the library again (§1).
  - Short-time delay setting 0 of the same breakers (current, corrected
    2026-12-31): the three sheets draw it at 0.07 s between Isd and Ii
    (F01362EN/07 pages 12 and 13, F01959EN/04 pages 18 and 19,
    F01964EN/02 page 19), and with I²t on as a sloping line of 0.07 s at
    12 × Ir. They draw one line and give no tolerance on time. The drawn
    time is used as the longest time, with the 20 % of the other settings:
    the upper curve is at 0.084 s (until then 0.01 s). This is the safe side
    for cables. The lower curve stays without a delay (0.001 s), which is
    the safe side for selectivity: no sheet states a shortest time, and an
    older Legrand brochure gives 0.01 s for this setting. So Is does not
    change. The earth fault delay tg starts at 0.1 s, so it has no
    setting 0.
- Message on opening (current, 2026-12-31): a project keeps its copy of a
  curve, so opening it names the library devices whose stored curve differs
  from the library (`model/librarycheck.py`), and asks to choose them from
  the library again. No value changes. A device is compared with the rows of
  the same type, subtype, trip unit and rated current. The settings, the
  breaking capacity and the let-through data are not compared. A device
  that the user renamed or gave another rating is not compared.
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
