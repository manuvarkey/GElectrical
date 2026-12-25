"""Line to earth faults of networks fed by generators (ADR 0084), end to end
against hand calculations with the formulas of IEC 60909-0 6.6.1 and 7.5"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder  # noqa: E402
from gelectrical.model.ruleinfo import split_message  # noqa: E402

LV = dict(vn_kv=0.415, sn_mva=1, cos_phi=0.8, xdss_pu=0.12, rdss_ohm=0.0031, x0_pu=0.05, r0_ohm=0.001)
HV = dict(vn_kv=11, sn_mva=2, cos_phi=0.8, xdss_pu=0.12, rdss_ohm=0.5, x0_pu=0.05, r0_ohm=0.2)
NGR = dict(neutral_earthing='Impedance', rn_ohm=15.9, xn_ohm=0.4)
ISOLATED = dict(neutral_earthing='Isolated')
C = {0.415: {'max': 1.05, 'min': 0.95}, 11: {'max': 1.1, 'min': 1.0}}


def _model(tmp_path, generators, extra=()):
    """Generators side by side on one busbar B1. ``extra``: elements below it"""
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.analysis import pipeline
    from gelectrical.model.project import ProjectModel

    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(tmp_path), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        ends = []
        for index, values in enumerate(generators):
            uid = b.insert('element_generator', (96 + 160*index, 40), 0, ref='G%d' % (index + 1), **values)
            ends.append(b.bottom(uid))
        for left, right in zip(ends, ends[1:]):
            runtime.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(left), list(right)]})
        b.chain(ends[0], [('element_busbar', dict(ref='B1', n_btm=1)), *extra])
        runtime.call('project.set_settings', {'values': {'Simulation': {
            'show_impedances': True, 'lv_tol_percent': 6}}})
        path = str(tmp_path / 'generators.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    # Without a grid the load flow has no reference source yet, so the network
    # diagnostics would stop the run
    pipeline.run_analysis(model, pipeline.AnalysisSettings(diagnostics=False, powerflow=False))
    return model


def _node(model, ref='B1'):
    network = model.networkmodel
    ekey = next(k for k, e in network.base_elements.items() if e.fields.get('ref', {}).get('value') == ref)
    return model.powermodel.node_results[network.gnode_element_mapping_inverted[ekey][0]]


def _rule(model, rule_id):
    """``{status: refs}`` of one rule"""
    from gelectrical.analysis import pipeline
    found = {}
    for category, items in pipeline.run_rules_check(model).items():
        for message, _elements in items:
            text = message['message'] if isinstance(message, dict) else message
            if text.startswith(rule_id + ' '):
                found.setdefault(category.rsplit(' - ', 1)[1], set()).update(split_message(text)[1].split(', '))
    return found


def _sequences(g):
    """K_G and the impedances of one generator without its neutral impedance"""
    z_base = g['vn_kv']**2/g['sn_mva']
    k_g = C[g['vn_kv']]['max']/(1 + g['xdss_pu']*math.sqrt(1 - g['cos_phi']**2))
    return (k_g*complex(g['rdss_ohm'], g['xdss_pu']*z_base), k_g*complex(g['r0_ohm'], g['x0_pu']*z_base))


def _ik1(g, n, z_0, case):
    """Ik1 (kA) of ``n`` equal sets with the zero sequence impedance ``z_0`` of the group"""
    z_1 = _sequences(g)[0]/n
    return math.sqrt(3)*C[g['vn_kv']][case]*g['vn_kv']/abs(2*z_1 + z_0)


def _check(model, g, n, z_0, rel=1e-6):
    node = _node(model)
    for case in ('max', 'min'):
        assert node['ikss_ka_1ph_' + case]['value'] == pytest.approx(_ik1(g, n, z_0, case), rel=rel), case
    # The three phase fault is untouched
    ik3 = C[g['vn_kv']]['max']*g['vn_kv']/math.sqrt(3)/abs(_sequences(g)[0]/n)
    assert node['ikss_ka_3ph_max']['value'] == pytest.approx(ik3, rel=1e-6)


def test_single_lv_generator_solidly_earthed(tmp_path):
    model = _model(tmp_path, [LV])
    _check(model, LV, 1, _sequences(LV)[1])
    # About 15 kA, where pandapower's own generator model gives 3 A
    assert _node(model)['ikss_ka_1ph_max']['value'] == pytest.approx(15, abs=0.6)


def test_lv_generators_all_earthed_share_the_zero_sequence_current(tmp_path):
    model = _model(tmp_path, [LV, LV])
    _check(model, LV, 2, _sequences(LV)[1]/2, rel=1e-5)


def test_sync_group_with_one_earthed_neutral(tmp_path):
    """Two sets, one neutral contactor closed: both feed the fault, but the zero
    sequence current flows through the earthed set only"""
    model = _model(tmp_path, [LV, dict(LV, **ISOLATED)])
    # rel: pandapower keeps about 244 Ohm for the isolated neutral
    _check(model, LV, 2, _sequences(LV)[1], rel=2e-4)
    assert _rule(model, 'E-20').get('Passed') == {'G1', 'G2'}
    # One N-PE bond only: not a zone fed by two bonded sources
    assert _rule(model, 'E-03') == {'Passed': {'G1', 'G2'}}


@pytest.mark.parametrize('n', [1, 4])
def test_hv_group_with_one_neutral_resistor(tmp_path, n):
    """The resistor is counted once, whatever the number of sets running"""
    model = _model(tmp_path, [dict(HV, **NGR)] + [dict(HV, **ISOLATED)]*(n - 1))
    _check(model, HV, n, _sequences(HV)[1] + 3*complex(15.9, 0.4), rel=1e-3)
    assert 0.38 < _node(model)['ikss_ka_1ph_max']['value'] < 0.45


def test_generator_out_of_service_feeds_no_fault(tmp_path):
    _check(_model(tmp_path, [LV, dict(LV, in_service=False)]), LV, 1, _sequences(LV)[1])


def test_running_group_without_an_earthed_neutral(tmp_path):
    """The earthed set is switched off: no earth fault current, and E-20 fails"""
    model = _model(tmp_path, [dict(LV, in_service=False), dict(LV, **ISOLATED)])
    assert _node(model)['ikss_ka_1ph_max']['value'] == 0
    assert 'G2' in _rule(model, 'E-20')['Failed']


@pytest.mark.parametrize('values', [dict(x0_pu=0), dict(x0_pu=0, r0_ohm=0), dict(x0_pu=0, **NGR)])
def test_zero_x0_is_used_as_entered(tmp_path, values):
    g = dict(LV, **values)
    z_n = 3*complex(15.9, 0.4) if 'rn_ohm' in values else 0
    _check(_model(tmp_path, [g]), g, 1, _sequences(g)[1] + z_n, rel=1e-5)


def test_isolated_hv_sets_give_no_earth_fault_current_through_a_transformer(tmp_path):
    """A YNyn transformer passes zero sequence current, but the isolated HV
    generators must not carry any: their X0 changes nothing on the LV side"""
    results = []
    for index, x0_pu in enumerate((0.05, 0.2)):
        folder = tmp_path / str(index)
        folder.mkdir()
        model = _model(folder, [dict(HV, x0_pu=x0_pu, **ISOLATED)], extra=[
            ('element_transformer', dict(ref='T1', vn_hv_kv=11, vn_lv_kv=0.433, vector_group='YNyn')),
            ('element_busbar', dict(ref='B2', n_btm=1))])
        assert _node(model)['ikss_ka_1ph_max']['value'] == 0
        assert 'ikss_ka_2nd_min' not in _node(model)
        results.append(_node(model, 'B2')['ikss_ka_1ph_max']['value'])
    assert results[0] == pytest.approx(results[1], rel=1e-9)


def test_it_generator_second_fault(tmp_path):
    """IT: no current for the first fault. The second one takes the loop with the
    source solidly earthed (ADR 0039)"""
    it = dict(earthing_system='IT', imd_provided=True, **ISOLATED)
    model = _model(tmp_path, [dict(LV, **it)])
    node = _node(model)
    assert node['ikss_ka_1ph_max']['value'] == 0
    z_1, z_0 = _sequences(LV)
    expected = C[0.415]['min']*0.415/(2*abs(2*z_1 + z_0)/3)
    assert node['ikss_ka_2nd_min']['value'] == pytest.approx(expected, rel=1e-6)
