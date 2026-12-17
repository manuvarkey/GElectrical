#!/usr/bin/env python3
"""Build ``tests/projects/cov_earth_faults.gepro`` (backlog Q06) through the
services, like ``build_earthing_project.py``::

    pixi run -e test python tools/baseline/build_earth_faults_project.py

The earthing rules that no other baseline project lists, or only lists as
passed. Each case has a supply of its own, so the cases do not touch:

1. TN-C with an RCD (E-06).
2. TN-C-S board below a TN-S system: nothing to split (E-01 fails).
3. TT: an RCD on a board with a 200 Ohm electrode, 300 mA (E-08 fails:
   60 V), and one on a board whose exposed parts reach no earth (E-08 not
   verifiable).
4. IT without an insulation monitor (E-12 fails), with loads on boards
   whose exposed parts are earthed in groups: one board with a 20 Ohm
   electrode (E-18 fails), one with none (E-18 and E-11 not verifiable).
5. IT with 50 uF leakage capacitance and an IMD (E-11 fails: RA x Id above
   UL) and a long thin final circuit with interconnected exposed parts
   (E-17 fails: the second fault does not trip its MCB in time).
6. A TN-S and a TT generator on one busbar (E-02 fails).
7. A TN-S transformer with an isolated neutral (E-20 fails).
8. A generator whose earthed neutral is on no earth network.

Regenerate only on purpose and capture the new project's baseline
afterwards (a new project adds stored files and moves no existing value).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build_earthing_project import Builder, cable, mcb, rcd, ROOT  # noqa: E402  (sets up the path and environment)

OUT = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_faults.gepro')

ADDITIONAL_CORE = 'As an additional core\nin cable/ conduit'


def supply(b, at, ref, trafo_fields, n_btm=1):
    """Grid, transformer and LV busbar from ``at``; returns the busbar uid"""
    n = ref[1:]
    _end, (_grid, _trafo, bus) = b.chain(at, [
        ('element_grid', dict(ref='G' + n)),
        ('element_transformer', dict(ref='T' + n, **trafo_fields)),
        ('element_busbar', dict(ref=ref, n_btm=n_btm)),
    ])
    return bus


def board(ref, r_a=0, **fields):
    """Busbar with one outgoing port, with a local electrode of ``r_a``
    (none for 0)"""
    if r_a:
        fields.update(earth_electrode='Local electrode', r_electrode=r_a)
    return ('element_busbar', dict(ref=ref, n_btm=1, **fields))


def load(ref):
    return ('element_load', dict(ref=ref, sn_kva=5))


def build(runtime):
    b = Builder(runtime)
    # 1. TN-C with an RCD (E-06)
    b1 = supply(b, (96, 40), 'B1', {'earthing_system': 'TN-C'})
    b.chain(b.bottom(b1), [rcd('Q1', 'RCBO', 0.03, 16, poles='TPN'), cable('W1', 4, cpe='Neutral'), load('X1')])
    # 2. TN-C-S below TN-S (E-01 fails)
    b2 = supply(b, (300, 40), 'B2', {'earthing_system': 'TN-S'})
    b.chain(b.bottom(b2), [mcb('Q2', 32, poles='TPN'), cable('W2', 10, cpe=ADDITIONAL_CORE, cpe_cross_section=10),
                           board('B3', earthing_system='TN-C-S'), mcb('Q3', 16), load('X2')])
    # 3. TT: RA x I(delta)n above UL, and RA not known (E-08)
    b4 = supply(b, (504, 40), 'B4', {'earthing_system': 'TT', 're_earth': 'Electrode', 're_ohm': 10}, n_btm=2)
    b.chain(b.bottom(b4, 0), [mcb('Q4', 32, poles='TPN'), cable('W3', 10, cpe='None'), board('B5', 200),
                              rcd('Q5', 'RCCB', 0.3, 40), mcb('Q6', 16), load('X3')])
    b.chain(b.bottom(b4, 1), [mcb('Q7', 32, poles='TPN'), cable('W4', 10, cpe='None'), board('B6'),
                              rcd('Q8', 'RCCB', 0.03, 40), mcb('Q9', 16), load('X4')])
    # 4. IT without an IMD; exposed parts earthed in groups (E-12, E-18, E-11)
    b7 = supply(b, (744, 40), 'B7', {'earthing_system': 'IT', 'neutral_earthing': 'Isolated',
                                     're_earth': 'Electrode', 're_ohm': 10}, n_btm=2)
    b.chain(b.bottom(b7, 0), [mcb('Q10', 32), cable('W5', 10, cpe='None'), board('B8', 20), mcb('Q11', 16),
                              load('X5')])
    b.chain(b.bottom(b7, 1), [mcb('Q12', 32), cable('W6', 10, cpe='None'), board('B9'), mcb('Q13', 16),
                              load('X6')])
    # 5. IT with large leakage capacitance; a long thin final circuit (E-11, E-17)
    b10 = supply(b, (984, 40), 'B10', {'earthing_system': 'IT', 'neutral_earthing': 'Isolated', 'imd_provided': True,
                                       'it_c_leak_uf': 50, 're_earth': 'Electrode', 're_ohm': 10})
    b.chain(b.bottom(b10), [mcb('Q14', 32), cable('W7', 2.5, cpe=ADDITIONAL_CORE, cpe_cross_section=2.5,
                                                  length_km=0.3), load('X7')])
    # 6. TN-S and TT generators on one busbar (E-02 fails)
    _end, (g21,) = b.chain((96, 560), [('element_generator', dict(ref='G21', earthing_system='TN-S'))])
    b11 = b.insert('element_busbar', b.bottom(g21), 0, ref='B11', n_top=2, n_btm=1)
    top = sorted((p for p in b.ports(b11) if p[1] == min(q[1] for q in b.ports(b11))), key=lambda p: p[0])
    b.insert('element_generator', top[1], 0, ref='G22', earthing_system='TT')
    b.chain(b.bottom(b11), [mcb('Q15', 16), cable('W8', 4), load('X8')])
    # 7. TN-S transformer with an isolated neutral (E-20 fails)
    b12 = supply(b, (400, 560), 'B12', {'earthing_system': 'TN-S', 'neutral_earthing': 'Isolated',
                                        're_earth': 'Electrode', 're_ohm': 2})
    b.chain(b.bottom(b12), [mcb('Q16', 16), cable('W9', 4), load('X9')])
    # 8. A generator whose earthed neutral is on no earth network
    _end, (g23, _bus) = b.chain((704, 560), [('element_generator', dict(ref='G23', earthing_system='TN-S')),
                                             board('B13')])
    b.chain(b.bottom(_bus), [mcb('Q17', 16), cable('W10', 4), load('X10')])
    runtime.call('drawing.set_fields', {'uids': [g23], 'values': {'neutral_network': ''}})
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'COV EARTH FAULTS'}}})


def main():
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    runtime = Runtime(emit=lambda event: None,
                      settings=SettingsStore(os.environ['GELECTRICAL_USER_DATA_DIR'], persist=False))
    try:
        runtime.call('project.new')
        build(runtime)
        runtime.call('project.save_as', {'path': OUT})
        print('written', OUT)
    finally:
        runtime.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
