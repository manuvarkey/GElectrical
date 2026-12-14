#!/usr/bin/env python3
"""Build ``tests/projects/cov_earth_topology.gepro`` (backlog Q06, ADR 0047)
through the services, like ``build_earthing_project.py``::

    pixi run -e test python tools/baseline/build_earth_topology_project.py

It covers the earthing topology cases that no other baseline project has,
so the targeted engine tests of ADR 0047 also become baseline checks:

* Zone 1: two transformers in parallel between the same two busbars (each
  with its own RE and RB), and two cables in parallel between the same two
  busbars, to a board with an electrode RA.
* Zone 2: a generator out of service with its own earthing inputs (RE and
  RB electrodes) on the busbar of a transformer (transformers have no
  *In service* input).
* Zone 3: an open switch (a normally open tie to the zone 2 board B4,
  which has an electrode), and a changeover in position 2 (fed by a second
  grid and transformer, the B5 side open) with a board with an electrode
  beyond it.

Regenerate only on purpose and capture the new project's baseline
afterwards (a new project adds stored files and moves no existing value).
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from build_earthing_project import Builder, cable, mcb, ROOT  # noqa: E402  (sets up the path and environment)

OUT = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_topology.gepro')

TRAFO = dict(earthing_system='TN-S', neutral_body='Separate',
             re_earth='Electrode', re_ohm=2, rb_earth='Electrode', rb_ohm=5)


def wire(b, start, end):
    """Wire from ``start`` down to ``end``: down half way, across, then down"""
    mid = (start[1] + end[1])/2
    points = [start, (start[0], mid), (end[0], mid), end] if start[0] != end[0] else [start, end]
    b.rt.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(p) for p in points]})


def top_ports(b, uid):
    ports = b.ports(uid)
    high = min(p[1] for p in ports)
    return sorted((p for p in ports if p[1] == high), key=lambda p: p[0])


def parallel_pair(b, upper, lower_ref, lower_fields, specs_a, specs_b, gap=24):
    """Two chains from the two bottom ports of busbar ``upper`` that both end
    on a new busbar ``lower_ref`` below (the same two nodes): the busbar is
    placed below the first chain and wired to both chain ends"""
    end_a, uids_a = b.chain(b.bottom(upper, 0), specs_a)
    end_b, uids_b = b.chain(b.bottom(upper, 1), specs_b)
    low = max(end_a[1], end_b[1]) + gap
    bus = b.insert('element_busbar', (end_a[0], low), 0, ref=lower_ref, n_top=2, **lower_fields)
    top = top_ports(b, bus)
    wire(b, end_a, top[0])
    wire(b, end_b, top[1])
    return bus, uids_a, uids_b


def build(runtime):
    b = Builder(runtime)

    # Zone 1: parallel transformers and parallel cables between the same nodes
    _, (g1, bh1) = b.chain((96, 88), [('element_grid', dict(ref='G1')),
                                      ('element_busbar', dict(ref='BH1', n_btm=2, width=24))])
    b1, _, _ = parallel_pair(b, bh1, 'B1', dict(n_btm=2, width=24),
                             [('element_transformer', dict(ref='T1', **TRAFO))],
                             [('element_transformer', dict(ref='T2', **TRAFO))])
    b2, _, _ = parallel_pair(b, b1, 'B2', dict(n_btm=1, earth_electrode='Local electrode', r_electrode=10),
                             [cable('W1', 16)], [cable('W2', 16)])
    b.chain(b.bottom(b2), [mcb('Q3', 16), cable('W3', 2.5), ('element_load', dict(ref='X1'))])

    # Zone 2: a generator out of service, with its own earthing inputs, on
    # the busbar of a transformer
    _, (g2, t3, b3) = b.chain((440, 88), [('element_grid', dict(ref='G2')),
                                          ('element_transformer', dict(ref='T3', **TRAFO)),
                                          ('element_busbar', dict(ref='B3', n_top=2, n_btm=1, width=24))])
    b.insert('element_generator', top_ports(b, b3)[1], 0, ref='G5', in_service=False, earthing_system='TN-S',
             neutral_body='Separate', re_earth='Electrode', re_ohm=1, rb_earth='Electrode', rb_ohm=3)
    _, (_, _, b4) = b.chain(b.bottom(b3), [mcb('Q4', 32), cable('W4', 6), ('element_busbar', dict(
        ref='B4', n_top=2, n_btm=1, width=24, earth_electrode='Local electrode', r_electrode=20))])
    b.chain(b.bottom(b4), [mcb('Q5', 16), cable('W5', 2.5), ('element_load', dict(ref='X2'))])

    # Zone 3: an open switch, and a changeover in position 2, each with a
    # board with an electrode beyond it
    _, (g3, t5, b5) = b.chain((740, 88), [('element_grid', dict(ref='G3')),
                                           ('element_transformer', dict(ref='T5', **TRAFO)),
                                           ('element_busbar', dict(ref='B5', n_btm=2, width=24))])
    # Normally open tie from B5 to the zone 2 board B4 (electrode RA 20)
    end, _ = b.chain(b.bottom(b5, 0), [('element_switch', dict(ref='S1', closed=False)), cable('W6', 10)])
    tie = top_ports(b, b4)[1]
    b.rt.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(end), [end[0], end[1] + 8],
                                                                [tie[0] + 40, end[1] + 8],
                                                                [tie[0] + 40, tie[1] - 8],
                                                                [tie[0], tie[1] - 8], list(tie)]})
    end, _ = b.chain(b.bottom(b5, 1), [mcb('Q7', 40), cable('W8', 10)])
    # Changeover with two inputs at the top (model 2): input 1 from B5,
    # input 2 from a second supply; position 2 connects the second supply
    co = b.insert('element_co_switch', end, 1, ref='K1', model='Model 2', position=2)
    inputs = top_ports(b, co)
    lv = (inputs[1][0] + 96, inputs[1][1] - 24)
    t6 = b.insert('element_transformer', lv, 1, ref='T6', **dict(TRAFO, re_ohm=4, rb_ohm=4))
    b.rt.call('drawing.add_wire', {'sheet': b.sheet, 'points': [list(lv), [lv[0], inputs[1][1] - 8],
                                                                [inputs[1][0], inputs[1][1] - 8],
                                                                list(inputs[1])]})
    b.insert('element_grid', top_ports(b, t6)[0], 0, ref='G4')
    b.chain(b.bottom(co), [cable('W9', 10),
                           ('element_busbar', dict(ref='B7', n_btm=1, earth_electrode='Local electrode',
                                                   r_electrode=10)),
                           mcb('Q8', 16), cable('W10', 2.5), ('element_load', dict(ref='X4'))])

    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'COV EARTH TOPOLOGY'}}})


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
