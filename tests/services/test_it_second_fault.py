"""IT second fault (ADR 0039), end to end against hand calculations"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb, rcd  # noqa: E402
from gelectrical.model import rulescheck  # noqa: E402
from gelectrical.model.ruleinfo import split_message  # noqa: E402

CPE_CORE = 'As an additional core\nin cable/ conduit'
C_MIN = 0.95  # IEC 60909-0 Table 1, LV with 6 % tolerance


BOARD_RA = {'earth_electrode': 'Local electrode', 'r_electrode': 20}


def _project(tmp_path, trafo=None, board_bus=None, device=None, **cable_fields):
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
            ('element_grid', dict(ref='G1')),
            # Substation earth RE = 10 Ohm, neutral isolated (IT)
            ('element_transformer', dict(ref='T1', earthing_system='IT', imd_provided=True,
                                         **{'neutral_earthing': 'Isolated', 're_earth': 'Electrode', 're_ohm': 10,
                                            **(trafo or {})})),
            ('element_busbar', dict(ref='B1', n_btm=1)),
            mcb('Q1', 63, poles='TP'),
            cable('W1', 16, **cable_fields),
            ('element_busbar', dict(ref='B2', n_btm=1, **(board_bus or {}))),
            device or mcb('Q2', 16, poles='TP'),
            ('element_load', dict(ref='X1', sn_kva=5, supply_type='Fixed equipment')),
        ])
        sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True, 'show_impedances': True}
        runtime.call('project.set_settings', {'values': {'Simulation': sim}})
        path = str(tmp_path / 'it.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    return model


def _run(model):
    from gelectrical.analysis import pipeline
    pipeline.run_analysis(model)
    network = model.networkmodel
    refs = {e.fields['ref']['value']: k for k, e in network.base_elements.items() if 'ref' in e.fields}
    gnode = network.gnode_element_mapping_inverted[refs['B2']][0]
    return model.results.node_results[gnode], refs, pipeline.run_rules_check(model)


def _complex(text):
    real, imag = text.split(' + j')
    return complex(float(real), float(imag))


def _z_s(result, dz0=0):
    """Phase-PE loop of the minimum case from pandapower's Z1 and Z0"""
    z1 = _complex(result['zk_ohm_1ph_min']['value'])
    z0 = _complex(result['zk0_ohm_1ph_min']['value'])
    return abs(2*z1 + z0 + dz0)/3


def _rules(messages):
    """caption -> (category, refs)"""
    rules = {}
    for category, items in messages.items():
        for message, _elements in items:
            text = message['message'] if isinstance(message, dict) else message
            caption, refs = split_message(text)
            rules.setdefault(caption, []).append((category, set(refs.split(', '))))
    return rules


def _status(rules, caption, ref):
    for category, refs in rules.get(caption, []):
        if ref in refs:
            return category.rsplit(' - ', 1)[1]
    return None


E17 = 'IT: second fault disconnected within the TN time, exposed parts interconnected'
E18 = 'IT: RA x Ia ≤ UL, exposed parts earthed in groups'
DISC_LINE = rulescheck.DISC_LINE
DISC_LOAD = rulescheck.DISC_LOAD


def test_interconnected_without_neutral(tmp_path):
    result, _refs, messages = _run(_project(tmp_path, cpe=CPE_CORE, cpe_cross_section=16))
    assert result['it_exposed_parts']['value'] == 'Interconnected'
    # I_2nd = c_min*U/(2*Zs): metallic loop, the source electrode not in it
    expected = C_MIN*0.415/(2*_z_s(result))
    # (impedance results are shown to 4 decimals)
    assert result['ikss_ka_2nd_min']['value'] == pytest.approx(expected, rel=1e-3)
    # The first fault has no earth return (isolated neutral): L-G current 0
    assert result['ikss_ka_1ph_min']['value'] == 0
    assert result['lg_return_path']['value'] == 'Isolated neutral'
    rules = _rules(messages)
    assert _status(rules, E17, 'W1') == 'Passed'
    assert _status(rules, E17, 'X1') == 'Passed'
    # The disconnection rules no longer check the IT circuits
    assert _status(rules, DISC_LINE, 'W1') is None
    assert _status(rules, DISC_LOAD, 'X1') is None


def test_interconnected_with_distributed_neutral(tmp_path):
    without, _, _ = _run(_project(tmp_path / 'a', cpe=CPE_CORE, cpe_cross_section=16))
    result, _, _ = _run(_project(tmp_path / 'b', trafo={'neutral_distributed': True},
                                 cpe=CPE_CORE, cpe_cross_section=16))
    # I_2nd = c_min*U0/(2*Z's), Z's taken as Zs
    expected = C_MIN*0.415/math.sqrt(3)/(2*_z_s(result))
    assert result['ikss_ka_2nd_min']['value'] == pytest.approx(expected, rel=1e-3)
    assert result['ikss_ka_2nd_min']['value'] == pytest.approx(
        without['ikss_ka_2nd_min']['value']/math.sqrt(3), rel=1e-6)


def test_groups_with_separate_electrodes(tmp_path):
    # No protective conductor in W1: the board's exposed parts are earthed
    # through their own electrode RA = 20 Ohm
    model = _project(tmp_path, board_bus=BOARD_RA, cpe='None')
    result, _refs, messages = _run(model)
    assert result['it_exposed_parts']['value'] == 'In groups'
    # Source neutral solidly earthed: the loop closes through RA only
    expected = C_MIN*0.415/(2*_z_s(result, 3*20))
    assert result['ikss_ka_2nd_min']['value'] == pytest.approx(expected, rel=0.01)
    fault = model.analysis.it_faults.second
    groups = [f for f in fault.values() if not f['interconnected']]
    assert len(groups) == 2  # board and load nodes, joined by Q2
    assert all(f['r_a'] == pytest.approx(20) for f in groups)
    rules = _rules(messages)
    # 16 A MCB: Ia of some 10*In at the TN time, RA*Ia far above 50 V
    assert _status(rules, E18, 'X1') == 'Failed'
    assert _status(rules, DISC_LOAD, 'X1') is None


def test_exposed_parts_without_any_earth(tmp_path):
    # C115: no protective conductor in W1 and no electrode at the board. There is no
    # loop for a second fault, so no value and no check; not that of an ideal earth
    model = _project(tmp_path, cpe='None')
    result, refs, messages = _run(model)
    assert 'ikss_ka_2nd_min' not in result
    assert result['it_exposed_parts']['value'] == 'Not connected to earth'
    rules = _rules(messages)
    for ref in ('W1', 'X1'):
        assert _status(rules, E18, ref) == 'Not checked' and _status(rules, E17, ref) is None
        assert _status(rules, 'IT: earth electrode resistance RA given for exposed parts earthed in groups', ref) == 'Warnings'
        assert 'disc_time' not in model.networkmodel.base_elements[refs[ref]].res_fields
    # Nor do the rules for the first fault take them over
    assert _status(rules, DISC_LINE, 'W1') is None and _status(rules, DISC_LOAD, 'X1') is None


def test_groups_with_rcd(tmp_path):
    model = _project(tmp_path, board_bus=BOARD_RA, device=rcd('Q2', 'RCBO', 0.03, 16, poles='TP'),
                     cpe='None')
    _result, _refs, messages = _run(model)
    # RA*IΔn = 20*0.03 = 0.6 V
    assert _status(_rules(messages), E18, 'X1') == 'Passed'


def test_neutral_earthing_reactor_not_in_the_loop(tmp_path):
    without, _, _ = _run(_project(tmp_path / 'a', cpe=CPE_CORE, cpe_cross_section=16))
    result, _, _ = _run(_project(tmp_path / 'b', trafo={'neutral_earthing': 'Impedance', 'xn_ohm': 50}, cpe=CPE_CORE, cpe_cross_section=16))
    assert result['ikss_ka_2nd_min']['value'] == pytest.approx(without['ikss_ka_2nd_min']['value'], rel=1e-3)
