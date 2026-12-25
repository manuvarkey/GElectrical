# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the three-phase motor library ``gelectrical/database/motor.csv``
from the transcribed tables of IS 12615.

Usage::

    pixi run python tools/library/motors.py [--check]

``--check`` only compares the file with the tables.

The power factor is not a value of the standard: it is worked out from the
full-load current (FLC) at 415 V, so that a motor of the library draws that
current::

    cos phi = P / (sqrt(3) x 415 V x FLC x efficiency)

The standard gives one FLC for each rating, a maximum that holds for every
efficiency class, so the power factor falls as the efficiency rises.
Ratings without a full-load current in the table ("as per manufacturer
catalogue") are left out.
"""

import csv
import io
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, '..', '..', 'gelectrical', 'database', 'motor.csv')

UN_V = 415
# R/X of the locked rotor impedance: IEC 60909-0:2016 3.8.1 (low voltage motor
# groups with their connection cables)
RX = '0.42'
CATEGORIES = {'IE1': 'IE1', 'IE2': 'IE2 (High efficiency)', 'IE3': 'IE3 (Premium efficiency)'}
POLES = (2, 4)
KW_RANGE = (0.37, 315)
# IE1 efficiencies of 0.37 and 0.55 kW: the IS 12615:2011 values were marked
# "under consideration"; IEC 60034-30-1 Table 1 (50 Hz) is used
IE1_SMALL = {(2, 0.37): 63.9, (2, 0.55): 69, (4, 0.37): 66, (4, 0.55): 70}


def source_text(edition, poles, table_efficiency=True):
    """Text of the ``source`` column. Tables 1 to 4 of IS 12615 are the 2, 4,
    6 and 8 pole motors."""
    efficiency = '' if table_efficiency else ', efficiency from IEC 60034-30-1 Table 1'
    return ('IS 12615:%s Table %d%s, power factor worked out from the full-load current at 415 V'
            % (edition, poles//2, efficiency))


def read_table(name):
    """Rows of a transcribed table, ``{(poles, kW): row}``"""
    with open(os.path.join(HERE, name), encoding='utf-8') as fileobj:
        lines = [line for line in fileobj if not line.startswith('#')]
    return {(int(row['poles']), float(row['p_kw'])): row for row in csv.DictReader(lines, delimiter=';')}


def power_factor(p_kw, flc_a, efficiency, un_v=UN_V):
    return p_kw*1000/(math.sqrt(3)*un_v*flc_a*efficiency/100)


def motor_rows():
    """The rows of the library, by class, poles and rating"""
    new, old = read_table('is12615_2018.csv'), read_table('is12615_2011.csv')
    rows = []
    for ie, category in CATEGORIES.items():
        for poles in POLES:
            # The 2018 edition has no IE1 class and no 125 kW rating: both
            # come from the 2011 edition
            table = dict(old) if ie == 'IE1' else {**{k: v for k, v in old.items() if k[1] == 125}, **new}
            for (p, kw), values in sorted(table.items()):
                if p != poles or not KW_RANGE[0] <= kw <= KW_RANGE[1] or not values['flc_a']:
                    continue
                eff = float(values['eff_' + ie.lower()])
                small = ie == 'IE1' and (p, kw) in IE1_SMALL
                if small:
                    eff = IE1_SMALL[(p, kw)]
                edition = 2011 if ie == 'IE1' or kw == 125 else 2018
                rows.append({'item_name': '%gkW, %dP, %s' % (kw, p, ie), 'item_category': category,
                             'p_kw': '%g' % kw, 'efficiency': '%g' % eff,
                             'cos_phi': '%.3f' % power_factor(kw, float(values['flc_a']), eff),
                             'k': '%g' % (float(values['lrc_' + ie.lower()])/100), 'rx': RX,
                             'source': source_text(edition, p, not small)})
    return rows


def to_text(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]), delimiter=';', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main():
    text = to_text(motor_rows())
    if '--check' in sys.argv[1:]:
        with open(TARGET, encoding='utf-8') as fileobj:
            same = fileobj.read() == text
        print('motor.csv %s the tables' % ('matches' if same else 'differs from'))
        return 0 if same else 1
    with open(TARGET, 'w', encoding='utf-8', newline='') as fileobj:
        fileobj.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
