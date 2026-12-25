# SPDX-License-Identifier: GPL-3.0-or-later
"""Harmonic currents of loads and the transformers above them (ADR 0084)"""

import math

import pytest

from gelectrical.core.database import load_database, validate_database_item
from gelectrical.model import harmonics, rulescheck
from gelectrical.model.analysiscontext import AnalysisContext

from .test_earthing import Net, new

T04 = 'Transformer can carry the harmonic currents of its loads'
SIX_PULSE = '5:32 7:9 11:4 13:3'


def network(spectrum=SIX_PULSE, loading=80, sn_kva=80, load='element_load', parallel=False, balanced=True, **transformer):
    """G1 - T1 (100 kVA Dyn, and T2 in parallel) - B1 - X1"""
    net = Net()
    keys = {'G1': net.add(new('element_grid', ref='G1'), 1)}
    for ref in ('T1', 'T2') if parallel else ('T1',):
        keys[ref] = net.add(new('element_transformer', ref=ref, sn_mva=0.1, **transformer), 1, 2)
    keys['B1'] = net.add(new('element_busbar', ref='B1'), 2)
    keys['X1'] = net.add(new(load, ref='X1', sn_kva=sn_kva, harmonics=spectrum), 2)
    earthing = net.build()
    for ref, key in keys.items():
        if ref.startswith('T') and loading is not None:
            net.model.base_elements[key].res_fields = {'loading_percent_max': {'value': loading}}
    return net, keys, AnalysisContext(net.model, earthing, balanced_flow=balanced)


def check(context):
    rules = {T04: rulescheck.electrical_rules[T04]}
    return rulescheck.rules_check(context, {}, {}, rules)


def test_spectrum_text():
    assert harmonics.parse_spectrum('5:32 7:9') == harmonics.parse_spectrum(' 5 : 32, 7:9;') == {5: 0.32, 7: 0.09}
    assert harmonics.parse_spectrum('') == harmonics.parse_spectrum(None) == {}
    for text in ('5', '5:x', '1:100', '51:2', '5:3 5:4', '5:-3', '__import__("os")'):
        with pytest.raises(harmonics.SpectrumError):
            harmonics.parse_spectrum(text)


def test_k_factor_and_permissible_loading_of_c57_110():
    # K = 1 + (5 x 0.2)² + (7 x 0.1)² at rated fundamental current
    spectrum = {5: 0.2, 7: 0.1}
    assert harmonics.k_factor(1, spectrum) == pytest.approx(1 + 1 + 0.49)
    # F_HL = 2.49/1.05; I = sqrt((1 + P)/(1 + F_HL x P))
    assert harmonics.permissible_loading(1, spectrum, 0.1) == pytest.approx(math.sqrt(1.1/(1 + 2.49/1.05*0.1)))
    # A sinusoidal current is not derated
    assert harmonics.permissible_loading(0.5, {}, 0.1) == pytest.approx(1)


def test_values_of_a_transformer():
    _net, k, context = network()
    values = context.harmonics.values(k['T1'])
    # 80 kVA on 100 kVA: every harmonic is 0.8 times its percentage
    assert values['harmonics'] == pytest.approx({5: 0.256, 7: 0.072, 11: 0.032, 13: 0.024})
    assert values['k'] == pytest.approx(0.64*(1 + 1.6**2 + 0.63**2 + 0.44**2 + 0.39**2))
    assert values['thd_percent'] == pytest.approx(100*math.sqrt(0.32**2 + 0.09**2 + 0.04**2 + 0.03**2))


@pytest.mark.parametrize('fields, status', [
    ({'k_factor_rated': 4}, 'passed'),
    ({'k_factor_rated': 2}, 'failed'),
    ({'pec_r_percent': 10}, 'passed'),   # 0.72 + 0.1 x 2.8 = 1.0 against 1.1
    ({'pec_r_percent': 50}, 'failed'),   # 0.72 + 0.5 x 2.8 = 2.1 against 1.5
    ({}, 'not checked'),
])
def test_rule(fields, status):
    _net, k, context = network(**fields)
    passed, failed, not_checked = check(context)
    assert (T04 in passed, T04 in failed, T04 in not_checked) == (
        status == 'passed', status == 'failed', status == 'not checked')
    if status == 'not checked':
        assert 'winding eddy loss' in not_checked[T04][k['T1']]


def test_rms_current_above_the_rating_fails_a_k_rated_transformer():
    _net, _k, context = network(loading=98, k_factor_rated=20)
    assert T04 in check(context)[1]


def test_rule_applies_only_with_harmonic_loads():
    _net, k, context = network(spectrum='')
    assert check(context) == ({}, {}, {})
    context.write_protection_results()
    assert not {'k_load', 'thd_i_percent'} & set(context.network.base_elements[k['T1']].res_fields)


def test_unreadable_spectrum_and_missing_loading_are_not_checked():
    assert 'harmonic currents of X1' in str(check(network(spectrum='5=3')[2])[2])
    assert '% Loading' in str(check(network(loading=None, k_factor_rated=4)[2])[2])


def test_parallel_transformers_share_the_harmonics():
    _net, k, context = network(parallel=True, loading=40)
    assert context.harmonics.values(k['T1'])['harmonics'][5] == pytest.approx(0.128)


def test_single_phase_load_counts_on_its_phase_in_an_unbalanced_power_flow():
    values = {balanced: network(spectrum='3:80', sn_kva=20, load='element_single_phase_load', balanced=balanced)
              for balanced in (True, False)}
    found = {balanced: context.harmonics.values(k['T1'])['harmonics'][3] for balanced, (_n, k, context) in values.items()}
    assert found == pytest.approx({True: 0.16, False: 0.48})


def test_third_harmonics_stop_at_a_delta_winding():
    net = Net()
    grid = net.add(new('element_grid', ref='G1'), 1)
    upper = net.add(new('element_transformer', ref='T1', sn_mva=1), 1, 2)
    lower = net.add(new('element_transformer', ref='T2', sn_mva=0.1), 2, 3)
    net.add(new('element_load', ref='X1', sn_kva=100, harmonics='3:80 5:60'), 3)
    earthing = net.build()
    for key in (upper, lower):
        net.model.base_elements[key].res_fields = {'loading_percent_max': {'value': 50}}
    found = AnalysisContext(net.model, earthing).harmonics
    assert found.values(lower)['harmonics'] == pytest.approx({3: 0.8, 5: 0.6})
    assert found.values(upper)['harmonics'] == pytest.approx({5: 0.06})
    assert found.values(grid) is None


def test_results_are_written():
    _net, k, context = network(pec_r_percent=10)
    context.write_protection_results()
    res = context.network.base_elements[k['T1']].res_fields
    assert {'k_load', 'thd_i_percent', 'i_harm_perm_percent'} <= set(res)
    assert 80 < res['i_harm_perm_percent']['value'] < 100


def test_library_spectra_can_be_read():
    load = new('element_load', ref='X1')
    count = 0
    for items in load_database(load.database_path).values():
        for item in items.values():
            values = validate_database_item(load.fields, item, load.database_path)
            assert list(values) == ['harmonics'] and harmonics.parse_spectrum(values['harmonics'])
            count += 1
    assert count >= 14


def test_a_motor_on_a_drive_can_state_harmonics():
    net = Net()
    net.add(new('element_grid', ref='G1'), 1)
    key = net.add(new('element_transformer', ref='T1', sn_mva=0.1), 1, 2)
    motor = new('element_async_motor_3ph', ref='M1', harmonics='5:30')
    motor.calculate_parameters()
    net.add(motor, 2)
    earthing = net.build()
    net.model.base_elements[key].res_fields = {'loading_percent_max': {'value': 10}}
    values = AnalysisContext(net.model, earthing).harmonics.values(key)
    # 5 kW, 85 % efficiency, power factor 0.8
    assert values['harmonics'][5] == pytest.approx(0.3*5/0.85/0.8/100)
