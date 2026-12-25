# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the rows of ``gelectrical/database/transformer.csv`` that come from
transcribed tables: IS 1180 with Amendment 4, dry type, 33/11 kV, K-factor
rated and medical isolating transformers.

Usage::

    pixi run python tools/library/transformers.py [--check]

The rows of the other categories (pandapower types, IS 1180 before Amendment
4) are kept as they are in the file. ``--check`` only compares.

Conventions of all rows:

* The zero sequence impedance of a Dyn transformer is taken equal to the
  positive sequence impedance, as in the older rows (ADR 0036).
* The phase shift is 30 degrees, as in the older rows, so that transformers of
  the library can run in parallel. Dyn11 is 330 degrees (-30) in pandapower.
* Tap positions count on the HV side: position +1 is one step more HV voltage.
* Where the source gives no no-load current, it is set to its active part
  P0/Sn, the smallest value that fits the no-load loss.
"""

import csv
import io
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, '..', '..', 'gelectrical', 'database', 'transformer.csv')

DEFAULTS = {'vn_lv_kv': 0.433, 'vn_lv_sys_kv': 0.415, 'shift_degree': 30, 'vector_group': 'Dyn', 'mag0_percent': 10,
            'mag0_rx': 0, 'si0_hv_partial': 0.1, 'tap_side': 'hv', 'tap_min': 0, 'tap_max': 0, 'tap_pos': 0,
            'tap_step_percent': 2.5, 'oltc': False, 'k_factor_rated': 1, 'pec_r_percent': 0, 'inrush_ratio': '',
            'leakage_ma': '', 'name': ''}
NO_I0 = ', no-load current not given: set to its active part'

AMD4 = 'IS 1180 (Part 1):2014 with Amendment 4'
# HV voltage (kV): (factor on the total losses, levels). Clauses 6.8.1 and
# 7.8.1: + 5 % for 22 kV and + 7.5 % for 33 kV
AMD4_HV = {3.3: (1, 3), 6.6: (1, 3), 11: (1, 5), 22: (1.05, 3), 33: (1.075, 3)}

# Dry type, 11/0.433 kV: rating (kVA): (no-load loss kW, load loss kW)
BSES = {250: (0.7, 2.2), 400: (0.9, 3.4), 630: (1.2, 5.4), 750: (1.4, 6.0), 1000: (1.78, 7.5), 1500: (3.2, 11.5),
        2000: (3.56, 15.25), 2500: (4.05, 17.0)}
BSES_SOURCE = ('BSES specification GN101-03-SP-79-03 R3 (2021), dry type cast resin or VPI, clause 3.14: '
               'maximum losses, load loss at 130 degC')
# Dry type, 11 and 22/0.433 kV: rating (kVA): no-load and load loss (W) at 11 kV, then at 22 kV
MSEDCL = {100: (430, 1600, 480, 1750), 200: (550, 2350, 600, 2500), 315: (900, 3200, 950, 3400),
          630: (1250, 3800, 1350, 4000), 1000: (1600, 4600, 1700, 4850), 1250: (1800, 6300, 1900, 6650),
          1600: (2150, 8300, 2250, 8750), 2000: (3000, 9000, 3200, 9500), 2500: (3500, 12000, 3700, 12600)}
MSEDCL_SOURCE = ('MSEDCL specification CE/T-QC/MSC/Dry Type Dist Transformer (08.10.2020), dry type VPI, Table 1: '
                 'losses, load loss at 75 degC, maximum no-load current 1.5 %')
# 33/11 kV: rating (MVA): (no-load loss kW, load loss kW at 75 degC, uk %)
WBSEDCL = {3.15: (3, 16, 7.15), 5: (4, 23, 7.15), 6.3: (4.6, 36, 7.15), 8: (5.5, 40, 8.35), 10: (7, 50, 8.35),
           12.5: (7.5, 65, 10)}
WBSEDCL_SOURCE = 'WBSEDCL technical specification of 33/11 kV power transformers, clause 34: maximum losses, load loss at 75 degC'
# Medical isolating transformers, 1 phase 230/230 V: rating (kVA): iron loss,
# iron loss of the Green Line version, copper loss (W)
BENDER = {3.15: (55, 19, 90), 4: (60, 20, 80), 5: (80, 27, 100), 6.3: (105, 33, 140), 8: (110, 40, 160),
          10: (130, 47, 210)}
BENDER_SOURCE = ('Bender ES710 datasheet D00109_09_D_XXEN: uk, no-load current, inrush and leakage current are the '
                 'stated maximum values')


def read_table(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as fileobj:
        return list(csv.DictReader([line for line in fileobj if not line.startswith('#')], delimiter=';'))


def number(value, decimals=4):
    return '%g' % round(value, decimals) if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def make_row(item_name, category, sn_kva, hv, p0_kw, pk_kw, uk, source, i0=None, **values):
    ukr = pk_kw/sn_kva*100
    if i0 is None:
        i0, source = math.ceil(p0_kw/sn_kva*1e6)/1e4, source + NO_I0
    return {**DEFAULTS, 'item_name': item_name, 'item_category': category, 'sn_mva': sn_kva/1000, 'vn_hv_kv': hv,
            'vk_percent': uk, 'vkr_percent': ukr, 'vk0_percent': uk, 'vkr0_percent': ukr, 'pfe_kw': p0_kw,
            'i0_percent': i0, 'source': source.replace(';', ','), **values}


def is1180_taps(kva):
    """Taps of IS 1180: none up to 100 kVA, +2.5 to -5 % up to 200 kVA, +5 to
    -10 % above"""
    if kva <= 100:
        return {}
    return {'tap_min': -2, 'tap_max': 1} if kva <= 200 else {'tap_min': -4, 'tap_max': 2}


def is1180_rows():
    rows = []
    for hv, (factor, levels) in AMD4_HV.items():
        for level in range(1, levels + 1):
            for values in read_table('is1180_2021.csv'):
                kva = float(values['kva'])
                p50, p100 = (float(values['%s_%d' % (p, level)])*factor/1000 for p in ('p50', 'p100'))
                # The load loss rises with the square of the load
                pk = (p100 - p50)/0.75
                raised = ', raised by %g %% for %g kV' % ((factor - 1)*100, hv) if factor > 1 else ''
                rows.append(make_row(
                    '%gkVA, %gkV/433V' % (kva, hv), '%gkV/433V, IS-1180 Amendment 4 (2021), Energy Efficiency Level %d' % (hv, level),
                    kva, hv, p100 - pk, pk, float(values['uk_percent']),
                    '%s, Table %d, level %d: losses at 50 %% and 100 %% load%s, no-load and load loss worked out from them, '
                    'largest no-load current allowed' % (AMD4, 3 if kva <= 200 else 6, level, raised),
                    i0=3 if kva <= 200 else 2, name='IS1180 A4, EEL%d' % level, **is1180_taps(kva)))
    return rows


def dry_rows():
    rows = [make_row('%gkVA, 11kV/433V' % kva, '11kV/433V, Dry type, IEC 60076-11 (BSES)', kva, 11, p0, pk,
                     5 if kva <= 1000 else 6, BSES_SOURCE, name='Dry type', tap_min=-2, tap_max=2)
            for kva, (p0, pk) in BSES.items()]
    for hv, column in ((11, 0), (22, 2)):
        for kva, losses in MSEDCL.items():
            # From 1000 kVA: on-load tap changer, +5 to -15 %. No taps below
            taps = {'tap_min': -6, 'tap_max': 2, 'oltc': True} if kva >= 1000 else {}
            rows.append(make_row('%gkVA, %gkV/433V%s' % (kva, hv, ', OLTC' if taps else ''), '%gkV/433V, Dry type, IS 11171 (MSEDCL)' % hv, kva, hv,
                                 losses[column]/1000, losses[column + 1]/1000, 5 if kva <= 1000 else 6.25, MSEDCL_SOURCE,
                                 i0=1.5, name='Dry type', **taps))
    return rows


def power_rows():
    rows = []
    for oltc in (False, True):
        taps = {'tap_min': -12, 'tap_max': 4, 'tap_step_percent': 1.25, 'oltc': True} if oltc else {'tap_min': -6, 'tap_max': 2}
        for mva, (p0, pk, uk) in WBSEDCL.items():
            rows.append(make_row('%gMVA, 33kV/11kV%s' % (mva, ', OLTC' if oltc else ''), '33kV/11kV, Power transformers (WBSEDCL)',
                                 mva*1000, 33, p0, pk, uk, WBSEDCL_SOURCE, vn_lv_kv=11, vn_lv_sys_kv=11, **taps))
    return rows


def k_factor_rows():
    rows = []
    for lv in (415, 240):
        for values in read_table('ortea_k_factor.csv'):
            k, kva, uk = values['k'], float(values['kva']), float(values['uk_percent'])
            p0, pk = float(values['p0_w'])/1000, float(values['pk_w'])/1000
            if pk/kva*100 >= uk:
                # The printed loss at 115 degC is above the printed impedance
                # voltage: the small ratings have no usable data
                continue
            rows.append(make_row('%gkVA, 415V/%dV, K-%s' % (kva, lv, k), 'LV/LV dry type, K-rated', kva, 0.415, p0, pk, uk,
                                 'Ortea Next LV transformers catalogue 2023.00-EN, DYN11 K%s, 400 V +/-10 %% primary: load loss at '
                                 '115 degC, lower end of the printed uk range' % k,
                                 vn_lv_kv=lv/1000, vn_lv_sys_kv=lv/1000, k_factor_rated=int(k), name='K-%s' % k))
    return rows


def medical_rows():
    """Three equal single-phase units, one on each phase. pandapower has no
    single-phase transformer. Star-star with both neutrals and no phase shift
    gives each phase the impedance of its own unit, so voltage drop, losses
    and fault current are right for three units. The ratings are those of the
    bank (three times one unit). The magnetising impedance is the same in the
    zero sequence, as the units have separate cores."""
    rows = []
    for green in (False, True):
        i0, inrush = (2, 5) if green else (3, 12)
        for kva, (iron, iron_green, copper) in BENDER.items():
            uk = 3
            rows.append(make_row(
                '3 x %gkVA 1 ph, 230V/230V%s' % (kva, ', low loss' if green else ''),
                'Medical IT isolating, IEC 61558-2-15 (three 1 ph units, one per phase)', 3*kva, 0.4,
                3*(iron_green if green else iron)/1000, 3*copper/1000, uk, BENDER_SOURCE, i0=i0, vn_lv_kv=0.4, vn_lv_sys_kv=0.4,
                shift_degree=0, vector_group='YNyn', mag0_percent=round(100/i0/(uk/100)), si0_hv_partial=0.5,
                inrush_ratio=inrush, leakage_ma=0.5, name='3 x 1 ph'))
    return rows


def built_rows():
    return is1180_rows() + dry_rows() + power_rows() + k_factor_rows() + medical_rows()


def library_text(current):
    """The library with the built rows after the kept rows of ``current``"""
    reader = csv.DictReader(io.StringIO(current), delimiter=';')
    built = built_rows()
    categories = {row['item_category'] for row in built}
    rows = [row for row in reader if row['item_category'] not in categories] + built
    out = io.StringIO()
    writer = csv.DictWriter(out, reader.fieldnames, delimiter=';', lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({code: number(value) for code, value in row.items()})
    return out.getvalue()


def main():
    with open(TARGET, encoding='utf-8') as fileobj:
        current = fileobj.read()
    text = library_text(current)
    if '--check' in sys.argv[1:]:
        print('transformer.csv %s the tables' % ('matches' if text == current else 'differs from'))
        return 0 if text == current else 1
    with open(TARGET, 'w', encoding='utf-8', newline='') as fileobj:
        fileobj.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
