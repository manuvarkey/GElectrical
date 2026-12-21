# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Add short-circuit data (ADR 0059) to the library gG fuse curve files.

Sources:

- Pre-arcing I²t: IEC 60269-1, Table 6 "Pre-arcing I²t values at 0,01 s
  for gG fuse links" (minimum column). Any fuse that meets the standard
  melts no sooner than this, so the minimum is the safe side when the fuse
  is the upstream device of an energy selectivity check. Table 6 starts at
  16 A, so smaller ratings get no pre-arcing value.
- Cut-off peak of the L&T fuses: L&T HRC fuse-links catalogue, "Cut-off
  Current Characteristics" of Type HF (page 10) and Type HN (page 11),
  asymmetrical fault conditions. The charts are vector drawings: each
  rating is a straight line on the log-log grid from the prospective peak
  line to the right edge of the chart (80 kA for HF, 100 kA for HN), so
  its two end points give the whole line. The values were read against
  every drawn grid line (the HN grid is a few per cent off a true log
  scale, so each value is read against the grid lines next to it):
  about 3 %. The HN chart labels one line "600 A"; it lies between the
  500 A and 315 A lines and the page lists no 600 A fuse, so it is the
  400 A line.
- The makers give no operating I²t, so there is no I²t chart. The
  Schneider NH catalogue in hand has no cut-off chart.
- L&T fuses, minimum pre-arcing and maximum operating I²t (ADR 0059
  addendum A4): IS 13703 (Part 2/Sec 2):1993 = IEC 60269-2-1:1987,
  Section I Table H (fuses with blade contacts, system A: L&T Type HN).
  Section III (cylindrical fuses, system F: L&T Type HF) refers to Section
  I for these values. Tested at 1.1 x Un/sqrt 3; gG fuses only (the
  standard gives no aM values). Both are taken as constant over the
  current-limiting range: ``i2t_prearc`` and ``i2t_operating`` of each
  chart. Table H replaces the IEC 60269-1 Table 6 minimum in these files.

The charts give no voltage (the fuses are rated 415 V), so ``un_kv`` is
null: the values are used at any system voltage.

Files:

- ``fuse_lnt/params.json``: the L&T Type HF rows (2-63 A).
- ``fuse_lnt/params_HN.json``: the L&T Type HN rows (63-800 A). Both
  ranges have a 63 A fuse with different cut-off lines, and a chart is
  chosen by rating only, so the HN rows get their own copy.
- ``fuse_schneider/params_gG.json``: a copy of the shared
  ``params.json`` (also used by the aM rows, which Table 6 does not cover)
  for the Schneider gG rows.

``fuse.csv`` is pointed at the copies. Projects keep the curve data they
stored when the fuse was picked, so only new picks change.

Usage::

    pixi run python tools/standards/let_through_gg_fuses.py [--check]

``--check`` only reports whether the files are up to date.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')

SOURCE_TABLE6 = 'IEC 60269-1 Table 6, gG fuse minimum pre-arcing I²t at 0.01 s (the maker gives no I²t)'
SOURCE_LNT = ('L&T HRC fuse-links catalogue, cut-off current characteristics, %s (read from the vector '
              'chart, about 3 %%); minimum pre-arcing and maximum operating I²t: IS 13703 (Part 2/Sec 2):1993 '
              '= IEC 60269-2-1:1987, %s, gG, tested at 1.1 x Un/sqrt 3, taken as constant over the '
              'current-limiting range (the maker gives no I²t)')
SECTION_A = 'Section I Table H (fuses with blade contacts, system A)'
SECTION_F = 'Section III (cylindrical fuses, system F), values of Section I Table H'

# IS 13703 (Part 2/Sec 2) Section I Table H, gG: (minimum pre-arcing I²t,
# maximum operating I²t) in A²s by rated current (A)
TABLE_H = {2: (0.67, 16.4), 4: (4.90, 67.6), 6: (16.4, 193.6), 8: (40, 390), 10: (67.6, 640), 12: (130, 820),
           16: (291, 1210), 20: (640, 2500), 25: (1210, 4000), 32: (2500, 5750), 40: (4000, 9000),
           50: (5750, 13700), 63: (9000, 21200), 80: (13700, 36000), 100: (21200, 64000),
           125: (36000, 104000), 160: (64000, 185000), 200: (104000, 302000), 250: (185000, 557000),
           315: (302000, 900000), 400: (557000, 1600000), 500: (900000, 2700000), 630: (1600000, 5470000),
           800: (2700000, 10000000), 1000: (5470000, 17400000), 1250: (10000000, 33100000)}

# Table 6, minimum pre-arcing I²t at 0.01 s, A²s, by rated current (A)
PREARC_MIN = {16: 300, 20: 500, 25: 1000, 32: 1800, 40: 3000, 50: 5000, 63: 9000, 80: 16000,
              100: 27000, 125: 46000, 160: 86000, 200: 140000, 250: 250000, 315: 400000,
              400: 760000, 500: 1300000, 630: 2250000, 800: 3800000, 1000: 7840000,
              1250: 13700000}

# L&T cut-off lines: [[prospective kA rms, cut-off kA peak] at the start on the
# prospective peak line, then at the right edge of the chart]
LNT_HF_IPK = {2: [[0.03, 0.07], [79.3, 0.945]], 4: [[0.043, 0.102], [79.2, 1.22]],
              6: [[0.06, 0.142], [80.1, 1.5]], 10: [[0.143, 0.34], [79.4, 2.77]],
              16: [[0.2, 0.477], [80.2, 3.46]], 20: [[0.3, 0.723], [79.2, 4.49]],
              25: [[0.33, 0.802], [80.3, 4.98]], 32: [[0.372, 0.901], [80.6, 5.21]],
              40: [[0.446, 1.09], [80.2, 5.84]], 50: [[0.5, 1.22], [80.4, 6.27]],
              63: [[0.6, 1.47], [80.6, 7.31]]}
LNT_HN_IPK = {63: [[1.33, 3.04], [100, 10.7]], 80: [[1.57, 3.55], [100, 12.2]],
              100: [[1.94, 4.41], [100, 14.2]], 125: [[2.3, 5.17], [99.9, 16.7]],
              160: [[2.87, 6.3], [100, 20.8]], 200: [[3.39, 7.46], [100, 23.1]],
              250: [[4.73, 10.5], [100, 30.0]], 315: [[5.91, 13.2], [100, 34.5]],
              400: [[7.98, 17.5], [100, 41.8]], 500: [[9.66, 21.1], [100, 45.7]],
              630: [[11.6, 25.7], [99.9, 57.2]], 800: [[15.8, 34.6], [99.9, 70.0]]}

LNT_HF = os.path.join(DATABASE, 'fuse_lnt', 'params.json')
LNT_HN = os.path.join(DATABASE, 'fuse_lnt', 'params_HN.json')
SCHNEIDER_SHARED = os.path.join(DATABASE, 'fuse_schneider', 'params.json')
SCHNEIDER_GG = os.path.join(DATABASE, 'fuse_schneider', 'params_gG.json')
CSV = os.path.join(DATABASE, 'fuse.csv')
# fuse.csv rows to point at a copy: {type column: (folder, copy)}
REPOINT = {'gG-DIN-NH': ('fuse_schneider', 'params_gG.json'),
           'gG-DIN-HN': ('fuse_lnt', 'params_HN.json')}


def block(source, ipk=None, table_h=False):
    """One chart per rating: the cut-off line where given, and the Table 6
    pre-arcing I²t where the rating is in the table, or with ``table_h``
    the Table H pre-arcing and operating I²t"""
    ratings = sorted(set(PREARC_MIN) if ipk is None else set(ipk))
    charts = []
    for rating in ratings:
        chart = {'in_a': [rating], 'un_kv': None}
        if ipk is not None:
            chart['ipk'] = ipk[rating]
        if table_h:
            chart['i2t_prearc'], chart['i2t_operating'] = TABLE_H[rating]
        elif rating in PREARC_MIN:
            chart['i2t_prearc'] = PREARC_MIN[rating]
        charts.append(chart)
    return {'version': 1, 'source': source, 'limiting': True, 'icw': None, 'ii_min': None,
            'charts': charts}


def render(base, value):
    """The params file with the block, one chart per line"""
    lines = ['{   "type"          : %s,' % json.dumps(base['type']),
             '    "parameters"    : %s,' % json.dumps(base['parameters']),
             '    "data"          : %s,' % json.dumps(base['data']),
             '    "let_through"   : {']
    for key in ('version', 'source', 'limiting', 'icw', 'ii_min'):
        lines.append('        "%s": %s,' % (key, json.dumps(value[key], ensure_ascii=False)))
    lines.append('        "charts": [')
    charts = value['charts']
    for number, item in enumerate(charts):
        end = ',' if number < len(charts) - 1 else ''
        lines.append('            %s%s' % (json.dumps(item), end))
    lines += ['        ]', '    },',
              '    "graph_model"   : %s' % json.dumps(base['graph_model']), '}', '']
    text = '\n'.join(lines)
    json.loads(text)  # still valid JSON
    return text


def csv_text():
    """fuse.csv with the rows of ``REPOINT`` pointed at their copies"""
    with open(CSV, encoding='utf-8') as handle:
        rows = handle.read().split('\n')
    out = []
    for row in rows:
        cells = row.split(';')
        if len(cells) > 6 and cells[3] in REPOINT:
            folder, copy = REPOINT[cells[3]]
            name = cells[6].split("'")[3]
            cells[6] = "('%s', '%s', '%s')" % (folder, name, copy)
        out.append(';'.join(cells))
    return '\n'.join(out)


def base_of(path):
    """The params file without its let-through block"""
    with open(path, encoding='utf-8') as handle:
        value = json.load(handle)
    value.pop('let_through', None)
    return value


def wanted():
    """``{path: text}`` each file should hold"""
    lnt = base_of(LNT_HF)
    schneider = base_of(SCHNEIDER_SHARED)
    return {LNT_HF: render(lnt, block(SOURCE_LNT % ('Type HF (page 10)', SECTION_F), LNT_HF_IPK, True)),
            LNT_HN: render(lnt, block(SOURCE_LNT % ('Type HN (page 11)', SECTION_A), LNT_HN_IPK, True)),
            SCHNEIDER_GG: render(schneider, block(SOURCE_TABLE6)),
            CSV: csv_text()}


def main(argv):
    check = '--check' in argv
    stale = []
    for path, text in wanted().items():
        current = None
        if os.path.exists(path):
            with open(path, encoding='utf-8') as handle:
                current = handle.read()
        if current == text:
            continue
        stale.append(os.path.relpath(path, ROOT))
        if not check:
            with open(path, 'w', encoding='utf-8', newline='') as handle:
                handle.write(text)
            print('Updated %s' % os.path.relpath(path, ROOT))
    if check and stale:
        print('Not up to date: %s' % ', '.join(stale))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
