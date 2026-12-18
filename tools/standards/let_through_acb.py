# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Add the rated short-time withstand current Icw (ADR 0059) of the library
air circuit breakers to their curve files.

Sources (tables of electrical characteristics, 415 V):

- L&T C-Power ACB catalogue: Icw for 1 s is 50 kA for the 50 kA versions
  (S1, C) of 400-2000 A, 65 kA for the 65 kA versions, and 55-100 kA for
  the larger frames.
- Legrand DMX3 catalogue: Icw for 1 s is 50, 65 and 85 kA for the 50, 65
  and 100 kA versions of the DMX3 2500 and 4000, and 100 kA for the DMX3
  6300.

One curve file serves every frame and version of a range, and the library
rows do not name the version, so each file gets the lowest Icw of the
versions its rows can be (50 kA): the safe side for selectivity, where Icw
is how far a short-time delay stays selective. The breakers do not limit
the current and the catalogues give no let-through charts, so the blocks
have no charts.

Usage::

    pixi run python tools/standards/let_through_acb.py [--check]

Inserts a ``let_through`` block before ``graph_model`` in each file and
leaves the rest of the text as it is; files that already have one are
left alone. ``--check`` only reports whether every file has it.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')

SOURCE_LNT = ('L&T C-Power ACB catalogue, technical data: Icw 1 s at 415 V; lowest of the versions '
              'the library rows can be (50 kA versions), the safe side for selectivity')
SOURCE_DMX3 = ('Legrand DMX3 catalogue, technical characteristics: Icw 1 s at 415 V; lowest of the '
               'versions the library rows can be (50 kA versions), the safe side for selectivity')


def block(source, icw_ka):
    return {'version': 1, 'source': source, 'limiting': False, 'icw': {'ka': icw_ka, 't_s': 1},
            'ii_min': None, 'charts': []}


FILES = {
    os.path.join('acb_lnt', 'dn1.json'): block(SOURCE_LNT, 50),
    os.path.join('acb_lnt', 'sr18.json'): block(SOURCE_LNT, 50),
    os.path.join('acb_legrand', 'legrand_mp4_l.json'): block(SOURCE_DMX3, 50),
}


def main(argv):
    check = '--check' in argv
    missing = []
    for name, value in FILES.items():
        path = os.path.join(DATABASE, name)
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
        if 'let_through' in json.loads(text):
            continue
        if check:
            missing.append(name)
            continue
        match = re.search(r'^([ \t]*)"graph_model"', text, flags=re.M)
        indent = match.group(1)
        body = json.dumps(value, ensure_ascii=False, indent=2).replace('\n', '\n' + indent)
        text = text[:match.start()] + '%s"let_through": %s,\n' % (indent, body) + text[match.start():]
        json.loads(text)  # still valid JSON
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        print('Added Icw to %s' % name)
    if check and missing:
        print('Without let-through data: %s' % ', '.join(missing))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
