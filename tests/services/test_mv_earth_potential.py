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


def _project(tmp_path, return_conductor='Connected at both ends', lv_board_electrode=0, transformer=None):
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
            ('element_transformer', dict(dict(ref='T1', earthing_system='TN-S', re_earth='Electrode', re_ohm=RE),
                                         **(transformer or {}))),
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
    epr = max(node('B2')['epr_v']['value'], node('B2').get('epr_received_v', {'value': 0})['value'])
    assert voltage == pytest.approx(epr)
    expected = 'Passed' if voltage <= limit else 'Failed'
    assert _status(messages, 'Earth potential rise of the earth grid within the permissible touch voltage (E-14)',
                   'T1') == expected
    # E-15: PEN (TN-S neutral) earthed at the substation only: Uf = RE*IE
    u_f, limit, _ = checks[('E-15', 'T1')]
    assert u_f == pytest.approx(epr)


def test_lv_electrodes_share_the_substation_earth(tmp_path):
    """C18 (ADR 0045): with *Linked* earthing the LV PE and the 10 Ohm board
    electrode are in parallel with RE for an HV earth fault. The EPR falls,
    and the board B4 sees RE's potential divided along the PE."""
    from gelectrical.model import earthingrules
    lv_r = 10.0
    network, refs, node, messages = _run(_project(tmp_path, lv_board_electrode=lv_r))
    b2 = node('B2')

    # Closed form: RE' = RE || (Z_ss of the PE of W2 + RA of B4), then the
    # single MV section split of ADR 0038 §2 with RE' in place of RE
    w1 = network.base_elements[refs['W1']].return_path_section(F, RHO, 'max')
    w2 = network.base_elements[refs['W2']].return_path_section(F, RHO, 'max')
    z_lv = w2.z_ss + lv_r
    re_eq = RE*z_lv/(RE + z_lv)
    i_k1 = b2['ikss_ka_1ph_max']['value']
    i_e = (w1.z_ss - w1.z_cs)/(w1.z_ss + re_eq + RB)*i_k1
    assert b2['epr_v']['value'] == pytest.approx(abs(i_e*re_eq)*1000, rel=1e-6)
    # The earth current is the part that flows into RE itself
    assert b2['i_e_ka']['value'] == pytest.approx(abs(i_e*re_eq)/RE, rel=1e-6)

    # The board gets RE's potential divided by its electrode and the PE
    u_b4 = abs(i_e*re_eq*lv_r/z_lv)*1000
    assert node('B4')['uf_v']['value'] == pytest.approx(u_b4, rel=1e-6)

    # E-15 takes the fault voltage at the LV nodes outside the substation:
    # the highest is at the end of W2 (B4 and the load node behind it)
    checks = {(rule[-5:-1], network.base_elements[ekey].fields['ref']['value']): voltage
              for rule, ekey, voltage, _limit, _t_f in earthingrules.epr_checks(network.earthing)}
    assert checks[('E-15', 'T1')] == pytest.approx(u_b4, rel=1e-6)
    assert checks[('E-15', 'T1')] < b2['epr_v']['value']


def test_stress_voltage_rule(tmp_path):
    """E-22 (ADR 0045): TN-a gives U1 = U2 = U0; TT-a gives U2 = R*IE + U0;
    a *Separate* neutral gives U1 = R*IE + U0. Limit U0 + 1200 V up to 5 s."""
    import math
    from gelectrical.model import earthingrules
    u0 = 415/math.sqrt(3)

    runs = []

    def stress(**kwargs):
        # One folder per run (a dict in a folder name is refused on Windows)
        runs.append(kwargs)
        model = _project(tmp_path / str(len(runs)), **kwargs)
        network, refs, node, messages = _run(model)
        checks = {network.base_elements[ekey].fields['ref']['value']: (u_1, u_2, limit, t_f)
                  for ekey, u_1, u_2, limit, t_f in earthingrules.stress_checks(network.earthing)}
        b2 = node('B2')
        epr = max(b2['epr_v']['value'], b2.get('epr_received_v', {'value': 0})['value'])
        return checks['T1'], epr, messages

    (u_1, u_2, limit, t_f), _epr, messages = stress()
    assert (u_1, u_2) == (pytest.approx(u0), pytest.approx(u0))
    assert t_f == 5
    assert limit == pytest.approx(u0 + 1200)
    assert _status(messages, earthingrules.E22, 'T1') == 'Passed'

    (u_1, u_2, limit, _t_f), epr, _ = stress(transformer=dict(earthing_system='TT'))
    assert u_1 == pytest.approx(u0)
    assert u_2 == pytest.approx(epr + u0)

    (u_1, u_2, limit, _t_f), epr, _ = stress(transformer=dict(neutral_body='Separate', rb_earth='Electrode',
                                                               rb_ohm=5))
    assert u_1 == pytest.approx(epr + u0)
    assert u_2 == pytest.approx(u0)


def test_transformer_results(tmp_path):
    """Uf, UTp, U1, U2 and the HV share on the transformer (ADR 0045);
    no HV share on the LV nodes; UE and IE shown where applicable, 0 included"""
    from gelectrical.model import earthingrules
    network, refs, node, _ = _run(_project(tmp_path, lv_board_electrode=10))
    res = network.base_elements[refs['T1']].res_fields
    checks = {rule[-5:-1]: (voltage, limit) for rule, ekey, voltage, limit, _t_f
              in earthingrules.epr_checks(network.earthing) if ekey == refs['T1']}
    assert (res['uf_v']['value'], res['u_tp_v']['value']) == pytest.approx(checks['E-15'])
    _ekey, u_1, u_2, limit, _t_f = earthingrules.stress_checks(network.earthing)[0]
    assert (res['u1_v']['value'], res['u2_v']['value'], res['u12_limit_v']['value']) == pytest.approx((u_1, u_2, limit))
    assert res['lg_hv_factor']['value'] == pytest.approx(3**-0.5)
    assert res['uf_v']['tooltip']
    b3 = node('B3')
    assert 'lg_hv_factor' not in b3
    # A fault at the transformer LV board returns through the neutral only:
    # the electrode RE there carries no current, shown as 0
    assert b3['epr_v']['value'] == pytest.approx(0, abs=1e-6)
    assert b3['i_e_ka']['value'] == pytest.approx(0, abs=1e-9)
    assert b3['uf_v']['caption'] == 'Uf'
