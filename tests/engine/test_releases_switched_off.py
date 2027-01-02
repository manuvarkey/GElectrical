# SPDX-License-Identifier: GPL-3.0-or-later
"""A release that is switched off, or has no curve yet, counts as not there (C154). Its settings
stay in the field, so that it can be switched on."""

import json

import pytest

from gelectrical.core.paths import abs_path
from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.elementmodel.switch import CircuitBreaker, Contactor
from gelectrical.model.coordination import coordination_dataset
from gelectrical.core.protection import releases
from gelectrical.model.protectionduty import LINE_EARTH, fault_of, only_switches


def curve_file(name):
    with open(abs_path('database', name), encoding='utf-8') as file:
        return json.load(file)


def library_breaker():
    """An MCCB of 100 A with an electronic trip unit, whose earth fault release is off in the library"""
    device = CircuitBreaker()
    device.set_text_field_value('custom', True)
    for code, value in (('In', 100), ('I0', 100), ('Isc', 50)):
        device.set_text_field_value(code, value)
    device.set_text_field_value('pcurve_l', curve_file('mccb_schneider/micrologic_l.json'))
    device.set_text_field_value('pcurve_g', curve_file('mccb_schneider/micrologic_g.json'))
    return device


def switch(device, curve, on, code='trip_on'):
    settings = device.fields[curve]['value']
    settings['parameters'][code][2] = on
    device.set_text_field_value(curve, settings)


def test_the_line_curve_clears_an_earth_fault_while_the_earth_fault_release_is_off():
    device = library_breaker()
    assert device.ground_protection_model is None
    fault = fault_of(LINE_EARTH, 5, 0.415)
    assert fault.curve_of(device).models == (device.line_protection_model,)
    switch(device, 'pcurve_g', True)
    assert device.ground_protection_model is not None
    assert fault.curve_of(device).models == (device.line_protection_model, device.ground_protection_model)
    switch(device, 'pcurve_g', False)
    assert device.ground_protection_model is None
    assert device.fields['pcurve_g']['value']['parameters']['i_m'][2] == 0.3


def test_the_coordination_graph_has_no_curve_for_it():
    device = library_breaker()
    assert 'ground' not in coordination_dataset([device], 5, 50, voltages=[0.415])
    switch(device, 'pcurve_g', True)
    graphs = coordination_dataset([device], 5, 50, voltages=[0.415])
    assert [item['curve'] for item in graphs['ground']['items'] if item['role'] == 'device'] == ['pcurve_g']


def test_a_custom_device_without_a_curve_yet():
    device = CircuitBreaker()
    device.set_text_field_value('custom', True)
    assert device.line_protection_model is None and not releases(device)
    assert device.fields['pcurve_l']['value']['data'] == {'curve_u': [], 'curve_l': []}


@pytest.mark.parametrize('on', (True, False))
def test_a_contactor_with_a_curve_of_its_own(on):
    contactor = Contactor()
    contactor.set_text_field_value('trip_unit', True)
    contactor.set_text_field_value('custom', True)
    assert only_switches(contactor)
    contactor.set_text_field_value('pcurve_l', curve_file('mccb_schneider/micrologic_l.json'))
    contactor.set_text_field_value('trip_unit', on)
    assert only_switches(contactor) is not on
    assert contactor.fields['pcurve_l']['value']['parameters']
