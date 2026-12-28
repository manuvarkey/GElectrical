#!/usr/bin/env python3
"""Build ``tests/two_wire/two_wire.gepro`` (ADR 0086 D6, single-phase transformers)
through the services::

    pixi run -e test python tools/baseline/build_two_wire_project.py

One transformer T1 (TN-S) feeds the board B1 with a three phase load and

* TM, 10 kVA 230/230 V on phase A: a medical IT system with a board and two loads,
* TC, 10 kVA 400/230 V between B and C: a control circuit with one pole earthed.

``tests/engine/test_two_wire_project.py`` checks it against hand calculations. It is
not one of the regression projects (``tests/projects/``) until the owner accepts a
baseline for it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_circuit_phases_project import cable_1ph  # noqa: E402
from build_earthing_project import cable, mcb, ROOT  # noqa: E402
from build_neutral_faults_project import PE_CORE, PeBuilder  # noqa: E402

OUT = os.path.join(ROOT, 'tests', 'two_wire', 'two_wire.gepro')
# 10 kVA of the library (Bender ES710). The 400/230 V unit has the same values, for the test only
UNIT = dict(sn_kva=10, vk_percent=3, p_load_w=210, p_iron_w=130, i0_percent=3)


def build(runtime, unbalanced=False, method='Power flow'):
    b = PeBuilder(runtime)
    _, (_g1, t1, b1) = b.chain((360, 40), [
        ('element_grid', dict(ref='G1')),
        ('element_transformer', dict(ref='T1', earthing_system='TN-S', re_earth='Electrode', re_ohm=1)),
        ('element_busbar', dict(ref='B1', n_btm=3, width=24))])
    # Three phases
    b.chain(b.bottom(b1, 0), [mcb('Q1', 32, poles='TPN'), cable('W1', 6, cpe=PE_CORE),
                              ('element_load', dict(ref='X1', sn_kva=9, cos_phi=0.9))])
    # Medical IT system on phase A
    _, (_q2, _w2, tm, _q3, b2) = b.chain(b.bottom(b1, 1), [
        mcb('Q2', 63, poles='SPN', circuit_phases='A'), cable_1ph('W2', 16, length_km=0.04, cpe=PE_CORE),
        ('element_transformer_1ph', dict(ref='TM', vn_hv_kv=0.23, vn_lv_kv=0.23, earthing_system='IT', neutral_earthing='Isolated',
                                         imd_provided=True, it_c_leak_uf=0.01, **UNIT)),
        mcb('Q3', 40, poles='DP'), ('element_busbar', dict(ref='B2', n_btm=2, width=12))])
    b.chain(b.bottom(b2, 0), [mcb('Q4', 16, poles='DP'), cable_1ph('W4', 2.5, length_km=0.02, cpe=PE_CORE),
                              ('element_single_phase_load', dict(ref='X4', sn_kva=2, cos_phi=1))])
    b.chain(b.bottom(b2, 1), [mcb('Q5', 25, poles='DP'), cable_1ph('W5', 4, length_km=0.03, cpe=PE_CORE),
                              ('element_single_phase_load', dict(ref='X5', sn_kva=4, cos_phi=0.9))])
    # One pole earthed, primary between two phases
    _, (_q6, _w6, tc, *_rest) = b.chain(b.bottom(b1, 2), [
        mcb('Q6', 40, poles='DP', circuit_phases='B-C'), cable_1ph('W6', 10, length_km=0.02, cpe=PE_CORE),
        ('element_transformer_1ph', dict(ref='TC', vn_hv_kv=0.4, vn_lv_kv=0.23, earthing_system='TN-S', **UNIT)),
        mcb('Q7', 32, poles='SPN'), cable_1ph('W7', 6, length_km=0.05, cpe=PE_CORE),
        ('element_single_phase_load', dict(ref='X7', sn_kva=5, cos_phi=0.8))])
    # Enclosures, protective conductors and the earthed pole are on the earth of T1
    earth = runtime.call('drawing.element', {'uid': t1})['fields']['body_network']
    runtime.call('drawing.set_fields', {'uids': [tm, tc], 'values': {'body_network': earth}})
    runtime.call('drawing.set_fields', {'uids': [tc], 'values': {'neutral_network': earth}})
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True, 'power_flow_3ph': unbalanced, 'pf_method': method}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'SINGLE-PHASE TRANSFORMERS'}}})


def main():
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    runtime = Runtime(emit=lambda event: None,
                      settings=SettingsStore(os.environ['GELECTRICAL_USER_DATA_DIR'], persist=False))
    try:
        runtime.call('project.new')
        build(runtime)
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        runtime.call('project.save_as', {'path': OUT})
        print('written', OUT)
    finally:
        runtime.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
