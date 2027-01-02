# 0108. The earthing system of a place is that of the source that supplies it

- Status: Proposed. Built on the branch `claude/study-corrections`; the moved values need the approval of the owner
- Date: 2027-01-02
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md) section 2,
  [ADR 0048](0048-open-switching-devices-keep-the-pe.md),
  [ADR 0053](0053-neutral-of-changeovers-and-four-pole-devices.md),
  [ADR 0098](0098-supply-configurations.md),
  [validation log](../migration/validation.md)

## Context

`EarthingModel.resolve` took its zones from the graph with every link, also open switches and sources out of
service, and gave the whole zone the system of its first source. What supplies a place was already worked out from
the links in service (`NetworkTopology.supply_parts`, ADR 0098). So the two answers could differ.

Example: T1 (TN-S) feeds board B1, T2 (TT) feeds board B2, and the breaker QC between the boards is open. A load X2 on
B2 (socket outlets, 16 A) got TN-S and 0.4 s in place of TT and 0.2 s, and rule E-10 (TT: RCD) was missing.

## Decision

### 1. Zones follow the links in service

A zone is what lines and closed switches join in service, up to the next transformer. Its system is that of its first
source in service. `NetworkTopology.supply_graph` gives the links for it, in the one place that answers what supplies what.

- Two parts with an open device between them are two zones, each with its own system. This holds for a coupler, a
  changeover switch and a line out of service alike. There is no rule for couplers.
- Sources with different systems that are joined in service are still a conflict (E-02). Only sources in service count
  for it. With an open coupler alone the rule passes.

### 2. A place without a supply belongs to a supply beside it

A place that no source is connected to (a board behind an open switch, a cable out of service) becomes a part of the
zone beside it, as it would be fed from there. If there are several, the one whose source comes first counts, as before.
So every place that showed a system still shows one. In a network with one source nothing changes.

A part with only sources out of service keeps the system of its own first source, for example the board of a standby
generator.

### 3. Busbar overrides use the same links

An override holds for the nodes that lose their supply when its busbar is taken away. The search now follows the links
in service too, and the links to places without a supply. In a ring with an open point the override holds up to this
point; before, the open point counted as a way around the busbar.

### 4. The protective conductor is not changed

It stays connected through open devices (ADR 0048). The zone solver and the earth networks do not use these zones. The
HV earth fault checks (Uf, U1, U2) ask what the protective conductor can join, so they now ask the topology for it
directly (`joined_nodes`) and cover the same boards as before.

## What uses the zones

| Use | Effect |
| --- | --- |
| Time limits, E-01, E-10, E-13, E-20, E-21, E-23, E-26 | The system of the supply |
| E-02, E-12, E-03 | Per supplied part. For E-02 and E-03 only sources in service count |
| E-27 (neutral of an open coupler) | Compares the systems on both sides of the device. TN-S with TN-C no longer depends on which comes first: it is not listed, as TN-C is left out there (ADR 0053) |
| IT first and second fault | Capacitance and insulation monitor of the part in service only |
| Clearing time of the grid, smallest L-G fault above 1 kV | The sources of the supplied part only |
| Share of an LV earth fault on the HV side | Now also given for a transformer behind an open coupler, as it feeds its part alone |
| Overlay of the earthing systems, table of the report | One region and one row for each supplied part. Both work without an analysis, as before |
| Designation RA or RE of a busbar electrode | The voltage of the sources of its part. It was missing where these have different rated voltages |

## Results

All 26 sample and test projects, with and without diversity, as time series, balanced and unbalanced, compared at full
precision. No rule verdict, no current, voltage or time and no earthing system moves. What changes:

| Project | Before | After |
| --- | --- | --- |
| `cov_earth_topology`, 5 elements of T5 and 7 of T6 | TN-S (from T3) | TN-S (from T5), TN-S (from T6), and TN-S at T5 and T6 |
| `cov_earth_topology`, T5 and T6: L-G fault current share on HV side | not shown | 0.5773502691896257 each (1/√3, Dyn) |
| `cov_earth_topology`, report: sources of the earthing systems | T3, G5, T5, T6 in one row | T3, G5; T5; T6 |
| `cov_earth_topology`, report: electrode of busbar B7 | E | RA |
| `cov_generator_supply`, 13 elements of G42 | TN-S (from G41) | TN-S (from G42), and TN-S at G42 |
| `cov_generator_supply`, report: sources of the earthing systems | G41, G42 in one row | G41; G42 |

The example of the context:

| Value | Before | After |
| --- | --- | --- |
| Earthing system of B2, Q2, W2 and X2 | TN-S (from T1) | TT (from T2) |
| Disconnection time limit of W2 and X2 | 0.4 s | 0.2 s |
| E-10 (TT: RCD) at X2 | not listed | warning |
| E-02 at T1 and T2 | failed | passed |
| E-03 (one source at a time) at T1 | not listed | passed |
| E-13, E-20 | | no change |

## Consequences

- Projects with sources of different systems and an open device between them get other time limits, and the rules of the
  system that is really there. Limits can become shorter and verdicts can change from passed to failed.
- If the switch position changes, the earthing system can change with it, as the supply does.
- `cov_earth_topology` and `cov_generator_supply` need an update of the baseline: `results.json` of the six runs of each
  and `report.txt`.

## Limits

- A source out of service that is connected to a supplied part no longer sets the system. Its insulation monitor, its
  leakage capacitance and its neutral earthing still count there (backlog C197).
- A transformer has no input *In service*. One with an open switch only on its HV side counts as a source of the LV part,
  as its neutral is connected there.

## Alternatives considered

- **Only the system of each node from the parts in service, the zones as before.** The rules, the IT calculation and the
  overlay would still join what is not connected, and E-02 would need a case of its own.
- **No system for places without a supply.** The overlay, the results and the time limits would lose values that are
  useful when a switch is closed next.
- **The system of the first source of all links for places without a supply.** The value is the same as now where this
  source is beside the place. Otherwise it would name a source that is further away than another one.

## Verification

`tests/engine/test_earthing_system_of_the_supply.py`. Five of its eight tests fail on the code before; the other three
hold what must not change.
