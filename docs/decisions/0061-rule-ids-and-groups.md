# 0061. Rule IDs and groups, standard clauses apart, CPE rule captions

- Status: Accepted (owner request, 2026-12-21)
- Date: 2026-12-21
- Related: [ADR 0037](0037-earthing-systems-and-disconnection-times.md),
  [ADR 0057](0057-baseline-wording-split.md)

## Context

Only the earthing rules had IDs, written into the caption as a suffix
("... (E-14)"). The electrical rules had none, the clause of the standard
was in neither, and the two protective conductor rules had captions that
did not say which case each checks ("CPE conductor sized for fault
current", "... for minimum fault current"). The owner asked for one ID
scheme by group, the clause shown apart, groups that can be switched off
per run, and CPE captions that name the case.

## Decision

1. **One ID per rule, `<group>-<nn>`.** Groups: **L** lines, **T**
   transformers, **P** protection and selectivity, **V** voltage and loads,
   **E** earthing. The data is in `gelectrical/model/ruleinfo.py`
   (`RuleInfo(id, group, clause)`), the tables in
   `rulescheck.ELECTRICAL_RULE_INFO` and `earthingrules.RULE_INFO`, merged
   as `rulescheck.RULE_INFO`. Every rule has an entry (tested).
2. **Earthing rules keep their numbers.** Two wordings of one check share
   the ID (E-08, E-11, E-18 with their *not verifiable* wording; E-23 for
   TN and TT). *No earth fault current here* is E-28, *Earthed neutral not
   connected to an earth electrode* is E-29. E-07 and E-09 (disconnection
   times in TN and TT) were always the two electrical rules *Automatic
   disconnection time of line / load*; they are P-01 and P-02 now. E-16
   (system label against the cable data) became E-23 earlier. The three
   numbers stay unused: numbers are permanent.
3. **Message format.** `<ID> <caption>`, then `Standard: <clause>` on its
   own line when there is one, then `Elements: <refs>`
   (`ruleinfo.rule_message`, parsed by `ruleinfo.split_message`). Captions
   no longer carry "(E-xx)". Results are sorted by group (L, T, P, V, E)
   and number.
4. **Groups per run.** The *Rules Check* settings page has five switches
   under *Rule Groups* (`check_lines`, `check_transformers`,
   `check_protection`, `check_voltage_loads`, `check_earthing`), all on by
   default. A switched-off group is not run (`rulescheck.enabled_rules`).
   Project settings merge new fields with their defaults on load, so stored
   projects need no migration and run every group.
5. **CPE captions.** L-05 *Protective conductor withstands the maximum
   earth fault at the line origin (let-through I²t)*; L-06 *Protective
   conductor withstands the minimum earth fault at the far end (longest
   clearing time)*, IEC 60364-5-54 543.1.2. The checks are unchanged.
6. **Clauses** (confirmed by the owner, 2026-12-21): L-01 IS 732:2019 Tables 21 to 32; L-02
   IEC 60364-4-43 433.1; L-04 433.1, 434.5.2; L-05 IEC 60364-5-54 543.1.2
   and 60364-4-43 434.5.2; L-06 543.1.2; L-07 431.2.3; L-08 IEC 61439-6;
   T-01 IEC 60076-7; T-02 IEC 60076-5, IEEE C57.109; P-01, P-02
   IEC 60364-4-41 411.3.2, Table 41.1; P-03 434.5.1; P-04, P-05
   IEC 60364-5-53 536.4.1, IEC 60947-2 Annex A; V-01 IEC 60364-5-52 525;
   V-02, V-03 IEC 60947-4-1; E-01, E-02, E-20, E-23 IEC 60364-1 312.2;
   E-03, E-27 IEC 60364-4-44 444.4.7; E-04 543.4.1; E-05 IEC 60364-4-46
   461.2; E-06 411.4.5; E-08 411.5.3; E-10 411.5.2; E-11 411.6.2; E-12
   411.6.3.1; E-13 411.3.3; E-14 IEC 61936-1 10.4, EN 50522 5.4.2; E-15
   IEC 60364-4-44 442.2; E-17, E-18 411.6.4; E-21 543.4; E-22 442.2,
   Table 44.A2; E-26 411.5; E-28 411.3.1.1. L-03, T-03, V-04, E-19, E-24,
   E-25 and E-29 are design or model checks with no clause.

## Alternatives considered

- **IDs in the caption, as before.** Mixes the check with its reference
  and makes the caption long; rejected by the owner.
- **Renumber the earthing rules densely.** Would break references in
  earlier reports and ADRs.

## Consequences

- Rule messages change wording only (ID prefix, clause line, CPE
  captions); no rule result moves from this ADR. The baseline wording is
  taken in with `baseline-accept-wording` once the owner approves.
- The MCP skill *rules-check-interpretation* lists the IDs.

## Verification

`tests/engine/test_rule_ids.py`: every rule has one ID of its group,
shared IDs only for the listed variants, retired numbers unused, message
round trip, groups on by default and switched off, CPE captions.
