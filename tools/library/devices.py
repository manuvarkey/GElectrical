# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the load spectra (``load.csv``), the detuned capacitor banks
(``capacitor.csv``), and the rows of ``cb.csv`` and ``cable_iec.csv`` that come
from standards or one catalogue table.

Usage::

    pixi run python tools/library/devices.py [--check]

The rows of the other categories of ``cb.csv`` and ``cable_iec.csv`` are kept
as they are in the files. ``--check`` only compares.
"""

import csv
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(HERE, '..', '..', 'gelectrical', 'database')

# -- harmonic currents of loads --------------------------------------------------------

SIEMENS = 'Siemens, Harmonics in power systems: causes, effects and control (white paper), Table 4.1'
ABB = 'ABB Technical guide No. 6, Guide to harmonics with AC drives (3AFE64292714 REV F), typical harmonic current components'
GRADY = 'W. M. Grady, Understanding Power System Harmonics (April 2012), Appendix A1, '
VFD = 'Harmonic currents - drives (VFD), three phase'
RECTIFIER = 'Harmonic currents - thyristor rectifiers (UPS, DC supplies), three phase'
SINGLE = 'Harmonic currents - electronic loads, single phase'
SIEMENS_ORDERS = (5, 7, 11, 13, 17, 19, 23, 25)
ABB_ORDERS = SIEMENS_ORDERS[:6]
# (name, category, orders, percent of the fundamental current, source)
SPECTRA = (
    ('6-pulse, no reactor (Siemens)', VFD, SIEMENS_ORDERS, (80, 58, 18, 10, 7, 6, 5, 2.5), SIEMENS),
    ('6-pulse, 2 to 3 % reactor (Siemens)', VFD, SIEMENS_ORDERS, (40, 15, 5, 4, 4, 3, 2, 2), SIEMENS),
    ('6-pulse, 5 % reactor (Siemens)', VFD, SIEMENS_ORDERS, (32, 9, 4, 3, 3, 2, 1.5, 1), SIEMENS),
    ('12-pulse (Siemens)', VFD, SIEMENS_ORDERS, (3.7, 1.2, 6.9, 3.2, 0.3, 0.2, 1.4, 1.3), SIEMENS),
    ('18-pulse (Siemens)', VFD, SIEMENS_ORDERS, (0.6, 0.8, 0.5, 0.4, 3, 2.2, 0.5, 0.3), SIEMENS),
    ('Active front end (Siemens)', VFD, SIEMENS_ORDERS, (0.9, 0.9, 0.2, 0.2, 0.2, 0.1, 0.1, 0.1), SIEMENS),
    ('6-pulse, no choke (ABB)', VFD, ABB_ORDERS, (63, 54, 10, 6.1, 6.7, 4.8), ABB),
    ('6-pulse, with choke (ABB)', VFD, ABB_ORDERS, (30, 12, 8.9, 5.6, 4.4, 4.1), ABB),
    ('12-pulse, polycon transformer (ABB)', VFD, ABB_ORDERS, (11, 5.8, 6.2, 4.7, 1.7, 1.4), ABB),
    ('12-pulse, double wound transformer (ABB)', VFD, ABB_ORDERS, (3.6, 2.6, 7.5, 5.2, 1.2, 1.3), ABB),
    # Ideal rectifiers: harmonic h is 1/h of the fundamental
    ('6-pulse rectifier, smooth DC current (ideal)', RECTIFIER, [h for h in range(5, 50) if h % 6 in (1, 5)], None,
     GRADY + 'idealized six-pulse current-source spectrum (100 %/h)'),
    ('12-pulse rectifier, smooth DC current (ideal)', RECTIFIER, [h for h in range(11, 50) if h % 12 in (1, 11)], None,
     GRADY + 'idealized twelve-pulse current-source spectrum (100 %/h)'),
    ('Computer power supply (SMPS), no power factor correction', SINGLE, range(3, 50, 2),
     (88.9, 73.6, 54.4, 35.6, 19, 7.4, 1, 2.8, 3.2, 2.4, 1.9, 1.8, 1.9, 2, 1.6, 1, 0.8, 1.2, 1.5, 1.3, 0.7, 0.5, 0.7, 0.8),
     GRADY + 'spectral data for Figure 2.1, 120 V PC current'),
    ('LED lamp, no power factor correction', SINGLE, range(2, 16),
     (6.67, 86.25, 6.18, 64.36, 7.89, 44.59, 6.67, 37.18, 1.62, 36.37, 3.17, 34.49, 5.37, 31.73),
     'Ramljak and Tokic, Harmonic emission of LED lighting, AIMS Energy 8(1) 2020, Table 11 (one measured lamp, orders 2 to 15 only)'),
)


def load_rows():
    rows = []
    for name, category, orders, values, source in SPECTRA:
        values = values or [round(100/h, 2) for h in orders]
        assert len(values) == len(orders)
        rows.append({'item_name': name, 'item_category': category,
                     'harmonics': ' '.join('%d:%g' % pair for pair in zip(orders, values)), 'source': source})
    return rows


# -- capacitor banks with detuned reactor ----------------------------------------------

# Copper reactors, 440 V, 50 Hz: detuning factor (%): tuning frequency (Hz),
# reactor losses (W) by the kvar of the bank with its reactor
REACTORS = {7: (189, {5: 45, 10: 75, 12.5: 80, 15: 90, 20: 100, 25: 120, 50: 210, 75: 275, 100: 350}),
            14: (134, {5: 80, 10: 105, 12.5: 120, 15: 150, 20: 180, 25: 210, 50: 270, 75: 375, 100: 500})}
REACTOR_SOURCE = ('Siemens Power Quality Solution (PQS_CC96112018), detuned reactors 4KA12, %g %%, copper: effective filter '
                  'output at 440 V 50 Hz and reactor losses (capacitor losses not included)')


def capacitor_rows():
    """The kvar of a detuned bank is the one of the capacitor and its reactor
    together at the rated voltage, as the catalogue gives it"""
    return [{'item_name': '%gkVAr, %g%%' % (kvar, factor),
             'item_category': 'Capacitor bank with detuned reactor, %g %% (%d Hz), 440 V' % (factor, f_hz),
             'p_kw': '%g' % (watt/1000), 'q_kvar': '%g' % -kvar, 'vn_kv': '0.44', 'source': REACTOR_SOURCE % factor}
            for factor, (f_hz, losses) in REACTORS.items() for kvar, watt in losses.items()]


# -- residual current devices and relays -----------------------------------------------

def breaker(name, category, **values):
    columns = ('custom', 'type', 'subtype', 'prot_curve_type', 'prot_0_curve_type', 'In', 'I0', 'Isc', 'pcurve_l', 'pcurve_g')
    return {'item_name': name, 'item_category': category, **{c: str(values.get(c, '')) for c in columns},
            'source': values['source']}


def residual_rows():
    """Residual current devices with the trip curves of the standard, which
    the element works out from the rating"""
    rows = []
    for kind, i0_values in (('Instantaneous', (0.03, 0.1, 0.3)), ('Selective', (0.1, 0.3))):
        for i0 in i0_values:
            letter = ', S' if kind == 'Selective' else ''
            # Type S exists only above 25 A (Table 1 of the standard)
            for i_n in (25, 40, 63, 80, 100)[1 if kind == 'Selective' else 0:]:
                rows.append(breaker(
                    '%gA, %gmA%s' % (i_n, i0*1000, letter), 'RCCB, 10 kA with back-up device - IEC 61008-1', custom=False, type='LV breakers', subtype='RCCB',
                    prot_0_curve_type=kind, In=i_n, I0='%g' % i0, Isc=10,
                    source='IS 12640 (Part 1):2008 = IEC 61008-1:1996, cl. 5.3.2, 5.3.3, 5.3.10 (standard ratings) and Table 1 '
                           '(break times). Check the short-circuit rating and the back-up device of the maker'))
    for curve in ('B', 'C'):
        for i0 in (0.03, 0.1, 0.3):
            for i_n in (6, 10, 16, 20, 25, 32, 40, 50, 63):
                rows.append(breaker(
                    '%gA, %s Curve, %gmA' % (i_n, curve, i0*1000), 'RCBO, 10 kA - IEC 61009-1', custom=False, type='LV breakers',
                    subtype='RCBO', prot_curve_type=curve + ' Curve', prot_0_curve_type='Instantaneous', In=i_n, I0='%g' % i0,
                    Isc=10, source='IS 12640 (Part 2):2008 = IEC 61009-1:1996, cl. 5.3.2, 5.3.3, Table 1 (standard ratings), '
                                   'Table 2 (break times), Table 3 (trip bands). Check the short-circuit rating of the maker'))
    return rows


RELAY_SOURCE = {'lti': 'ABB REG670 technical manual, IEC long time inverse characteristic'}
# Constants k, c, alpha of t = TMS (k/((I/Is)^alpha - 1) + c)
IDMT = {'si': ('Standard inverse', 0.14, 0, 0.02), 'vi': ('Very inverse', 13.5, 0, 1), 'ei': ('Extremely inverse', 80, 0, 2),
        'lti': ('Long time inverse', 120, 0, 1)}


def relay_source(code):
    return RELAY_SOURCE.get(code, 'IEC 60255-151:2009, %s characteristic' % IDMT[code][0].lower())


def idmt_curve(code, name, k, c, alpha):
    """Curve file of an IDMT relay. The time stays constant above 20 times the
    setting. The pickup limits and time tolerances are those of the generic
    relay of the element and can be changed, as they depend on the relay."""
    def side(pickup, tolerance, sign):
        end = 'min(20*d.i_s*f.In, 1000*f.Isc)'
        factor = '(100%sd.%s)/100' % (sign, tolerance)
        t_end = 'd.tms*%g/((%s/(d.i_s*f.In))**%g - 1)*%s' % (k, end, alpha, factor)
        return [['point', 'd.%s*d.i_s*f.In' % pickup, '1e5'],
                ['IEC', 'd.tms*' + factor, 'd.i_s*f.In', 'd.%s*d.i_s*f.In*1.01' % pickup, end, 0, 100, k, c, alpha],
                ['point', '1000*f.Isc', t_end]]
    return {'type': 'protection',
            'parameters': {'i_s': ['Is', 'xIn', 1, None, 'Current setting, in multiples of the rated current of the breaker'],
                           'tms': ['TMS', '', 1, None, 'Time multiplier setting'],
                           'i_nf': ['Lower pickup limit', 'xIs', 1.05, None, 'The relay does not pick up below this current'],
                           'i_f': ['Upper pickup limit', 'xIs', 1.3, None, 'The relay picks up above this current'],
                           'tol_p': ['Time tol (+)', '%', 20, None, 'Time tolerance (+)'],
                           'tol_m': ['Time tol (-)', '%', 20, None, 'Time tolerance (-)']},
            'data': {'curve_u': side('i_f', 'tol_p', '+'), 'curve_l': side('i_nf', 'tol_m', '-')},
            'graph_model': [],
            'source': relay_source(code)}


def relay_rows():
    return [breaker('%dA, %s' % (i_n, name), 'MV breaker with IDMT relay, 25 kA - IEC 60255-151', custom=True, type='MV breakers', subtype='VCB',
                    prot_curve_type=name, In=i_n, I0=i_n, Isc=25, pcurve_l="('relay_iec', '', '%s.json')" % code,
                    source=relay_source(code) + '. Breaker: 630 and 1250 A with 25 kA, as in the ABB VD4 and Mitsubishi vacuum breaker ranges (IEC 62271-100)')
            for code, (name, *_constants) in IDMT.items() for i_n in (630, 1250)]


# -- single-core cables, 400 to 630 sq.mm ----------------------------------------------

# Size (sq.mm): reactance (Ohm/km) and capacitance (nF/km)
SINGLE_CORE = {400: (0.077, 880), 500: (0.076, 900), 630: (0.075, 940)}


def cable_rows():
    """IS 732 rates these sizes only as single-core cables in methods F and G"""
    rows = []
    for material, code in (('Copper', '2XY'), ('Aluminium', 'A2XY')):
        for cores, neutral in ((3, 0), (4, 1)):
            for size, (x, c) in SINGLE_CORE.items():
                name = '%dx1Cx%d %s' % (cores, size, code)
                rows.append({'item_name': name,
                             'item_category': '%s XLPE Cables - Single Core (installation method F or G)' % material,
                             'designation': name, 'conductor_material': material, 'insulation_material': 'XLPE/EPR',
                             'conductor_cross_section': str(size), 'neutral_xsec': str(neutral), 'type_of_cable': '3ph',
                             'x_ohm_per_km': '%g' % x, 'c_nf_per_km': str(c), 'armour_material': 'Steel',
                             'armour_cross_section': '',
                             'source': 'Havells industrial cable catalogue 2018, Table 13: single core XLPE unarmoured, IS 7098 (Part 1)'})
    return rows


# -- files -----------------------------------------------------------------------------

def to_text(rows, columns=None):
    out = io.StringIO()
    writer = csv.DictWriter(out, columns or list(rows[0]), delimiter=';', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def with_kept_rows(filename, built):
    """The rows of the library in other categories, then the built rows"""
    with open(os.path.join(DATABASE, filename), encoding='utf-8', newline='') as fileobj:
        reader = csv.DictReader(fileobj, delimiter=';')
        categories = {row['item_category'] for row in built}
        return to_text([row for row in reader if row['item_category'] not in categories] + built, reader.fieldnames)


def files():
    """``{path below the database folder: text}``"""
    out = {'load.csv': to_text(load_rows()), 'capacitor.csv': to_text(capacitor_rows()),
           'cb.csv': with_kept_rows('cb.csv', residual_rows() + relay_rows()),
           'cable_iec.csv': with_kept_rows('cable_iec.csv', cable_rows())}
    for code, values in IDMT.items():
        out['relay_iec/%s.json' % code] = json.dumps(idmt_curve(code, *values), indent=1, ensure_ascii=False) + '\n'
    return out


def main():
    same = True
    for name, text in files().items():
        path = os.path.join(DATABASE, *name.split('/'))
        if '--check' in sys.argv[1:]:
            with open(path, encoding='utf-8') as fileobj:
                if fileobj.read() != text:
                    print('%s differs from the tables' % name)
                    same = False
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='') as fileobj:
            fileobj.write(text)
    return 0 if same else 1


if __name__ == '__main__':
    sys.exit(main())
