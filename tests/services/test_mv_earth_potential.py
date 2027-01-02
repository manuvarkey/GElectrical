"""MV return path and earth potential rise (ADR 0038 step 2), end to end"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb  # noqa: E402
from gelectrical.model.ruleinfo import split_message  # noqa: E402

TREFOIL = 'UG cable - \n1 core with screen\nTrefoil'
F = 50
RHO = 100
RE = 1.0   # substation earth grid
RB = 0.5   # source substation earth grid


def _electrode(r):
    """Busbar fields of a local electrode (none for 0)"""
    return {'earth_electrode': 'Local electrode', 'r_electrode': r} if r else {}


def _project(tmp_path, return_conductor='Connected at both ends', lv_board_electrode=0, transformer=None, grid=None,
             lv_busbar=True):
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
            ('element_grid', dict(dict(ref='G1', neutral_earthing='Electrode', rb_ohm=RB), **(grid or {}))),
            ('element_busbar', dict(ref='B1', n_btm=1)),
            ('element_line_custom', dict(ref='W1', laying_type=TREFOIL, conductor_material='Copper',
                                         conductor_cross_section=240, dims_dia=18.4, dims_d=0.045,
                                         screen_dia=42, screen_cross_section=25, return_conductor=return_conductor, length_km=2)),
            ('element_busbar', dict(ref='B2', n_btm=1)),
            # The substation earth RE is entered on the transformer: it earths
            # the HV node B2 and, linked, the LV neutral
            ('element_transformer', dict(dict(ref='T1', earthing_system='TN-S', re_earth='Electrode', re_ohm=RE),
                                         **(transformer or {}))),
            *([('element_busbar', dict(ref='B3', n_btm=1))] if lv_busbar else []),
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
        # The node of an element, by reference, or a node number
        gnode = network.element_nodes(refs[ref])[0] if ref in refs else ref
        return model.results.node_results[gnode]
    return network, refs, node, messages


def _hv_fault_checks(network):
    """``{(rule number, reference): (voltage, limit, tF)}`` of E-14 and E-15"""
    study = network.project.analysis.hv_faults
    return {(rule, network.base_elements[ekey].fields['ref']['value']): check[:3]
            for rule, checks in (('E-14', study.ue_by_element), ('E-15', study.uf_by_element))
            for ekey, check in checks.items()}


def _status(messages, caption, ref):
    for category, items in messages.items():
        for message, _elements in items:
            text = message['message'] if isinstance(message, dict) else message
            head, refs = split_message(text)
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
    checks = _hv_fault_checks(network)
    # No protective device upstream: the earth fault clearing time of the
    # grid (3 s for a new grid, ADR 0064); UE permissible is UTp, no touch
    # voltage measures assumed (ADR 0062), on the electrode holder and the
    # busbar, with the time it is read for
    voltage, limit, t_f = checks[('E-14', 'T1')]
    assert t_f == 3
    assert node('B2')['ue_limit_t_s']['value'] == 3
    assert node('B2')['ue_limit_basis']['value'].endswith('no protective device upstream, clearing time of grid G1')
    assert limit == pytest.approx(standards.permissible_touch_voltage(3))
    assert checks[('E-14', 'B2')] == checks[('E-14', 'T1')]
    assert node('B2')['ue_limit_v']['value'] == pytest.approx(limit)
    epr = max(node('B2')['epr_v']['value'], node('B2').get('epr_received_v', {'value': 0})['value'])
    assert voltage == pytest.approx(epr)
    expected = 'Passed' if voltage <= limit else 'Failed'
    assert _status(messages, earthingrules.E14, 'T1') == expected
    # E-15: PEN (TN-S neutral) earthed at the substation only: Uf = RE*IE
    # on the board outside; the transformer carries no copy
    u_f, limit, _ = checks[('E-15', 'B4')]
    assert u_f == pytest.approx(epr)
    assert ('E-15', 'T1') not in checks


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

    # A fault at the grid bus B1 (grid fault place, ADR 0066) sends part of
    # its current along W1's screen to RE: the current divides between RB and
    # the screen with RE' behind it, and B4 again gets RE's potential divided
    w1_max = network.base_elements[refs['W1']].return_path_section(F, RHO, 'max')
    i_screen = node('B1')['ikss_ka_1ph_max']['value']*RB/(RB + w1_max.z_ss + re_eq)
    u_b4_grid = abs(i_screen*re_eq*lv_r/z_lv)*1000
    # The board shows the higher of the two
    assert node('B4')['uf_v']['value'] == pytest.approx(max(u_b4, u_b4_grid), rel=1e-6)

    # E-15 checks each HV fault against the limit for its own duration and
    # reports the one with the least margin, so its voltage is one of the two
    u_f, _limit, _t_f = _hv_fault_checks(network)[('E-15', 'B4')]
    assert u_f in (pytest.approx(u_b4, rel=1e-6), pytest.approx(u_b4_grid, rel=1e-6))


def test_stress_voltage_rule(tmp_path):
    """E-22 on the LV busbars (ADR 0062): U1 on B3 in the substation, U2 on
    the board B4. TN-a gives U0 on both; a *Separate* neutral gives U1 =
    R*IE + U0 (Table 44.A1, TN-b). Limit U0 + 1200 V up to 5 s."""
    import math
    from gelectrical.model import earthingrules
    u0 = 415/math.sqrt(3)

    runs = []

    def stress(**kwargs):
        # One folder per run (a dict in a folder name is refused on Windows)
        runs.append(kwargs)
        model = _project(tmp_path / str(len(runs)), **kwargs)
        network, refs, node, messages = _run(model)
        checks = {network.base_elements[ekey].fields['ref']['value']: (inside, us)
                  for ekey, _gnode, inside, _uf, us in network.project.analysis.hv_faults.boards
                  if ekey is not None}
        b2 = node('B2')
        epr = max(b2['epr_v']['value'], b2.get('epr_received_v', {'value': 0})['value'])
        return checks, epr, messages, node

    checks, _epr, messages, node = stress()
    assert checks['B3'][0] and not checks['B4'][0]
    (u_1, limit, t_f, _basis), (u_2, _limit, _t_f, _basis2) = checks['B3'][1], checks['B4'][1]
    assert (u_1, u_2) == (pytest.approx(u0), pytest.approx(u0))
    assert t_f == 3
    assert limit == pytest.approx(u0 + 1200)
    assert _status(messages, earthingrules.E22, 'B3') == 'Passed'
    assert _status(messages, earthingrules.E22, 'B4') == 'Passed'
    # U1 in the substation, U2 elsewhere; one limit caption on both
    assert node('B3')['u1_v']['value'] == pytest.approx(u0) and 'u2_v' not in node('B3')
    assert node('B4')['u2_v']['value'] == pytest.approx(u0) and 'u1_v' not in node('B4')
    assert node('B4')['u12_limit_v']['caption'] == 'U1/U2 permissible'

    checks, epr, messages, _node = stress(transformer=dict(neutral_body='Separate', rb_earth='Electrode', rb_ohm=5))
    assert checks['B3'][1][0] == pytest.approx(epr + u0)
    assert checks['B4'][1][0] == pytest.approx(u0)
    assert _status(messages, earthingrules.E22, 'B3') == 'Failed'


def test_transformer_results(tmp_path):
    """The transformer shows only the HV share of an LV fault; U1 and
    U1/U2 permissible are on its LV node and substation busbar, each limit
    with its fault duration (ADR 0064); no HV share on the LV nodes; UE
    and IE shown where applicable, 0 included"""
    network, refs, node, _ = _run(_project(tmp_path, lv_board_electrode=10))
    res = network.base_elements[refs['T1']].res_fields
    assert not {'uf_v', 'u_tp_v', 'u2_v', 'u1_v', 'u12_limit_v'} & set(res)
    assert res['lg_hv_factor']['value'] == pytest.approx(3**-0.5)
    lv_node = network.element_nodes(refs['T1'])[1]
    lv = node(lv_node)
    assert lv['u1_v']['value'] == pytest.approx(node('B3')['u1_v']['value'])
    assert lv['u12_limit_v']['value'] == pytest.approx(node('B3')['u12_limit_v']['value'])
    assert node('B3')['u12_limit_t_s']['value'] == node('B2')['ue_limit_t_s']['value']
    assert node('B3')['u12_limit_basis']['caption'] == 'tF basis (U1/U2 permissible)'
    b3 = node('B3')
    assert 'lg_hv_factor' not in b3
    # UE, IE and r are HV results; the LV substation board shows U1 only
    assert not {'epr_v', 'i_e_ka', 'r_reduction', 'uf_v', 'u2_v'} & set(b3)
    assert b3['u1_v']['caption'] == 'U1'
    # The HV busbar shows UE, IE, r and UE permissible
    assert {'epr_v', 'i_e_ka', 'r_reduction', 'ue_limit_v'} <= set(node('B2'))


@pytest.mark.parametrize('system', ['Default', 'TT'])
def test_grid_bus_earth_fault_returns_through_the_grid_neutral_earth(tmp_path, system):
    """ADR 0060: the grid bus stands for the utility substation, so a fault
    there returns through the grid's own neutral earth RB whatever earthing
    system the grid gives downstream: Ik1 = sqrt(3)*c*Un/|2*Z1 + Z0 + 3*RB|.
    W1's screen is not connected here, so no conductor leaving the bus takes
    a share (with one, see tests/services/test_fault_places.py, ADR 0066)."""
    import math
    model = _project(tmp_path, return_conductor='Not connected')
    if system != 'Default':
        grid = next(e for e in model.drawing_models[0].elements if e.code == 'element_grid')
        grid.set_text_field_value('earthing_system', system)
    network, refs, node, _ = _run(model)
    g = network.base_elements[refs['G1']].fields
    c, u_n = 1.1, g['vn_kv']['value']*1000
    z_1 = c*u_n**2/(g['s_sc_max_mva']['value']*1e6)
    x_1 = z_1/math.sqrt(1 + g['rx_max']['value']**2)
    x_0 = g['x0x_max']['value']*x_1
    z1 = complex(g['rx_max']['value']*x_1, x_1)
    z0 = complex(g['r0x0_max']['value']*x_0, x_0)
    i_k1 = math.sqrt(3)*c*u_n/abs(2*z1 + z0 + 3*RB)/1000
    b1 = node('B1')
    assert b1['ikss_ka_1ph_max']['value'] == pytest.approx(i_k1, rel=1e-3)
    # The whole fault current flows through RB: UE = Ik1*RB
    assert b1['epr_v']['value'] == pytest.approx(i_k1*1000*RB, rel=1e-3)
    assert b1['ue_limit_v']['value'] > 0


@pytest.mark.parametrize('clear_time', [0, 0.5])
def test_grid_clearing_time_sets_the_hv_fault_duration(tmp_path, clear_time):
    """ADR 0064: with no protective device upstream, an HV fault lasts the
    grid's earth fault clearing time; 0 (not given, as in stored projects)
    falls back to the maximum disconnection time of the rules check"""
    from gelectrical.core import standards
    network, refs, node, _ = _run(_project(tmp_path, grid=dict(fault_clear_time=clear_time)))
    b2 = node('B2')
    expected = clear_time or 5
    assert b2['ue_limit_t_s']['value'] == expected
    assert b2['ue_limit_v']['value'] == pytest.approx(standards.permissible_touch_voltage(expected))
    basis = b2['ue_limit_basis']['value']
    assert basis.startswith('Earth fault at B2')
    assert basis.endswith('clearing time of grid G1' if clear_time else 'maximum disconnection time')
    # The LV limits read for the same fault show the same time
    assert node('B3')['u12_limit_t_s']['value'] == expected


def test_disconnection_time_of_lines_and_loads(tmp_path):
    """ADR 0064: the disconnection time is the upstream device's clearing
    time at Ik min, as rules P-01 and P-02 take it, shown with the limit"""
    from gelectrical.core.protection import releases
    from gelectrical.model.protectionduty import Releases
    model = _project(tmp_path)
    network, refs, node, messages = _run(model)
    disconnection = network.project.analysis.disconnection
    for line, device in (('W2', 'Q1'), ('X1', 'Q2')):
        res = network.base_elements[refs[line]].res_fields
        # The time limit is for the fault to earth (ADR 0091), here the smallest one
        (fault,) = disconnection.faults(refs[line]).values()
        assert fault.kind == 'L-G'
        i_ka = fault.i_ka
        expected = max(Releases(releases(network.base_elements[refs[device]])).get_time(i_ka*1000))
        assert res['disc_time']['value'] == pytest.approx(expected)
        assert res['disc_time_from']['value'] == 'Ik min %.3f kA, cleared by %s' % (i_ka, device)
        rule = earthingrules_disc(line)
        passed = res['disc_time']['value'] < res['disc_time_limit']['value']
        assert _status(messages, rule, line) == ('Passed' if passed else 'Failed')


def earthingrules_disc(ref):
    from gelectrical.model import rulescheck
    return rulescheck.DISC_LOAD if ref.startswith('X') else rulescheck.DISC_LINE


def test_substation_without_lv_busbar_reports_e22_on_the_transformer(tmp_path):
    """C70: with no busbar at the transformer's LV side, U1 shows on its LV
    node and rule E-22 reports it on the transformer"""
    from gelectrical.model import earthingrules
    network, refs, node, messages = _run(_project(tmp_path, lv_busbar=False,
                                                  transformer=dict(neutral_body='Separate', rb_earth='Electrode',
                                                                   rb_ohm=5)))
    lv = node(network.element_nodes(refs['T1'])[1])
    u_1, limit = lv['u1_v']['value'], lv['u12_limit_v']['value']
    assert _status(messages, earthingrules.E22, 'T1') == ('Passed' if u_1 <= limit else 'Failed')
    assert _status(messages, earthingrules.E22, 'T1') is not None


def test_substation_with_lv_busbar_reports_e22_on_the_busbar_only(tmp_path):
    """C70: where a busbar of the substation already shows the worst U1, the
    transformer gets no E-22 entry of its own"""
    from gelectrical.model import earthingrules
    _network, _refs, _node, messages = _run(_project(tmp_path))
    assert _status(messages, earthingrules.E22, 'B3') is not None
    assert _status(messages, earthingrules.E22, 'T1') is None
