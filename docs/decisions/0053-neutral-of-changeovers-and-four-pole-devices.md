# 0053. Neutral of changeovers and four-pole devices

- Status: Accepted (2026-12-17, owner: option A, four-pole changeovers by default)
- Date: 2026-12-17
- Related: backlog C25,
  [ADR 0038](0038-earth-fault-return-path-and-epr.md),
  [ADR 0048](0048-open-switching-devices-keep-the-pe.md) (section 5)

## Context

The return path model solves each zone on two layers: the phase layer and
the return layer (PE, PEN, armour, screens). A separate neutral conductor
(TN-S, and TN-C-S below the PEN split) is not modelled. In TN-C there is
nothing to add: the PEN is the return layer, and open devices keep it
joined (ADR 0048). That is exact while the neutral is joined to the protective
conductor at one point only (one N-PE bond per system): it then carries no
earth-fault current.

A three-pole changeover, or a three-pole bus coupler, does not switch the
neutral. It joins the neutrals of both sources whichever way it is set.
When each source has its own N-PE bond (two TN sources, each bonded at
its star point) and the device is in a part with a separate neutral, the system has two bonds. An earth fault then returns to
the active source along two paths in parallel:

- the PE from the fault to the active source's bond (modelled today);
- the PE to the standby source, its bond, the standby source's neutral
  conductor, the changeover's neutral link and the active source's
  neutral conductor (not modelled).

A four-pole device switches the neutral: open, it separates the neutrals
and only one bond remains in use.

Estimate (resistance and reactance per metre; a 1000 kVA transformer and a
generator on a three-pole changeover, 240 sq.mm feeders, 16 sq.mm final
circuit of 40 m):

| Feeders (transformer, generator) | Earth-fault current at the main board | At the end of the final circuit | Share of the fault current in the neutral |
| --- | --- | --- | --- |
| 50 m, 30 m | +10 % | +2 % | 34 % |
| 50 m, 100 m | +5 % | +1 % | 17 % |
| 20 m, 20 m | +4 % | +0.5 % | 27 % |

So the model gives a lower maximum earth-fault current than the
installation has near the main board. A large share of the fault current
also runs in the neutral conductors and through the standby source's
bond. Neutral current also flows in the PE in normal service, which is why
installations either switch the neutral (four-pole) or bond at one point
only. Today nothing in the rules check points this out.

The data exists: changeovers, breakers and switches have a *Poles* field
(TP, TPN), and cables give the neutral size (`neutral_xsec`).

## Options

**A. Warning rule only.** A new warning lists each three-pole changeover
or open three-pole device that joins the neutrals of two sources with
their own N-PE bonds: "Neutral joins two N-PE bonds: neutral current flows
in the protective conductor and the earth-fault current is higher than
calculated. Use a four-pole device or bond at one point only". No result
changes; small.

**B. Neutral layer in the return path model.** A third layer, the
neutral:

- lines join it through their neutral conductor (size from
  `neutral_xsec`; a PEN line joins it to the return layer along the
  line);
- closed devices join it; open devices and the unselected way of a
  changeover join it unless they are four-pole (TPN);
- each source's star point joins it, and an N-PE bond joins it to the
  return layer at the source (as the phase-return join today).

With one bond per system the neutral layer is a dead end and every result
is unchanged. Where a three-pole device joins two bonds, the fault loop,
earth current split, EPR and Uf include the neutral path. Medium to large;
changes results in projects with such devices; baseline update with owner
approval.

**C. A, then B.** The warning first (small, no result change), the
neutral layer after it.

## Recommendation

C: the warning tells the user now that the installation has two bonds,
which is usually the real problem to fix. The neutral layer then makes
the calculated currents right for installations that keep both bonds.

## Decision

Option A (owner, 2026-12-17). Joining two N-PE bonds through an unswitched
neutral is not good practice (IEC 60364-4-44 444.4.7 asks multiple-source
TN systems to bond at one point only), so the warning points at the
installation fault instead of modelling it. Option B stays in the backlog
(C25) at low priority.

1. **Rule E-27 (warning).** It checks each changeover switch, and each
   switch, breaker, fuse or contactor left open, whose open way lies
   between two parts each fed by an in-service source that declares a TN
   system and has an earthed neutral (not *Isolated*). Parts are the nodes
   joined by closed links; transformers end them. The device must be in
   TN-S or TN-C-S at both sides. It passes when its *Poles* switch the
   neutral (SPN, DP, TPN, FP) and warns otherwise. TN-C is left out: the
   PEN must not be switched (E-05). A TT or isolated source has no bond
   of its own, so the rule does not apply. Closed parallel TN-S sources
   stay with E-03.
2. **Four-pole changeovers by default.** A new changeover switch has
   *Poles* TPN, with the pole list of the breakers to choose from. Stored
   files keep their value, so old projects still load as drawn (TP stays
   TP) and E-27 lists them where it applies.
3. No calculated value changes. In the baseline, `cov_earth_topology`
   gains the E-27 warning on K1 (changeover between T5 and T6) and S1
   (open tie between T5 and T3), and the changeover of `cov_advanced` and
   `cov_earth_topology` stores the new pole list in `model.json`. Baseline
   updated with owner approval (2026-12-17).
