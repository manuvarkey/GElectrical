"""IEC 60909-3:2003 Annex B.2: line-to-earth short circuit inside station B
of a 132 kV system, built through the GElectrical model (validation case V2).

Stations A, B and C (figures B.1 and B.2) are network feeders with the
short-circuit impedances ZA = j6.4, ZB = j7.6, ZC = j21 Ohm and the
zero-sequence impedances of their transformers Z(0)A = j12, Z(0)B = j7,
Z(0)C = j20.3 Ohm. Overhead lines A-B (40 km) and B-C (100 km) with
Z'(1)L = 0.06 + j0.298 and Z'(0)L = 0.272 + j1.48 Ohm/km (earth wire
included). Expected I"k1 = (0.555 - j15.789) kA, c = 1.1.

Station B's earth potential rise (UEB = 0.972 kV) is not checked: it needs
the chain of tower earths along the lines (backlog C33).
"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder  # noqa: E402

IK1_B = abs(complex(0.555, -15.789))
UN_KV = 132


def station(ref, x_ohm, x0_ohm):
    """Network feeder of reactance X (Ohm at 132 kV, c = 1.1) and zero-sequence
    reactance X(0): S"k = c*Un^2/X, X(0)/X given, R = 0"""
    s_sc = 1.1*UN_KV**2/x_ohm
    return ('element_grid', dict(ref=ref, vn_kv=UN_KV, s_sc_max_mva=s_sc, s_sc_min_mva=s_sc, rx_max=0, rx_min=0,
                                 r0x0_max=0, r0x0_min=0, x0x_max=x0_ohm/x_ohm, x0x_min=x0_ohm/x_ohm))


def overhead_line(ref, length_km):
    """B.1: Z'(1)L = 0.06 + j0.298, Z'(0)L = 0.272 + j1.48 Ohm/km; no return
    conductor data, so Z(0) is used as given"""
    return ('element_line', dict(ref=ref, length_km=length_km, r_ohm_per_km=0.06, x_ohm_per_km=0.298,
                                 r0g_ohm_per_km=0.272, x0g_ohm_per_km=1.48, r0n_ohm_per_km=0.272,
                                 x0n_ohm_per_km=1.48, r_temp_degree=20, return_distance_mm=0, endtemp_degree=160,
                                 c_nf_per_km=0, c0g_nf_per_km=0, c0n_nf_per_km=0,
                                 type='Over Head'))


@pytest.fixture(scope='module')
def node_b(tmp_path_factory):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.analysis import pipeline
    from gelectrical.model.project import ProjectModel

    folder = tmp_path_factory.mktemp('iec60909_3_b')
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(folder), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        # Step 1: station A, line A-B, busbar B, line B-C, station C
        _, (_, _, _, bus_b, _, _, _) = b.chain((96, 40), [
            station('A', 6.4, 12),
            ('element_busbar', dict(ref='BA')),
            overhead_line('L1', 40),
            ('element_busbar', dict(ref='BB', n_btm=2)),
            overhead_line('L2', 100),
            ('element_busbar', dict(ref='BC')),
            station('C', 21, 20.3),
        ])
        # Step 2: station B's own feeder on busbar B
        # (the chain used the right-hand bottom port for line B-C)
        b.chain(b.bottom(bus_b, 0), [station('B', 7.6, 7)])
        runtime.call('project.set_settings', {'values': {'Simulation': {
            'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}}})
        path = str(folder / 'iec60909_3_annex_b.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    pipeline.run_analysis(model)
    network = model.networkmodel
    for ekey, element in network.base_elements.items():
        if element.fields.get('ref', {}).get('value') == 'BB':
            return model.powermodel.node_results[network.gnode_element_mapping_inverted[ekey][0]]
    raise AssertionError('busbar BB not found')


def test_line_to_earth_current_in_station_b(node_b):
    assert node_b['ikss_ka_1ph_max']['value'] == pytest.approx(IK1_B, rel=0.002)
