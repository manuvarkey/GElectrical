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
catalogue": above 375 kW, and 8 poles from 200 kW) are left out, except for
the IE4 motors of one maker, whose catalogue values are used as printed.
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
CATEGORIES = {'IE1': 'IE1', 'IE2': 'IE2 (High efficiency)', 'IE3': 'IE3 (Premium efficiency)',
              'IE4': 'IE4 (Super premium efficiency)'}
POLES = (2, 4, 6, 8)
# IS 12615:2011 prints the same 2-pole full-load current for 355 and 375 kW,
# so the IE1 class stops at 315 kW
IE1_MAX_KW = 315
# Maker rows: rated at 400 V, 50 Hz
MAKER_CATEGORY = 'IE4 - ABB M3BP cast iron, above 375 kW'
MAKER_SOURCE = 'ABB IE4 cast iron motors M3BP, 9AKK107424 EN 03-2021, technical data 400 V 50 Hz'
# IE1 efficiencies of 0.37 and 0.55 kW: the IS 12615:2011 values were marked
# "under consideration"; IEC 60034-30-1 Table 1 (50 Hz) is used
IE1_SMALL = {(2, 0.37): 63.9, (2, 0.55): 69, (4, 0.37): 66, (4, 0.55): 70}


def source_text(edition, poles, p_kw, table_efficiency=True):
    """Text of the ``source`` column. Tables 1 to 4 of IS 12615 are the 2, 4,
    6 and 8 pole motors. 125 kW is not a standard rating."""
    rating = ', not a standard rating (not in the 2018 edition)' if p_kw == 125 else ''
    efficiency = '' if table_efficiency else ', efficiency from IEC 60034-30-1 Table 1'
    return ('IS 12615:%s Table %d%s%s, power factor worked out from the full-load current at 415 V'
            % (edition, poles//2, rating, efficiency))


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
                if p != poles or not values['flc_a'] or not values.get('eff_' + ie.lower()):
                    continue
                if ie == 'IE1' and kw > IE1_MAX_KW:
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
                             'source': source_text(edition, p, kw, not small)})
    for (p, kw), values in read_table('abb_m3bp_ie4.csv').items():
        rows.append({'item_name': '%gkW, %dP, IE4, ABB M3BP' % (kw, p), 'item_category': MAKER_CATEGORY,
                     'p_kw': '%g' % kw, 'efficiency': '%g' % float(values['efficiency']),
                     'cos_phi': '%g' % float(values['cos_phi']), 'k': '%g' % float(values['is_in']), 'rx': RX,
                     'source': MAKER_SOURCE})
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
