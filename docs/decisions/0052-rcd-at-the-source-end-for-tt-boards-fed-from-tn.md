# 0052. RCD at the source end for TT boards fed from TN

- Status: Accepted (scope: owner, 2026-12-16); implemented 2026-12-16; no
  baseline change.
- Date: 2026-12-16
- Related: backlog C22,
  [ADR 0046](0046-tn-to-tt-boards-and-one-end-return-conductors.md)
  (Not covered), [ADR 0047](0047-earth-networks.md) (E-23)

## Context

ADR 0046 left two checks of a TT board fed from a TN system out. The
owner reduced them on 2026-12-16 to what the project data can show:

- (a) the protective conductor of the incoming cable is not joined to the
  TT enclosure;
- (b) the stretch from the TN board to the TT board's own RCD has an RCD
  at the cable's source end, or is class II. The data does not say
  whether that stretch is class II, so the message says so.

The checks of electrode separation and of whether TN and TT parts can be
touched at the same time were dropped.

A fault in the TT board before its own RCD (incoming terminals, busbar)
goes from a TN-fed conductor to an enclosure on RA. The current returns
through RA and the earth: about 21 A in the ADR 0046 test case, too small
for the 63 A MCB at the source end. IEC 60364-4-41 411.5 needs an RCD
there, or class II construction up to the board's RCD.

## Decision

1. **(a) needs no new rule.** E-23 (ADR 0047) already lists a busbar
   declared TT whose protective conductors join it to the source neutral
   ("Declared TT, but … makes it TN"). Armour or a core connected at both
   ends does that. Connected at the load end only, it does not join the TN
   protective conductor. In that case a fault onto it is a TT fault: the
   line disconnection check fails without an RCD at the source end (ADR
   0046). Connected at the source end only, the far end is taken as
   insulated from the TT enclosure. The data cannot show whether that end
   is out of reach.
2. **(b) is rule E-26, a warning.** It applies to each busbar set to TT
   below a TN system, fed through a line, whose earth connections keep it
   TT (no E-23 *TN* mismatch). It passes where every incoming line (the
   nearest line on each path to the source) has an RCD (RCCB or RCBO)
   between it and the source. The message names the class II alternative.
   It is a warning, not a failure, because the class II case is not in the
   data.
3. A TT board joined directly to its TN board (no line between them) is
   not checked.

## Results

Test case of ADR 0046 (`tests/services/test_tn_tt_board.py`):

| W2 return conductor, Q1 | E-26 on B4 |
| --- | --- |
| Not connected, source end only or load end only; Q1 MCB | Warning |
| Not connected; Q1 300 mA RCBO | Passed |
| Connected at both ends | Not listed (E-23 lists B4) |

Baseline projects: none has a TT board fed from TN, so no rules result
changes (capture compared 19/19 identical).

## Consequences

- New warning E-26; no calculation result changes.
- Projects with a TT board fed through a cable from a TN board and an
  overcurrent device at the cable's source end now get the warning.
