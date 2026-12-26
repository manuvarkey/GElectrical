# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the rows of ``gelectrical/database/load_profiles.csv`` that come from
transcribed tables: ECSBC 2024, further US DOE building types and the solar
climate bands.

Usage::

    pixi run python tools/library/load_profiles.py [--check]

The other rows are kept as they are in the file. ``--check`` only compares.
"""

import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from order import sort_rows, to_text  # noqa: E402

TARGET = os.path.join(HERE, '..', '..', 'gelectrical', 'database', 'load_profiles.csv')
HOURS = [str(hour) for hour in range(24)]
ECSBC = 'ECSBC 2024'


def read_table(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as fileobj:
        return list(csv.DictReader([line for line in fileobj if not line.startswith('#')], delimiter=';'))


def make_row(name, category, values, source):
    """The title of a profile in the project is its library name"""
    return {'item_name': name, 'item_category': category, 'name': name, 'name1': 'Default',
            **{hour: values[hour] for hour in HOURS}, 'source': source}


def ecsbc_rows():
    rows = []
    for values in read_table('ecsbc_2024.csv'):
        source = 'Energy Conservation and Sustainable Building Code 2024 (BEE), Table %s, weekday schedule' % values['table']
        if values['name'].endswith('HVAC'):
            source += ', fan on or off'
        if values['name'].startswith('Food Court') and values['name'].endswith('HVAC'):
            source += ' (printed under the heading Equipment Schedule)'
        rows.append(make_row(values['name'], ECSBC, values, source))
    return rows


def doe_rows():
    return [make_row(values['name'], 'NREL', values,
                     'US DOE building models (NREL), schedule "%s" in openstudio-standards 0.8.7, weekday' % values['schedule'])
            for values in read_table('doe_buildings.csv')]


def solar_rows():
    return [make_row('Solar PV - %s - %s' % (values['group'], values['day']), 'Solar', values,
                     'NASA POWER data 2014 to 2023, mean of eight cities, PVWatts model (pvlib 0.16.2), solar time: '
                     'highest sun at 12:00')
            for values in read_table('solar_profiles.csv')]


def library_text(current):
    """The library with the built rows and the kept rows of ``current``"""
    reader = csv.DictReader(io.StringIO(current), delimiter=';')
    built = ecsbc_rows() + doe_rows() + solar_rows()
    names = {(row['item_category'], row['item_name']) for row in built}
    kept = [row for row in reader if row['item_category'] != ECSBC and (row['item_category'], row['item_name']) not in names]
    return to_text(sort_rows('load_profiles.csv', kept + built), reader.fieldnames)


def main():
    with open(TARGET, encoding='utf-8') as fileobj:
        current = fileobj.read()
    text = library_text(current)
    if '--check' in sys.argv[1:]:
        print('load_profiles.csv %s the tables' % ('matches' if text == current else 'differs from'))
        return 0 if text == current else 1
    with open(TARGET, 'w', encoding='utf-8', newline='') as fileobj:
        fileobj.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
