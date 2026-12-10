"""MV return path and earth potential rise (ADR 0038 step 2), end to end"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb  # noqa: E402

TREFOIL = 'UG cable - \n1 core with screen\nTrefoil'
F = 50
RHO = 100
RE = 1.0   # substation earth grid
RB = 0.5   # source substation earth grid


def _electrode(r):
    """Busbar fields of a local electrode (none for 0)"""
    return {'earth_electrode': 'Local electrode', 'r_electrode': r} if r else {}


def _project(tmp_path, return_conductor='Connected at both ends', lv_board_electrode=0):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    tmp_path.mkdir(parents=True, exist_ok=True)
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(tmp_path), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        b.chain((96, 40), [
            ('element_grid', dict(ref='G1', neutral_earthing='Electrode', rb_ohm=RB)),
            ('element_busbar', dict(ref='B1', n_btm=1)),
            ('element_line_custom', dict(ref='W1', laying_type=TREFOIL, conductor_material='Copper',
                                         conductor_cross_section=240, dims_dia=18.4, dims_d=0.045,
                                         screen_dia=42, screen_cross_section=25, return_conductor=return_conductor, length_km=2)),
            ('element_busbar', dict(ref='B2', n_btm=1)),
            # The substation earth RE is entered on the transformer: it earths
            # the HV node B2 and, linked, the LV neutral
            ('element_transformer', dict(ref='T1', earthing_system='TN-S', re_earth='Electrode', re_ohm=RE)),
            ('element_busbar', dict(ref='B3', n_btm=1)),
            mcb('Q1', 63, poles='TPN'),
            cable('W2', 16, cpe='As an additional core\nin cable/ conduit', cpe_cross_section=16),
            ('element_busbar', dict(ref='B4', n_btm=1, **_electrode(lv_board_electrode))),
            mcb('Q2', 16),
            ('element_load', dict(ref='X1', sn_kva=5)),
        ])
        sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
        runtime.call('project.set_settings', {'values': {'Simulation': sim}})
        path = str(tmp_path / 'mv.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    return model


def _run(model):
    from gelectrical.analysis import pipeline
    pipeline.run_analysis(model)
    messages = pipeline.run_rules_check(model)
    network = model.networkmodel
    refs = {e.fields['ref']['value']: k for k, e in network.base_elements.items() if 'ref' in e.fields}

    def node(ref):
        return model.powermodel.node_results[network.gnode_element_mapping_inverted[refs[ref]][0]]
    return network, refs, node, messages


def _status(messages, caption, ref):
    for category, items in messages.items():
        for message, _elements in items:
            text = message['message'] if isinstance(message, dict) else message
            head, refs = text.split('\nElements: ')
            if head == caption and ref in refs.split(', '):
                return category.rsplit(' - ', 1)[1]
    return None


def test_screens_carry_most_of_the_return_current(tmp_path):
    network, refs, node, _ = _run(_project(tmp_path))
    b2 = node('B2')
    assert b2['lg_return_path']['value'] == 'Return path model'
    # Closed form of one section (ADR 0038 §2): I_E/I = (Z_ss - Z_cs)/(Z_ss + RE + RB)
    section = network.base_elements[refs['W1']].return_path_section(F, RHO, 'max')
    ratio = abs((section.z_ss - section.z_cs)/(section.z_ss + RE + RB))
    i_k1 = b2['ikss_ka_1ph_max']['value']
    assert b2['i_e_ka']['value'] == pytest.approx(ratio*i_k1, rel=1e-6)
    assert b2['epr_v']['value'] == pytest.approx(ratio*i_k1*1000*RE, rel=1e-6)
    assert ratio < 0.5
    # The source grid receives the earth current through RB
    assert node('B1')['epr_received_v']['value'] == pytest.approx(ratio*i_k1*1000*RB, rel=1e-6)


def test_single_point_bonding_returns_through_earth(tmp_path):
    _network, _refs, node, _ = _run(_project(tmp_path, return_conductor='Not connected'))
    b2 = node('B2')
    # The whole fault current flows through RE and RB
    assert b2['i_e_ka']['value'] == pytest.approx(b2['ikss_ka_1ph_max']['value'], rel=1e-6)
    assert b2['epr_v']['value'] == pytest.approx(b2['ikss_ka_1ph_max']['value']*1000*RE, rel=1e-6)


def test_epr_rules(tmp_path):
    from gelectrical.core import standards
    from gelectrical.model import earthingrules
    model = _project(tmp_path)
    network, refs, node, messages = _run(model)
    checks = {(rule[-5:-1], network.base_elements[ekey].fields['ref']['value']): (voltage, limit, t_f)
              for rule, ekey, voltage, limit, t_f in earthingrules.epr_checks(network.earthing)}
    # No protective device upstream: maximum disconnection time (5 s)
    voltage, limit, t_f = checks[('E-14', 'T1')]
    assert t_f == 5
    assert limit == pytest.approx(standards.permissible_touch_voltage(5))
    epr = max(node('B2')['epr_v']['value'], node('B2')['epr_received_v']['value'])
    assert voltage == pytest.approx(epr)
    expected = 'Passed' if voltage <= limit else 'Failed'
    assert _status(messages, 'Earth potential rise of the earth grid within the permissible touch voltage (E-14)',
                   'T1') == expected
    # E-15: PEN (TN-S neutral) earthed at the substation only: Uf = RE*IE
    u_f, limit, _ = checks[('E-15', 'T1')]
    assert u_f == pytest.approx(epr)


def test_epr_rule_e15_with_multiple_neutral_earthing(tmp_path):
    from gelectrical.model import earthingrules
    network, refs, node, _ = _run(_project(tmp_path, lv_board_electrode=10))
    checks = {(rule[-5:-1], network.base_elements[ekey].fields['ref']['value']): voltage
              for rule, ekey, voltage, _limit, _t_f in earthingrules.epr_checks(network.earthing)}
    epr = max(node('B2')['epr_v']['value'], node('B2')['epr_received_v']['value'])
    assert checks[('E-15', 'T1')] == pytest.approx(0.5*epr)
