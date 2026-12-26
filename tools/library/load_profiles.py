# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Build the rows of ``gelectrical/database/load_profiles.csv`` that come from
transcribed tables: ECSBC 2024, further US DOE building types, the US building
stock and the solar climate bands.

Usage::

    pixi run python tools/library/load_profiles.py [--check]

The other rows are kept as they are in the file. Every row gets its basis: what
the value 1.0 stands for. ``--check`` only compares.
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
STOCK = 'NREL Stock (US)'

# Basis (explained to the user in gelectrical/core/database.py) and its mark
# in the name. The name goes with the profile into a project, so a basis that
# needs care stays visible there
CONNECTED, DESIGN, RUNNING, PEAK, PANEL = ('Connected load', 'Design equipment load', 'Running hours', 'Peak demand',
                                           'Panel rating')
MARKS = {RUNNING: 'running hours', PEAK: 'of peak'}


def read_table(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as fileobj:
        return list(csv.DictReader([line for line in fileobj if not line.startswith('#')], delimiter=';'))


def make_row(name, category, values, source):
    """The title of a profile in the project is its library name"""
    return {'item_name': name, 'item_category': category, 'name': name, 'name1': 'Default',
            **{hour: values[hour] for hour in HOURS}, 'source': source}


def plain_name(name):
    """The name without the mark of its basis"""
    for mark in MARKS.values():
        name = name.removesuffix(' (%s)' % mark).replace(', %s)' % mark, ')')
    return name


def marked_name(name, mark):
    """'Light' -> 'Light (of peak)', 'Cooling (hot-dry)' -> 'Cooling (hot-dry, of peak)'"""
    return '%s, %s)' % (name[:-1], mark) if name.endswith(')') else '%s (%s)' % (name, mark)


def basis_of(category, name):
    if category in ('IIIT Delhi', STOCK):
        return PEAK
    if category == 'Solar':
        return PANEL
    # Schedules of the building codes and models
    if name.endswith((' - HVAC', ' - Ventilation', ' - Exhaust')):
        return RUNNING
    if name.endswith(' - Equipment') and category != 'Miscellaneous':
        return DESIGN
    return CONNECTED


def add_basis(row):
    name = plain_name(row['item_name'])
    basis = basis_of(row['item_category'], name)
    if basis in MARKS:
        name = marked_name(name, MARKS[basis])
    return {**row, 'item_name': name, 'name': name, 'basis': basis}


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


def stock_rows():
    states = {'FL': 'Florida', 'LA': 'Louisiana', 'AZ': 'Arizona', 'NV': 'Nevada'}
    releases = {'ComStock': 'ComStock 2025 release 3', 'ResStock': 'ResStock 2025 release 1'}
    rows = []
    for values in read_table('stock_profiles.csv'):
        source = 'NREL %s (CC BY 4.0), simulated US buildings, mean of %s, %s of 2018' % (
            releases[values['dataset']], ', '.join(states[state] for state in values['states'].split()),
            '26 weekdays with the most cooling' if ' - Cooling' in values['name'] else 'weekdays')
        rows.append(make_row(values['name'], STOCK, values, source))
    return rows


def solar_rows():
    return [make_row('Solar PV - %s - %s' % (values['group'], values['day']), 'Solar', values,
                     'NASA POWER data 2014 to 2023, mean of eight cities, PVWatts model (pvlib 0.16.2), solar time: '
                     'highest sun at 12:00')
            for values in read_table('solar_profiles.csv')]


def library_text(current):
    """The library with the built rows and the kept rows of ``current``"""
    reader = csv.DictReader(io.StringIO(current), delimiter=';')
    built = ecsbc_rows() + doe_rows() + stock_rows() + solar_rows()
    names = {(row['item_category'], row['item_name']) for row in built}
    kept = [row for row in reader if row['item_category'] not in (ECSBC, STOCK)
            and (row['item_category'], plain_name(row['item_name'])) not in names]
    rows = [add_basis(row) for row in kept + built]
    return to_text(sort_rows('load_profiles.csv', rows), ['item_name', 'item_category', 'name', 'name1', *HOURS, 'basis', 'source'])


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
