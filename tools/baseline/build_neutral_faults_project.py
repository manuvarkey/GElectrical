#!/usr/bin/env python3
"""Build ``tests/neutral_faults/neutral_faults.gepro`` (ADR 0086 D3) through the
services::

    pixi run -e test python tools/baseline/build_neutral_faults_project.py

* G1 (TN-S): 1000 and 250 kVA on one grid, with a cable between their boards. A third
  board has N and PE joined. Circuits of one phase with an RCCB and with half a neutral.
* G2 (TT): circuit of one phase next to the transformer, where L-N is above Ik3.
* G3 (IT): one circuit of one phase, with the neutral distributed.
* G4: transformer and generator on one board.

``tests/engine/test_neutral_faults_project.py`` checks it against hand calculations. It
is not one of the regression projects (``tests/projects/``) until the owner accepts a
baseline for it.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_circuit_phases_project import cable_1ph  # noqa: E402
from build_earth_topology_project import top_ports, wire  # noqa: E402
from build_earthing_project import Builder, cable, mcb, rcd, source_column, ROOT  # noqa: E402

OUT = os.path.join(ROOT, 'tests', 'neutral_faults', 'neutral_faults.gepro')
PE_CORE = 'As an additional core\nin cable/ conduit'


class PeBuilder(Builder):
    def chain(self, at, specs):
        """As before, and gives a PE core its cross-section, which can be set only after
        the type of the PE: as the phase, 16 mm² from there, then half
        (IEC 60364-5-54 table 54.2)"""
        point, uids = super().chain(at, specs)
        for uid, (_code, fields) in zip(uids, specs):
            if fields.get('cpe') == PE_CORE:
                area = fields['conductor_cross_section']
                self.rt.call('drawing.set_fields', {'uids': [uid], 'values': {
                    'cpe_cross_section': 35 if area > 35 else min(area, 16)}})
        return point, uids


def one_phase(b, at, number, area=2.5, length_km=0.03, protection=None, **line):
    """Circuit of phase A and neutral: breaker, cable and load"""
    protection = protection or [mcb('Q%d' % number, 16, poles='SPN', circuit_phases='A')]
    b.chain(at, [*protection, cable_1ph('W%d' % number, area, length_km=length_km, **{'cpe': PE_CORE, **line}),
                 ('element_single_phase_load', dict(ref='X%d' % number, sn_kva=1, cos_phi=1))])


def build(runtime):
    b = PeBuilder(runtime)
    # Two transformers on one grid, with a cable between their boards
    _, (_g1, bh) = b.chain((176, 40), [('element_grid', dict(ref='G1')),
                                      ('element_busbar', dict(ref='BH', n_btm=2, width=32))])
    _, (_t1, b1) = b.chain(b.bottom(bh, 0), [
        ('element_transformer', dict(ref='T1', sn_mva=1.0, earthing_system='TN-S', re_earth='Electrode', re_ohm=5)),
        ('element_busbar', dict(ref='B1', n_btm=3, width=12))])
    end, _ = b.chain(b.bottom(bh, 1), [('element_transformer', dict(ref='T2', sn_mva=0.25, earthing_system='TN-S', re_earth='Electrode', re_ohm=10))])
    b2 = b.insert('element_busbar', (end[0], end[1] + 96), 0, ref='B2', n_top=2, n_btm=1, width=12)
    tops = top_ports(b, b2)
    tie, _ = b.chain(b.bottom(b1, 2), [cable('W1', 70, cpe=PE_CORE)])
    wire(b, tie, tops[0])
    wire(b, end, tops[1])
    # Board with N and PE joined a second time
    _, (_q2, _w2, b3) = b.chain(b.bottom(b1, 0), [
        mcb('Q2', 63, poles='TPN'), cable('W2', 25, cpe=PE_CORE),
        ('element_busbar', dict(ref='B3', n_btm=1, n_pe_joined=True))])
    one_phase(b, b.bottom(b3), 3)
    # Half a neutral
    one_phase(b, b.bottom(b1, 1), 4, area=25, length_km=0.1, neutral_xsec=0.5)
    # RCCB: it does not see the fault between phase and neutral
    one_phase(b, b.bottom(b2), 5, protection=[mcb('Q5', 16, poles='SPN', circuit_phases='A'),
                                              rcd('Q6', 'RCCB', 0.03, 40, poles='SPN')])
    # TT: the largest fault of a circuit next to the transformer is L-N
    b4 = source_column(b, 624, 'G2', 'T3', 'B4', {'earthing_system': 'TT', 're_earth': 'Electrode', 're_ohm': 10,
                                                  'sn_mva': 1.0}, {})
    b.chain(b.bottom(b4, 0), [mcb('Q7', 32, poles='TPN'), cable('W7', 6, cpe='None'), ('element_load', dict(ref='X7'))])
    one_phase(b, b.bottom(b4, 1), 8, cpe='None')
    # IT with a neutral
    b5 = source_column(b, 816, 'G3', 'T4', 'B5', {'earthing_system': 'IT', 'neutral_earthing': 'Isolated',
                                                  'neutral_distributed': True, 'imd_provided': True}, {})
    b.chain(b.bottom(b5, 0), [mcb('Q9', 32, poles='TPN'), cable('W9', 6, cpe=PE_CORE), ('element_load', dict(ref='X9'))])
    one_phase(b, b.bottom(b5, 1), 10)
    # Transformer in parallel with a generator
    end, _ = b.chain((1008, 40), [('element_grid', dict(ref='G4')),
                                  ('element_transformer', dict(ref='T5', earthing_system='TN-S'))])
    b6 = b.insert('element_busbar', (end[0], end[1] + 64), 0, ref='B6', n_top=2, n_btm=1, width=12)
    tops = top_ports(b, b6)
    wire(b, end, tops[0])
    b.insert('element_generator', tops[1], 0, ref='G5', earthing_system='TN-S')
    one_phase(b, b.bottom(b6), 11)
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'NEUTRAL FAULTS'}}})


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
