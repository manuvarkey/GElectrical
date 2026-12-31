# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Add the Legrand DPX3 electronic-release let-through data (ADR 0059) and the
fixed instantaneous trip current Ii to the library curve files.

Sources: Legrand technical sheets, "Restricted curve in thermal constraint"
(I²t) and "Limitation curve" (cut-off peak), Ue = 415 V AC:

- DPX3 250 electronic, F01362EN/04, pages 8 and 9 (two curves: In 40-100 A
  and In 160-250 A);
- DPX3 630 electronic, F01959EN/02, pages 18 and 19 (one curve);
- DPX3 1600 electronic, F01964EN/01, pages 10 and 11 (three curves: In
  500-800 A, 1000-1250 A and 1600 A).

How the values were read: the charts are raster images. Each page was
rendered at 300 dpi and the curves traced column by column. Pixels were
mapped to values piecewise between the drawn grid lines of each log axis
(not the printed labels), so a grid that is not quite logarithmic does not
add error. The reading error is about 3 % on the peak and 5 % on I²t.
Values are kept to three significant figures. Each curve is kept over the
range it is drawn: below its first point the breaker does not limit (the
curve lies on the prospective line), and the rules then use the time-current
curves.

Voltage: the charts are for 415 V. They are also used at 380-400 V, where a
breaker lets through no more than at 415 V, so the data errs on the safe
side there.

Icw: only the DPX3 1600 sheet gives it (page 2, for 0.5 s): 10 kA up to
800 A, 15 kA up to 1250 A and 20 kA up to 1600 A. The block holds one Icw,
so the DPX3 1600 rows get one file per Icw group. The DPX3 250 and 630
sheets give no Icw (icw null).

Ii cannot be set by the user. It depends on the frame, and not on the rating
alone, as a 500 or 630 A breaker exists in two frames:

- DPX3 630: 5 kA at every rating (F01959EN/04 page 19, in words and in the curve). Section 7
  of that sheet lists the values of the DPX3 1600 instead (15 and 20 kA, ratings up to 1600 A);
- DPX3 1600: 15 kA up to 1250 A and 20 kA at 1600 A (F01964EN/02 pages 4 to 6 and 19);
- DPX3 250: 4 kA, **not confirmed**. F01362EN/07 gives 3 kA for the S2 release and
  5 kA for the Sg release, and its curve for both (page 13) drops between 3 and 4 kA.

The tolerance of Ii is 20 % and that of Isd 10 % (the same sheets, not DPX3 250).

Short-time delay tsd = 0: all three sheets draw this setting at 0.07 s between Isd and Ii
(F01362EN/07 pages 12 and 13, F01959EN/04 pages 18 and 19, F01964EN/02 page 19). With I²t on
they draw a sloping line of 0.07 s at 12 x Ir, as for the other settings. They draw one line and
give no tolerance on time. The drawn time is used as the longest time: the upper curves of the
shared file have ``max(d.t_m, 0.07)`` for the delay, with the 20 % of the other settings. The
lower curves have no delay at this setting, as nothing states a shortest time.

Files: ``mccb_legrand/legrand_sg_l.json`` is the shared trip curve of all
MP-Sg rows, with the Ii of the DPX3 250. This tool writes one copy per frame
(and per Icw group), each with its own Ii and let-through block, and points
the MP-Sg rows of ``cb.csv`` at them. Projects keep the curve data they were
saved with.

Usage::

    pixi run python tools/standards/let_through_legrand.py [--check]

``--check`` only reports whether the files are up to date.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')
FOLDER = 'mccb_legrand'
BASE = os.path.join(DATABASE, FOLDER, 'legrand_sg_l.json')
CSV = os.path.join(DATABASE, 'cb.csv')

SOURCE = ('Legrand DPX3 %s electronic release, technical sheet %s, restricted curve in thermal '
          'constraint and limitation curve, Ue 415 V (read from the raster chart, about 3 %% on peak, '
          '5 %% on I²t)')
UN_KV = [0.38, 0.415]

# [prospective kA rms, cut-off peak kA] and [prospective kA rms, I²t A²s]
CURVES = {
    '250 40-100': {
        'ipk': [[3, 3.33], [5, 5.17], [10, 9.24], [20, 14.8], [25, 16.8], [36, 19.6], [50, 21.4],
                [60, 22.1], [68.8, 22.6]],
        'i2t': [[1, 4.16e4], [2, 8.75e4], [5, 2.13e5], [10, 3.86e5], [20, 6.5e5], [25, 7.59e5],
                [36, 9.5e5], [50, 1.14e6], [70, 1.34e6]]},
    '250 160-250': {
        'ipk': [[3, 3.33], [5, 5.81], [10, 11.3], [20, 19.0], [25, 21.6], [36, 25.2], [50, 28.2],
                [60, 29.3], [70, 29.7]],
        'i2t': [[1, 8.09e4], [2, 1.84e5], [5, 4.57e5], [10, 7.88e5], [20, 1.25e6], [25, 1.42e6],
                [36, 1.72e6], [50, 2.0e6], [70, 2.26e6]]},
    '630': {
        'ipk': [[5, 7.83], [6, 9.26], [8, 11.7], [10, 14.0], [15, 19.2], [20, 23.8], [25, 27.9],
                [30, 31.5], [36, 35.3], [40, 37.7], [50, 43.0], [60, 47.3], [70, 50.4], [80, 53.0],
                [99.9, 56.2]],
        'i2t': [[5, 5.26e5], [6, 6.28e5], [8, 8.48e5], [10, 1.06e6], [15, 1.58e6], [20, 2.08e6],
                [25, 2.54e6], [30, 2.98e6], [36, 3.48e6], [40, 3.81e6], [50, 4.53e6], [60, 5.19e6],
                [70, 5.75e6], [80, 6.26e6], [97.9, 6.89e6]]},
    '1600 500-800': {
        'ipk': [[15.8, 25.6], [20, 30.5], [25, 36.7], [30, 42.3], [36, 48.8], [40, 52.3], [50, 59.9],
                [60, 65.4], [70, 68.7], [80, 72.0], [90, 74.0], [99.5, 75.3]],
        'i2t': [[6.45, 8.67e5], [8, 1.28e6], [10, 1.68e6], [15, 3.15e6], [20, 4.52e6], [25, 6.06e6],
                [30, 7.32e6], [36, 9.19e6], [40, 1.04e7], [50, 1.25e7], [60, 1.44e7], [70, 1.66e7],
                [80, 1.81e7], [90, 1.91e7], [97.9, 1.97e7]]},
    '1600 1000-1250': {
        'ipk': [[14.4, 25.0], [15, 25.9], [20, 32.3], [25, 40.1], [30, 47.4], [36, 56.0], [40, 60.8],
                [50, 71.8], [60, 80.7], [70, 86.7], [80, 91.8], [90, 93.7], [99.5, 94.0]],
        'i2t': [[7.7, 1.49e6], [8, 1.57e6], [10, 2.03e6], [15, 3.75e6], [20, 5.46e6], [25, 7.32e6],
                [30, 9.0e6], [36, 1.13e7], [40, 1.26e7], [50, 1.55e7], [60, 1.76e7], [70, 2.02e7],
                [80, 2.2e7], [90, 2.42e7], [97.9, 2.51e7]]},
    '1600 1600': {
        'ipk': [[16.6, 28.7], [20, 33.9], [25, 41.9], [30, 50.0], [36, 59.0], [40, 64.5], [50, 77.3],
                [60, 88.4], [70, 96.1], [80, 103], [90, 108], [99.5, 110]],
        'i2t': [[8.44, 2.06e6], [10, 2.68e6], [15, 4.92e6], [20, 7.43e6], [25, 1.0e7], [30, 1.22e7],
                [36, 1.48e7], [40, 1.68e7], [50, 2.02e7], [60, 2.33e7], [70, 2.68e7], [80, 2.92e7],
                [90, 3.16e7], [97.9, 3.23e7]]},
}

SHEETS = {'250': ('250', 'F01362EN/04 pages 8-9'),
          '630': ('630', 'F01959EN/02 pages 18-19'),
          '1600': ('1600', 'F01964EN/01 pages 10-11')}

# Ii in A as it stands in the curve expressions of the shared file
BASE_II = '(4000)'

# {file name: (frame, Ii in A, icw block or None, [(curve, ratings), ...])}
FILES = {
    'legrand_sg_l_dpx3_250.json': ('250', 4000, None, [('250 40-100', [40, 100]),
                                                       ('250 160-250', [160, 200, 250])]),
    'legrand_sg_l_dpx3_630.json': ('630', 5000, None, [('630', [250, 320, 400, 500, 630])]),
    'legrand_sg_l_dpx3_1600_800.json': ('1600', 15000, {'ka': 10, 't_s': 0.5},
                                        [('1600 500-800', [500, 630, 800])]),
    'legrand_sg_l_dpx3_1600_1250.json': ('1600', 15000, {'ka': 15, 't_s': 0.5},
                                         [('1600 1000-1250', [1000, 1250])]),
    'legrand_sg_l_dpx3_1600_1600.json': ('1600', 20000, {'ka': 20, 't_s': 0.5},
                                         [('1600 1600', [1600])]),
}


def file_for(frame, rating):
    """The file a ``cb.csv`` MP-Sg row of ``frame`` and ``rating`` (A) uses"""
    for name, (file_frame, _ii, _icw, charts) in FILES.items():
        if file_frame == frame and any(rating in ratings for _curve, ratings in charts):
            return name
    raise KeyError('No DPX3 %s file for %s A' % (frame, rating))


def block(frame, icw, charts):
    return {'version': 1, 'source': SOURCE % SHEETS[frame], 'limiting': True, 'icw': icw, 'ii_min': None,
            'charts': [{'in_a': ratings, 'un_kv': UN_KV, 'i2t': CURVES[curve]['i2t'],
                        'ipk': CURVES[curve]['ipk']} for curve, ratings in charts]}


def render(base_text, value):
    """The shared params text with the block inserted before ``graph_model``,
    one chart per line group"""
    match = re.search(r'^([ \t]*)"graph_model"', base_text, flags=re.M)
    indent = match.group(1)
    lines = ['%s"let_through": {' % indent]
    for key in ('version', 'source', 'limiting', 'icw', 'ii_min'):
        lines.append('%s  "%s": %s,' % (indent, key, json.dumps(value[key], ensure_ascii=False)))
    lines.append('%s  "charts": [' % indent)
    for number, item in enumerate(value['charts']):
        parts = ['%s    "%s": %s' % (indent, k, json.dumps(v)) for k, v in item.items()]
        end = ',' if number < len(value['charts']) - 1 else ''
        lines.append('%s   {\n%s\n%s   }%s' % (indent, ',\n'.join(parts), indent, end))
    lines.append('%s  ]' % indent)
    lines.append('%s},' % indent)
    text = base_text[:match.start()] + '\n'.join(lines) + '\n' + base_text[match.start():]
    json.loads(text)  # still valid JSON
    return text


def csv_text():
    """cb.csv with the DPX3 MP-Sg rows pointed at their frame's copy"""
    with open(CSV, encoding='utf-8', newline='') as handle:
        rows = handle.read().split('\n')
    out = []
    for row in rows:
        cells = row.split(';')
        if len(cells) > 10 and cells[5] == 'MP-Sg' and cells[3] == 'Legrand DPX3':
            frame = cells[0].rsplit('DPX3 ', 1)[1].strip()
            name = file_for(frame, int(float(cells[7])))
            cells[10] = "('%s', '', '%s')" % (FOLDER, name)
        out.append(';'.join(cells))
    return '\n'.join(out)


def wanted():
    """``{path: text}`` each file should hold"""
    with open(BASE, encoding='utf-8', newline='') as handle:
        base_text = handle.read()
    assert 'let_through' not in json.loads(base_text)
    assert BASE_II in base_text
    out = {os.path.join(DATABASE, FOLDER, name): render(base_text.replace(BASE_II, '(%d)' % ii_a),
                                                        block(frame, icw, charts))
           for name, (frame, ii_a, icw, charts) in FILES.items()}
    out[CSV] = csv_text()
    return out


def main(argv):
    check = '--check' in argv
    stale = []
    for path, text in wanted().items():
        current = None
        if os.path.exists(path):
            with open(path, encoding='utf-8', newline='') as handle:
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
