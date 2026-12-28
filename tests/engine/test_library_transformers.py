# SPDX-License-Identifier: GPL-3.0-or-later
"""Transformer rows built from transcribed tables (tools/library/)"""

import importlib.util
import math
import os

import pandapower as pp
import pytest

from gelectrical.core.database import load_database, validate_database_item

from .helpers import pandapower_values
from .test_earthing import new

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_spec = importlib.util.spec_from_file_location('library_transformers',
                                               os.path.join(ROOT, 'tools', 'library', 'transformers.py'))
transformers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(transformers)


def items():
    element = new('element_transformer', ref='T1')
    return element, load_database(element.database_path)


def test_library_file_matches_the_tables():
    with open(transformers.TARGET, encoding='utf-8') as fileobj:
        current = fileobj.read()
    assert transformers.library_text(current) == current


def test_is_1180_losses_come_back_at_50_and_100_percent_load():
    _element, data = items()
    row = data['Oil 11kV/433V - IS 1180 (2021), EEL5']['1000kVA, 11kV/433V']
    p0, pk = float(row['pfe_kw']), float(row['vkr_percent'])/100*1000
    assert p0 + pk == pytest.approx(5.259, abs=0.002) and p0 + pk/4 == pytest.approx(2.170, abs=0.002)


def test_tap_range_and_neutral_tap_of_every_row():
    _element, data = items()
    for category, rows in data.items():
        for name, row in rows.items():
            assert int(row['tap_min']) <= int(row['tap_pos']) == 0 <= int(row['tap_max']), (category, name)
            assert row['tap_side'] == 'hv' and float(row['k_factor_rated']) >= 1


def test_dyn11_leads_by_30_degrees():
    """pandapower counts the phase shift clockwise, so Dyn11 is 330 degrees. Its
    own standard types are Dyn5"""
    element, data = items()
    shifts = {('pandapower' in category, row['shift_degree']) for category, rows in data.items()
              for row in rows.values() if row['vector_group'] == 'Dyn'}
    assert shifts == {(True, '150'), (False, '330')}
    # A new transformer has the same shift: the LV voltage leads by 30 degrees
    model = pandapower_values(element)
    net = pp.create_empty_network()
    hv, lv = pp.create_bus(net, model['vn_hv_kv']), pp.create_bus(net, model['vn_lv_kv'])
    pp.create_ext_grid(net, hv)
    pp.create_transformer_from_parameters(net, hv, lv, **{k: v for k, v in model.items() if k != 'oltc'})
    pp.runpp(net, calculate_voltage_angles=True)
    assert net.res_bus.va_degree[lv] == pytest.approx(30, abs=0.5)


def test_library_of_single_phase_transformers():
    """The file has the values of the tables. A row gives the element its data, and the
    maker's inrush and leakage current stay in the library"""
    with open(transformers.TARGET_1PH, encoding='utf-8') as fileobj:
        assert transformers.single_phase_text() == fileobj.read()
    element = new('element_transformer_1ph', ref='T1')
    row = load_database(element.database_path)['Medical IT 230V/230V - Bender']['5kVA, 230V/230V']
    values = validate_database_item(element.fields, row, element.database_path)
    assert 'leakage_ma' not in values and row['leakage_ma'] == '0.5'
    for code, value in values.items():
        element.fields[code]['value'] = value
    (data,) = element.equipment()
    # Usc 3 % and 100 W of load loss, by hand
    z = 0.03*230**2/5000
    r = 100/(5000/230)**2
    assert data.z_ohm == pytest.approx(complex(r, math.sqrt(z**2 - r**2)))
    # Iron loss 80 W, no-load current 3 % of 5 kVA
    assert data.s_no_load_va == pytest.approx(complex(80, math.sqrt(150**2 - 80**2)))
