"""Earth-fault return path at LV (ADR 0038 step 1), end to end"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb  # noqa: E402


def _electrode(r):
    """Busbar fields of a local electrode"""
    return {'earth_electrode': 'Local electrode', 'r_electrode': r}


def _project(tmp_path, source_bus, board_bus, grid=None, trafo=True, trafo_fields=None, **cable_fields):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    tmp_path.mkdir(parents=True, exist_ok=True)
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(tmp_path), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        source = [('element_grid', dict(ref='G1', **(grid or {})))]
        if trafo:
            source.append(('element_transformer', dict(ref='T1', **(trafo_fields or {}))))
        b.chain((96, 40), source + [
            ('element_busbar', dict(ref='B1', n_btm=1, **source_bus)),
            mcb('Q1', 63, poles='TPN'),
            cable('W1', 16, **cable_fields),
            ('element_busbar', dict(ref='B2', n_btm=1, **board_bus)),
            mcb('Q2', 16),
            ('element_load', dict(ref='X1', sn_kva=5)),
        ])
        sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True, 'show_impedances': True}
        runtime.call('project.set_settings', {'values': {'Simulation': sim}})
        path = str(tmp_path / 'returnpath.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    return model


def _board_result(model):
    from gelectrical.analysis import pipeline
    pipeline.run_analysis(model)
    network = model.networkmodel
    (b2,) = [k for k, e in network.base_elements.items() if e.fields.get('ref', {}).get('value') == 'B2']
    gnode = network.gnode_element_mapping_inverted[b2][0]
    return model.powermodel.node_results[gnode]


def _complex(text):
    real, imag = text.split(' + j')
    return complex(float(real), float(imag))


def _expected_ik1(result, case, dz0):
    """IEC 60909 L-G current from pandapower's Z1 and Z0 plus dz0"""
    vn_kv = result['vn_kv']['value']
    c = 1.05 if case == 'max' else 0.95
    z1 = _complex(result['zk_ohm_1ph_' + case]['value'])
    z0 = _complex(result['zk0_ohm_1ph_' + case]['value'])
    return 3*c*vn_kv/math.sqrt(3)/abs(2*z1 + z0 + dz0)


def test_tn_electrode_in_parallel_barely_changes_fault_current(tmp_path):
    without = _board_result(_project(tmp_path / 'a', {}, {}, cpe='As an additional core\nin cable/ conduit',
                                     cpe_cross_section=16))
    model = _project(tmp_path / 'b', {}, _electrode(10), cpe='As an additional core\nin cable/ conduit',
                     cpe_cross_section=16)
    with_ra = _board_result(model)
    assert with_ra['lg_return_path']['value'] == 'Return path model'
    # Before ADR 0038: 3*RA in series, about 50 times lower; now within 1 %
    assert with_ra['ikss_ka_1ph_min']['value'] == pytest.approx(without['ikss_ka_1ph_min']['value'], rel=0.01)
    assert with_ra['ikss_ka_1ph_min']['value'] > 5*_expected_ik1(with_ra, 'min', 30)


def test_tt_electrodes_ra_and_rb_in_series(tmp_path):
    model = _project(tmp_path, {}, _electrode(20), trafo_fields={'re_earth': 'Electrode', 're_ohm': 2}, cpe='None')
    result = _board_result(model)
    for case in ('max', 'min'):
        expected = _expected_ik1(result, case, 3*(20 + 2))
        assert result['ikss_ka_1ph_' + case]['value'] == pytest.approx(expected, abs=0.006)


def test_grid_source_electrode_rb(tmp_path):
    # Utility LV supply straight from the grid: RB of the grid element in
    # parallel with the electrode of its busbar (rule E-19 asks for one entry)
    model = _project(tmp_path, _electrode(6), _electrode(20),
                     grid={'vn_kv': 0.415, 'neutral_earthing': 'Electrode', 'rb_ohm': 3}, trafo=False, cpe='None')
    result = _board_result(model)
    for case in ('max', 'min'):
        expected = _expected_ik1(result, case, 3*(20 + 2))
        assert result['ikss_ka_1ph_' + case]['value'] == pytest.approx(expected, abs=0.006)
