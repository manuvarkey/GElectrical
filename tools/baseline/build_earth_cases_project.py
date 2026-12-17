#!/usr/bin/env python3
"""Build ``tests/projects/cov_earth_cases.gepro`` (backlog Q06, E03)
through the services, like ``build_earthing_project.py``::

    pixi run -e test python tools/baseline/build_earth_cases_project.py

It covers earthing cases that no other baseline project had, so the
targeted tests of ADR 0038, 0046, 0047 and 0052 also become baseline
checks:

* An MV chain (E03): an 11 kV grid earthed through RB, a 2 km screened
  cable to the substation busbar B2, and from B2 a second screened cable to
  the MV busbar B6 of a second substation (transformer T2, its own RE). T1
  and T2 are TN-S with the LV neutral on their substation earth RE
  (*Linked*); the cable screens join the substation earths.
* TT boards fed from the TN board B3 (ADR 0046, 0052), one per armour
  connection of the incoming cable: source end only with an MCB at the
  source end (E-26 warning, E-22 on the board), load end only with an RCBO
  at the source end (E-26 passes), and both ends (the board is TN in fact:
  E-23).
* A board declared TN whose cable has no protective conductor, so its
  exposed parts reach the source only through its own electrode and the
  ground (E-23).
* An earth link (ADR 0047 phase 3c): a buried conductor of 0.2 Ohm joins
  the electrodes of the TT boards B4 and B5.

Regenerate only on purpose and capture the new project's baseline
afterwards (a new project adds stored files and moves no existing value).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build_earthing_project import Builder, cable, mcb, rcd, ROOT  # noqa: E402  (sets up the path and environment)

OUT = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_cases.gepro')

TREFOIL = 'UG cable - \n1 core with screen\nTrefoil'


def mv_cable(ref, length_km):
    """Single-core 240 sq.mm copper cable with a 25 sq.mm screen, in trefoil"""
    return ('element_line_custom', dict(ref=ref, laying_type=TREFOIL, conductor_material='Copper',
                                        conductor_cross_section=240, dims_dia=18.4, dims_d=0.045, screen_dia=42,
                                        screen_cross_section=25, length_km=length_km))


def armoured(ref, return_conductor):
    """16 sq.mm cable whose 44 sq.mm steel armour is the protective conductor"""
    return cable(ref, 16, cpe='Cable armour', armour_material='Steel', armour_cross_section=44,
                 return_conductor=return_conductor)


def wire(b, start, end):
    """Wire from ``start`` to ``end``: down half way, across, then down"""
    mid = (start[1] + end[1])/2
    points = [start, (start[0], mid), (end[0], mid), end]
    b.rt.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(p) for p in points]})


def tt_board(ref, r_a=10):
    return ('element_busbar', dict(ref=ref, n_btm=1, earthing_system='TT', earth_electrode='Local electrode',
                                   r_electrode=r_a))


def build(runtime):
    b = Builder(runtime)
    # Step 1: the MV chain to the substation busbar B2 and transformer T1
    _end, uids = b.chain((96, 40), [
        ('element_grid', dict(ref='G1', neutral_earthing='Electrode', rb_ohm=0.5)),
        ('element_busbar', dict(ref='B1', n_btm=1)),
        mv_cable('W1', 2),
        ('element_busbar', dict(ref='B2', n_btm=2)),
        ('element_transformer', dict(ref='T1', earthing_system='TN-S', re_earth='Electrode', re_ohm=1)),
        ('element_busbar', dict(ref='B3', n_btm=4)),
    ])
    b2, b3 = uids[3], uids[5]
    # Step 2: on along the MV chain to the second substation (B6, T2), drawn
    # well to the right so that it meets none of B3's feeders
    start = b.bottom(b2, 0)
    branch = (start[0] + 640, start[1] + 16)
    wire(b, start, branch)
    b.chain(branch, [
        mv_cable('W8', 1),
        ('element_busbar', dict(ref='B6', n_btm=1)),
        ('element_transformer', dict(ref='T2', earthing_system='TN-S', re_earth='Electrode', re_ohm=2)),
        ('element_busbar', dict(ref='B7', n_btm=1)),
        mcb('Q9', 32, poles='TPN'),
        cable('W9', 10, cpe='As an additional core\nin cable/ conduit', cpe_cross_section=10),
        ('element_load', dict(ref='X5', sn_kva=10)),
    ])
    # Step 3: TT boards fed from the TN board B3, one per armour connection
    b.chain(b.bottom(b3, 0), [mcb('Q1', 63, poles='TPN'), armoured('W2', 'Connected at source end only'),
                              tt_board('B4'), rcd('Q2', 'RCBO', 0.03, 16), ('element_load', dict(ref='X1', sn_kva=5))])
    b.chain(b.bottom(b3, 1), [rcd('Q3', 'RCBO', 0.3, 63, poles='TPN'), armoured('W3', 'Connected at load end only'),
                              tt_board('B5'), mcb('Q4', 16), ('element_load', dict(ref='X2', sn_kva=5))])
    b.chain(b.bottom(b3, 2), [mcb('Q5', 63, poles='TPN'), armoured('W4', 'Connected at both ends'),
                              tt_board('B8'), rcd('Q6', 'RCBO', 0.03, 16), ('element_load', dict(ref='X3', sn_kva=5))])
    # Step 4: a board declared TN (inherited) on its own electrode, fed by a
    # cable with no protective conductor
    b.chain(b.bottom(b3, 3), [mcb('Q7', 32, poles='TPN'), cable('W5', 10, cpe='None'),
                              ('element_busbar', dict(ref='B9', n_btm=1, earth_electrode='Local electrode',
                                                      r_electrode=20)),
                              mcb('Q8', 16), ('element_load', dict(ref='X4', sn_kva=5))])
    # Step 5: the earth link between the electrodes of B4 and B5
    networks = runtime.call('earthnetworks.get')
    electrode = {item['name']: item['uid'] for item in networks}
    link = {'name': 'Link B4-B5', 'a': electrode['RA B4'], 'b': electrode['RA B5'], 'r_ohm': 0.2, 'x_ohm': 0}
    runtime.call('earthnetworks.set', {'networks': networks, 'links': [link]})
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'COV EARTH CASES'}}})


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
