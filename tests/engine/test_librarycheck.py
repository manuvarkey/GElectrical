"""Library devices with a trip curve that differs from the library (ADR 0059)"""

import copy
import json

import pytest

from gelectrical.model.librarycheck import devices_with_other_curves

from .test_selectivity import _library_pick

LEGRAND = ('element_circuitbreaker', 'MCCB - Legrand DPX3', '630A, MP-Sg, DPX3 1600')


def _with_curve(element, old, new):
    """The element with a stored curve in which the expression ``new`` still is ``old``"""
    value = element.fields['pcurve_l']['value']
    text = json.dumps(value['data'])
    assert new in text
    value['data'] = json.loads(text.replace(new, old))
    return element


@pytest.mark.parametrize('new, old', [
    ('(15000)', '(4000 if f.In<=250 else (5000 if f.In<=630 else 20000))'),   # instantaneous trip
    ('max(d.t_m, 0.07)*1.2', 'max(d.t_m*1.2, 0.01)'),                        # delay setting 0
])
def test_a_device_with_a_curve_that_was_corrected_is_named(new, old):
    assert devices_with_other_curves([_with_curve(_library_pick(*LEGRAND), old, new)]) == ['Q1']


@pytest.mark.parametrize('pick', [
    LEGRAND,
    # The curve of this one comes from a table of points
    ('element_fuse', 'gG fuse - L&T HF', '25A, gG, HF'),
    ('element_circuitbreaker', 'MCCB - Schneider NSX', '100A, TM-D'),
])
def test_a_device_as_in_the_library_is_not_named(pick):
    element = _library_pick(*pick)
    assert devices_with_other_curves([element]) == []
    # The same after it was stored in a project file
    element.fields['pcurve_l']['value'] = json.loads(json.dumps(element.fields['pcurve_l']['value']))
    assert devices_with_other_curves([element]) == []


def test_settings_of_the_user_are_not_a_difference():
    element = _library_pick(*LEGRAND)
    parameters = element.fields['pcurve_l']['value']['parameters']
    parameters['t_m'][2] = 0.4
    parameters['i_r'][2] = 0.63
    element.calculate_parameters()
    element.fields['Isc']['value'] = 50
    assert devices_with_other_curves([element]) == []


@pytest.mark.parametrize('field, value', [('type', 'My breaker'), ('In', 640), ('custom', False)])
def test_a_device_of_the_user_is_not_compared(field, value):
    element = _with_curve(_library_pick(*LEGRAND), '(9000)', '(15000)')
    assert devices_with_other_curves([element]) == ['Q1']
    changed = copy.deepcopy(element.fields[field])
    changed['value'] = value
    element.fields[field] = changed
    assert devices_with_other_curves([element]) == []
