"""Build the bundled block library ``gelectrical/database/blocks`` (ADR 0085).

    pixi run build-blocks

The blocks are drawn with the service commands, as a user would, and saved
with the same code. Change them here and run the script again; do not edit
the JSON files.

Where the values come from:

* Boards: the number of ways and the incomer ratings that makers list for
  SPN and TPN boards (4 to 12 ways, 125 A and 250 A pan assemblies).
* Breaker ratings: the preferred ratings of IEC 60898-1 and IEC 60947-2 that
  the program offers. Breaking capacity: 10 kA for MCBs, RCCBs (the preset of
  the program) and the lowest common class of the library makers above the
  transformer's fault level for MCCBs (36 kA) and ACBs (50 and 65 kA).
* Transformers and motors: the library items (IS 1180 level 2, IE3).
* Generators: X''d is the preset of the program (0.12 pu), Rdss follows from
  it (0.15 X''d, IEC 60909-0 6.6.1). The user enters the data sheet values.
* Cables: the smallest size whose rating, as the program works it out for
  the preset laying, carries the rating of the breaker.
* Loads are left out, as they belong to the project.
"""

import json
import math
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gelectrical.core.paths import abs_path  # noqa: E402
from gelectrical.persistence import blocks  # noqa: E402

M = 8       # drawing points per symbol unit
GRID = 16   # wire points stand on this grid
BAY = 8     # distance between ways, symbol units: on the grid, and 12 ways fit on an A3 sheet
START = (400, 80)
CPE_CORE = 'As an additional core\nin cable/ conduit'
CABLE_SIZES = (2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300)
MCCB_RATINGS = (16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 320, 400, 500, 630)
ACB_RATINGS = (800, 1000, 1250, 1600, 2000, 2500, 3200, 4000)
U_KV = 0.415


class Drawing:
    """An empty project in which one block is drawn"""

    def __init__(self, runtime):
        self.rt = runtime
        runtime.call('project.new')
        self.sheet = runtime.call('project.state')['sheets'][0]['uid']

    def add(self, code, at, port=0, orientation='vertical', **fields):
        value = self.rt.call('drawing.insert', {'sheet': self.sheet, 'code': code, 'x': at[0], 'y': at[1],
                                                'attachment_port': port, 'orientation': orientation,
                                                'fields': fields or None})['value']
        return value['uids'][0]

    def element(self, uid):
        return self.rt.call('drawing.element', {'uid': uid})

    def bottom(self, uid):
        """Ports on the lower side, from left to right"""
        ports = [tuple(p) for p in self.element(uid)['ports']]
        low = max(y for _x, y in ports)
        return sorted(p for p in ports if p[1] == low)

    def wire(self, *points):
        # A point off the grid would be moved to it, which gives a slanted wire
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            assert x1 == x2 or y1 == y2, points
        assert all(x % GRID == 0 and y % GRID == 0 for x, y in points[1:-1]), points
        self.rt.call('drawing.add_wire', {'sheet': self.sheet, 'points': [list(p) for p in points]})

    def uids(self):
        return [e['uid'] for e in self.rt.call('drawing.sheet', {'sheet': self.sheet})['elements']]

    def assemble(self, name, text=''):
        self.rt.call('drawing.assemble', {'uids': self.uids()})
        frame = [e['uid'] for e in self.rt.call('drawing.sheet', {'sheet': self.sheet})['elements']
                 if e['code'] == 'element_assembly']
        self.rt.call('drawing.set_fields', {'uids': frame, 'values': {'name': name, 'text1': text}})

    # Devices

    def breaker(self, at, subtype, i_n, poles, name='', **fields):
        isc = 10 if subtype in ('MCB', 'RCCB', 'RCBO') else 36 if subtype == 'MCCB' else 50
        values = dict(type='LV breakers', subtype=subtype, poles=poles, In=i_n, name=name, Isc=isc)
        if subtype == 'ACB':
            values['prot_curve_type'] = 'Microprocessor'
            values['drawout'] = True
        values.update(fields)
        return self.add('element_circuitbreaker', at, **values)

    def busbar(self, at, i_n, isc, ways, bay=BAY, port=0, n_top=1):
        return self.add('element_busbar', at, port, In=i_n, Isc=isc, n_top=n_top, n_btm=ways, width=bay)

    def cable(self, at, i_n, neutral=True):
        """Cable for a breaker of ``i_n`` amperes, PE as a core of the cable
        (sizes of IEC 60364-5-54 Table 54.2)"""
        uid = self.add('element_line_cable', at)
        for size in CABLE_SIZES:
            pe = size if size <= 16 else 16 if size <= 35 else next(s for s in CABLE_SIZES if s >= size/2)
            self.rt.call('drawing.set_fields', {'uids': [uid], 'values': {'cpe': CPE_CORE}})
            self.rt.call('drawing.set_fields', {'uids': [uid], 'values': {
                'conductor_cross_section': size, 'cpe_cross_section': pe, 'neutral_xsec': 1 if neutral else 0}})
            if self.element(uid)['fields']['max_i_ka']*1000 >= i_n:
                return uid
        raise ValueError('No cable for %g A' % i_n)


def next_rating(ratings, current):
    return next(rating for rating in ratings if rating >= current)


def _text(value):
    return '%g' % value


# Distribution boards -----------------------------------------------------

def single_phase_board(d, ways, rccb):
    """SPN board: double pole incomer, an RCCB where asked, one single pole
    MCB for each way"""
    point = d.bottom(d.breaker(START, 'MCB', 40, 'DP', 'Incomer'))[0]
    if rccb:
        point = d.bottom(d.breaker(point, 'RCCB', 40, 'DP', 'RCCB', I0=0.03))[0]
    bus = d.busbar(point, 63, 10, ways)
    for way, port in enumerate(d.bottom(bus), start=1):
        d.breaker(port, 'MCB', 16, 'SP', 'Way %d' % way)
    d.assemble('SPN DB, %d way' % ways, '1 phase' + (', RCCB 30 mA' if rccb else ''))


def three_phase_board(d, ways, common_rccb=False, phase_rccb=False):
    """TPN board with single pole outgoing ways. Each phase is one row: a
    busbar with ``ways`` MCBs, behind its own RCCB in a segregated board."""
    point = d.bottom(d.breaker(START, 'MCB', 63, 'FP', 'Incomer'))[0]
    if common_rccb:
        point = d.bottom(d.breaker(point, 'RCCB', 63, 'FP', 'RCCB', I0=0.03))[0]
    drops = d.bottom(d.busbar(point, 100, 10, 3, bay=10))
    right = drops[-1][0]
    row_height = 18*M
    first_row = drops[0][1] + (10*M if phase_rccb else 4*M)
    # The phases drop from right to left, so that no wire crosses a row
    for row, (phase, port) in enumerate(zip('ABC', reversed(drops))):
        if phase_rccb:
            port = d.bottom(d.breaker(port, 'RCCB', 63, 'DP', 'RCCB ' + phase, I0=0.03))[0]
        # Step 1: the row starts to the right of the drops; its busbar is fed
        # at its (centred) upper port
        top = first_row + row*row_height
        feed = (right + 6*M + ((ways - 1)//2)*BAY*M, top)
        d.wire(port, (port[0], top - 2*M), (feed[0], top - 2*M), feed)
        bus = d.busbar(feed, 63, 10, ways)
        # Step 2: its ways
        for way, outgoing in enumerate(d.bottom(bus), start=1):
            d.breaker(outgoing, 'MCB', 16, 'SP', '%d%s' % (way, phase))
    note = 'RCCB 30 mA for each phase' if phase_rccb else 'RCCB 30 mA' if common_rccb else 'single pole outgoing'
    d.assemble('TPN DB, %d way' % ways, note)


def vertical_board(d, ways, incomer, i_incomer, outgoing, i_outgoing):
    """Vertical TPN board: triple pole outgoing ways on one busbar"""
    isc = 36 if outgoing == 'MCCB' else 10
    point = d.bottom(d.breaker(START, incomer, i_incomer, 'FP', 'Incomer'))[0]
    bus = d.busbar(point, max(i_incomer, 100), isc, ways, bay=10)
    for way, port in enumerate(d.bottom(bus), start=1):
        d.breaker(port, outgoing, i_outgoing, 'TP', 'Way %d' % way)
    d.assemble('Vertical TPN DB, %d way' % ways, '%s incomer, %s outgoing' % (incomer, outgoing))


# Supplies ----------------------------------------------------------------

def main_breaker(d, at, current, name):
    """Main breaker for ``current``: an MCCB up to 630 A, an ACB above"""
    if current <= MCCB_RATINGS[-1]:
        rating = next_rating(MCCB_RATINGS, current)
        return d.breaker(at, 'MCCB', rating, 'FP', name, prot_curve_type='Microprocessor'), rating
    rating = next_rating(ACB_RATINGS, current)
    return d.breaker(at, 'ACB', rating, 'FP', name), rating


def transformer_supply(d, kva):
    category = '11kV/433V, IS-1180, Energy Efficiency Level 2'
    trafo = d.add('element_transformer', START)
    d.rt.call('library.apply', {'uid': trafo, 'category': category, 'item': '%dkVA, 11kV/433V' % kva})
    fields = d.element(trafo)['fields']
    # Fault level of the transformer alone (kA), voltage factor 1.05 (IEC 60909-0, 6 % tolerance)
    fault = 1.05*kva/1000/(math.sqrt(3)*U_KV)/(fields['vk_percent']/100)
    breaker, rating = main_breaker(d, d.bottom(trafo)[0], kva/(math.sqrt(3)*U_KV), 'LV main')
    isc = 36 if rating <= 630 else 50
    if fault > isc:
        isc = 65
    d.rt.call('drawing.set_fields', {'uids': [breaker], 'values': {'Isc': isc}})
    d.busbar(d.bottom(breaker)[0], rating, isc, 3)


def generator_supply(d, kva):
    sn = kva/1000
    generator = d.add('element_generator', START, vn_kv=U_KV, sn_mva=sn, p_mw=0.8*sn, cos_phi=0.8, xdss_pu=0.12,
                      rdss_ohm=float('%.3g' % (0.15*0.12*U_KV**2/sn)), name='DG SET')
    breaker, rating = main_breaker(d, d.bottom(generator)[0], kva/(math.sqrt(3)*U_KV), 'DG main')
    d.busbar(d.bottom(breaker)[0], rating, 36 if rating <= 630 else 50, 3)


def changeover_supply(d, rating):
    """Mains and generator incomers on a changeover switch"""
    subtype = 'MCCB'
    mains = d.breaker(START, subtype, rating, 'FP', 'Mains')
    dg = d.breaker((START[0] + 16*M, START[1]), subtype, rating, 'FP', 'DG')
    # Model 2 has its common terminal on the lower side
    a, b = d.bottom(mains)[0], d.bottom(dg)[0]
    switch = d.add('element_co_switch', (a[0] + 6*M, a[1] + 4*M), 1, In=rating, poles='FP', name='Mains / DG',
                   model='Model 2')
    ports = [tuple(p) for p in d.element(switch)['ports']]
    first, second = ports[1], ports[2]
    assert first[1] == second[1] < ports[0][1] and first[0] < second[0], ports
    d.wire(a, (a[0], first[1] - 2*M), (first[0], first[1] - 2*M), first)
    d.wire(b, (b[0], second[1] - 2*M), (second[0], second[1] - 2*M), second)
    d.busbar(ports[0], rating, 36, 3)


def bus_coupler(d, rating):
    """Two busbar sections joined by a coupler"""
    subtype = 'ACB' if rating > 630 else 'MCCB'
    isc = 50 if subtype == 'ACB' else 36
    left = d.busbar(START, rating, isc, 4)
    a = d.bottom(left)[-1]
    low = a[1] + 4*M
    coupler = d.breaker((a[0] + 6*M, low), subtype, rating, 'FP', 'Coupler')
    end = d.bottom(coupler)[0]
    d.wire(a, (a[0], low - 2*M), (a[0] + 6*M, low - 2*M), (a[0] + 6*M, low))
    right_port = (a[0] + 24*M, START[1])
    right = d.busbar(right_port, rating, isc, 4)
    b = d.bottom(right)[0]
    d.wire(end, (end[0], end[1] + 2*M), (b[0], end[1] + 2*M), b)


# Outgoing circuits -------------------------------------------------------

def feeder(d, subtype, i_n):
    breaker = d.breaker(START, subtype, i_n, 'FP')
    d.cable(d.bottom(breaker)[0], i_n)


def motor_starter(d, kw):
    """Direct on line starter: magnetic breaker, contactor with overload
    relay set to the motor current, cable and motor. Relay class 20: the
    lowest class that the starting current of the IE3 motors does not trip"""
    breaker = d.breaker(START, 'MCCB', 16, 'TP', prot_curve_type='Magnetic')
    # The contactor is drawn first with any rating; the motor gives it
    contactor = d.add('element_contactor', d.bottom(breaker)[0], trip_unit=True, prot_curve_type='Class 20')
    cable = d.cable(d.bottom(contactor)[0], 16, neutral=False)
    motor = d.add('element_async_motor_3ph', d.bottom(cable)[0])
    d.rt.call('library.apply', {'uid': motor, 'category': 'IE3 (Premium efficiency)', 'item': '%skW, 4P, IE3' % _text(kw)})
    fields = d.element(motor)['fields']
    current = fields['p_kw']/(fields['efficiency']/100)/fields['cos_phi']/(math.sqrt(3)*fields['vn_kv'])
    rating = next_rating(MCCB_RATINGS, current)
    d.rt.call('drawing.set_fields', {'uids': [breaker], 'values': {'In': rating}})
    d.rt.call('drawing.set_fields', {'uids': [contactor], 'values': {'In': math.ceil(current*10)/10, 'Isc': 36}})
    # The cable for the breaker rating
    at = tuple(d.element(cable)['ports'][0])
    d.rt.call('drawing.delete', {'uids': [cable]})
    d.cable(at, rating, neutral=False)


def capacitor_bank(d, kvar):
    """Breaker and contactor for 1.5 times the rated current: IEC 60831-1
    allows 1.3 times for harmonics, and the capacitance tolerance adds to it"""
    current = kvar/(math.sqrt(3)*U_KV)
    breaker = d.breaker(START, 'MCCB', next_rating(MCCB_RATINGS, 1.5*current), 'TP')
    contactor = d.add('element_contactor', d.bottom(breaker)[0], type='AC-6b', In=math.ceil(current))
    d.add('element_shunt_cap', d.bottom(contactor)[0], q_kvar=-kvar, vn_kv=U_KV)


# The library -------------------------------------------------------------

NOTE_DB = ' Outgoing ratings are 16 A; change them to suit the circuits.'
SPN, TPN, VTPN = 'Distribution boards, 1 phase', 'Distribution boards, 3 phase', 'Distribution boards, vertical'
SUPPLY, OUTGOING = 'Supplies and main boards', 'Outgoing circuits'


def library():
    """``(id, name, category, description, family, options, function,
    arguments)`` of every block. The options tell the variants of a family
    apart; the arguments draw the variant."""
    for n in (4, 6, 8, 12):
        yield ('spn-%d' % n, 'SPN DB, %d way' % n, SPN,
               '40 A double pole MCB incomer, single pole MCBs.' + NOTE_DB,
               'SPN DB', {'Ways': str(n), 'RCCB': 'None'},
               single_phase_board, (n, False))
        yield ('spn-rccb-%d' % n, 'SPN DB with RCCB, %d way' % n, SPN,
               '40 A double pole MCB incomer, 40 A 30 mA RCCB, single pole MCBs.' + NOTE_DB,
               'SPN DB', {'Ways': str(n), 'RCCB': '30 mA'},
               single_phase_board, (n, True))
        yield ('tpn-%d' % n, 'TPN DB, %d way' % n, TPN,
               '63 A four pole MCB incomer, %d single pole MCBs on each phase.' % n + NOTE_DB,
               'TPN DB', {'Ways': str(n), 'RCCB': 'None'},
               three_phase_board, (n,))
        yield ('tpn-rccb-%d' % n, 'TPN DB with RCCB, %d way' % n, TPN,
               '63 A four pole MCB incomer and 63 A 30 mA four pole RCCB, %d single pole MCBs on each phase.' % n
               + NOTE_DB,
               'TPN DB', {'Ways': str(n), 'RCCB': 'Common, 30 mA'},
               three_phase_board, (n, True))
        yield ('tpn-phase-rccb-%d' % n, 'TPN DB, phase segregated with RCCBs, %d way' % n, TPN,
               '63 A four pole MCB incomer, a 63 A 30 mA double pole RCCB for each phase, %d single pole MCBs'
               ' on each phase.' % n + NOTE_DB,
               'TPN DB', {'Ways': str(n), 'RCCB': 'Each phase, 30 mA'},
               three_phase_board, (n, False, True))
        yield ('vtpn-mcb-mcb-%d' % n, 'Vertical DB, MCB incomer 63 A, MCB outgoing, %d way' % n, VTPN,
               'Four pole MCB incomer, 32 A triple pole MCBs.',
               'Vertical DB', {'Ways': str(n), 'Incomer': 'MCB 63 A', 'Outgoing': 'MCB 32 A'},
               vertical_board, (n, 'MCB', 63, 'MCB', 32))
        yield ('vtpn-mccb-mcb-%d' % n, 'Vertical DB, MCCB incomer 125 A, MCB outgoing, %d way' % n, VTPN,
               'Four pole MCCB incomer, 32 A triple pole MCBs.',
               'Vertical DB', {'Ways': str(n), 'Incomer': 'MCCB 125 A', 'Outgoing': 'MCB 32 A'},
               vertical_board, (n, 'MCCB', 125, 'MCB', 32))
        yield ('vtpn-mccb-mccb-%d' % n, 'Vertical DB, MCCB incomer 250 A, MCCB outgoing, %d way' % n, VTPN,
               'Four pole MCCB incomer, 63 A triple pole MCCBs.',
               'Vertical DB', {'Ways': str(n), 'Incomer': 'MCCB 250 A', 'Outgoing': 'MCCB 63 A'},
               vertical_board, (n, 'MCCB', 250, 'MCCB', 63))
    for kva in (250, 500, 630, 1000, 1250, 1600, 2000, 2500):
        yield ('transformer-%d' % kva, 'Transformer incomer, %d kVA' % kva, SUPPLY,
               '11/0.433 kV transformer (IS 1180, level 2), LV main breaker and main busbar.'
               ' Set the earth networks of the transformer.',
               'Transformer incomer', {'Rating': '%d kVA' % kva},
               transformer_supply, (kva,))
    for kva in (125, 250, 500, 1000):
        yield ('generator-%d' % kva, 'Generator incomer, %d kVA' % kva, SUPPLY,
               "Generator, main breaker and busbar. X''d is 0.12 pu until you enter the data sheet value. An analysis"
               ' needs an external grid in the network as well.'
               ' Set the earth networks of the generator.',
               'Generator incomer', {'Rating': '%d kVA' % kva},
               generator_supply, (kva,))
    for rating in (100, 250, 400, 630):
        yield ('changeover-%d' % rating, 'Mains / DG changeover, %d A' % rating, SUPPLY,
               'Mains and generator breakers, four pole changeover switch and busbar.',
               'Mains / DG changeover', {'Rating': '%d A' % rating},
               changeover_supply, (rating,))
    for rating in (400, 630, 1000, 1600, 2500):
        yield ('coupler-%d' % rating, 'Bus coupler, %d A' % rating, SUPPLY,
               'Two busbar sections with a coupler.',
               'Bus coupler', {'Rating': '%d A' % rating},
               bus_coupler, (rating,))
    for subtype, i_n in (('MCB', 32), ('MCB', 63), ('MCCB', 100), ('MCCB', 160), ('MCCB', 250), ('MCCB', 400)):
        yield ('feeder-%d' % i_n, 'Feeder, %s %d A' % (subtype, i_n), OUTGOING,
               'Four pole breaker and copper XLPE cable in the ground, sized for the breaker. Set the length and'
               ' the laying.',
               'Feeder', {'Breaker': '%d A %s' % (i_n, subtype)},
               feeder, (subtype, i_n))
    for kw in (2.2, 5.5, 7.5, 11, 15, 22, 30, 37, 45, 55, 75):
        yield ('motor-dol-%s' % _text(kw).replace('.', '-'), 'Motor, direct on line, %s kW' % _text(kw), OUTGOING,
               'Magnetic breaker, contactor with overload relay, cable and IE3 motor.',
               'Motor, direct on line', {'Motor': '%s kW, IE3' % _text(kw)},
               motor_starter, (kw,))
    for kvar in (25, 50, 100):
        yield ('capacitor-%d' % kvar, 'Capacitor bank, %d kVAr' % kvar, OUTGOING,
               'Breaker, contactor and capacitor.',
               'Capacitor bank', {'Rating': '%d kVAr' % kvar},
               capacitor_bank, (kvar,))


def _slim(content):
    """Leave out the curves that the program works out from the other fields"""
    for model in content['elements']:
        fields = model['fields']
        if not fields.get('custom', {}).get('value'):
            for code in ('pcurve_l', 'pcurve_g', 'dcurve'):
                if code in fields:
                    fields[code]['value'] = None
    return content


def build(target, only=None):
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    data_dir = tempfile.mkdtemp(prefix='gelectrical_blocks_')
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(data_dir, persist=False))
    count = 0
    try:
        for block_id, name, category, description, family, options, function, arguments in library():
            if only and block_id not in only:
                continue
            drawing = Drawing(runtime)
            function(drawing, *arguments)
            session = next(iter(runtime.sessions.values()))
            sheet = session.project.drawing_models[0]
            content = _slim(blocks.block_content(sheet, list(sheet.elements)))
            blocks.write_block(name, category, description, content, block_id=block_id, target=target,
                               family=family, options=options)
            count += 1
    finally:
        runtime.close()
        shutil.rmtree(data_dir, ignore_errors=True)
    return count


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else abs_path('database', 'blocks')
    os.makedirs(target, exist_ok=True)
    count = build(target)
    # Files of blocks that are not in the list any more
    known = {entry[0] + '.json' for entry in library()}
    for name in os.listdir(target):
        if name.endswith('.json') and name not in known:
            os.remove(os.path.join(target, name))
    size = sum(os.path.getsize(os.path.join(target, name)) for name in os.listdir(target))
    print(json.dumps({'blocks': count, 'kB': round(size/1024), 'folder': target}))


if __name__ == '__main__':
    main()
