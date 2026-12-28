# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Names and order of the equipment library (ADR 0090).

* A category is ``type - maker or standard``. Categories stand in the order of
  ``CATEGORIES``: by type of equipment, then by maker.
* An item is ``rating, type details, model``. Items stand in the order of their
  rating, then of the rest of the name (numbers by value: 2C, 3C, 3.5C, 4C).
* A load profile is ``building - space - load``, in alphabetical order. The
  category is its source.
"""

import csv
import io
import re

IS1180_HV = (3.3, 6.6, 11, 22, 33)
# HV voltages (kV) with the loss levels of IS 1180 of each edition
IS1180_LEVELS = {'2021': {3.3: 3, 6.6: 3, 11: 5, 22: 3, 33: 3}, '2014': {11: 3, 22: 3, 33: 3}}


def is1180_category(hv, edition, level):
    return 'Oil %gkV/433V - IS 1180 (%s), EEL%d' % (hv, edition, level)


CATEGORIES = {
    'cable_iec.csv': [
        'Cu PVC - In conduit',
        'Cu XLPE - Unarmoured', 'Cu XLPE - Wire armoured', 'Cu XLPE - Strip armoured', 'Cu XLPE - Single core',
        'Al XLPE - Unarmoured', 'Al XLPE - Wire armoured', 'Al XLPE - Strip armoured', 'Al XLPE - Single core'],
    'capacitor.csv': ['Detuned 7% (189Hz) - 440V', 'Detuned 14% (134Hz) - 440V'],
    'cb.csv': [
        'MCB - L&T', 'MCB - Legrand DX3', 'MCB - Schneider Acti9',
        'RCCB - IEC 61008-1', 'RCBO - IEC 61009-1',
        'MCCB - L&T DSINE', 'MCCB - Legrand DPX3', 'MCCB - Schneider NSX', 'MCCB - Schneider NSXm',
        'ACB - L&T CPOWER', 'ACB - Legrand DMX3', 'ACB - Schneider MasterPact',
        'VCB - IDMT relay'],
    'fuse.csv': [
        'gG fuse - L&T HF', 'gG fuse - L&T HN', 'gG fuse - Schneider NH', 'aM fuse - Schneider NH', 'MV fuse - ABB CEF'],
    'generator.csv': [
        'DG set 415V - Cummins', 'DG set 415V - Kirloskar', 'DG set 11kV - Cummins', 'Alternator 415V - Stamford'],
    'line.csv': [
        'LV cable - pandapower',
        'MV cable - IS 7098-2, in air', 'MV cable - IS 7098-2, in duct', 'MV cable - IS 7098-2, in ground',
        'MV cable - pandapower', 'HV cable - pandapower',
        'Overhead 0.4kV, 3 wire - pandapower', 'Overhead 0.4kV, 4 wire - pandapower',
        'Overhead 10 to 110kV - pandapower', 'Overhead 220 to 380kV - pandapower'],
    'line_busbar.csv': ['Al - Legrand MR', 'Al - Legrand SCP (PE1)', 'Cu - Legrand MR', 'Cu - Legrand SCP (PE1)'],
    'line_custom.csv': ['ACSR - IS 398-2'],
    'load_profiles.csv': ['NREL', 'NREL Stock (US)', 'ECSBC 2024', 'IIIT Delhi', 'Solar', 'Miscellaneous'],
    'motor.csv': ['IE1', 'IE2', 'IE3', 'IE4', 'IE4 - ABB M3BP'],
    'motor1ph.csv': ['CSIR - IS 996', 'CSCR - IS 996'],
    'transformer.csv': [
        *(is1180_category(hv, edition, level) for hv in IS1180_HV for edition, levels in IS1180_LEVELS.items()
          for level in range(1, levels.get(hv, 0) + 1)),
        'Distribution 10 to 20kV - pandapower',
        'Dry 11kV/433V - BSES', 'Dry 11kV/433V - MSEDCL', 'Dry 22kV/433V - MSEDCL', 'Dry LV/LV - Ortea, K-rated',
        'Power 33kV/11kV - WBSEDCL', 'Power 110 to 380kV - pandapower'],
    'transformer3w.csv': ['Power 110kV - pandapower'],
    'transformer_1ph.csv': ['Medical IT 230V/230V - Bender'],
}

PREFIX = {'': 1, 'k': 1e3, 'M': 1e6}
RATING = re.compile(r'(?:(\d+)x)?([\d.]+)(?:/[\d./]+)?(k|M)?(A|VAr|VA|W|sq\.mm)(?= |,|$)')


def rating(item_name):
    """Value of the rating at the start of an item name, in A, W, VA, VAr or
    sq.mm; ``None`` if the name does not start with one"""
    match = RATING.match(item_name)
    return match and int(match[1] or 1)*float(match[2])*PREFIX[match[3] or '']


def item_key(item_name):
    """Sort key: the rating, then the rest of the name with numbers by value"""
    value = rating(item_name)
    # Load profiles have no rating: they stand by building, space and load
    rest = item_name.partition(',')[2] if value else item_name.replace(' - ', '\0')
    parts = re.split(r'(\d+(?:\.\d+)?)', rest)
    return value or 0, [(1, float(p), '') if i % 2 else (2, 0, p.lower()) for i, p in enumerate(parts) if p]


def sort_rows(filename, rows):
    """Library rows by category and item. An unknown category is an error, so
    that a new one is given its place here"""
    order = {category: i for i, category in enumerate(CATEGORIES[filename])}
    return sorted(rows, key=lambda row: (order[row['item_category']], item_key(row['item_name'])))


def to_text(rows, columns=None):
    """CSV text of library rows"""
    out = io.StringIO()
    writer = csv.DictWriter(out, columns or list(rows[0]), delimiter=';', lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()
