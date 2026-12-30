#!/usr/bin/env python3
"""Build ``tests/projects/cov_generator_supply.gepro`` (ADR 0094, networks supplied only by
generators) through the services::

    pixi run -e test python tools/baseline/build_generator_supply_project.py

Backup supplies of buildings in India, 415 V and 50 Hz, one case on each sheet. No case is
connected to another one:

1. Sets of 1 and 0.5 MVA with 50 m of cable between them, and a distribution board.
2. A set of 2 MVA at 11 kV with a transformer that has an on-load tap changer.
3. A solar inverter without grid or set: no load flow results, and a message.
4. Grid and set with a changeover switch in the position of the set, and solar at the load.
   The breaker Q45 is large compared with the set: a fault current that falls to a few times
   the rated current of the set does not trip it at once.
5. A set with too much load (V-09), and one that gets power back from solar (V-10).

The data come from the library. ``tests/engine/test_generator_supply_project.py`` checks the
results against hand calculations. It is one of the regression projects. Regenerate it only on
purpose, and capture its baseline again.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_earth_topology_project import top_ports, wire  # noqa: E402
from build_earthing_project import Builder, ROOT  # noqa: E402  (sets up the path and environment)

OUT = os.path.join(ROOT, 'tests', 'projects', 'cov_generator_supply.gepro')

# Categories of the library
CUMMINS = 'DG set 415V - Cummins'
KIRLOSKAR = 'DG set 415V - Kirloskar'
ACB = 'ACB - Schneider MasterPact'
MCCB = 'MCCB - Schneider NSX'
MCB = 'MCB - Schneider Acti9'
ARMOURED = 'Al XLPE - Strip armoured'
CONDUIT = 'Cu PVC - In conduit'
PE_CORE = 'As an additional core\nin cable/ conduit'
PE_STRIP = 'Armour in parallel\nwith external CPC conductor'
B1 = 'Reference method B1 - \nInsulated conductors in conduit \non a wooden wall'
FIXED = 'Fixed equipment'


class LibraryBuilder(Builder):
    """Places elements with the data of a library item, sheet by sheet"""

    def __init__(self, runtime):
        super().__init__(runtime)
        self.used = False

    def new_sheet(self, name, title):
        if self.used:
            self.sheet = self.rt.call('drawing.add_sheet')['value']['uid']
        self.used = True
        self.rt.call('drawing.set_sheet_fields', {'sheet': self.sheet, 'values': {
            'name': name, 'title': title, 'date_of_issue': '2026-12-30'}})

    def insert(self, code, at, port=0, item=None, after=None, trip=None, **fields):
        """``item``: ``(category, name)`` in the library. ``fields`` are set after it, so they win.
        ``after``: fields that can be set only after these. ``trip``: settings of the trip unit"""
        uid = super().insert(code, at, port, **({'ref': fields['ref']} if item else fields))
        if item:
            self.rt.call('library.apply', {'uid': uid, 'category': item[0], 'item': item[1]})
            self.rt.call('drawing.set_fields', {'uids': [uid], 'values': fields})
        if after:
            self.rt.call('drawing.set_fields', {'uids': [uid], 'values': after})
        if trip:
            self.rt.call('protection.set_parameters', {'uid': uid, 'curve': 'pcurve_l', 'parameters': trip})
        return uid


def breaker(ref, item, poles='FP', **fields):
    return ('element_circuitbreaker', dict(ref=ref, item=item, poles=poles, **fields))


def armoured(ref, area, length_km, strip, **fields):
    """Aluminium cable with 3.5 cores in the ground, and beside each run a steel strip (GI) of
    ``strip`` mm² as protective conductor, as usual in India"""
    item = (ARMOURED, '%dsq.mm, 3.5C, A2XFY' % area)
    return ('element_line_cable', dict(ref=ref, item=item, length_km=length_km, cpe=PE_STRIP,
                                       after=dict(cpe_material='Steel', cpe_cross_section=strip), **fields))


def conduit(ref, area, length_km, cores='4x1C'):
    """Copper wires in conduit, with a protective conductor of the same size"""
    return ('element_line_cable', dict(ref=ref, item=(CONDUIT, '%gsq.mm, %s, Y' % (area, cores)), length_km=length_km,
                                       laying_type=B1, cpe=PE_CORE, after=dict(cpe_cross_section=min(area, 16))))


def load(ref, name, sn_kva, cos_phi, **fields):
    return ('element_load', dict(ref=ref, name=name, sn_kva=sn_kva, cos_phi=cos_phi, **{'supply_type': FIXED, **fields}))


def busbar(ref, i_n, isc, n_btm, **fields):
    return ('element_busbar', dict(ref=ref, In=i_n, Isc=isc, n_btm=n_btm, **{'width': 14, **fields}))


def two_supplies(b, code, end_1, end_2, **fields):
    """Busbar or changeover switch below two chains, wired to their ends"""
    x, y = (end_1[0] + end_2[0])/2, max(end_1[1], end_2[1]) + 48
    uid = b.insert(code, (x, y), 1 if code == 'element_co_switch' else 0, **fields)
    for end, top in zip((end_1, end_2), top_ports(b, uid)):
        wire(b, end, top)
    return uid


def solar(ref, p_mw):
    return ('element_staticgenerator', dict(ref=ref, name='SOLAR INVERTER', p_mw=p_mw, q_mvar=0))


def two_sets(b):
    """Sheet 1. G1 is in a plant room, 50 m away from the main board with G2"""
    b.new_sheet('Two sets', 'TWO SETS IN PARALLEL')
    # The usual alternator of a set of 1 MVA. The library has it with 1.03 MVA, so its
    # reactances in pu are converted to 1 MVA
    end_1, _ = b.chain((160, 120), [
        ('element_generator', dict(ref='G1', name='DG SET 1', item=('Alternator 415V - Stamford', '1030kVA, HCI634J'),
                                   sn_mva=1, p_mw=0.8, xdss_pu=round(0.14/1.03, 4), x0_pu=round(0.02/1.03, 4))),
        breaker('Q1', (ACB, '1600A, Micrologic'), trip=dict(i_r=0.9, i_m=3, t_m=0.4)),
        armoured('W1', 300, 0.05, 150, parallel=5)])
    end_2, _ = b.chain((400, 120), [
        ('element_generator', dict(ref='G2', name='DG SET 2', item=(CUMMINS, '500kVA prime, C500D5P'))),
        breaker('Q2', (ACB, '800A, Micrologic'), trip=dict(i_r=0.9, i_m=4, t_m=0.4))])
    b1 = two_supplies(b, 'element_busbar', end_1, end_2, ref='B1', In=2500, Isc=50, n_top=2, n_btm=3, width=24)
    chiller = dict(i_r=0.95, i_m=4, t_m=0.1)
    b.chain(b.bottom(b1, 0), [breaker('Q3', (MCCB, '630A, Micrologic'), trip=chiller),
                              armoured('W3', 300, 0.06, 150, parallel=2), load('X3', 'CHILLER 1', 400, 0.85)])
    b.chain(b.bottom(b1, 1), [breaker('Q4', (MCCB, '630A, Micrologic'), trip=chiller),
                              armoured('W4', 300, 0.06, 150, parallel=2), load('X4', 'CHILLER 2', 400, 0.85)])
    # The distribution board
    _, (*_, b2) = b.chain(b.bottom(b1, 2), [
        breaker('Q5', (MCCB, '400A, Micrologic'), trip=dict(i_r=0.8, i_m=5, t_m=0.2)),
        armoured('W5', 300, 0.12, 300), busbar('B2', 400, 25, 4)])
    b.chain(b.bottom(b2, 0), [breaker('Q6', (MCCB, '100A, TM-D')), armoured('W6', 95, 0.04, 150), load('X6', 'LIFTS', 60, 0.8)])
    b.chain(b.bottom(b2, 1), [breaker('Q7', (MCCB, '100A, TM-D')), armoured('W7', 95, 0.05, 150), load('X7', 'VENTILATION', 60, 0.8)])
    b.chain(b.bottom(b2, 2), [breaker('Q8', (MCB, '50A, C Curve, iC60a')), conduit('W8', 16, 0.03), load('X8', 'LIGHTING', 30, 0.95)])
    # A circuit of one phase, for the unbalanced load flow of a later stage
    b.chain(b.bottom(b2, 3), [breaker('Q9', ('RCBO - IEC 61009-1', '20A, C Curve, 30mA'), poles='SPN', circuit_phases='A'),
                              conduit('W9', 6, 0.025, '2x1C'),
                              ('element_single_phase_load', dict(ref='X9', name='SOCKETS', sn_kva=3, cos_phi=0.9))])


def tap_changer(b):
    """Sheet 2. A set of 11 kV, as used for campuses. The loads are at 415 V"""
    b.new_sheet('Tap changer', 'TAP CHANGER ON A SET')
    b.chain((240, 120), [
        ('element_generator', dict(ref='G11', name='DG SET 11 KV', item=('DG set 11kV - Cummins', '2000kVA prime, C2000D5P'))),
        # Relay at 126 A, 1.5 times the rated current of the transformer (84 A)
        breaker('Q11', ('VCB - IDMT relay', '630A, Extremely inverse'), poles='TP', Un=11, trip=dict(i_s=0.2, tms=0.2)),
        # Taps of +5 to -15 % in steps of 1.25 %, usual in India for a tap changer on load
        ('element_transformer', dict(ref='T11', item=('Oil 11kV/433V - IS 1180 (2021), EEL2', '1600kVA, 11kV/433V'),
                                     oltc=True, tap_min=-12, tap_max=4, tap_step_percent=1.25)),
        breaker('Q12', (ACB, '2500A, Micrologic'), trip=dict(i_r=0.8, t_r=1, i_m=2, t_m=0.3)),
        busbar('B11', 2500, 65, 1),
        breaker('Q13', (ACB, '1600A, Micrologic'), trip=dict(i_r=0.9, t_r=0.5, i_m=2, t_m=0.1)),
        armoured('W13', 300, 0.04, 150, parallel=5),
        load('X13', 'CAMPUS', 1000, 0.85)])


def solar_only(b):
    """Sheet 3. An inverter cannot hold the voltage alone, so there is no result.

    There is no busbar on purpose: with one in a part without grid or set, the calculation of
    the whole project stops (docs/backlog.md, C153). Add one when this is corrected."""
    b.new_sheet('Solar only', 'SOLAR ONLY, NO RESULT')
    b.chain((240, 120), [
        solar('G21', 0.02), breaker('Q21', (MCB, '50A, C Curve, iC60a')), conduit('W21', 16, 0.03), load('X21', 'LIGHTING', 25, 0.9)])


def changeover(b):
    """Sheet 4. The changeover switch is on the set, the grid has no load"""
    b.new_sheet('Changeover', 'CHANGEOVER TO THE SET')
    end_1, _ = b.chain((160, 120), [
        ('element_grid', dict(ref='G41', name='GRID', vn_kv=0.415, s_sc_max_mva=15, s_sc_min_mva=10)),
        breaker('Q41', (MCCB, '100A, TM-D'))])
    end_2, _ = b.chain((320, 120), [
        ('element_generator', dict(ref='G42', name='DG SET', item=(KIRLOSKAR, '62.5kVA prime, 69W50'))),
        breaker('Q42', (MCCB, '100A, TM-D'))])
    k1 = two_supplies(b, 'element_co_switch', end_1, end_2, ref='K41', model='Model 2', poles='FP', In=125, position=2)
    end_k, _ = b.chain(b.bottom(k1), [armoured('W43', 70, 0.03, 75)])
    end_s, _ = b.chain((480, 320), [solar('G46', 0.01), breaker('Q46', (MCB, '20A, C Curve, iC60a'))])
    b41 = two_supplies(b, 'element_busbar', end_k, end_s, ref='B41', In=125, Isc=25, n_top=2, n_btm=2, width=20)
    b.chain(b.bottom(b41, 0), [breaker('Q44', (MCB, '32A, C Curve, iC60a')), conduit('W44', 10, 0.02), load('X44', 'LIGHTING', 15, 0.95)])
    # C63 trips at once from 630 A. That is 7 times the rated current of the set (87 A)
    b.chain(b.bottom(b41, 1), [breaker('Q45', (MCB, '63A, C Curve, iC60a')), conduit('W45', 25, 0.02), load('X45', 'FIRE PUMP', 30, 0.8)])


def rating(b):
    """Sheet 5. Two sets that are not used as they are rated"""
    b.new_sheet('Set rating', 'OVERLOAD, POWER BACK')
    b.chain((160, 120), [
        ('element_generator', dict(ref='G51', name='DG SET, TOO SMALL', item=(CUMMINS, '35kVA prime, CI 35D5P'))),
        breaker('Q51', (MCCB, '63A, TM-D')), busbar('B51', 63, 25, 1),
        breaker('Q52', (MCB, '63A, C Curve, iC60a')), conduit('W52', 25, 0.02), load('X52', 'PUMPS', 40, 0.8)])
    # 60 kW of solar and 27 kW of load
    end_1, _ = b.chain((400, 120), [
        ('element_generator', dict(ref='G53', name='DG SET', item=(CUMMINS, '82.5kVA prime, C82.5D5P'))),
        breaker('Q53', (MCCB, '125A, TM-D'))])
    end_2, _ = b.chain((560, 120), [solar('G55', 0.06), breaker('Q55', (MCB, '100A, C Curve, C120'))])
    b53 = two_supplies(b, 'element_busbar', end_1, end_2, ref='B53', In=125, Isc=25, n_top=2, n_btm=1, width=20)
    b.chain(b.bottom(b53), [breaker('Q54', (MCB, '50A, C Curve, iC60a')), conduit('W54', 16, 0.02), load('X54', 'OFFICES', 30, 0.9)])


def build(runtime):
    b = LibraryBuilder(runtime)
    for sheet in (two_sets, tap_changer, solar_only, changeover, rating):
        sheet(b)
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'GENERATOR SUPPLIES'}}})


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
