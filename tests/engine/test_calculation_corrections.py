"""Calculation corrections of the 2026-12-06 audit, C1-C4 (ADR 0034)"""

import math

import pytest

from gelectrical.core import constants, fields
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel import registry


def new(code):
    return registry.ELEMENT_MODELS[code](project_settings=fields.new_project_settings())


def set_values(element, **values):
    for code, value in values.items():
        element.set_text_field_value(code, value)


# C1, C2: motors

def test_motor_3ph_input_power_and_rated_current():
    motor = new('element_async_motor_3ph')
    set_values(motor, p_kw=0.37, efficiency=66.1, cos_phi=0.75, vn_kv=0.415)
    p_in = 0.37/0.661
    assert motor.fields['sn_kva']['value'] == pytest.approx(p_in/0.75)
    i_n = p_in*1000/0.75/(math.sqrt(3)*415)
    assert _first_point_current(motor) == pytest.approx(i_n)


def test_motor_3ph_short_circuit_model_uses_input_power():
    motor = new('element_async_motor_3ph')
    set_values(motor, p_kw=10, efficiency=80, cos_phi=0.8)
    ((table, _, model),) = motor.get_power_model('0', constants.POWER_MODEL_LINEFAULT)
    assert table == 'sgen'
    assert -model['p_mw'] == pytest.approx(0.0125)
    assert model['sn_mva'] == pytest.approx(0.0125/0.8)


def test_motor_1ph_rated_current_line_neutral():
    motor = new('element_async_motor_1ph')
    set_values(motor, p_kw=1, efficiency=80, cos_phi=0.8, vn_kv=0.24)
    assert _first_point_current(motor) == pytest.approx(1000/0.8/0.8/240)


def _first_point_current(motor):
    curve_l = motor.damage_model.data_struct['data']['curve_l']
    kind, current, time = curve_l[0]
    assert (kind, time) == ('point', 3600)
    return current
