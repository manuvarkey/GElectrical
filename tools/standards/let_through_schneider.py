# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Add the Schneider ComPacT NSX and NSXm let-through data (ADR 0059) to
the library curve files.

Source: Schneider Electric ComPacT NSX/NSXm catalogue, "Additional
characteristics - Current and energy limiting curves", pages H-21 (NSXm)
and H-22 (NSX), 400/440 V AC charts.

How the values were read: the charts are vector drawings. The curve paths
were taken from the PDF page (mutool SVG output) and mapped to values by a
least-squares fit of the major grid lines on each log axis (largest grid
line residual 1.1 pt on a decade of 51-92 pt: about 3 % on the peak and 5 %
on I²t). The breaking-capacity markers on the curves land within 2 % of
their printed values (25, 36, 50, 70, 100, 150, 200 kA). Values are kept to
three significant figures.

Frames: the library rows do not name the frame. TM-D 16-50 A fit only the
NSX100 and NSX160 (one curve); 63-160 A also fit the NSX250, whose curve
is higher, so 63-250 A use the NSX250 curve (the safe side: more
let-through). Micrologic 40-250 A likewise use the NSX250 curve.

Usage::

    pixi run python tools/standards/let_through_schneider.py [--check]

Inserts a ``let_through`` block before ``graph_model`` in each file and
leaves the rest of the text as it is; files that already have one are
left alone. ``--check`` only reports whether every file has it.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FOLDER = os.path.join(ROOT, 'gelectrical', 'database', 'mccb_schneider')

SOURCE_NSX = ('Schneider Electric ComPacT NSX catalogue, current and energy limiting curves, '
              'page H-22, 400/440 V AC (read from the vector chart, about 3 % on peak, 5 % on I²t)')
SOURCE_NSXM = ('Schneider Electric ComPacT NSXm catalogue, current and energy limiting curves, '
               'page H-21, 400/440 V AC (read from the vector chart, about 3 % on peak, 5 % on I²t)')
NOTE_NSX250 = '; NSX250 curve used for ratings that also fit the NSX100/160 (safe side)'
UN_KV = [0.4, 0.44]

# [prospective kA rms, cut-off peak kA] and [prospective kA rms, I²t A²s]
CURVES = {
    'NSX100/160': {
        'ipk': [[4, 5.6], [5, 6.59], [6, 7.38], [8, 8.69], [10, 9.79], [15, 11.8], [20, 13.4], [25, 14.7],
                [30, 15.8], [36, 17.0], [40, 17.7], [50, 19.3], [70, 21.8], [100, 24.5], [150, 27.5],
                [200, 28.7]],
        'i2t': [[4, 1.64e5], [5, 1.99e5], [6, 2.32e5], [8, 2.92e5], [10, 3.46e5], [15, 4.46e5], [20, 5.07e5],
                [25, 5.43e5], [30, 5.61e5], [36, 5.72e5], [40, 5.77e5], [50, 5.85e5], [70, 5.97e5],
                [100, 6.07e5], [150, 6.18e5], [200, 6.34e5]]},
    'NSX250': {
        'ipk': [[5, 7.09], [6, 7.98], [8, 9.4], [10, 10.5], [15, 12.8], [20, 14.5], [25, 15.9], [30, 17.1],
                [36, 18.3], [40, 19.1], [50, 20.8], [70, 23.4], [100, 26.5], [150, 30.4], [200, 31.7]],
        'i2t': [[5, 2.9e5], [6, 3.42e5], [8, 4.35e5], [10, 5.02e5], [15, 6.16e5], [20, 6.75e5], [25, 6.95e5],
                [30, 7.06e5], [36, 7.19e5], [40, 7.26e5], [50, 7.42e5], [70, 7.64e5], [100, 7.84e5],
                [150, 7.94e5], [200, 8.14e5]]},
    'NSX400': {
        'ipk': [[8, 12.5], [10, 14.1], [15, 17.5], [20, 20.3], [25, 22.6], [30, 24.7], [36, 26.9], [40, 28.1],
                [50, 31.0], [70, 35.6], [100, 40.7], [150, 46.3], [200, 49.6]],
        'i2t': [[10, 1.21e6], [15, 1.64e6], [20, 1.88e6], [25, 2.02e6], [30, 2.14e6], [36, 2.23e6],
                [40, 2.29e6], [50, 2.4e6], [70, 2.58e6], [100, 2.78e6], [150, 2.98e6], [200, 3.43e6]]},
    'NSX630': {
        'ipk': [[10, 15.9], [15, 19.9], [20, 23.3], [25, 26.1], [30, 28.6], [36, 31.1], [40, 32.6], [50, 36.0],
                [70, 41.2], [100, 46.8], [150, 52.2], [200, 55.6]],
        'i2t': [[10, 1.43e6], [15, 2.09e6], [20, 2.46e6], [25, 2.67e6], [30, 2.81e6], [36, 2.91e6],
                [40, 2.98e6], [50, 3.11e6], [70, 3.33e6], [100, 3.57e6], [150, 3.88e6], [200, 4.47e6]]},
    'NSXm': {
        'ipk': [[3, 4.16], [4, 5.04], [5, 5.98], [6, 6.72], [8, 7.95], [10, 9.03], [15, 10.8], [16, 11.1],
                [20, 12.2], [25, 13.7], [30, 15.1], [36, 16.0], [40, 16.6], [50, 18.0]],
        'i2t': [[3, 1.0e5], [4, 1.29e5], [5, 1.53e5], [6, 1.77e5], [8, 2.2e5], [10, 2.61e5], [15, 3.48e5],
                [16, 3.59e5], [20, 4.0e5], [25, 4.12e5], [30, 4.22e5], [36, 4.29e5], [40, 4.33e5],
                [50, 4.52e5], [70, 4.7e5]]},
}


def chart(curve, ratings):
    return {'in_a': ratings, 'un_kv': UN_KV, 'i2t': CURVES[curve]['i2t'], 'ipk': CURVES[curve]['ipk']}


def block(source, charts):
    return {'version': 1, 'source': source, 'limiting': True, 'icw': None, 'ii_min': None, 'charts': charts}


def files():
    """``{file name: let_through block}``"""
    out = {}
    for rating in (16, 25, 32, 40, 50):
        out['params_NSX_TMD_%d.json' % rating] = block(SOURCE_NSX, [chart('NSX100/160', [rating])])
    for rating in (63, 80, 100, 125, 160, 200, 250):
        source = SOURCE_NSX + (NOTE_NSX250 if rating <= 160 else '')
        out['params_NSX_TMD_%d.json' % rating] = block(source, [chart('NSX250', [rating])])
    for rating in (16, 25, 32, 40, 50, 63, 80, 100, 125, 160):
        out['params_NSXm_TMD_%d.json' % rating] = block(SOURCE_NSXM, [chart('NSXm', [rating])])
    out['micrologic_l.json'] = block(SOURCE_NSX + NOTE_NSX250, [chart('NSX250', [40, 100, 160, 250]),
                                                                chart('NSX400', [400]),
                                                                chart('NSX630', [630])])
    return out


def render(value, indent):
    """The block as JSON text: one chart per line group, readable in a diff"""
    lines = ['{']
    keys = [k for k in value if k != 'charts']
    for key in keys:
        lines.append('%s  "%s": %s,' % (indent, key, json.dumps(value[key], ensure_ascii=False)))
    lines.append('%s  "charts": [' % indent)
    for number, item in enumerate(value['charts']):
        parts = ['%s    "%s": %s' % (indent, k, json.dumps(v)) for k, v in item.items()]
        end = ',' if number < len(value['charts']) - 1 else ''
        lines.append('%s   {\n%s\n%s   }%s' % (indent, ',\n'.join(parts), indent, end))
    lines.append('%s  ]' % indent)
    lines.append('%s}' % indent)
    return '\n'.join(lines)


def main(argv):
    check = '--check' in argv
    missing = []
    for name, value in files().items():
        path = os.path.join(FOLDER, name)
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
        if 'let_through' in json.loads(text):
            continue
        if check:
            missing.append(name)
            continue
        match = re.search(r'^([ \t]*)"graph_model"', text, flags=re.M)
        indent = match.group(1)
        insert = '%s"let_through": %s,\n' % (indent, render(value, indent))
        text = text[:match.start()] + insert + text[match.start():]
        json.loads(text)  # still valid JSON
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        print('Added let-through data to %s' % name)
    if check and missing:
        print('Without let-through data: %s' % ', '.join(missing))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
