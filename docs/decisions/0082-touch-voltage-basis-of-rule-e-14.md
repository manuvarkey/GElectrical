# 0082. Touch voltage basis of each earth network for rule E-14

- Status: **Proposed** (2026-12-25). Not built. It would change results of rule E-14, so it
  needs the owner's approval, with values before and after
- Date: 2026-12-25
- Related: backlog E08; [ADR 0080](0080-earthing-design-module.md) D6 (touch voltage of a layout),
  [ADR 0081](0081-soil-coupling-of-earth-networks.md) (soil coupling),
  [ADR 0062](0062-earth-fault-result-placement-and-categories.md) (UE at the HV nodes),
  [ADR 0064](0064-fault-durations-grid-clearing-time-and-disconnection-time.md) (fault duration), [ADR 0047](0047-earth-networks.md) (earth networks)

## Context

Rule E-14 compares the earth potential rise UE of each HV node with the permissible touch voltage
UTp for the time that a fault at this node lasts (IEC 61936-1 10.4, EN 50522 5.4.2). The network
analysis does not know the electrodes on the site, so it assumes that a person can touch
the whole of UE. The earthing design module now works out the touch voltage on the site. This leaves
three problems.

1. **E-14 can pass when it should not.** Two earth networks close to each other can have voltages of
   opposite sign. Then a person can touch more than UE. Owner's test project, fault at Q1, T1:
   UE of *RE T1* is 3091 V, but the touch voltage in the layout reaches 5808 V, at
   equipment that is connected to *RB G1* and stands inside the grid of *RE T1*.
2. **A good design cannot pass.** With a grid that keeps the touch voltage within the limit, E-14 still
   fails, because it reads UE only.
3. **Two verdicts for one question.** The layout compares its touch voltage with its own limit, and
   E-14 compares UE with UTp. They can disagree, and neither shows the other.

A layout is not a proof by itself. It may be drawn for the resistance alone, without
the metal that can be touched (owner, 2026-12-25). If no metal is connected to an earth network, the layout
shows the touch voltage at every place of the map. That is **not** UE. In the owner's
test project with all outlines removed:

| Earth currents | UE of RE T1 | Highest touch voltage on the map |
| --- | --- | --- |
| RE T1 only, 5 m around the layout | 4058 V | 3508 V |
| RE T1 only, 50 m around the layout | 4058 V | 3888 V |
| RE T1 and RB G1, opposite | 3095 V | 6082 V |

It can be lower than UE, because the ground at the edge of the map is not at zero volts, and then it depends on
the size of the map. So this value must never be used for the rule.

## Decision

### D1. Basis on the earth network

Each earth network gets one input, **Touch voltage basis**. It is kept with the network in
the project (`ProjectModel.earth_networks`), so there is one place for it. It is edited in the *Earth
networks* dialog, and shown and edited in the layout too, through the same service command.

| Basis | E-14 compares |
| --- | --- |
| **UE** (default) | UE, or the voltage in D2 if that is higher, with UTp |
| **Earthing layout** | The touch voltage of the layout with the limit of the layout (D3) |
| **Measures provided** | Nothing. The user states the measures (D4) |

Older files have no value and load as *UE*.

### D2. Basis UE: earth networks close to each other

For the earth networks of one layout, the voltage compared with UTp is the highest of

- UE of the network;
- the voltage difference between this network and each other network of the layout, for the
  same fault, with the angles of both.

No touch voltage of the network can be higher than this. In uniform soil the potential at any place is
a weighted average of the voltages of the networks and of remote earth (0 V), with weights from 0 to 1 that add up to 1. The
distance from the voltage of the network to such an average is largest at one of the voltages themselves.
This holds for voltages with any angle, because it holds for distances in the complex plane.

It can only make the rule stricter. In the owner's project the fault at Q1, T1 gives 6418 V
(3091 V + 3327 V) against 3091 V, and the calculated 5808 V is within it. It needs no
metal in the layout, because a layout is drawn to scale (ADR 0080 D1). Networks that share no layout are
independent, as in ADR 0081, and stay on UE.

### D3. Basis Earthing layout

E-14 uses the highest touch voltage within reach of the metal and in the areas to check of this
network, and the limit that the layout has for the same fault duration. **Every** HV earth fault that
raises the network is worked out, each with its own currents and duration. The worst one against
its limit is shown. The fault that is chosen in the layout does not matter.

It counts only if all of these hold. If one does not, the rule goes back to basis UE and the message says which:

- the calculation of the layout is up to date;
- at least one metal outline or area to check is connected to the network;
- the layout has a limit for this fault (IEEE 80 has none above 3 s).

The tooltip of the choice says what the user confirms with it: all metal that can be touched
is drawn in the layout. Isolated metal (ADR 0080 D6) near the network is checked as well.

The analysis reads only stored resistances today, but the touch voltage needs the solution of the
layout. To be settled when building: work it out in the rules check, or store with each
solution the highest touch voltage for 1 A into each network. The second is exact only for a
single network, because the place of the highest value moves with the currents.

### D4. Basis Measures provided

For measures that a layout cannot show. The user picks from a short list and can add a note:

- insulating floor covering or insulated standing place;
- wall or fence that does not conduct;
- no access while the installation is live;
- touch voltages verified by measurement;
- other, with a note that must be filled in.

A measure that *can* be drawn belongs in the layout, where its effect is calculated: a grading ring is
a strip, and crushed rock is the surface layer of the IEEE 80 limits.

E-14 then reports a **declaration by the user**, with the measure, UE and UTp. It must not look like
a calculated pass. Proposed: its own state in the list, worded "Measures stated by the user, not calculated".

**To check in the standard before building:** EN 50522 5.4.2 and Annex E name recognised measures and, from
memory, allow them only up to a multiple of UTp. This text was not at hand for this record. If
that is right, a UE above the multiple must fail with this basis too.

### D5. One verdict

The layout shows the E-14 result of each of its networks beside its own values, from the analysis
and not calculated again. The report has one table with network, basis, compared value, limit and
result; the earthing schedule and the layout section both refer to it.

### D6. No option for the resistances

The earth resistances and transfer resistances of a layout are always used (ADR 0080 D3, ADR 0081). They
depend only on the electrodes and their distances, which are drawn in every layout, not on
the metal. For a measured resistance the soil resistivity of the layout is adjusted until the result
agrees, which keeps the transfer resistances consistent.

### Not part of this decision

- **E-15 and E-22** stay as they are. They check the fault voltage and stress voltage that reach LV
  equipment, which a layout does not work out.
- Touch voltage between two metal parts within reach of one person.
- Step voltage: IS 3043 / IEC 61936-1 has no limit for it.

## Alternatives considered

- **Use the layout whenever there is one.** Rejected: a layout for the resistance alone would pass E-14 with metal
  missing.
- **One switch for the whole layout.** Rejected: one network of a layout can be modelled in full and
  another one only for its effect on the first.
- **A tick in the layout only.** Rejected: a network without a layout can have measures too, and
  the basis would be in two places.
- **Leave E-14 on UE.** Safe in most cases, but it keeps problem 1, which is not safe.

## Consequences

- Results of E-14 change for projects with two or more earth networks in one layout, also with the
  default basis (D2). Without a layout nothing changes.
- New stored fields of the earth networks: basis, measure and note. The
  [compatibility policy](../architecture/project-format.md#4-compatibility-policy-current) applies.
- MCP `edit_earth_networks` and `get_topology` get the new fields, and the skills *earthing* and
  *earthing-design* have to say that an assistant must not choose a basis without asking.

## Verification

To be done when building:

- `tests/baseline/` unchanged, as no project there has a layout; a new regression project with a layout and
  two networks (needs the owner's approval);
- owner's test project before and after: 3091 V to 6418 V for *RE T1* with the default basis;
- the calculated touch voltage never above the value of D2, for random layouts with currents of any angle;
- each reason to go back to UE in D3, and each basis after saving and opening;
- files without the new fields load with basis UE and give the same results.

## Open questions for the owner

1. D2 makes the default stricter. Is this wanted at once, or first as a warning?
2. D4: how should a declared measure count in the summary of the rules check: passed, warning, or a state of its own?
3. D3: is the limit of the layout right (it may be IEEE 80 or ENA), or must E-14 always use UTp?
