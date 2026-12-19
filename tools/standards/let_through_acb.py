# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Add the rated short-time withstand current Icw (ADR 0059) of the library
air circuit breakers to their curve files.

Sources (tables of electrical characteristics, 415 V):

- L&T C-Power ACB catalogue, page 6 (technical data sheet): for every
  frame and version, Icw for 1 s equals the rated ultimate breaking
  capacity Icu at 380/415/500 V (50 kA for E, S1 and C up to 2000 A, 60 kA
  for the 2500 A S1 and C, 75 kA for the 3200 and 4000 A H2, 95 kA for the
  5000 and 6300 A C, and so on).
- Legrand DMX3 catalogue: Icw for 1 s is 50, 65 and 85 kA for the 50, 65
  and 100 kA versions of the DMX3 2500 and 4000, and 100 kA for the DMX3
  6300.

The library rows do not name the version, but their Icu does, so each row
gets the Icw of its version: the L&T rows Icw = Icu; the DMX3 2500 and
4000 rows (Icu 50 kA) 50 kA and the DMX3 6300 rows (Icu 100 kA) 100 kA.
One curve file serves a whole range, and the block holds one Icw, so the
rows are pointed at one copy of the file per Icw value (the original file
keeps the 50 kA rows). The breakers do not limit the current and the
catalogues give no let-through charts, so the blocks have no charts.

Usage::

    pixi run python tools/standards/let_through_acb.py [--check]

``--check`` only reports whether the files are up to date.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')
CSV = os.path.join(DATABASE, 'cb.csv')

SOURCE_LNT = ('L&T C-Power ACB catalogue, page 6 (technical data sheet): Icw 1 s at 415 V of the '
              '%d kA versions (Icw equals Icu for every version)')
SOURCE_DMX3 = ('Legrand DMX3 catalogue, technical characteristics: Icw 1 s at 415 V of the %d kA '
               'versions')

# {cb.csv item_category: (folder, base files, source, {row Icu kA: Icw kA})}
RANGES = {
    'ACB - L&T CPOWER': ('acb_lnt', ('dn1', 'sr18'), SOURCE_LNT, {50: 50, 60: 60, 75: 75, 95: 95}),
    'ACB - Legrand DMX3': ('acb_legrand', ('legrand_mp4_l',), SOURCE_DMX3, {50: 50, 100: 100}),
}
BASE_ICW = 50  # the original files keep the 50 kA rows

# The block as this tool writes it: from its first line to the closing
# brace at the same indent
BLOCK_RE = re.compile(r'^([ \t]*)"let_through": \{\n.*?^\1\},\n', flags=re.M | re.S)


def file_name(base, icw):
    return '%s.json' % base if icw == BASE_ICW else '%s_icw%d.json' % (base, icw)


def block(source, icw_ka):
    return {'version': 1, 'source': source % icw_ka, 'limiting': False,
            'icw': {'ka': icw_ka, 't_s': 1}, 'ii_min': None, 'charts': []}


def with_block(text, value):
    """``text`` (a params file) with its let-through block replaced by ``value``"""
    text = BLOCK_RE.sub('', text)
    match = re.search(r'^([ \t]*)"graph_model"', text, flags=re.M)
    indent = match.group(1)
    body = json.dumps(value, ensure_ascii=False, indent=2).replace('\n', '\n' + indent)
    text = text[:match.start()] + '%s"let_through": %s,\n' % (indent, body) + text[match.start():]
    json.loads(text)  # still valid JSON
    return text


def csv_text():
    """cb.csv with each ACB row pointed at the copy for its Icw"""
    with open(CSV, encoding='utf-8', newline='') as handle:
        rows = handle.read().split('\n')
    out = []
    for row in rows:
        cells = row.split(';')
        if len(cells) > 10 and cells[1] in RANGES:
            folder, bases, _source, icw_of = RANGES[cells[1]]
            current = cells[10].split("'")[5]
            base = next(b for b in bases if current in ('%s.json' % b,) or current.startswith(b + '_icw'))
            icw = icw_of[int(float(cells[9]))]
            cells[10] = "('%s', '', '%s')" % (folder, file_name(base, icw))
        out.append(';'.join(cells))
    return '\n'.join(out)


def wanted():
    """``{path: text}`` each file should hold"""
    out = {}
    for folder, bases, source, icw_of in RANGES.values():
        for base in bases:
            path = os.path.join(DATABASE, folder, base + '.json')
            with open(path, encoding='utf-8', newline='') as handle:
                text = handle.read()
            for icw in sorted(set(icw_of.values())):
                out[os.path.join(DATABASE, folder, file_name(base, icw))] = with_block(text, block(source, icw))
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
