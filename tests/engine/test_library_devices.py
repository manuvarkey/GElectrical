# SPDX-License-Identifier: GPL-3.0-or-later
"""Library rows built from standards and catalogue tables: residual current
devices, IDMT relays, capacitor banks, single-core cables (tools/library/)"""

import importlib.util
import os

import pytest

from gelectrical.core.database import load_database, validate_database_item

from .test_earthing import new

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location('library_devices', os.path.join(ROOT, 'tools', 'library', 'devices.py'))
devices = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(devices)


def from_library(code, category, name):
    """The element after *Load from database*, set field by field as the
    service does"""
    element = new(code, ref='E1')
    item = load_database(element.database_path)[category][name]
    for field, value in validate_database_item(element.fields, item, element.database_path).items():
        element.set_text_field_value(field, value)
    element.set_model_cleanup()
    return element


def test_library_files_match_the_tables():
    for name, text in devices.files().items():
        with open(os.path.join(devices.DATABASE, *name.split('/')), encoding='utf-8') as fileobj:
            assert fileobj.read() == text, name


@pytest.mark.parametrize('category, name, kind, i_n, i0', [
    ('RCCB, 10 kA with back-up device - IEC 61008-1', '40A, 30mA', 'Instantaneous', 40, 0.03),
    ('RCCB, 10 kA with back-up device - IEC 61008-1', '63A, 300mA, S', 'Selective', 63, 0.3),
    ('RCBO, 10 kA - IEC 61009-1', '16A, C Curve, 30mA', 'Instantaneous', 16, 0.03),
])
def test_residual_current_devices(category, name, kind, i_n, i0):
    device = from_library('element_circuitbreaker', category, name)
    fields = {code: field['value'] for code, field in device.fields.items()}
    assert (fields['In'], fields['I0'], fields['prot_0_curve_type']) == (i_n, i0, kind)
    assert fields['custom'] is False and fields['type'] == 'LV breakers'
    # Break time at 5 times the rated residual current (IEC 61008-1 Table 1)
    slowest = max(device.ground_protection_model.get_time(max(5*i0, 0.25)))
    assert slowest == pytest.approx(0.15 if kind == 'Selective' else 0.04, rel=0.02)
    assert (device.line_protection_model is not None) == category.startswith('RCBO')


@pytest.mark.parametrize('name, seconds', [('Standard inverse', 2.971), ('Very inverse', 1.5), ('Extremely inverse', 0.808),
                                           ('Long time inverse', 13.333)])
def test_idmt_relay_time_at_ten_times_the_setting(name, seconds):
    """IEC 60255-151: operating time for TMS 1 at 10 times the setting, with
    the 20 % tolerance of the row on both sides"""
    device = from_library('element_circuitbreaker', 'MV breaker with IDMT relay, 25 kA - IEC 60255-151', '630A, %s' % name)
    times = device.line_protection_model.get_time(6300)
    assert min(times) == pytest.approx(0.8*seconds, rel=0.02) and max(times) == pytest.approx(1.2*seconds, rel=0.02)


def test_capacitor_bank_supplies_its_effective_kvar():
    bank = from_library('element_shunt_cap', 'Capacitor bank with detuned reactor, 7 % (189 Hz), 440 V', '25kVAr, 7%')
    ((_kind, _nodes, model),) = bank.get_power_model('C')
    assert (model['q_mvar'], model['p_mw'], model['vn_kv']) == pytest.approx((-0.025, 0.00012, 0.44))


def test_large_single_core_cable_is_rated_in_method_f():
    cable = from_library('element_line_cable', 'Copper XLPE Cables - Single Core (installation method F or G)', '3x1Cx400 2XY')
    assert cable.fields['conductor_cross_section']['value'] == 400
    laying = next(text for text in cable.fields['laying_type']['selection_list'] if 'method F' in text)
    cable.set_text_field_value('laying_type', laying)
    assert cable.rating_covered and cable.fields['max_i_ka']['value'] > 0.5
