"""TT board fed from a TN system (ADR 0046), end to end.

The network: an 11 kV grid and screened cable feed transformer T1, whose
substation earth RE (1 Ohm) also earths the LV neutral (*Linked*). The
main board B3 is TN. Cable W2 feeds the sub-board B4, which is TT with its
own 10 Ohm electrode. Checked here:

* the return conductor of W2 connected at one end only (source end, load
  end), and the line disconnection check that follows from it;
* E-22 on the TT board: its neutral rises with RE in an HV earth fault;
* E-15 on each TN board outside the substation, and no E-15 when there
  is none;
* E-26: an RCD at the source end of the TT board's incoming cable.
"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb, rcd  # noqa: E402
from gelectrical.model import hvfaultchecks, rulescheck  # noqa: E402
from gelectrical.model.ruleinfo import split_message  # noqa: E402

TREFOIL = 'UG cable - \n1 core with screen\nTrefoil'
RE = 1.0
RA = 10.0
U0 = 415/math.sqrt(3)
LINE_RULE = rulescheck.DISC_LINE


def _project(tmp_path, armour='Not connected', tn_board=False, pen_split=False, system='TN-S', board_on_re=False,
             source_rcd=False):
    """Build the network. ``tn_board`` adds a TN sub-board B5 on a second
    feeder of B3; ``board_on_re`` puts its exposed parts on T1's substation
    earth RE in place of its own electrode. ``pen_split`` feeds W2 from B6,
    a TN-C-S board at the end of the PEN cable W0 (T1 then TN-C).
    ``source_rcd`` makes Q1, at the source end of W2, a 300 mA RCBO."""
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    tmp_path.mkdir(parents=True, exist_ok=True)
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(tmp_path), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        # Step 1: supply, transformer and main board B3
        _point, uids = b.chain((96, 40), [
            ('element_grid', dict(ref='G1', neutral_earthing='Electrode', rb_ohm=0.5)),
            ('element_busbar', dict(ref='B1', n_btm=1)),
            ('element_line_custom', dict(ref='W1', laying_type=TREFOIL, conductor_material='Copper',
                                         conductor_cross_section=240, dims_dia=18.4, dims_d=0.045,
                                         screen_dia=42, screen_cross_section=25, length_km=2)),
            ('element_busbar', dict(ref='B2', n_btm=1)),
            ('element_transformer', dict(ref='T1', earthing_system=system, re_earth='Electrode', re_ohm=RE)),
            ('element_busbar', dict(ref='B3', n_btm=2)),
        ])
        b3 = uids[-1]
        # Step 2: the TT sub-board B4, through the TN-C-S board B6 if asked
        feeder = [rcd('Q1', 'RCBO', 0.3, 63, poles='TPN') if source_rcd else mcb('Q1', 63, poles='TPN')]
        if pen_split:
            feeder += [cable('W0', 25, cpe='Neutral'),
                       ('element_busbar', dict(ref='B6', n_btm=1, earthing_system='TN-C-S',
                                               earth_electrode='Local electrode', r_electrode=5)),
                       mcb('Q5', 63, poles='TPN')]
        feeder += [cable('W2', 16, cpe='Cable armour', armour_material='Steel', armour_cross_section=44, return_conductor=armour),
                   ('element_busbar', dict(ref='B4', n_btm=1, earthing_system='TT',
                                           earth_electrode='Local electrode', r_electrode=RA)),
                   mcb('Q2', 16),
                   ('element_load', dict(ref='X1', sn_kva=5))]
        b.chain(b.bottom(b3, 0), feeder)
        # Step 3: a TN sub-board B5 on the second feeder
        if tn_board:
            _end, sub = b.chain(b.bottom(b3, 1), [
                mcb('Q3', 32, poles='TPN'),
                cable('W3', 10, cpe='As an additional core\nin cable/ conduit', cpe_cross_section=10),
                ('element_busbar', dict(ref='B5', n_btm=1, earth_electrode='Local electrode', r_electrode=20)),
                mcb('Q4', 16),
                ('element_load', dict(ref='X2', sn_kva=5)),
            ])
            if board_on_re:
                listed = runtime.call('earthnetworks.get')
                re_uid = next(item['uid'] for item in listed
                              if item['name'].startswith('RE T1') and item['r_earth'] == RE)
                runtime.call('drawing.set_fields', {'uids': [sub[2]], 'values': {'earth_network': re_uid}})
        sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
        runtime.call('project.set_settings', {'values': {'Simulation': sim}})
        path = str(tmp_path / 'tntt.gepro')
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

    def gnode(ref):
        return network.gnode_element_mapping_inverted[refs[ref]][0]

    def res(ref):
        return network.base_elements[refs[ref]].res_fields
    return network, refs, gnode, res, messages


def _status(messages, caption, ref):
    for category, items in messages.items():
        for message, _elements in items:
            text = message['message'] if isinstance(message, dict) else message
            head, refs = split_message(text)
            if head == caption and ref in refs.split(', '):
                return category.rsplit(' - ', 1)[1]
    return None


@pytest.fixture(scope='module')
def runs(tmp_path_factory):
    """One analysed project for each armour connection of W2"""
    results = {}
    for index, armour in enumerate(('Not connected', 'Connected at source end only', 'Connected at load end only')):
        results[armour] = (_project(tmp_path_factory.mktemp('armour%d' % index), armour=armour),)
        results[armour] += _run(results[armour][0])
    return results


def test_one_end_armour_leaves_the_node_results_alone(runs):
    """An armour open at one end floats for faults at the nodes: every node
    result is the same as with the armour not connected"""
    base = runs['Not connected'][0].results.node_results
    keys = ('ikss_ka_1ph_max', 'ikss_ka_1ph_min', 'epr_v', 'uf_v', 'epr_received_v')
    for armour in ('Connected at source end only', 'Connected at load end only'):
        nodes = runs[armour][0].results.node_results
        for node, values in base.items():
            for key in keys:
                if key in values:
                    assert nodes[node][key]['value'] == pytest.approx(values[key]['value'], rel=1e-9), (armour, key)


def test_armour_at_source_end_clears_a_fault_onto_it(runs):
    """Source end only: a fault onto the armour is a TN loop through it
    (closed form: corrected loop at B3 plus the metallic loop of W2), and
    the 63 A MCB clears it in time"""
    from gelectrical.model.powerengine.shortcircuit import voltage_factors
    model, network, refs, gnode, res, messages = runs['Connected at source end only']
    w2 = network.base_elements[refs['W2']]
    earth_fault = model.power_networks.earth_fault
    bus, sc = earth_fault.buses[gnode('B3')], earth_fault.net
    # The last pandapower run is the minimum case
    z_1 = complex(sc.res_bus_sc.rk_ohm[bus], sc.res_bus_sc.xk_ohm[bus])
    z_0 = complex(sc.res_bus_sc.rk0_ohm[bus], sc.res_bus_sc.xk0_ohm[bus]) + (
        model.results.earth_faults.corrections[gnode('B3')]['min'])
    loop = (2*z_1 + z_0)/3 + w2.metallic_loop_impedance('min')
    expected = voltage_factors(0.415, 6)[1]*0.415/math.sqrt(3)/abs(loop)
    assert res('W2')['ikss_ka_1ph_ret_min']['value'] == pytest.approx(expected, rel=1e-9)
    assert network.project.analysis.earthing.line_faults[refs['W2']][1] == pytest.approx(expected, rel=1e-9)
    # About 1 kA: close to the board fault with the armour connected at both
    # ends, and far above the 21 A that returns through RA when it is open
    open_fault = runs['Not connected'][0].results.node_results[gnode('B4')]['ikss_ka_1ph_min']['value']
    assert 0.9 < expected < 1.2
    assert expected > 40*open_fault
    assert _status(messages, LINE_RULE, 'W2') == 'Passed'


def test_armour_at_load_end_needs_an_rcd_at_the_source(runs):
    """Load end only, or not connected: a fault onto the armour returns
    through RA and RE (about 23 A); the 63 A MCB cannot clear it"""
    for armour in ('Connected at load end only', 'Not connected'):
        _model, network, refs, _gnode, res, messages = runs[armour]
        assert 'ikss_ka_1ph_ret_min' not in res('W2')
        assert refs['W2'] not in network.project.analysis.earthing.line_faults
        assert _status(messages, LINE_RULE, 'W2') == 'Failed'


def test_tt_board_insulation_stress(runs):
    """E-22 on the TT board B4: its TN-S neutral sits at the voltage of the
    star point, which an HV earth fault raises with RE. U2 = that voltage +
    U0 (about 1793 + 240 V) is above U0 + 1200 V, so it fails. The
    transformer itself (TN-a) keeps U1 = U2 = U0."""
    from gelectrical.core import standards
    from gelectrical.model import earthingrules
    model, network, refs, gnode, res, messages = runs['Not connected']
    earthing = network.project.analysis.earthing
    checks = {network.base_elements[ekey].fields['ref']['value']: us
              for ekey, _gnode, _inside, _uf, us in network.project.analysis.hv_faults.boards if ekey is not None}
    u_2, limit, t_f, _basis = checks['B4']
    # Faults at B2 (the HV side of T1) and at B1 (the grid bus). The fault at
    # B1 enters the substation earth of the grid; W1's screen, connected at
    # both ends, takes the share RB/(RB + Z_ss + RE) of it to RE (ADR 0066)
    neutral = earthing.transferred_by_fault[gnode('B3')]
    w1 = network.base_elements[refs['W1']].return_path_section(50, 100, 'max')
    i_b1 = model.results.node_results[gnode('B1')]['ikss_ka_1ph_max']['value']
    assert neutral[gnode('B1')] == pytest.approx(abs(i_b1*0.5/(0.5 + w1.z_ss + RE))*RE*1000, rel=1e-9)
    assert neutral[gnode('B2')] + U0 == pytest.approx(2033, abs=1)
    # E-22 checks each fault against the limit for its own duration and
    # keeps the one with the least margin
    assert u_2 in (pytest.approx(neutral[gnode('B1')] + U0, rel=1e-9),
                   pytest.approx(neutral[gnode('B2')] + U0, rel=1e-9))
    assert limit == pytest.approx(standards.permissible_stress_voltage(t_f, U0))
    assert res('B4')['u2_v']['value'] == pytest.approx(u_2)
    assert res('B4')['u12_limit_v']['value'] == pytest.approx(limit)
    assert _status(messages, earthingrules.E22, 'B4') == 'Failed'
    # The substation board B3 (TN-a) has U1 = U0; the transformer shows none
    assert checks['B3'][0] == pytest.approx(U0)
    assert _status(messages, earthingrules.E22, 'B3') == 'Passed'
    assert res('B3')['u1_v']['value'] == pytest.approx(U0)
    assert 'u2_v' not in res('T1')


def test_no_e15_without_tn_boards_outside_the_substation(runs):
    """The only TN board is B3, inside the substation (E-14 covers it): the
    transformer has no E-15 entry, where it used to fall back to the
    voltage of RE. The TT board B4 outside gets its own (ADR 0062)."""
    from gelectrical.model import earthingrules
    _model, network, refs, _gnode, res, messages = runs['Not connected']
    assert set(network.project.analysis.hv_faults.uf_by_element) == {refs['B4']}
    assert _status(messages, earthingrules.E15, 'T1') is None
    assert _status(messages, earthingrules.E15, 'B3') is None
    assert 'u_tp_v' not in res('T1')
    assert 'uf_v' not in res('B3')


def test_e15_on_each_tn_board(tmp_path):
    """A TN board B5 outside the substation gets E-15 with its own Uf; the
    transformer has no E-15 entry or Uf of its own (each board shows its
    own, ADR 0062); the TT board B4 is checked too"""
    from gelectrical.core import standards
    from gelectrical.model import earthingrules
    network, refs, gnode, res, messages = _run(_project(tmp_path, tn_board=True))
    earthing = network.project.analysis.earthing
    checks = {network.base_elements[ekey].fields['ref']['value']: check
              for ekey, check in network.project.analysis.hv_faults.uf_by_element.items()}
    assert set(checks) == {'B4', 'B5'}
    u_f, limit, t_f, _basis = checks['B5']
    assert u_f == pytest.approx(earthing.transferred[gnode('B5')], rel=1e-9)
    # The board's electrode and the PE of W3 lower its voltage below RE's
    assert u_f < earthing.transferred[gnode('B3')]
    assert limit == pytest.approx(standards.permissible_touch_voltage(t_f))
    assert res('B5')['u_tp_v']['value'] == pytest.approx(limit)
    assert _status(messages, earthingrules.E15, 'T1') is None
    assert not {'uf_v', 'u_tp_v'} & set(res('T1'))
    expected = 'Passed' if u_f <= limit else 'Failed'
    assert _status(messages, earthingrules.E15, 'B5') == expected
    # The TT board B4 is checked too, on its own electrode (ADR 0062)
    assert _status(messages, earthingrules.E15, 'B4') == 'Passed'


def test_no_e15_on_a_tn_board_on_the_substation_earth(tmp_path):
    """B5 is fed by a cable but its exposed parts are on RE (ADR 0047
    phase 3): it is inside the substation earth, rises with it and is
    covered by E-14, so E-15 has no entry for it or for T1"""
    from gelectrical.model import earthingrules
    network, refs, gnode, res, messages = _run(_project(tmp_path, tn_board=True, board_on_re=True))
    assert not {refs['B5'], refs['T1']} & set(network.project.analysis.hv_faults.uf_by_element)
    assert next(board for board in network.project.analysis.hv_faults.boards if board.ekey == refs['B5']).inside
    assert _status(messages, earthingrules.E15, 'B5') is None
    assert _status(messages, earthingrules.E15, 'T1') is None


def test_tt_board_neutral_after_a_pen_split(tmp_path):
    """TN-C-S: the neutral of B4 is the PEN of W0 up to B6, where it splits.
    The neutral keeps the PEN voltage at B6, which B6's electrode holds
    below the voltage at B3."""
    from gelectrical.model import earthingrules
    network, refs, gnode, res, messages = _run(_project(tmp_path, pen_split=True, system='TN-C'))
    earthing = network.project.analysis.earthing
    graph = network.graph_with_status
    zone = earthing.zones[earthing.node_zone[gnode('B4')]]['nodes']
    assert hvfaultchecks._neutral_node(network, graph, zone, gnode('B4'), gnode('B3')) == gnode('B6')
    checks = {ekey: us for ekey, _gnode, _inside, _uf, us in network.project.analysis.hv_faults.boards}
    u_2 = checks[refs['B4']][0]
    assert u_2 == pytest.approx(earthing.transferred[gnode('B6')] + U0, rel=1e-9)
    assert earthing.transferred[gnode('B6')] < earthing.transferred[gnode('B3')]


def test_tt_board_joined_to_tn_by_the_armour(tmp_path):
    """Armour connected at both ends joins B4's enclosures to the TN PE, so
    they rise with the neutral: U2 is only the difference plus U0"""
    from gelectrical.model import earthingrules
    network, refs, gnode, res, messages = _run(_project(tmp_path, armour='Connected at both ends'))
    earthing = network.project.analysis.earthing
    checks = {ekey: us for ekey, _gnode, _inside, _uf, us in network.project.analysis.hv_faults.boards}
    u_2 = checks[refs['B4']][0]
    # One of the two HV faults (at B2, or at the grid bus B1 through W1's
    # screen) gives the least margin
    expected = []
    for fault in (gnode('B1'), gnode('B2')):
        difference = (earthing.transferred_by_fault[gnode('B3')][fault]
                      - earthing.transferred_by_fault[gnode('B4')][fault])
        expected.append(pytest.approx(abs(difference) + U0, rel=1e-9))
    assert u_2 in expected
    assert earthing.transferred[gnode('B4')] > 1000
    assert _status(messages, earthingrules.E22, 'B4') == 'Passed'


def test_tt_board_without_an_rcd_at_the_cable_source_end(runs):
    """E-26: with an MCB at Q1, a fault in B4 before its own RCD returns
    through RA (about 21 A) and is not cleared. Listed for every armour
    connection that keeps B4 apart from the TN protective conductor"""
    from gelectrical.model import earthingrules
    for armour in runs:
        messages = runs[armour][-1]
        assert _status(messages, earthingrules.E26, 'B4') == 'Warnings'


def test_tt_board_with_an_rcd_at_the_cable_source_end(tmp_path):
    """E-26 passes with an RCBO at Q1"""
    from gelectrical.model import earthingrules
    _network, _refs, _gnode, _res, messages = _run(_project(tmp_path, source_rcd=True))
    assert _status(messages, earthingrules.E26, 'B4') == 'Passed'


def test_no_e26_on_a_tt_board_joined_to_tn(tmp_path):
    """Armour connected at both ends makes B4 TN in fact: E-23 lists it,
    E-26 does not apply"""
    from gelectrical.model import earthingrules
    _network, _refs, _gnode, _res, messages = _run(_project(tmp_path, armour='Connected at both ends'))
    assert _status(messages, earthingrules.E23_TN, 'B4') == 'Warnings'
    assert _status(messages, earthingrules.E26, 'B4') is None
