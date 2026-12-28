"""Rule IDs, groups and clauses (ADR 0061) and result categories (ADR 0062)"""

import re

from gelectrical.core import fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import earthingrules, rulescheck
from gelectrical.model.ruleinfo import GROUPS, Rule, group_enabled, rule_message, split_message
from gelectrical.elementmodel import resultcategories


ALL_RULES = dict(rulescheck.electrical_rules, **earthingrules.earthing_rules)


def test_every_rule_has_one_id_of_its_group():
    assert set(rulescheck.RULES) == set(ALL_RULES)
    for caption, info in rulescheck.RULES.items():
        assert re.fullmatch(r'[LTPVE]-\d\d', info.id), caption
        assert info.group == info.id[0], caption
        # The clause is kept apart from the caption
        assert '(E-' not in caption and not re.search(r'\b[LTPVE]-\d\d\b', caption), caption


def test_ids_are_unique_except_rule_variants():
    by_id = {}
    for caption, info in rulescheck.RULES.items():
        by_id.setdefault(info.id, []).append(caption)
    shared = {rule_id for rule_id, captions in by_id.items() if len(captions) > 1}
    # Variants of one check (a second wording, TN and TT, single-phase transformers) share their ID
    assert shared <= {'T-02', 'T-03', 'E-08', 'E-11', 'E-18', 'E-23'}
    # Retired numbers stay unused
    assert not {'E-07', 'E-09', 'E-16'} & set(by_id)


def test_cpe_rules_say_which_case_they_check():
    assert rulescheck.RULES[rulescheck.CPE_MAX].id == 'L-05'
    assert rulescheck.RULES[rulescheck.CPE_MIN].id == 'L-06'
    assert 'maximum' in rulescheck.CPE_MAX and 'origin' in rulescheck.CPE_MAX
    assert 'minimum' in rulescheck.CPE_MIN and 'far end' in rulescheck.CPE_MIN


def test_message_round_trip():
    info = Rule('E-14', 'Caption of the check', 'IEC 61936-1 10.4', [], 'True')
    text = rule_message('Caption of the check', info, 'B1, T1')
    assert text == 'E-14 Caption of the check\nStandard: IEC 61936-1 10.4\nElements: B1, T1'
    assert split_message(text) == ('Caption of the check', 'B1, T1')
    assert split_message(rule_message('Other', Rule('E-19', 'Other', None, [], 'True'), 'X1')) == ('Other', 'X1')


def test_groups_are_switched_on_by_default_and_can_be_switched_off():
    settings = fields.new_project_settings()['Rules Check']
    for _letter, code, _title in GROUPS:
        assert settings[code]['value'] is True
    assert rulescheck.enabled_rules(ALL_RULES, settings) == ALL_RULES
    settings['check_earthing']['value'] = False
    enabled = rulescheck.enabled_rules(ALL_RULES, settings)
    assert enabled and all(rulescheck.RULES[caption].group != 'E' for caption in enabled)
    assert set(ALL_RULES) - set(enabled) == {c for c, i in rulescheck.RULES.items() if i.group == 'E'}
    # A missing setting (older settings) counts as on
    assert group_enabled(Rule('L-01', 'Rule', None, [], 'True'), {})


def test_no_return_rule_reports_the_busbar_only():
    assert earthingrules.earthing_rules[earthingrules.NO_RETURN].codes == ('element_busbar',)


def test_result_categories():
    cat = resultcategories.result_category
    assert cat('vm_pu') == resultcategories.LOAD_FLOW
    assert cat('ikss_ka_1ph_max') == resultcategories.SHORT_CIRCUIT
    for code in ('epr_v', 'i_e_ka', 'r_reduction', 'ue_limit_v', 'uf_v', 'u_tp_v', 'u1_v', 'u2_v', 'u12_limit_v'):
        assert cat(code) == resultcategories.EARTH_FAULT, code
    assert cat('sel_status') == resultcategories.PROTECTION
    for code in ('i2t_lt_3ph', 'i2t_lt_1ph', 'ip_cut_ka'):
        assert cat(code) == resultcategories.PROTECTION, code
    assert cat('unbalance_perc') == resultcategories.LOAD_FLOW
    for code in ('disc_time', 'disc_time_from', 'disc_time_limit', 'disc_time_basis'):
        assert cat(code) == resultcategories.PROTECTION, code
    for code in ('k2s2_ph', 'k2s2_pe'):
        assert cat(code) == resultcategories.RATINGS, code
    for code in ('ikss_ka_1ph_ret_max', 'ikss_ka_1ph_ret_min', 'ikss_ka_2nd_min'):
        assert cat(code) == resultcategories.SHORT_CIRCUIT, code
    for code in ('ue_limit_t_s', 'ue_limit_basis', 'u_tp_t_s', 'u_tp_basis', 'u12_limit_t_s', 'u12_limit_basis'):
        assert cat(code) == resultcategories.EARTH_FAULT, code
    assert cat('something_else') == resultcategories.RATINGS
    assert resultcategories.ordered_codes(['u1_v', 'vm_pu', 'x', 'ikss_ka_max']) == ['vm_pu', 'ikss_ka_max', 'u1_v', 'x']
