"""IEC TR 60909-4:2000 clause 4: three-phase short-circuit currents in a
medium-voltage system 33 kV/6 kV with asynchronous motors, built through the
GElectrical model (validation case V1).

Network of figure 9: feeder Q (33 kV, I"kQ = 13.12 kA, RQ/XQ = 0.1), two
30 kV cables (0.1 + j0.1 Ohm/km, 4.85 km) to two transformers T1, T2
(15 MVA, 33/6.3 kV, ukr 15 %, uRr 0.6 %) feeding the 6 kV busbar. Motor M1
(5 MW) and M2 (three 1 MW motors) on the busbar. Expected values from 4.2
(complex calculation, c = cmax = 1.1).
"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder  # noqa: E402

# 4.2: I"k at F (kA) from the transformers alone and with the motors
IK_WITHOUT_MOTORS = 14.78
IK_WITH_MOTORS = 19.55
IP_WITH_MOTORS = 49.02


def cable(ref):
    """Figure 9: three-core 30 kV cable, R'L = X'L = 0.1 Ohm/km, 4.85 km"""
    return ('element_line', dict(ref=ref, length_km=4.85, r_ohm_per_km=0.1, x_ohm_per_km=0.1,
                                 r0g_ohm_per_km=0.4, x0g_ohm_per_km=0.4, r0n_ohm_per_km=0.4, x0n_ohm_per_km=0.4,
                                 r_temp_degree=20, return_distance_mm=0, endtemp_degree=160,
                                 c_nf_per_km=0, c0g_nf_per_km=0, c0n_nf_per_km=0, type='Under Ground'))


def transformer(ref):
    """Figure 9: SrT = 15 MVA, 33/6.3 kV, ukr = 15 %, uRr = 0.6 %"""
    return ('element_transformer', dict(ref=ref, sn_mva=15, vn_hv_kv=33, vn_lv_kv=6.3, vn_lv_sys_kv=6,
                                        vk_percent=15, vkr_percent=0.6, vk0_percent=15, vkr0_percent=0.6,
                                        vector_group='Dyn', pfe_kw=0, i0_percent=0))


def motor(ref, p_mw, cos_phi, efficiency, k, in_service):
    """Figure 9: 6 kV motors; RM/XM = 0.1 for a rated power per pair of
    poles of 1 MW or more (IEC 60909-0 3.8.1)"""
    return ('element_async_motor_3ph', dict(ref=ref, p_kw=p_mw*1000, vn_kv=6, cos_phi=cos_phi,
                                            efficiency=efficiency, k=k, rx=0.1, in_service=in_service))


def _build_and_run(folder, motors):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.analysis import pipeline
    from gelectrical.model.project import ProjectModel

    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(folder), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        i_kq = 13.12
        # Step 1: feeder, first cable and transformer, the 6 kV busbar F
        _, (_, bus_q, _, _, bus_f) = b.chain((96, 40), [
            ('element_grid', dict(ref='Q', vn_kv=33, s_sc_max_mva=math.sqrt(3)*33*i_kq,
                                  s_sc_min_mva=math.sqrt(3)*33*i_kq, rx_max=0.1, rx_min=0.1)),
            ('element_busbar', dict(ref='QB', n_btm=2)),
            cable('L1'),
            transformer('T1'),
            ('element_busbar', dict(ref='F', n_top=2, n_btm=4)),
        ])
        # Step 2: second cable and transformer, wired to F
        # (the chain used the right-hand bottom port of QB for L1)
        end, _ = b.chain(b.bottom(bus_q, 0), [cable('L2'), transformer('T2')])
        tops = sorted((p for p in b.ports(bus_f) if p[1] == min(y for _, y in b.ports(bus_f))), key=lambda p: p[0])
        f_top = tops[-1]
        runtime.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(end), [f_top[0], end[1]], list(f_top)]})
        # Step 3: motor M1 and the three motors of M2 on F
        specs = [motor('M1', 5, 0.86, 97, 4, motors)] + [motor('M2%d' % n, 1, 0.83, 94, 5.5, motors) for n in (1, 2, 3)]
        for index, spec in enumerate(specs):
            b.chain(b.bottom(bus_f, index), [spec])
        runtime.call('project.set_settings', {'values': {'Simulation': {
            'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': False}}})
        path = str(folder / 'tr60909_4_clause4.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    pipeline.run_analysis(model)
    network = model.networkmodel
    for ekey, element in network.base_elements.items():
        if element.fields.get('ref', {}).get('value') == 'F':
            return model.powermodel.node_results[network.gnode_element_mapping_inverted[ekey][0]]
    raise AssertionError('busbar F not found')


@pytest.fixture(scope='module')
def results(tmp_path_factory):
    return {motors: _build_and_run(tmp_path_factory.mktemp('clause4_%s' % motors), motors)
            for motors in (False, True)}


def test_initial_current_without_motors(results):
    assert results[False]['ikss_ka_3ph_max']['value'] == pytest.approx(IK_WITHOUT_MOTORS, rel=0.002)


def test_initial_current_with_motors(results):
    assert results[True]['ikss_ka_3ph_max']['value'] == pytest.approx(IK_WITH_MOTORS, rel=0.002)


def test_peak_current_with_motors(results):
    # 4.2 adds the partial peak currents (49.02 kA); the whole-network
    # method of pandapower gives 48.91 kA, 0.2 % lower
    assert results[True]['ipss_ka_3ph_max']['value'] == pytest.approx(IP_WITH_MOTORS, rel=0.003)
