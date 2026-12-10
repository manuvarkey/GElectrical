#!/usr/bin/env python3
"""Transcribe the current-carrying capacity tables of IS 732:2019.

Writes gelectrical/database/standards/current_capacity_tables.json from the
text of the published standard (Tables 21 to 24 and 29 to 32). The LV cable
takes its rating from these cells (ADR 0041); the standards conformance
tests compare the Annex U formulae with them (backlog Q01)::

    pdftotext -layout "IS 732.pdf" is732.txt
    python3 tools/standards/transcribe_is732.py is732.txt

Review the diff of the JSON file after running it: pdftotext layout can
change between versions.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'gelectrical', 'database', 'standards', 'current_capacity_tables.json')


def find(text, title):
    for i, line in enumerate(text):
        if title in line:
            return i
    raise KeyError(title)


def parse(text, start, material):
    out = {}
    for line in text[start + 1:start + 120]:
        s = line.strip()
        if s.startswith('NOTE') or s.startswith('Table '):
            break
        if s in ('Copper', 'Aluminium'):
            material = s
            continue
        s = s.replace(',', '.')                    # decimal commas in the source
        s = re.sub(r'(\d) (\d{3})', r'\1\2', s)    # thousands separators
        parts = s.split()
        if (len(parts) >= 3 and re.fullmatch(r'\d+(\.\d+)?', parts[0])
                and all(re.fullmatch(r'[\d.]+|–', p) for p in parts[1:])):
            out.setdefault(material, {})[parts[0]] = [None if p == '–' else float(p) for p in parts[1:]]
    return out


def dump(obj, path):
    text = json.dumps(obj, indent=1, ensure_ascii=False)
    text = re.sub(r'\[\s*([^\[\]{}]*?)\s*\]',
                  lambda m: '[' + ', '.join(x.strip() for x in m.group(1).split(',')) + ']' if m.group(1).strip() else '[]',
                  text, flags=re.S)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write(text + '\n')


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    with open(argv[0], encoding='utf-8') as handle:
        text = handle.read().split('\n')
    result = {'source': 'IS 732:2019 Tables 21 to 24 (columns A1, A2, B1, B2, C, D1, D2) and Tables 29 to 32 '
                        '(columns E two loaded, E three loaded, then methods F and G), in amperes; transcribed by '
                        'tools/standards/transcribe_is732.py',
              'tables': {}}
    for table in (21, 22, 23, 24):
        result['tables'][str(table)] = parse(text, find(text, 'Table %d Current' % table), 'Copper')
    for table, material in ((29, 'Copper'), (30, 'Aluminium'), (31, 'Copper'), (32, 'Aluminium')):
        result['tables'][str(table)] = parse(text, find(text, 'Table %d Current' % table), material)
    dump(result, OUT)
    print('written', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
