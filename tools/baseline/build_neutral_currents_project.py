#!/usr/bin/env python3
"""Build ``tests/neutral_currents/neutral_currents.gepro`` (ADR 0086 D4) through the
services::

    pixi run -e test python tools/baseline/build_neutral_currents_project.py

Four networks with unbalanced loads that pandapower's model of the return path does
not cover: a second connection of N and PE at a sub-board, two transformers with a
cable between their boards, a transformer between two boards with a second connection
each, and a board that no neutral reaches.

``tests/engine/test_neutral_currents_project.py`` checks it. It is not one of the
regression projects (``tests/projects/``) until the owner accepts a baseline for it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_circuit_phases_project import cable_1ph  # noqa: E402  (sets up the path and environment)
from build_earthing_project import cable, mcb, source_column, ROOT  # noqa: E402
from build_neutral_faults_project import PE_CORE, PeBuilder, top_ports, wire  # noqa: E402

OUT = os.path.join(ROOT, 'tests', 'neutral_currents', 'neutral_currents.gepro')


def one_phase(b, at, number, phase, sn_kva, area=6, length_km=0.02):
    """Circuit of one phase and neutral: breaker, cable and load"""
    b.chain(at, [mcb('Q%d' % number, 40, poles='SPN', circuit_phases=phase),
                 cable_1ph('W%d' % number, area, length_km=length_km, cpe=PE_CORE),
                 ('element_single_phase_load', dict(ref='X%d' % number, sn_kva=sn_kva, cos_phi=1))])


def board(b, at, number, joined, area=25, n_btm=2, **line):
    """Cable to a sub-board, with N and PE ``joined`` there or not"""
    _, (_q, _w, uid) = b.chain(at, [
        mcb('Q%d' % number, 63, poles='TPN'), cable('W%d' % number, area, length_km=0.05, **{'cpe': PE_CORE, **line}),
        ('element_busbar', dict(ref='B%d' % number, n_btm=n_btm, n_pe_joined=joined, width=12))])
    return uid


def build(runtime):
    b = PeBuilder(runtime)
    # Second connection of N and PE at a sub-board
    b1 = source_column(b, 96, 'G1', 'T1', 'B1', dict(earthing_system='TN-S', re_earth='Electrode', re_ohm=5, sn_mva=0.4), {})
    b2 = board(b, b.bottom(b1, 0), 2, True, n_btm=3)
    one_phase(b, b.bottom(b2, 0), 3, 'A', 6)
    one_phase(b, b.bottom(b2, 1), 4, 'B', 2)
    b.chain(b.bottom(b2, 2), [mcb('Q5', 32, poles='TP'), cable('W5', 6, cpe=PE_CORE, neutral_xsec=0),
                              ('element_async_motor_3ph', dict(ref='M5'))])
    one_phase(b, b.bottom(b1, 1), 6, 'C', 3)

    # Two transformers on one grid, with a cable between their boards
    _, (_g, bh) = b.chain((496, 40), [('element_grid', dict(ref='G2')),
                                     ('element_busbar', dict(ref='BH', n_btm=2, width=32))])
    _, (_t, b10) = b.chain(b.bottom(bh, 0), [
        ('element_transformer', dict(ref='T2', sn_mva=0.4, earthing_system='TN-S', re_earth='Electrode', re_ohm=5)),
        ('element_busbar', dict(ref='B10', n_btm=2, width=12))])
    end, _ = b.chain(b.bottom(bh, 1), [
        ('element_transformer', dict(ref='T3', sn_mva=0.25, earthing_system='TN-S', re_earth='Electrode', re_ohm=10))])
    b11 = b.insert('element_busbar', (end[0], end[1] + 96), 0, ref='B11', n_top=2, n_btm=1, width=12)
    tops = top_ports(b, b11)
    tie, _ = b.chain(b.bottom(b10, 1), [cable('W10', 70, cpe=PE_CORE)])
    wire(b, tie, tops[0])
    wire(b, end, tops[1])
    one_phase(b, b.bottom(b10, 0), 12, 'A', 6)
    one_phase(b, b.bottom(b11), 13, 'B', 4)

    # A transformer between two boards with a second connection of N and PE
    b20 = source_column(b, 896, 'G4', 'T4', 'B20', dict(earthing_system='TN-S', re_earth='Electrode', re_ohm=5, sn_mva=0.4,
                                                       vn_lv_kv=0.69, vn_lv_sys_kv=0.69), {})
    b21 = board(b, b.bottom(b20, 0), 21, True)
    one_phase(b, b.bottom(b21, 0), 22, 'A', 5)
    b23 = b.chain(b.bottom(b21, 1), [
        ('element_transformer', dict(ref='T5', sn_mva=0.063, vn_hv_kv=0.69, vn_lv_kv=0.4, vn_lv_sys_kv=0.4, earthing_system='TN-S',
                                     re_earth='Electrode', re_ohm=10)),
        ('element_busbar', dict(ref='B23', n_btm=1, width=12))])[1][1]
    b24 = board(b, b.bottom(b23), 24, True)
    one_phase(b, b.bottom(b24, 0), 25, 'A', 5)
    one_phase(b, b.bottom(b24, 1), 26, 'C', 2)

    # No neutral reaches the board: its loads share a star point without earth
    b30 = source_column(b, 1296, 'G6', 'T6', 'B30', dict(earthing_system='TN-S', re_earth='Electrode', re_ohm=5, sn_mva=0.4), {})
    b31 = board(b, b.bottom(b30, 0), 31, False, n_btm=3, neutral_xsec=0)
    for index, (phase, sn_kva) in enumerate((('A', 3), ('B', 2.5), ('C', 2.5))):
        one_phase(b, b.bottom(b31, index), 32 + index, phase, sn_kva)
    one_phase(b, b.bottom(b30, 1), 35, 'B', 2)

    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True, 'power_flow_3ph': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'NEUTRAL CURRENTS'}}})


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
