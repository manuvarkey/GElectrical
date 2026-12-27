"""IEC TR 60909-4:2000 clause 3: short-circuit currents in a low-voltage
system Un = 400 V, built through the GElectrical model (backlog Q02).

Network of figure 6 with the data of table 3: feeder Q (20 kV, I"kQ = 10 kA),
transformers T1 (630 kVA) and T2 (400 kVA) Dyn5, 20/0.41 kV, ukr 4 %, cables
L1, L2 to the common busbar, cable L3 and overhead line L4 to F3. Expected
values from table 4a (c = cmax = 1.05).
"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder  # noqa: E402

# Table 4a: Ik" (kA), ip(c) (kA), Ik1" (kA)
EXPECTED = {'F1': (34.62, 70.85, 35.64), 'F2': (34.12, 69.10, 34.98), 'F3': (6.95, 10.38, 4.83)}


def transformer(ref, sn_mva, pkr_kw):
    """Table 3: ukr = 4 %, R(0)T/RT = 1.0, X(0)T/XT = 0.95"""
    ukr = 4
    urr = pkr_kw/(sn_mva*1000)*100
    uxr = math.sqrt(ukr**2 - urr**2)
    return ('element_transformer', dict(ref=ref, sn_mva=sn_mva, vn_hv_kv=20, vn_lv_kv=0.41, vn_lv_sys_kv=0.4,
                                        vk_percent=ukr, vkr_percent=urr, vkr0_percent=urr,
                                        vk0_percent=math.sqrt(urr**2 + (0.95*uxr)**2),
                                        vector_group='Dyn', pfe_kw=0, i0_percent=0))


def line(ref, length_m, r, x, r0_r, x0_x, parallel=1, overhead=False):
    """Table 3: R'L + jX'L (Ohm/km) with the zero-sequence ratios"""
    return ('element_line', dict(ref=ref, length_km=length_m/1000, r_ohm_per_km=r, x_ohm_per_km=x,
                                 r0g_ohm_per_km=r0_r*r, x0g_ohm_per_km=x0_x*x,
                                 r0n_ohm_per_km=r0_r*r, x0n_ohm_per_km=x0_x*x,
                                 r_temp_degree=20, return_distance_mm=0, endtemp_degree=160,
                                 c_nf_per_km=0, c0g_nf_per_km=0, c0n_nf_per_km=0, parallel=parallel,
                                 # Four conductors: the current comes back in one only, the PEN.
                                 # With N and PE apart, both would join the two transformers
                                 cpe='Neutral (PEN)',
                                 type='Over Head' if overhead else 'Under Ground'))


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.analysis import pipeline
    from gelectrical.model.project import ProjectModel

    folder = tmp_path_factory.mktemp('iec60909_4')
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(folder), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        i_kq = 10
        _, (_, bus_q, _, _, _, bus_f2, *_rest) = b.chain((96, 40), [
            ('element_grid', dict(ref='Q', vn_kv=20, s_sc_max_mva=math.sqrt(3)*20*i_kq,
                                  s_sc_min_mva=math.sqrt(3)*20*i_kq, rx_max=0.1, rx_min=0.1)),
            ('element_busbar', dict(ref='QB', n_btm=2)),
            transformer('T1', 0.63, 6.5),
            ('element_busbar', dict(ref='F1', n_btm=1)),
            line('L1', 10, 0.077, 0.079, 3.7, 1.81, parallel=2),
            ('element_busbar', dict(ref='F2', n_top=2, n_btm=1)),
            line('L3', 20, 0.271, 0.087, 3, 4.46),
            ('element_busbar', dict(ref='A', n_btm=1)),
            line('L4', 50, 0.3704, 0.297, 2, 3, overhead=True),
            ('element_busbar', dict(ref='F3')),
        ])
        q_bottom = min(p for p in b.ports(bus_q) if p[1] == max(y for _, y in b.ports(bus_q)))
        end, _ = b.chain(q_bottom, [transformer('T2', 0.4, 4.6),
                                    line('L2', 4, 0.208, 0.068, 4.23, 1.21, parallel=2)])
        f2_top = max(p for p in b.ports(bus_f2) if p[1] == min(y for _, y in b.ports(bus_f2)))
        runtime.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(end), [f2_top[0], end[1]], list(f2_top)]})
        runtime.call('project.set_settings', {'values': {'Simulation': {
            'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True, 'lv_tol_percent': 6}}})
        path = str(folder / 'tr60909_4.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    pipeline.run_analysis(model)
    network = model.networkmodel
    out = {}
    for ekey, element in network.base_elements.items():
        ref = element.fields.get('ref', {}).get('value')
        if ref in EXPECTED:
            out[ref] = model.results.node_results[network.gnode_element_mapping_inverted[ekey][0]]
    return out


@pytest.mark.parametrize('location', sorted(EXPECTED))
def test_three_phase_initial_and_peak_current(results, location):
    ik, ip, _ = EXPECTED[location]
    assert results[location]['ikss_ka_3ph_max']['value'] == pytest.approx(ik, rel=0.002)
    assert results[location]['ipss_ka_3ph_max']['value'] == pytest.approx(ip, rel=0.002)


@pytest.mark.parametrize('location', sorted(EXPECTED))
def test_line_to_earth_current(results, location):
    _, _, ik1 = EXPECTED[location]
    assert results[location]['ikss_ka_1ph_max']['value'] == pytest.approx(ik1, rel=0.003)
    # The same conductor is the neutral
    assert results[location]['ikss_ka_ln_max']['value'] == pytest.approx(ik1, rel=0.003)
