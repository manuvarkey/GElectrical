# SPDX-License-Identifier: GPL-3.0-or-later
"""The smallest fault of networks with generators, from the lowest current of the data sheet, and X2
(ADR 0094 stage 2). Hand calculations for a small and a large set of the library: 35 kVA (S1L2-J) and
1500 kVA (S7L1D-C4). Their lowest currents, 1.4 and 2.45 x In, were read from curves by eye for
the ADR, so they are test inputs and not data of the library."""

import csv
import math
import os

import pytest

from gelectrical.model.powerengine.shortcircuit import generator_impedances
from gelectrical.core.equipment import GeneratorData

from test_generator_earth_faults import ISOLATED, LV, ROOT, _model, _node, _rule

SMALL = dict(vn_kv=0.415, sn_mva=0.035, p_mw=0.028, cos_phi=0.8, xdss_pu=0.11, rdss_ohm=0.08119, x0_pu=0.038, r0_ohm=0.254,
             x2_pu=0.187, ik_lowest=1.4)
LARGE = dict(vn_kv=0.415, sn_mva=1.5, p_mw=1.2, cos_phi=0.8, xdss_pu=0.1355, rdss_ohm=0.002333, x0_pu=0.0194, r0_ohm=0.0015,
             x2_pu=0.1645, ik_lowest=2.45, ik_sustained=3.35)
U, C_MAX, C_MIN = 0.415, 1.05, 0.95
MIN = {'three phase': 'ikss_ka_3ph_min', 'L-L': 'ikss_ka_2ph_min', 'L-N': 'ikss_ka_ln_min', 'L-G': 'ikss_ka_1ph_min'}
MISSING = 'smallest_fault_missing'


def value(node, code):
    return node[code]['value']


def rated_ka(g):
    return g['sn_mva']/math.sqrt(3)/g['vn_kv']


def lasting(g, k):
    """(Z1, Z2, Z0) in Ohm of a set by hand, with ``k`` x In in a three phase fault"""
    z_base = g['vn_kv']**2/g['sn_mva']
    r = g['rdss_ohm']
    return complex(r, z_base/k), complex(r, (g['x2_pu'] or g['xdss_pu'])*z_base), complex(g['r0_ohm'], g['x0_pu']*z_base)


def first(g):
    """The same at the start of the fault, with K_G (IEC 60909-0 6.6.1)"""
    z_base = g['vn_kv']**2/g['sn_mva']
    k_g = C_MAX/(1 + g['xdss_pu']*math.sqrt(1 - g['cos_phi']**2))
    _z1, z_2, z_0 = lasting(g, 1)
    return k_g*complex(g['rdss_ohm'], g['xdss_pu']*z_base), k_g*z_2, k_g*z_0


def currents(sequences, c, z_line=0, z0_line=0):
    """Fault currents (kA) from the sequence impedances"""
    z_1, z_2, z_0 = (z + line for z, line in zip(sequences, (z_line, z_line, z0_line)))
    single = math.sqrt(3)*c*U/abs(z_1 + z_2 + z_0)
    return {'three phase': c*U/math.sqrt(3)/abs(z_1), 'L-L': c*U/abs(z_1 + z_2), 'L-N': single, 'L-G': single}


# Hand calculations

@pytest.mark.parametrize('g, k', [(SMALL, 1.4), (LARGE, 2.45), (dict(LARGE, ik_sustained=2), 2)],
                         ids=['small', 'large', 'sustained current below the lowest one'])
def test_at_the_terminals(tmp_path, g, k):
    node = _node(_model(tmp_path, [g]))
    expected = currents(lasting(g, k), C_MIN)
    for fault, code in MIN.items():
        assert value(node, code) == pytest.approx(expected[fault], rel=1e-5), fault
    # The maker's factors at the lowest point: L-L 1.8 and L-N 3.2 times the three phase current
    assert expected['three phase'] < k*rated_ka(g)
    assert expected['L-L'] < 1.8*k*rated_ka(g) and expected['L-N'] < 3.2*k*rated_ka(g)
    # The largest faults have the first current, and X2
    expected = currents(first(g), C_MAX)
    assert value(node, 'ikss_ka_3ph_max') == pytest.approx(expected['three phase'], rel=1e-5)
    assert value(node, 'ikss_ka_1ph_max') == pytest.approx(expected['L-G'], rel=1e-5)
    assert MISSING not in node


# 50 m of cable. Neutral and protective conductor are equal: Z0n for L-N and Z0g for L-G
CABLE = dict(ref='W1', length_km=0.05, r_ohm_per_km=0.727, x_ohm_per_km=0.08, r0n_ohm_per_km=2.9, x0n_ohm_per_km=0.32,
             r0g_ohm_per_km=2.9, x0g_ohm_per_km=0.32, r_temp_degree=20, endtemp_degree=20, max_i_ka=0.1)
Z_LINE, Z0_LINE = 0.05*complex(0.727, 0.08), 0.05*complex(2.9, 0.32)


@pytest.mark.parametrize('g', [SMALL, LARGE], ids=['small', 'large'])
def test_at_the_end_of_a_cable(tmp_path, g):
    model = _model(tmp_path, [g], extra=[('element_line', CABLE), ('element_busbar', dict(ref='B2', n_btm=1))])
    node = _node(model, 'B2')
    expected = currents(lasting(g, g['ik_lowest']), C_MIN, Z_LINE, Z0_LINE)
    for fault, code in MIN.items():
        assert value(node, code) == pytest.approx(expected[fault], rel=1e-4), fault


def test_two_sets_one_without_data(tmp_path):
    """The set without data counts as 0 in the smallest fault, and as before in the largest one"""
    other = dict(LARGE, ik_lowest=0, ik_sustained=0)
    node, alone = _node(_model(tmp_path, [LARGE, other])), currents(lasting(LARGE, 2.45), C_MIN)
    for fault, code in MIN.items():
        assert value(node, code) == pytest.approx(alone[fault], rel=1e-5), fault
    assert value(node, 'ikss_ka_3ph_max') == pytest.approx(2*currents(first(LARGE), C_MAX)['three phase'], rel=1e-5)
    assert MISSING not in node


def test_isolated_neutral_carries_no_zero_sequence_current(tmp_path):
    node = _node(_model(tmp_path, [LARGE, dict(LARGE, **ISOLATED)]))
    z_1, z_2, z_0 = lasting(LARGE, 2.45)
    expected = currents((z_1/2, z_2/2, z_0), C_MIN)
    # rel: an isolated neutral has about 244 Ohm here
    assert value(node, 'ikss_ka_1ph_min') == pytest.approx(expected['L-G'], rel=3e-4)
    assert value(node, 'ikss_ka_2ph_min') == pytest.approx(expected['L-L'], rel=1e-5)


def test_second_fault_of_an_it_system(tmp_path):
    node = _node(_model(tmp_path, [dict(LARGE, earthing_system='IT', imd_provided=True, **ISOLATED)]))
    expected = C_MIN*U*3/(2*abs(sum(lasting(LARGE, 2.45))))
    assert value(node, 'ikss_ka_2nd_min') == pytest.approx(expected, rel=1e-5)


# Data that is not known

def test_without_data_the_first_current_stays_and_is_marked(tmp_path):
    node = _node(_model(tmp_path, [LV, LV]))
    z_1, _z2, z_0 = first(dict(LV, x2_pu=0))
    expected = currents((z_1/2, z_1/2, z_0/2), C_MIN)
    for fault, code in MIN.items():
        assert value(node, code) == pytest.approx(expected[fault], rel=1e-5), fault
    assert value(node, MISSING).startswith('lowest current of G1, G2 during a short circuit. Enter Ik lowest')


def test_sustained_current_alone_is_an_upper_limit(tmp_path):
    g = dict(LARGE, ik_lowest=0)
    node = _node(_model(tmp_path, [g]))
    assert value(node, 'ikss_ka_3ph_min') == pytest.approx(currents(lasting(g, 3.35), C_MIN)['three phase'], rel=1e-5)
    assert MISSING in node


# Every rule that reads the smallest fault

def circuit(line=None, breaker=None):
    """A circuit of 32 A with a load"""
    return [('element_circuitbreaker', dict(ref='Q1', **(breaker or {}))), ('element_line', dict(CABLE, **(line or {}))),
            ('element_load', dict(ref='X1', sn_kva=10))]


LINE = dict(phase_sc_current_rating=5, cpe_sc_current_rating=5)
RULES = {'L-06': 'W1', 'L-09': 'W1', 'P-01': 'W1', 'P-02': 'X1'}


def verdicts(model):
    return {rule: next((status for status, refs in _rule(model, rule).items() if ref in refs), None) for rule, ref in RULES.items()}


def test_rules_with_and_without_data(tmp_path):
    results = []
    for index, g in enumerate((LARGE, dict(LARGE, ik_lowest=0, ik_sustained=0))):
        folder = tmp_path / str(index)
        folder.mkdir()
        results.append(_model(folder, [g], extra=circuit(LINE)))
    with_data, without = results
    assert set(verdicts(with_data).values()) == {'Passed'}
    assert set(verdicts(without).values()) == {'Not checked'}
    line = {model: next(e for e in model.networkmodel.base_elements.values() if e.fields['ref']['value'] == 'W1') for model in results}
    assert line[with_data].res_fields['disc_time']['value'] > 0
    assert line[without].res_fields.get('disc_time') is None
    assert 'lowest current of G1' in line[without].res_fields['disc_time_from']['value']


def test_a_rule_that_fails_with_the_first_current_stays_failed(tmp_path):
    g = dict(LARGE, ik_lowest=0, ik_sustained=0)
    model = _model(tmp_path, [g], extra=circuit(dict(LINE, length_km=2)))
    found = verdicts(model)
    assert found['P-01'] == found['P-02'] == 'Failed'


# The maker's factors as upper limits, over the library

def library():
    with open(os.path.join(ROOT, 'gelectrical', 'database', 'generator.csv'), encoding='utf-8', newline='') as f:
        rows = list(csv.DictReader(f, delimiter=';'))
    return [{key: float(text) for key, text in row.items() if key not in ('item_name', 'item_category')} for row in rows]


def test_below_the_factors_of_the_maker():
    """Sustained: L-L 1.5 and L-N 2.5 times the three phase current. Every set of the library stays below"""
    checked = 0
    for g in library():
        if not g['ik_sustained']:
            continue
        data = GeneratorData(name='', vm_pu=1, z_neutral_ohm=0j, in_service=True, **g)
        z_12, z_0 = generator_impedances(data, g['vn_kv'], 1.05, g['ik_sustained'], x2=True)
        z_1, _z0 = generator_impedances(data, g['vn_kv'], 1.05, g['ik_sustained'])
        ik3 = g['vn_kv']/math.sqrt(3)/abs(z_1)
        assert ik3 == pytest.approx(g['ik_sustained']*rated_ka(g), rel=0.02)
        assert g['vn_kv']/2/abs(z_12) < 1.5*ik3
        assert math.sqrt(3)*g['vn_kv']/abs(2*z_12 + z_0) < 2.5*ik3
        checked += 1
    assert checked > 90
