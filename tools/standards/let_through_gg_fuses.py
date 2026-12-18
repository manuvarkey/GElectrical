# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Add the IEC 60269-1 minimum pre-arcing I²t (ADR 0059) to the library gG
fuse curve files.

Source: IEC 60269-1, Table 6 "Pre-arcing I²t values at 0,01 s for gG fuse
links" (minimum column). Any fuse that meets the standard melts no sooner
than this, so the minimum is the safe side when the fuse is the upstream
device of an energy selectivity check. The makers' catalogues in hand (L&T
HRC and HF fuses, Schneider NH fuses) give cut-off current charts but no
I²t, so there is no let-through chart: only the pre-arcing level.

Table 6 starts at 16 A, so smaller ratings get no data. aM fuses are not
covered by Table 6 and get none either.

Files:

- ``fuse_lnt/params.json``: used only by the L&T gG rows, so the block is
  added there.
- ``fuse_schneider/params.json`` is shared by the Schneider gG and aM rows.
  The block goes into a copy, ``params_gG.json``, and the gG rows of
  ``fuse.csv`` are pointed at it. Projects keep the curve data they stored
  when the fuse was picked, so only new picks change.

Usage::

    pixi run python tools/standards/let_through_gg_fuses.py [--check]

``--check`` only reports whether the files are up to date.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')

SOURCE = 'IEC 60269-1 Table 6, gG fuse minimum pre-arcing I²t at 0.01 s (the maker gives no I²t)'

# Table 6, minimum pre-arcing I²t at 0.01 s, A²s, by rated current (A)
PREARC_MIN = {16: 300, 20: 500, 25: 1000, 32: 1800, 40: 3000, 50: 5000, 63: 9000, 80: 16000,
              100: 27000, 125: 46000, 160: 86000, 200: 140000, 250: 250000, 315: 400000,
              400: 760000, 500: 1300000, 630: 2250000, 800: 3800000, 1000: 7840000,
              1250: 13700000}

LNT_FILE = os.path.join(DATABASE, 'fuse_lnt', 'params.json')
SCHNEIDER_SHARED = os.path.join(DATABASE, 'fuse_schneider', 'params.json')
SCHNEIDER_GG = os.path.join(DATABASE, 'fuse_schneider', 'params_gG.json')
CSV = os.path.join(DATABASE, 'fuse.csv')
OLD_REF = "'fuse_schneider', '%s', 'params.json')"
NEW_REF = "'fuse_schneider', '%s', 'params_gG.json')"


def block():
    charts = [{'in_a': [rating], 'un_kv': None, 'i2t_prearc': value}
              for rating, value in sorted(PREARC_MIN.items())]
    return {'version': 1, 'source': SOURCE, 'limiting': True, 'icw': None, 'ii_min': None,
            'charts': charts}


def render(base):
    """The params file with the block, one chart per line"""
    value = block()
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
    """fuse.csv with the Schneider gG rows pointed at params_gG.json"""
    with open(CSV, encoding='utf-8') as handle:
        rows = handle.read().split('\n')
    out = []
    for row in rows:
        cells = row.split(';')
        if len(cells) > 6 and cells[3] == 'gG-DIN-NH':
            name = cells[6].split("'")[3]
            cells[6] = cells[6].replace(OLD_REF % name, NEW_REF % name)
        out.append(';'.join(cells))
    return '\n'.join(out)


def wanted():
    """``{path: text}`` each file should hold"""
    with open(SCHNEIDER_SHARED, encoding='utf-8') as handle:
        shared = json.load(handle)
    with open(LNT_FILE, encoding='utf-8') as handle:
        lnt = json.load(handle)
    lnt.pop('let_through', None)
    return {LNT_FILE: render(lnt), SCHNEIDER_GG: render(shared), CSV: csv_text()}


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
