#!/usr/bin/env python3
"""Build ``tests/projects/phases/circuit_phases.gepro`` (ADR 0086 D5) through the
services::

    pixi run -e test python tools/baseline/build_circuit_phases_project.py

One transformer feeds a board B1 with a three phase load, a load on phase A, a
motor on phase B, a load between A and B, and a changeover switch between a
supply on phase A and one on phase C. A sub-board on phase C with diversity
feeds two loads.

``tests/engine/test_circuit_phases.py`` checks it against hand calculations. It
is not one of the regression projects (``tests/projects/*.gepro``) until the
owner accepts a baseline for it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_earthing_project import Builder, cable, mcb, ROOT  # noqa: E402  (sets up the path and environment)

OUT = os.path.join(ROOT, 'tests', 'projects', 'phases', 'circuit_phases.gepro')


def cable_1ph(ref, area, **extra):
    return cable(ref, area, type_of_cable='1ph', **extra)


def build(runtime, unbalanced=False, method='Power flow'):
    b = Builder(runtime)
    _, (_g1, _t1, b1) = b.chain((96, 40), [
        ('element_grid', dict(ref='G1')),
        ('element_transformer', dict(ref='T1')),
        ('element_busbar', dict(ref='B1', n_btm=7, width=12)),
    ])
    way = [b.bottom(b1, index) for index in range(7)]
    b.chain(way[0], [mcb('Q1', 32, poles='TPN'), cable('W1', 6), ('element_load', dict(ref='X1', sn_kva=9, cos_phi=0.9))])
    # Phase A to neutral
    b.chain(way[1], [mcb('Q2', 25, poles='SPN', circuit_phases='A'), cable_1ph('W2', 4),
                     ('element_single_phase_load', dict(ref='X2', sn_kva=4, cos_phi=1))])
    # A motor on phase B
    b.chain(way[2], [mcb('Q3', 16, poles='SPN', circuit_phases='B'), cable_1ph('W3', 2.5),
                     ('element_async_motor_1ph', dict(ref='M3', p_kw=1.1))])
    # Between A and B
    b.chain(way[3], [mcb('Q4', 25, poles='DP', circuit_phases='A-B'), cable_1ph('W4', 4),
                     ('element_single_phase_load', dict(ref='X4', sn_kva=5, cos_phi=1))])
    # Changeover: way 1 on phase A, way 2 on phase C. The load follows it
    at_a, _ = b.chain(way[4], [mcb('Q5', 16, poles='SPN', circuit_phases='A')])
    at_c, _ = b.chain(way[5], [mcb('Q6', 16, poles='SPN', circuit_phases='C')])
    co = b.insert('element_co_switch', (at_a[0], at_a[1] + 32), 1, ref='K1', model='Model 2', poles='SPN')
    inputs = sorted((p for p in b.ports(co) if p[1] == min(q[1] for q in b.ports(co))))
    for start, end in ((at_a, inputs[0]), (at_c, inputs[1])):
        points = [list(start), [start[0], start[1] + 16], [end[0], start[1] + 16], list(end)]
        b.rt.call('drawing.add_wire', {'sheet': b.sheet, 'points': [
            point for index, point in enumerate(points) if index == 0 or point != points[index - 1]]})
    b.chain(b.bottom(co), [cable_1ph('W5', 2.5), ('element_single_phase_load', dict(ref='X5', sn_kva=2, cos_phi=1))])
    # A board on phase C
    _, (_q7, _w7, b2) = b.chain(way[6], [
        mcb('Q7', 32, poles='SPN', circuit_phases='C'), cable_1ph('W7', 6),
        ('element_busbar', dict(ref='B2', n_btm=2, width=12, DF=0.8))])
    b.chain(b.bottom(b2, 0), [mcb('Q8', 16, poles='SP'), cable_1ph('W8', 2.5),
                              ('element_single_phase_load', dict(ref='X8', sn_kva=2.5, cos_phi=1))])
    b.chain(b.bottom(b2, 1), [mcb('Q9', 16, poles='SP'), cable_1ph('W9', 2.5),
                              ('element_single_phase_load', dict(ref='X9', sn_kva=1, cos_phi=0.9, phase='C'))])
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True, 'power_flow_3ph': unbalanced, 'pf_method': method}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'CIRCUIT PHASES'}}})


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
