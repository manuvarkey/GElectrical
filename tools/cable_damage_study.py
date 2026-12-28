#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare damage curves of cables between 5 s and the overload range (study for ADR 0093).

This script changes nothing: it takes the current rating Iz, the short-time rating k S and
the trip curves from the engine and compares ways to draw the damage curve::

    pixi run python tools/cable_damage_study.py check      # methods against published values
    pixi run python tools/cable_damage_study.py curves     # withstand times at multiples of Iz
    pixi run python tools/cable_damage_study.py strict     # where a method is stricter than master
    pixi run python tools/cable_damage_study.py devices    # devices that meet 433.1 exactly
    pixi run python tools/cable_damage_study.py conflicts  # currents at which those are slower than master
    pixi run python tools/cable_damage_study.py heat       # temperatures at 1.45 Iz

The constants are marked with their source. *Not confirmed* means that the text of the
standard was not read (see the ADR)."""

import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.modules.setdefault('gi', None)

from gelectrical.model import project  # noqa: E402,F401  (import order: model before elementmodel)
from gelectrical.elementmodel.line import LTCableIEC  # noqa: E402
from gelectrical.elementmodel.switch import CircuitBreaker, Fuse  # noqa: E402

SETTINGS = {'Simulation': {'grid_frequency': {'value': 50}}}
HOUR = 3600
PVC, XLPE = 'PVC', 'XLPE/EPR'
SIZES = (1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400)
SHOWN = (1.5, 10, 50, 120, 240, 400)
METHODS = {'air': 'Reference method E', 'buried': 'Reference method D2'}
# Normal and short circuit temperature (degC): IEC 60724 Table 1 and IEC 60502-1 Table 3, read in the text,
# valid up to 5 s only
T_NORMAL = {PVC: 70, XLPE: 90}
T_SHORT = {PVC: 160, XLPE: 250}
# Reference ambient temperature of the ratings (IEC 60364-5-52): air, ground
T_AMBIENT = {'air': 30, 'buried': 20}
# Overload temperature for hours. XLPE 130: SKM guide after IEEE 242, makers (secondary). PVC 90: ASSUMED, 20 K above
# normal as IEEE 242 has for THW (75 to 95). No source was found for PVC of 70 degC
T_OVERLOAD = {PVC: 90, XLPE: 130}
# IEC 60949 Table III, X and Y. XLPE from a secondary source; PVC worked out in check()
NON_ADIABATIC = {('Copper', PVC): (0.29, 0.06), ('Copper', XLPE): (0.41, 0.12),
                 ('Aluminium', PVC): (0.40, 0.08), ('Aluminium', XLPE): (0.57, 0.16)}
SHORT_NAME = {'Copper': 'Cu', 'Aluminium': 'Al'}
BETA = {'Copper': 234.5, 'Aluminium': 228}
MULTIPLES = (1.45, 1.6, 2, 2.5, 3, 5, 10)


class Cable:
    """One cable at the reference conditions of its rating"""

    def __init__(self, material, insulation, place, size):
        self.material, self.insulation, self.place, self.size = material, insulation, place, size
        line = LTCableIEC(project_settings=SETTINGS)
        line.model_loading = True
        laying = next(name for name in line.laying_types if name.startswith(METHODS[place]))
        for code, value in (('conductor_material', material), ('insulation_material', insulation),
                            ('laying_type', laying), ('conductor_cross_section', size)):
            line.set_text_field_value(code, value)
        line.model_loading = False
        line.calculate_parameters()
        self.line = line
        self.known = line.rating_covered and line.fields['max_i_ka']['value'] > 0
        self.i_z = line.fields['max_i_ka']['value']*1000
        self.ks = line.fields['phase_sc_current_rating']['value']*1000

    @property
    def name(self):
        return '%s %s %s %g' % (SHORT_NAME[self.material], self.insulation[:4], self.place, self.size)


# Withstand time (s) at i_a. inf: for good

def adiabatic(cable, i_a):
    """t = (k S / I)^2, IEC 60364-4-43 434.5.2, also beyond the 5 s it is given for"""
    return (cable.ks/i_a)**2


def straight(cable, i_a, t_end):
    """Straight line on the logarithmic chart from 1.45 Iz at ``t_end`` to 10 s, then adiabatic"""
    i_end, i_10 = 1.45*cable.i_z, cable.ks/math.sqrt(10)
    if i_a < i_end*(1 - 1e-9):
        return math.inf
    if i_a >= i_10:
        return adiabatic(cable, i_a)
    return 10*(t_end/10)**(math.log(i_10/i_a)/math.log(i_10/i_end))


def master(cable, i_a):
    return straight(cable, i_a, HOUR)


def by_rating(cable, i_a):
    """Branch commit 3c7fdf8b: 1 h to 4 h by the rated current"""
    return straight(cable, i_a, next((h for limit, h in ((63, 1), (160, 2), (400, 3)) if cable.i_z <= limit), 4)*HOUR)


def heating(i_ratio2, ratio, tau):
    """Time in which a body with one time constant ``tau`` (s) goes from its normal temperature to ``ratio``
    times its normal rise. ``i_ratio2`` is the square of the current over the rated current"""
    return math.inf if i_ratio2 <= ratio else tau*math.log((i_ratio2 - 1)/(i_ratio2 - ratio))


def rise_ratio(cable, t_end, t_ambient=None):
    t_a = T_AMBIENT[cable.place] if t_ambient is None else t_ambient
    return (t_end - t_a)/(T_NORMAL[cable.insulation] - t_a)


def time_constant(cable):
    """Time constant (s) that gives (k S / I)^2 for large currents: only the metal stores heat"""
    return (cable.ks/cable.i_z)**2/(rise_ratio(cable, T_SHORT[cable.insulation]) - 1)


def one_body(cable, i_a, t_end=None):
    t_end = T_SHORT[cable.insulation] if t_end is None else t_end
    return heating((i_a/cable.i_z)**2, rise_ratio(cable, t_end), time_constant(cable))


def one_body_overload(cable, i_a):
    return one_body(cable, i_a, T_OVERLOAD[cable.insulation])


def iec_60949(cable, i_a):
    """I = sqrt(1 + X sqrt(t/S) + Y t/S) k S / sqrt(t), solved for t. Beyond a finite current it never ends"""
    x, y = NON_ADIABATIC[cable.material, cable.insulation]
    # (I/kS)^2 t = 1 + X sqrt(t/S) + Y t/S is quadratic in sqrt(t)
    a = (i_a/cable.ks)**2 - y/cable.size
    b = x/math.sqrt(cable.size)
    return math.inf if a <= 0 else ((b + math.sqrt(b*b + 4*a))/(2*a))**2


def k_factor(cable):
    """Time constant (h) of IEEE 242 by size and installation, as in the SKM guide. AWG 2 is 33.6 mm2, 4/0 is 107 mm2"""
    values = {'air': (0.33, 1.0, 1.5), 'buried': (1.25, 3.0, 6.0)}[cable.place]
    return values[0 if cable.size < 33.6 else 1 if cable.size <= 107.2 else 2]


def ieee_242(cable, i_a):
    """Intermediate zone of IEEE 242, given from 10 s on"""
    beta, t_n, t_e = BETA[cable.material], T_NORMAL[cable.insulation], T_OVERLOAD[cable.insulation]
    hot = (beta + t_e)/(beta + t_n)     # the resistance is taken at the overload temperature
    return heating((i_a/cable.i_z)**2*hot, rise_ratio(cable, t_e), k_factor(cable)*HOUR)


CURVES = (('master', master), ('by rating', by_rating), ('adiabatic', adiabatic), ('one body', one_body),
          ('IEC 60949', iec_60949), ('one body, overload temp.', one_body_overload), ('IEEE 242', ieee_242))


def cables(sizes=SIZES):
    for material in ('Copper', 'Aluminium'):
        for insulation in (PVC, XLPE):
            for place in METHODS:
                for size in sizes:
                    if material == 'Aluminium' and size < 2.5:
                        continue
                    cable = Cable(material, insulation, place, size)
                    if cable.known:
                        yield cable


def seconds(t):
    return 'no limit' if t == math.inf else '%.0f' % t if t >= 100 else '%.3g' % t


def table(head, rows):
    print('| ' + ' | '.join(head) + ' |\n|' + ' --- |'*len(head))
    for row in rows:
        print('| ' + ' | '.join(row) + ' |')
    print()


# Reports

def check():
    """The methods against published values"""
    print('IEEE 242 formula against the table of the SKM guide: XLPE 90/130, THHN 90/105, THW 75/95 degC, ambient 40')
    published = {(90, 130, 0.5): (1136, 374, 160, 126, 126), (90, 130, 1): (1602, 518, 195, 128, 127),
                 (90, 130, 6): (3916, 1244, 407, 168, 147), (90, 105, 1): (1020, 338, 146, 112, 111),
                 (75, 95, 1.5): (1703, 548, 202, 125, 122)}
    for (t_n, t_e, k), row in published.items():
        ratio, hot = (t_e - 40)/(t_n - 40), (230 + t_n)/(230 + t_e)
        found = []
        for t in (10, 100, 1000, 10000, 18000):
            e = math.exp(-t/HOUR/k)
            found.append(100*math.sqrt((ratio - e)/(1 - e)*hot))
        print(' ', (t_n, t_e, k), 'published', row, 'formula', [round(v) for v in found])
    print('IEC 60949 constants from clause 5.1 with C1 = 2464, C2 = 1.22, F = 0.7 (from memory):')
    for metal, sigma_c in (('Cu', 3.45e6), ('Al', 2.5e6)):
        for name, rho, sigma in (('PVC', 5.0, 1.7e6), ('XLPE', 3.5, 2.4e6)):
            print('  %s %s: X = %.3f, Y = %.3f' % (metal, name, 0.7*2464/sigma_c*math.sqrt(sigma/rho), 0.49*1.22/sigma_c*sigma/rho))
    x, y = NON_ADIABATIC['Copper', XLPE]
    ratio = 0.5/121.91
    print('  factor of 121.91 mm2 Cu XLPE for 0.5 s: %.4f (ieccalc.com gives 1.0134)' % math.sqrt(1 + x*math.sqrt(ratio) + y*ratio))


def curves():
    for cable in cables(SHOWN):
        i_5 = cable.ks/math.sqrt(5)
        print('**%s mm²**: Iz %.0f A, k S %.0f A, 5 s at %.1f Iz, 0.1 s at %.0f A, 0.01 s at %.0f A\n' % (
            cable.name, cable.i_z, cable.ks, i_5/cable.i_z, cable.ks/math.sqrt(0.1), cable.ks*10))
        table(['x Iz', *('%g' % m for m in MULTIPLES)],
              [[name, *(seconds(f(cable, m*cable.i_z)) for m in MULTIPLES)] for name, f in CURVES])


def strict():
    """Smallest and largest quotient of each method to master between 1.45 Iz and the 5 s current"""
    rows = []
    for cable in cables():
        i_0, i_1 = 1.45*cable.i_z, cable.ks/math.sqrt(5)
        points = [i_0*(i_1/i_0)**(n/200) for n in range(201)]
        row = [cable.name]
        for _name, f in CURVES[1:]:
            quotients = [f(cable, i)/master(cable, i) for i in points]
            low, high = min(quotients), max(quotients)
            row.append('%.2f at %.1f; %s' % (low, points[quotients.index(low)]/cable.i_z,
                                              'no limit' if high == math.inf else '%.2f' % high))
        rows.append(row)
    table(['Cable', *(name for name, _f in CURVES[1:])], rows)


def device(cls, i_n, **fields):
    element = cls()
    for code, value in dict(fields, In=i_n, Isc=50).items():
        element.set_text_field_value(code, value)
    return element.line_protection_model


DEVICES = [('MCB C', 1.45, lambda n: device(CircuitBreaker, n, type='LV breakers', subtype='MCB', prot_curve_type='C Curve'),
            (6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100)),
           ('MCCB', 1.45, lambda n: device(CircuitBreaker, n, type='LV breakers', subtype='MCCB', prot_curve_type='Thermal Magnetic'),
            (100, 160, 250, 400, 630)),
           ('gG', None, lambda n: device(Fuse, n, type='LV fuses', subtype='gG', prot_curve_type='gG IEC'),
            (16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630))]


def late_ranges(model, cable, i_z=None):
    """Ranges of current between 1.45 Iz and the 5 s current in which the device trips later than master allows"""
    cable.i_z = i_z or cable.i_z
    low, high = 1.45*cable.i_z*(1 + 1e-6), cable.ks/math.sqrt(5)
    ranges, before = [], False
    for i in (low*(high/low)**(n/600) for n in range(601)):
        late = model.clearing_time(i) > master(cable, i)*(1 + 1e-6)
        if late and not before:
            ranges.append([])
        if late:
            ranges[-1].append(i)
        before = late
    return ranges


def conflicts():
    """Where a device that meets 433.1 exactly trips later than the master curve allows. Same cables as devices(),
    or the largest one with the rated current of the device where no size is large enough"""
    rows = []
    for insulation in (PVC, XLPE):
        stock = [c for c in (Cable('Copper', insulation, 'air', size) for size in SIZES) if c.known]
        for kind, _factor, make, ratings in DEVICES:
            for i_n in ratings:
                model = make(i_n)
                i_2 = model.linestring_upper.coords[0][0]
                cable = next((c for c in stock if c.i_z >= (i_n if kind != 'gG' else i_2/1.45)), stock[-1])
                rated, cable.i_z = cable.i_z, i_n if kind != 'gG' else i_2/1.45
                exact, ranges = cable.i_z, late_ranges(model, cable)
                if ranges:
                    # The rated current of the same cable from which on nothing is late any more
                    need = next((n for n in range(101, 151) if not late_ranges(model, cable, exact*n/100)), None)
                    cable.i_z = exact
                    rows.append(['%s %d' % (kind, i_n), '%s %g mm²' % (insulation, cable.size),
                                 '; '.join('%.2f to %.2f' % (a[0]/exact, a[-1]/exact) for a in ranges),
                                 '; '.join('%.1f' % max(model.clearing_time(i)/master(cable, i) for i in a) for a in ranges),
                                 '; '.join('%.0f to %.0f s' % (model.clearing_time(a[0]), model.clearing_time(a[-1])) for a in ranges),
                                 '%.2f' % (need/100) if need else 'none up to 1.5'])
                cable.i_z = rated
    table(['Device', 'Cable', 'Too slow (x Iz)', 'Longest trip time over withstand', 'Trip times', 'Iz needed (x)'], rows)


def devices():
    """Each device on the smallest copper PVC and XLPE cable in air that 433.1 allows, derated so that it is met exactly:
    In = Iz for breakers, 1.6 In = 1.45 Iz for fuses. The number is the longest trip time over the withstand time in the
    range below 5 s and above it"""
    stock = {ins: [Cable('Copper', ins, 'air', size) for size in SIZES] for ins in (PVC, XLPE)}
    for insulation, found in stock.items():
        found = [cable for cable in found if cable.known]
        rows = []
        for kind, _factor, make, ratings in DEVICES:
            for i_n in ratings:
                model = make(i_n)
                i_2 = model.linestring_upper.coords[0][0]
                i_z = i_n if kind != 'gG' else i_2/1.45
                cable = next((c for c in found if c.i_z >= i_z), None)
                if cable is None:
                    continue
                rated, cable.i_z = cable.i_z, i_z
                try:
                    i_5 = cable.ks/math.sqrt(5)
                    points = [1.45*i_z*(1 + 1e-6)*(i_5/1.45/i_z)**(n/300) for n in range(301)]
                    row = ['%s %d' % (kind, i_n), '%g mm²' % cable.size]
                    trip = [model.clearing_time(i) for i in points]
                    for _name, f in CURVES:
                        quotients = [t/f(cable, i) for t, i in zip(trip, points)]
                        worst = max(quotients)
                        row.append('ok' if worst <= 1 + 1e-6 else '%.1f at %.1f Iz' % (worst, points[quotients.index(worst)]/i_z))
                    # Below 5 s, up to 20 times the current of 5 s: the confirmed part
                    # and only down to 0.1 s, as the let-through I²t counts below that
                    below = [(model.clearing_time(i), i) for i in (i_5*20**(n/300) for n in range(301))]
                    short = max((t/adiabatic(cable, i) for t, i in below if t >= 0.1), default=0)
                    row.append('ok' if short <= 1 + 1e-6 else '%.1f' % short)
                finally:
                    cable.i_z = rated
                rows.append(row)
        print('Copper, %s, in air\n' % insulation)
        table(['Device', 'Cable', *(name for name, _f in CURVES), 'below 5 s'], rows)


def heat():
    """Conductor temperature at 1.45 Iz: what 433.1 accepts. The resistance rises with the temperature"""
    rows = []
    for insulation in (PVC, XLPE):
        for place in METHODS:
            t_a, t_n = T_AMBIENT[place], T_NORMAL[insulation]
            beta = BETA['Copper']
            # Steady: rise = 1.45^2 (T_n - T_a) (beta + T)/(beta + T_n)
            gain = 1.45**2*(t_n - t_a)/(beta + t_n)
            rows.append([insulation, place, '%.0f °C' % (t_a + 1.45**2*(t_n - t_a)), '%.0f °C' % ((t_a + gain*beta)/(1 - gain))])
    table(['Insulation', 'Laid', 'Final, constant resistance', 'Final, resistance rises'], rows)
    rows = []
    for insulation in (PVC, XLPE):
        for place in METHODS:
            for size in (10, 50, 240):
                cable = Cable('Copper', insulation, place, size)
                if not cable.known:
                    continue
                tau, row = k_factor(cable)*HOUR, [cable.name, '%g h' % k_factor(cable)]
                rise = T_NORMAL[insulation] - T_AMBIENT[place]
                for t in (1, 2, 3, 4):
                    row.append('%.0f °C' % (T_NORMAL[insulation] + rise*(1.45**2 - 1)*(1 - math.exp(-t*HOUR/tau))))
                rows.append(row)
    table(['Cable', 'K of IEEE 242', '1 h', '2 h', '3 h', '4 h'], rows)


if __name__ == '__main__':
    commands = {f.__name__: f for f in (check, curves, strict, devices, conflicts, heat)}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
