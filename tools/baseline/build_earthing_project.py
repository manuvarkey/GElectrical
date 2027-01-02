#!/usr/bin/env python3
"""Build ``tests/projects/cov_earthing.gepro`` (ADR 0037) through the services.

The first coverage projects were built with the retired GTK editor and have no
script. This one uses the backend services (the same commands as the desktop
editor) so it can be regenerated headless::

    pixi run -e test python tools/baseline/build_earthing_project.py

Zones: TN-C with a TN-C-S busbar override (E-01 pass, E-04/E-05 failures,
E-13), IT with an IMD and leakage capacitance (E-11, E-12), TT with and
without an RCD (E-08, E-10; cables without a protective conductor back to
the source, ADR 0038), and two TN-S generators in parallel (E-03).
Regenerate only on purpose and re-capture the baseline afterwards.
"""

import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.modules.setdefault('gi', None)
os.environ.setdefault('GELECTRICAL_USER_DATA_DIR', tempfile.mkdtemp(prefix='gelectrical_build_'))

OUT = os.path.join(ROOT, 'tests', 'projects', 'cov_earthing.gepro')
A1 = 'Reference method A1 - \nInsulated conductors in conduit \nin a thermally insulated wall'


V1_CODES = ('neutral_body', 're_earth', 're_ohm', 'rb_earth', 'rb_ohm', 'earth_electrode', 'r_electrode')


def _is_v1(code, key, value=None):
    """True for a version 1 earthing input (a grid *Electrode* with RB too)"""
    if code == 'element_grid' and key == 'neutral_earthing':
        return value == 'Electrode'
    return key.replace('_mv', '').replace('_lv', '') in V1_CODES


class Builder:
    def __init__(self, runtime):
        self.rt = runtime
        self.sheet = runtime.call('project.state')['sheets'][0]['uid']

    def insert(self, code, at, port=0, **fields):
        # Version 1 earthing inputs (RE, RB, Linked / Separate, busbar
        # electrode) become earth networks after the insert (ADR 0047)
        v1 = {key: fields.pop(key) for key in list(fields) if _is_v1(code, key, fields[key])}
        result = self.rt.call('drawing.insert', {'sheet': self.sheet, 'code': code, 'x': at[0], 'y': at[1],
                                                 'attachment_port': port, 'fields': fields})
        uid = result['value']['uids'][0]
        if v1:
            self.set_v1(uid, code, dict(fields, **v1))
        return uid

    def set_v1(self, uid, code, values, default_system='TN-S'):
        """Give element ``uid`` the earth networks of version 1 inputs
        (``migrations.v1_networks``, as the file migration does)"""
        from gelectrical.model import earthnetworks
        from gelectrical.persistence import migrations
        listed = self.rt.call('earthnetworks.get')
        networks = earthnetworks.networks_from_storage(listed)
        added = []

        def new_network(name, r):
            added.append(earthnetworks.add_network(networks, name, r))
            return added[-1]

        ref = values.get('ref', '')
        new_fields = migrations.v1_networks(code, values, ref, default_system, new_network)
        items = [dict(item, uid=key) if key not in added else {'name': item['name'], 'r_earth': item['r_earth']}
                 for key, item in networks.items()]
        listing = self.rt.call('earthnetworks.set', {'networks': items})['value']
        # New networks are numbered in order after the listed ones
        uids = dict(zip(added, [item['uid'] for item in listing[len(listing) - len(added):]]))
        given = values
        values = {key: uids.get(value, value) for key, value in new_fields.items()}
        if code == 'element_busbar':
            values.setdefault('earth_network', '')
        # The neutral network of an isolated neutral is hidden (not editable)
        values = {key: value for key, value in values.items()
                  if not (key.startswith('neutral_network')
                          and given.get(key.replace('neutral_network', 'neutral_earthing')) == 'Isolated')}
        self.rt.call('drawing.set_fields', {'uids': [uid], 'values': values})

    def ports(self, uid):
        return [tuple(p) for p in self.rt.call('drawing.element', {'uid': uid})['ports']]

    def bottom(self, uid, index=-1):
        ports = self.ports(uid)
        low = max(p[1] for p in ports)
        return sorted((p for p in ports if p[1] == low), key=lambda p: p[0])[index]

    def chain(self, at, specs):
        uids = []
        point = at
        for code, fields in specs:
            uid = self.insert(code, point, 0, **fields)
            uids.append(uid)
            point = self.bottom(uid)
        return point, uids


def mcb(ref, i_n, **extra):
    return ('element_circuitbreaker', dict(ref=ref, type='LV breakers', subtype='MCB', In=i_n, **extra))


def rcd(ref, subtype, i0, i_n=40, **extra):
    return ('element_circuitbreaker', dict(ref=ref, type='LV breakers', subtype=subtype, In=i_n, I0=i0, **extra))


def cable(ref, area, **extra):
    # Final circuits in conduit (PVC, method A1), set here because a new
    # cable is an armoured XLPE cable in the ground (R06)
    values = dict(ref=ref, conductor_cross_section=area, length_km=0.03, insulation_material='PVC',
                  laying_type=A1)
    values.update(extra)
    return ('element_line_cable', values)


def source_column(b, x, grid_ref, trafo_ref, bus_ref, trafo_fields, bus_fields):
    point, (grid, trafo, bus) = b.chain((x, 40), [
        ('element_grid', dict(ref=grid_ref)),
        ('element_transformer', dict(ref=trafo_ref, **trafo_fields)),
        ('element_busbar', dict(ref=bus_ref, n_btm=2, **bus_fields)),
    ])
    return bus


def build(runtime):
    b = Builder(runtime)
    # TN-C supply, PEN split at B2 (TN-C-S)
    b1 = source_column(b, 96, 'G1', 'T1', 'B1', {'earthing_system': 'TN-C'}, {})
    _, (q1, w1, b2) = b.chain(b.bottom(b1, 0), [
        mcb('Q1', 63, poles='TP'), cable('W1', 16, cpe='Neutral'),
        ('element_busbar', dict(ref='B2', n_btm=1, earthing_system='TN-C-S')),
    ])
    b.chain(b.bottom(b2), [rcd('Q2', 'RCBO', 0.03, 16), cable('W2', 2.5), ('element_load', dict(ref='X1'))])
    b.chain(b.bottom(b1, 1), [mcb('Q3', 25, poles='TPN'), cable('W3', 4, cpe='Neutral'),
                              ('element_load', dict(ref='X2', supply_type='Fixed equipment'))])
    # IT supply with IMD and leakage capacitance
    b3 = source_column(b, 400, 'G2', 'T2', 'B3',
                       {'earthing_system': 'IT', 'imd_provided': True, 'it_c_leak_uf': 1.0,
                        'neutral_earthing': 'Isolated', 're_earth': 'Electrode', 're_ohm': 10}, {})
    b.chain(b.bottom(b3, 0), [mcb('Q4', 32), cable('W4', 6), ('element_load', dict(ref='X3'))])
    # TT supply: one outgoing circuit with an RCD, one without. No protective
    # conductor back to the source (CPE None): the earth fault current returns
    # through earth (ADR 0038)
    b4 = source_column(b, 704, 'G3', 'T3', 'B4', {'earthing_system': 'TT', 're_earth': 'Electrode', 're_ohm': 50}, {})
    b.chain(b.bottom(b4, 0), [rcd('Q5', 'RCCB', 0.3, 40), mcb('Q6', 16), cable('W5', 2.5, cpe='None'),
                              ('element_load', dict(ref='X4'))])
    b.chain(b.bottom(b4, 1), [mcb('Q7', 16), cable('W6', 2.5, cpe='None'), ('element_load', dict(ref='X5'))])
    # Two TN-S generators in parallel on B5
    _, (g4,) = b.chain((1008, 40), [('element_generator', dict(ref='G4', earthing_system='TN-S'))])
    b5 = b.insert('element_busbar', b.bottom(g4), 0, ref='B5', n_top=2, n_btm=1)
    top = sorted((p for p in b.ports(b5) if p[1] == min(q[1] for q in b.ports(b5))), key=lambda p: p[0])
    b.insert('element_generator', top[1], 0, ref='G5', earthing_system='TN-S')
    b.chain(b.bottom(b5), [mcb('Q8', 20), cable('W7', 4), ('element_load', dict(ref='X6'))])
    sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
    runtime.call('project.set_settings', {'values': {'Simulation': sim,
                                                     'Information': {'project_name': 'COV EARTHING'}}})


def write_project(build, out):
    """Write the project that ``build(runtime)`` draws to the file ``out``"""
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    runtime = Runtime(emit=lambda event: None,
                      settings=SettingsStore(os.environ['GELECTRICAL_USER_DATA_DIR'], persist=False))
    try:
        runtime.call('project.new')
        build(runtime)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        runtime.call('project.save_as', {'path': out})
        print('written', out)
    finally:
        runtime.close()


if __name__ == '__main__':
    write_project(build, OUT)
