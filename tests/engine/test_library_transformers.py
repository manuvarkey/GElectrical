# SPDX-License-Identifier: GPL-3.0-or-later
"""Transformer rows built from transcribed tables (tools/library/)"""

import importlib.util
import math
import os

import pandapower as pp
import pytest

from gelectrical.core.database import load_database, validate_database_item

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
    row = data['11kV/433V, IS-1180 Amendment 4 (2021), Energy Efficiency Level 5']['1000kVA, 11kV/433V']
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
    shifts = {(category == 'Standard Types', row['shift_degree']) for category, rows in data.items()
              for row in rows.values() if row['vector_group'] == 'Dyn'}
    assert shifts == {(True, '150'), (False, '330')}
    # A new transformer has the same shift: the LV voltage leads by 30 degrees
    ((_kind, _nodes, model),) = element.get_power_model('T')
    net = pp.create_empty_network()
    hv, lv = pp.create_bus(net, model['vn_hv_kv']), pp.create_bus(net, model['vn_lv_kv'])
    pp.create_ext_grid(net, hv)
    pp.create_transformer_from_parameters(net, hv, lv, **{k: v for k, v in model.items() if k != 'oltc'})
    pp.runpp(net, calculate_voltage_angles=True)
    assert net.res_bus.va_degree[lv] == pytest.approx(30, abs=0.5)


def test_medical_bank_behaves_as_one_unit_on_each_phase():
    """The rows stand for three single-phase units: one unit at its rated
    load is loaded to about 100 %, and a short circuit at its terminals gives
    230 V over its own impedance"""
    element, data = items()
    category = next(c for c in data if c.startswith('Medical IT'))
    values = validate_database_item(element.fields, data[category]['3 x 5kVA 1 ph, 230V/230V'], element.database_path)
    assert 'leakage_ma' not in values and data[category]['3 x 5kVA 1 ph, 230V/230V']['leakage_ma'] == '0.5'
    for code, value in values.items():
        element.fields[code]['value'] = value
    ((_kind, _nodes, model),) = element.get_power_model('T')
    net = pp.create_empty_network()
    hv, lv = pp.create_bus(net, 0.4), pp.create_bus(net, 0.4)
    pp.create_ext_grid(net, hv, s_sc_max_mva=1000, rx_max=0.1, r0x0_max=0.1, x0x_max=1)
    pp.create_transformer_from_parameters(net, hv, lv, **{k: v for k, v in model.items() if k != 'oltc'})
    pp.create_asymmetric_load(net, lv, p_a_mw=0.005)
    pp.runpp_3ph(net)
    assert net.res_trafo_3ph.loading_a_percent.iloc[0] == pytest.approx(103, abs=2)
    assert net.res_trafo_3ph.loading_b_percent.iloc[0] < 5
    z = 0.03*230.94**2/5000
    assert float(model['vk_percent'])/100*0.4**2/model['sn_mva'] == pytest.approx(z, rel=1e-4)
    assert math.isclose(model['pfe_kw'], 0.24)
