"""Neutral current of the asymmetric power flow (ADR 0040), end to end"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb  # noqa: E402

CAPTION = 'Neutral current < Neutral conductor rating'


def _project(tmp_path, pf_method, **cable_fields):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(tmp_path), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        b.chain((96, 40), [
            ('element_grid', dict(ref='G1')),
            ('element_transformer', dict(ref='T1')),
            ('element_busbar', dict(ref='B1', n_btm=1)),
            mcb('Q1', 63, poles='TPN'),
            cable('W1', 16, **cable_fields),
            ('element_single_phase_load', dict(ref='X1', sn_kva=10, cos_phi=1, phase='A')),
        ])
        sim = {'run_powerflow': True, 'power_flow_3ph': True, 'run_sc_sym': True, 'run_sc_gf': True,
               'pf_method': pf_method}
        runtime.call('project.set_settings', {'values': {'Simulation': sim}})
        path = str(tmp_path / 'neutral.gepro')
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
    (line,) = [e for e in model.networkmodel.base_elements.values() if e.code == 'element_line_cable']
    return line, messages


def _listed(messages, key):
    return any(CAPTION in (entry[0]['message'] if isinstance(entry[0], dict) else entry[0])
               for entry in messages.get(key, []))


@pytest.mark.parametrize('pf_method', ['Power flow', 'Time series'])
def test_single_phase_load_neutral_current_equals_phase_current(tmp_path, pf_method):
    # One loaded phase: KCL gives IN = Ia
    model = _project(tmp_path, pf_method, neutral_xsec=0.5, perc_3rd_harm=20)
    line, messages = _run(model)
    i_a = line.res_fields['i_ka_max']['value']
    assert line.res_fields['i_n_ka_max']['value'] == pytest.approx(i_a, abs=2e-4)
    # 10 kVA on one phase at about 230-240 V
    assert 0.040 < i_a < 0.045
    # IN with 3rd harmonic: sqrt(1 + 0.6^2)*Ia = 1.166*Ia (about 48 A) against the
    # reduced neutral (about 24 A): fails
    assert math.hypot(1, 0.6)*i_a > line.neutral_rating_ka
    assert _listed(messages, 'Electrical Rules Check - Failed')


def test_full_neutral_without_harmonics_passes(tmp_path):
    model = _project(tmp_path, 'Power flow', neutral_xsec=1, perc_3rd_harm=0)
    line, messages = _run(model)
    assert line.res_fields['i_n_ka_max']['value'] < line.neutral_rating_ka
    assert _listed(messages, 'Electrical Rules Check - Passed')
    assert not _listed(messages, 'Electrical Rules Check - Failed')
