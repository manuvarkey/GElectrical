# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Write the EN 60898-1 energy class limits of MCBs (ADR 0059 addendum A7)
into the curve files.

Source of the class 3 values: BEAMA guide to low voltage circuit-breakers,
3.4.9 (B curve) and 3.4.10 (C curve), which give the EN 60898-1 limits:
maximum let-through I²t in A²s, one row per rated short-circuit capacity
Icn, one column per band of rated currents. The values were supplied by the
owner on 2026-12-21.

Each row limits a breaker of that Icn up to its Icn. A chart therefore
holds the rows under ``i2t_max_by_icn`` (``[[Icn kA, A²s], ...]``): the row
equal to the breaker's own Icn gives a flat I²t at every current up to Icn.
There is no interpolation between rows, and an Icn that is not a row gets
no value. (Points under ``i2t`` would be joined on log-log axes from row to
row, which is not what the table says.)

Files:

- ``mcb_generic/mcb_{b,c}_class3.json``: the class 3 values.
- ``mcb_generic/mcb_{b,c}_class2.json``: placeholder rows (``null``) until
  the owner enters the class 2 values.
- ``mcb_generic/mcb_{b,c}_class1.json``: no let-through data (class 1
  states no limit).
- The B and C curve files of the L&T MCBs (``mcb_lnt/lnt_mcb_{b,c}.json``)
  and of the Legrand DX3 MCBs up to 63 A (``mcb_legrand/params_{b,c}.json``),
  which their catalogues state as energy class 3: the class 3 values.

Only the ``let_through`` block of each file is written; the rest of the
file is kept as it is. Projects keep the curve data they stored when the
breaker was picked, so only new picks change.

Usage::

    pixi run python tools/standards/let_through_mcb_class.py [--check]

``--check`` only reports whether the files are up to date.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')

SOURCE_CLASS3 = ('BEAMA guide to low voltage circuit-breakers 3.4.%s (from EN 60898-1): energy class 3, '
                 '%s curve, maximum let-through I²t by rated short-circuit capacity Icn')
SOURCE_LIBRARY = SOURCE_CLASS3 + '; the maker states energy class 3'
SOURCE_CLASS2 = 'EN 60898-1 energy class 2, %s curve (values to be entered)'
SOURCE_CLASS1 = 'EN 60898-1 energy class 1, %s curve: the standard states no let-through limit'
CLAUSE = {'B': 9, 'C': 10}

# Rated current bands of the table columns (A): up to 16 A, 20-32 A, 40 A,
# 50-63 A
BANDS = ([1, 2, 3, 4, 6, 10, 13, 16], [20, 25, 32], [40], [50, 63])
# Rated short-circuit capacities of the table rows (kA)
ICN_KA = (3, 4.5, 6, 10)
# Class 3 maximum I²t (A²s): rows by Icn, columns by band
CLASS3 = {'B': ((15000, 18000, 21600, 28000),
                (25000, 32000, 38400, 48000),
                (35000, 45000, 54000, 65000),
                (70000, 90000, 108000, 135000)),
          'C': ((17000, 20000, 24000, 30000),
                (28000, 37000, 45000, 55000),
                (40000, 52000, 63000, 75000),
                (80000, 100000, 120000, 145000))}
# EN 60898-1 covers rated voltages up to 440 V; the charts are for 230 V
# and 400/415 V systems
UN_KV = [0.23, 0.415]

GENERIC = os.path.join(DATABASE, 'mcb_generic', 'mcb_%s_class%d.json')
LIBRARY = {os.path.join(DATABASE, 'mcb_lnt', 'lnt_mcb_b.json'): 'B',
           os.path.join(DATABASE, 'mcb_lnt', 'lnt_mcb_c.json'): 'C',
           os.path.join(DATABASE, 'mcb_legrand', 'params_b.json'): 'B',
           os.path.join(DATABASE, 'mcb_legrand', 'params_c.json'): 'C'}


def charts(curve, energy_class):
    """Charts of one curve and class: one per band, the Icn rows in each"""
    if energy_class == 1:
        return []
    out = []
    for column, band in enumerate(BANDS):
        rows = [[icn, CLASS3[curve][row][column] if energy_class == 3 else None]
                for row, icn in enumerate(ICN_KA)]
        out.append({'in_a': band, 'un_kv': UN_KV, 'i2t_max_by_icn': rows})
    return out


def block(curve, energy_class, source):
    return {'version': 1, 'source': source, 'limiting': energy_class != 1, 'icw': None, 'ii_min': None,
            'charts': charts(curve, energy_class)}


def block_text(value, indent):
    """The block, one chart per line, at ``indent`` spaces"""
    pad = ' '*indent
    lines = ['{']
    for key in ('version', 'source', 'limiting', 'icw', 'ii_min'):
        lines.append('%s  "%s": %s,' % (pad, key, json.dumps(value[key], ensure_ascii=False)))
    if value['charts']:
        lines.append('%s  "charts": [' % pad)
        for number, chart in enumerate(value['charts']):
            end = ',' if number < len(value['charts']) - 1 else ''
            lines.append('%s    %s%s' % (pad, json.dumps(chart, ensure_ascii=False), end))
        lines.append('%s  ]' % pad)
    else:
        lines.append('%s  "charts": []' % pad)
    lines.append('%s}' % pad)
    return '\n'.join(lines)


def without_block(text):
    """``text`` with its ``"let_through": {...},`` entry removed"""
    start = text.find('"let_through"')
    if start < 0:
        return text
    line_start = text.rfind('\n', 0, start) + 1
    depth, index = 0, text.index('{', start)
    while True:
        char = text[index]
        if char == '"':
            # Skip a string (the source text may hold braces)
            index += 1
            while text[index] != '"':
                index += 2 if text[index] == '\\' else 1
        elif char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                break
        index += 1
    end = index + 1
    last = text[end] != ','
    if not last:
        end += 1
    if text[end] == '\n':
        end += 1
    before = text[:line_start]
    if last:
        # The entry was the last one: drop the comma of the entry before it
        cut = before.rstrip()
        if cut.endswith(','):
            before = cut[:-1] + before[len(cut):]
    return before + text[end:]


def with_block(text, value):
    """``text`` with the block put in front of its ``"graph_model"`` entry"""
    text = without_block(text)
    start = text.index('"graph_model"')
    line_start = text.rfind('\n', 0, start) + 1
    indent = start - line_start
    entry = '%s"let_through": %s,\n' % (' '*indent, block_text(value, indent))
    result = text[:line_start] + entry + text[line_start:]
    json.loads(result)  # still valid JSON
    return result


def wanted():
    """``{path: text}`` each file should hold"""
    out = {}
    for curve in ('B', 'C'):
        for energy_class, source in ((1, SOURCE_CLASS1 % curve), (2, SOURCE_CLASS2 % curve),
                                     (3, SOURCE_CLASS3 % (CLAUSE[curve], curve))):
            path = GENERIC % (curve.lower(), energy_class)
            with open(path, encoding='utf-8') as handle:
                out[path] = with_block(handle.read(), block(curve, energy_class, source))
    for path, curve in LIBRARY.items():
        with open(path, encoding='utf-8') as handle:
            out[path] = with_block(handle.read(), block(curve, 3, SOURCE_LIBRARY % (CLAUSE[curve], curve)))
    return out


def main(argv):
    check = '--check' in argv
    stale = []
    for path, text in wanted().items():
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
