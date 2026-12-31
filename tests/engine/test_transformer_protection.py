"""Transformer protection (backlog C10) and the X0 of core returns (C02)"""

import math

import pytest

from gelectrical.core import constants, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.model import coordination
from gelectrical.model.protectionduty import LINE_EARTH, LINE_LINE, fault_of
from gelectrical.elementmodel import registry
from gelectrical.elementmodel.transformer import damage_category, through_fault_curve


def new(code, **values):
    element = registry.ELEMENT_MODELS[code](project_settings=fields.new_project_settings())
    for key, value in values.items():
        element.set_text_field_value(key, value)
    return element


# IEEE C57.109 through-fault curves

def test_categories_follow_the_rating():
    assert [damage_category(kva) for kva in (500, 501, 5000, 5001, 30000, 30001)] == \
        ['I', 'II', 'II', 'III', 'III', 'IV']


def test_category_i_follows_1250_beyond_25_per_unit():
    # Z = 3 %: the curve reaches 1/Z = 33.3 per unit with I^2*t = 1250
    curve = through_fault_curve(0.03, 'I', True)
    assert curve[:6] == list(dict(curve[:6]).items())  # the thermal points
    i, t = curve[-1]
    assert i == pytest.approx(1/0.03) and t == pytest.approx(1250/i**2)


def test_category_i_ends_at_the_largest_through_fault_current():
    # Z = 5 %: the curve ends at 20 per unit, about I^2*t = 1250
    i, t = through_fault_curve(0.05, 'I', True)[-1]
    assert i == pytest.approx(20) and t == pytest.approx(1250/400, rel=0.02)


def test_category_ii_frequent_faults_add_the_mechanical_part():
    z = 0.06
    frequent = through_fault_curve(z, 'II', True)
    # From 0.7/Z the curve drops to I^2*t = 2*(1/Z)^2: 2/0.49 s, then 2 s at 1/Z
    assert frequent[-3][0] == frequent[-2][0] == pytest.approx(0.7/z)
    assert frequent[-2][1] == pytest.approx(2/0.49)
    assert frequent[-1] == (pytest.approx(1/z), pytest.approx(2))
    # Infrequent: thermal part only, up to 1/Z
    infrequent = through_fault_curve(z, 'II', False)
    assert infrequent[-1][0] == pytest.approx(1/z) and infrequent[-1][1] > 2


def test_category_iii_mechanical_part_starts_at_half():
    curve = through_fault_curve(0.08, 'III', True)
    assert curve[-2] == (pytest.approx(0.5/0.08), pytest.approx(8))


def _damage_upper(trafo, **parameters):
    """Upper damage curve (I, t) with the given curve parameters"""
    data = trafo.damage_model.get_data_fields()
    for key, value in parameters.items():
        data[key]['value'] = value
    evaluated = trafo.damage_model.get_evaluated(trafo.fields, data_fields=data)
    return list(zip(*evaluated.linestring_upper.xy))


def test_transformer_damage_curve_parameters():
    trafo = new('element_transformer')  # 1 MVA, 0.433 kV, 5 %: category II (Auto)
    i_n = 1000/(math.sqrt(3)*0.433)
    curve = _damage_upper(trafo)
    assert curve[0] == (pytest.approx(2*i_n), 1800)
    assert curve[-1] == (pytest.approx(i_n/0.05), pytest.approx(2))  # frequent: mechanical part
    assert _damage_upper(trafo, frequent=False)[-1][1] > 2  # thermal part only
    # Category I chosen by hand: I^2*t = 1250 at 1/Z = 20 per unit
    assert _damage_upper(trafo, category='I')[-1][1] == pytest.approx(1250/400, rel=0.02)


# Dyn earth fault seen on the HV side

@pytest.mark.parametrize('group, factor', [('Dyn', 1/math.sqrt(3)), ('Yzn', 1/math.sqrt(3)),
                                           ('Yyn', 2/3), ('YNyn', 1)])
def test_earth_fault_factor(group, factor):
    trafo = new('element_transformer', vector_group=group)
    assert trafo.earth_fault_factor == pytest.approx(factor)


def test_hv_side_markers_of_an_lv_node():
    results = {'ikss_ka_1ph_min': 10.0, 'ikss_ka_1ph_max': 20.0, 'ikss_ka_3ph_max': 18.0,
               'lg_hv_factor': 1/math.sqrt(3)}
    scale = 0.415/11
    markers = dict(coordination.node_result_markers('5', results, scale))
    hv = markers[coordination.ROLE_FAULT_LG_HV_MAX]['xval'][0]
    assert hv == pytest.approx(20000*scale/math.sqrt(3))
    assert markers[coordination.ROLE_FAULT_LG_MAX]['xval'][0] == pytest.approx(20000*scale)
    # On the node's own voltage there is no HV side marker
    assert coordination.ROLE_FAULT_LG_HV_MAX not in dict(coordination.node_result_markers('5', results, 1))


# X0 of a core return (C02)

def test_x0_of_equal_and_reduced_neutral():
    cable = new('element_line_cable')
    x_1 = cable.fields['x_ohm_per_km']['value']
    assert cable.fields['x0n_ohm_per_km']['value'] == pytest.approx(4*x_1, abs=1e-3)
    cable.set_text_field_value('neutral_xsec', 0.5)
    # GMR term 3*(omega*mu_0/(4*pi))*ln(2): 0.065 Ohm/km at 50 Hz
    assert cable.fields['x0n_ohm_per_km']['value'] == pytest.approx(4*x_1 + 0.0653, abs=1e-3)
    # The same term for an additional CPE core of half the phase size
    cable = new('element_line_cable', cpe='As an additional core\nin cable/ conduit')
    cable.set_text_field_value('cpe_cross_section', cable.fields['conductor_cross_section']['value']/2)
    assert cable.fields['x0g_ohm_per_km']['value'] == pytest.approx(4*x_1 + 0.0653, abs=1e-3)


# HV line currents by vector group (ADR 0065 D2, backlog C21): L-G, L-L and
# whether an earth fault current is left on the HV side
@pytest.mark.parametrize('groups, l_g, l_l, residual', [
    (['Dyn'], 1/math.sqrt(3), 2/math.sqrt(3), False), (['Yzn'], 1/math.sqrt(3), 2/math.sqrt(3), False),
    (['Yyn'], 2/3, 1, False), (['YNyn'], 1, 1, True),
    # Two Dyn stages: 2/3, not 1/3
    (['Dyn', 'Dyn'], 2/3, 1, False), (['Dyn', 'YNyn'], 1/math.sqrt(3), 2/math.sqrt(3), False)])
def test_fault_current_through_transformers(groups, l_g, l_l, residual):
    earth, line = fault_of(LINE_EARTH, 1, 0.415), fault_of(LINE_LINE, 1, 0.415)
    for group in groups:
        trafo = new('element_transformer', vector_group=group)
        earth, line = earth.through(trafo), line.through(trafo)
    assert earth.share == pytest.approx(l_g) and line.share == pytest.approx(l_l)
    assert earth.has_residual == residual and not line.has_residual


def test_a_three_phase_fault_keeps_its_size():
    a = complex(-0.5, math.sqrt(3)/2)
    for group in constants.VECTOR_GROUP_CURRENTS:
        phases = new('element_transformer', vector_group=group).hv_phase_currents((1, a**2, a))
        assert [abs(i) for i in phases] == pytest.approx([1, 1, 1])


def test_an_earth_fault_curve_does_not_act_beyond_a_dyn_transformer():
    device = type('Device', (), {'code': 'element_circuitbreaker', 'line_protection_model': 'line', 'ground_protection_model': 'ground'})()
    fault = fault_of(LINE_EARTH, 1, 0.415)
    assert fault.curve_of(device).models == ('line', 'ground')
    assert fault.through(new('element_transformer', vector_group='YNyn')).curve_of(device).models == ('line', 'ground')
    assert fault.through(new('element_transformer', vector_group='Dyn')).curve_of(device).models == ('line',)
