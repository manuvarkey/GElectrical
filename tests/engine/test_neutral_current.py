"""Neutral conductor rating and overload rule (ADR 0040)"""

from types import SimpleNamespace

import pytest

from gelectrical.core import fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel import registry

CAPTION = 'Neutral current < Neutral conductor rating'


def new_cable(**values):
    cable = registry.ELEMENT_MODELS['element_line_cable'](project_settings=fields.new_project_settings())
    for code, value in values.items():
        cable.set_text_field_value(code, value)
    return cable


def test_neutral_rating_follows_neutral_size_and_derating():
    full = new_cable(conductor_cross_section=16, neutral_xsec=1)
    half = new_cable(conductor_cross_section=16, neutral_xsec=0.5)
    # Phase governs (no harmonics): phase rating = table rating
    table = full.fields['max_i_ka']['value']
    assert full.neutral_rating_ka == pytest.approx(table*full.fields['df']['value'], rel=1e-2)
    assert half.neutral_rating_ka == pytest.approx(full.neutral_rating_ka/2)
    assert new_cable(neutral_xsec=0).neutral_rating_ka == 0


def test_neutral_rating_consistent_with_neutral_governed_sizing():
    # 3h = 0.6 >= neutral_xsec 0.5: phase rating limited to table*0.5/0.6, so
    # a phase current at the phase rating gives a neutral current at the
    # neutral rating (both with the cable derating)
    cable = new_cable(conductor_cross_section=16, neutral_xsec=0.5, perc_3rd_harm=20)
    df = cable.fields['df']['value']
    phase_rating = cable.fields['max_i_ka']['value']*df
    assert cable.neutral_rating_ka == pytest.approx(phase_rating*0.6, rel=1e-2)


class _Network:
    def __init__(self, element):
        self.base_elements = {('0', 'w'): element}
        # The cable is not connected, so its circuit has no phases
        self.circuit_phases = SimpleNamespace(carrying_node=lambda ekey: None)


def _check(cable, i_n_ka, i_ka):
    from gelectrical.model import rulescheck
    from gelectrical.model.analysiscontext import AnalysisContext
    cable.res_fields = {'i_n_ka_max': {'value': i_n_ka}, 'i_ka_max': {'value': i_ka}}
    rules = {CAPTION: rulescheck.electrical_rules[CAPTION]}
    return rulescheck.rules_check(AnalysisContext(_Network(cable)), {}, {}, rules)[:2]


def test_rule_uses_rms_sum_of_unbalance_and_third_harmonic():
    cable = new_cable(conductor_cross_section=16, neutral_xsec=1, perc_3rd_harm=10, parallel=2)
    rating = cable.neutral_rating_ka*2
    # IN = sqrt(i_n^2 + (3*0.1*i)^2) with i_n = 0.6*rating, i = 2*rating: 0.849*rating
    passes, fails = _check(cable, 0.6*rating, 2*rating)
    assert CAPTION in passes and CAPTION not in fails
    # i_n = 0.9*rating: IN = 1.082*rating
    passes, fails = _check(cable, 0.9*rating, 2*rating)
    assert CAPTION in fails and CAPTION not in passes


def test_rule_skipped_without_neutral_or_asymmetric_results():
    from gelectrical.model import rulescheck
    from gelectrical.model.analysiscontext import AnalysisContext
    rules = {CAPTION: rulescheck.electrical_rules[CAPTION]}
    # No neutral conductor (the default CPE is the PEN conductor)
    cable = new_cable(neutral_xsec=0, cpe='None')
    passes, fails = _check(cable, 1, 1)
    assert CAPTION not in passes and CAPTION not in fails
    # Balanced power flow: no neutral current result
    cable = new_cable(neutral_xsec=1)
    cable.res_fields = {}
    passes, fails, _not_checked = rulescheck.rules_check(AnalysisContext(_Network(cable)), {}, {}, rules)
    assert CAPTION not in passes and CAPTION not in fails
    # PEN conductor counts as a neutral
    cable = new_cable(neutral_xsec=1, cpe='Neutral')
    passes, fails = _check(cable, 0, 0)
    assert CAPTION in passes


def test_a_time_series_compares_the_currents_of_the_same_hour():
    from gelectrical.model import rulescheck
    from gelectrical.model.analysiscontext import AnalysisContext
    rules = {CAPTION: rulescheck.electrical_rules[CAPTION]}
    cable = new_cable(conductor_cross_section=16, neutral_xsec=1, perc_3rd_harm=20)
    rating = cable.neutral_rating_ka

    def check(neutral, phase):
        cable.res_fields = {code: {'type': 'graph', 'value': ['', [{'yval': [value*rating for value in values]}]]}
                            for code, values in (('i_n_ka', neutral), ('i_ka', phase))}
        cable.res_fields.update({code + '_max': {'value': max(values)*rating}
                                 for code, values in (('i_n_ka', neutral), ('i_ka', phase))})
        return rulescheck.rules_check(AnalysisContext(_Network(cable)), {}, {}, rules)[:2]
    # IN 0.9 in one hour and 0.6*1.2 in another: 0.90 and 0.72, but 1.15 for both together
    passes, fails = check([0.9, 0.0], [0.0, 1.2])
    assert CAPTION in passes and CAPTION not in fails
    passes, fails = check([0.9, 0.0], [1.2, 0.0])
    assert CAPTION in fails and CAPTION not in passes
