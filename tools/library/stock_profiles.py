# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Load profiles from the simulated US building stock (NREL ComStock and
ResStock, 2025 releases, weather of 2018), for ``stock_profiles.csv``.

Usage::

    pixi run python tools/library/stock_profiles.py FOLDER [--check]

The state files (about 700 MB) are downloaded to FOLDER once. ``--check``
compares with ``stock_profiles.csv`` in place of writing it.

Method: electricity of all buildings of a type in one state, mean of each
clock hour over the weekdays, divided by the highest hour. Cooling takes only
the tenth of the weekdays with the most cooling, because the mean of a year
hides the shape of a hot day. A row is the mean of its states, divided again
by the highest hour. 1.0 is therefore the peak demand of many buildings
together, not the connected load.
"""

import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stock_profiles.csv')
ROOT = ('https://oedi-data-lake.s3.amazonaws.com/nrel-pds-building-stock/'
        'end-use-load-profiles-for-us-building-stock/2025/%s/timeseries_aggregates/by_state/upgrade=0/state=%s/%s')
COMSTOCK, RESSTOCK = 'comstock_amy2018_release_3', 'resstock_amy2018_release_1'

# State: hours behind Eastern Standard Time, in which all files are written
STATES = {'FL': 0, 'LA': -1, 'AZ': -2, 'NV': -3}
HUMID, DRY, ALL = ('FL', 'LA'), ('AZ', 'NV'), ('FL', 'LA', 'AZ', 'NV')
SUMMER_TIME = ('2018-03-11 02:00', '2018-11-04 01:00')
HOT_DAYS = 26  # a tenth of the 261 weekdays

HOMES = ('single-family_detached', 'single-family_attached', 'mobile_home',
         'multi-family_with_2_-_4_units', 'multi-family_with_5plus_units')
OFFICE, RETAIL, GROCERY = ('mediumoffice',), ('retailstandalone',), ('grocery',)

# Name, data set, building types, end use, states
PROFILES = (
    ('Home - Building - Cooling (hot-dry)', RESSTOCK, HOMES, 'cooling', DRY),
    ('Home - Building - Cooling (hot-humid)', RESSTOCK, HOMES, 'cooling', HUMID),
    ('Home - Building - EV Charging', RESSTOCK, HOMES, 'ev_charging', ALL),
    ('Home - Building - Equipment', RESSTOCK, HOMES, 'plug_loads', ALL),
    ('Home - Building - Hot Water', RESSTOCK, HOMES, 'hot_water', ALL),
    ('Home - Building - Light', RESSTOCK, HOMES, 'lighting_interior', ALL),
    ('Home - Kitchen - Cooking', RESSTOCK, HOMES, 'range_oven', ALL),
    ('Office - Building - Cooling (hot-dry)', COMSTOCK, OFFICE, 'cooling', DRY),
    ('Office - Building - Cooling (hot-humid)', COMSTOCK, OFFICE, 'cooling', HUMID),
    ('Retail - Building - Cooling (hot-dry)', COMSTOCK, RETAIL, 'cooling', DRY),
    ('Retail - Building - Cooling (hot-humid)', COMSTOCK, RETAIL, 'cooling', HUMID),
    ('Supermarket - Building - Refrigeration', COMSTOCK, GROCERY, 'refrigeration', ALL),
)


def file_name(dataset, state, building):
    return '%s-%s-%s.csv' % ('up0' if dataset == COMSTOCK else 'up00', state.lower(), building)


def download(folder):
    os.makedirs(folder, exist_ok=True)
    names = sorted({(dataset, state, building) for _name, dataset, buildings, _use, states in PROFILES
                    for state in states for building in buildings})

    def fetch(item):
        dataset, state, building = item
        name = file_name(dataset, state, building)
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            urllib.request.urlretrieve(ROOT % (dataset, state, name), path + '.part')
            os.replace(path + '.part', path)  # a broken download is not taken for a file

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, names))


def end_use(folder, dataset, state, building, use):
    """Electricity of one end use (kWh in 15 minutes) by local clock time"""
    path = os.path.join(folder, file_name(dataset, state, building))
    # The two data sets write the unit in different ways
    column = next(name for name in pd.read_csv(path, nrows=0).columns
                  if name.startswith('out.electricity.%s.energy_consumption.' % use))
    data = pd.read_csv(path, usecols=['timestamp', column])
    # A time stamp is the end of its 15 minutes, in Eastern Standard Time
    time = pd.to_datetime(data['timestamp']) - pd.Timedelta(minutes=15) + pd.Timedelta(hours=STATES[state])
    # The simulated schedules follow summer time. Arizona has none; the home
    # model knows this, the commercial model does not
    if not (state == 'AZ' and dataset == RESSTOCK):
        summer = (time >= SUMMER_TIME[0]) & (time < SUMMER_TIME[1])
        time += pd.to_timedelta(summer.astype(int), unit='h')
    return data[column].groupby(pd.DatetimeIndex(time)).sum()


def state_shape(folder, dataset, state, buildings, use):
    # Step 1: all building types together, weekdays of 2018
    power = sum(end_use(folder, dataset, state, building, use) for building in buildings)
    power = power[(power.index.dayofweek < 5) & (power.index.year == 2018)]
    # Step 2: cooling on hot days only
    if use == 'cooling':
        hot = set(power.groupby(power.index.date).sum().nlargest(HOT_DAYS).index)
        power = power[[day in hot for day in power.index.date]]
    # Step 3: mean of each clock hour, by the highest hour
    hours = power.groupby(power.index.hour).mean()
    return hours/hours.max()


def table_text(folder):
    lines = ['# US building stock (NREL ComStock 2025 release 3, ResStock 2025 release 1), built by stock_profiles.py',
             ';'.join(['name', 'dataset', 'states', *(str(hour) for hour in range(24))])]
    for name, dataset, buildings, use, states in PROFILES:
        mean = sum(state_shape(folder, dataset, state, buildings, use) for state in states)
        values = ['%.2f' % value for value in mean/mean.max()]
        lines.append(';'.join([name, 'ComStock' if dataset == COMSTOCK else 'ResStock', ' '.join(states), *values]))
    return '\n'.join(lines) + '\n'


def main():
    arguments = [argument for argument in sys.argv[1:] if argument != '--check']
    if len(arguments) != 1:
        print(__doc__)
        return 2
    download(arguments[0])
    text = table_text(arguments[0])
    if '--check' in sys.argv[1:]:
        with open(TARGET, encoding='utf-8') as fileobj:
            same = fileobj.read() == text
        print('stock_profiles.csv %s the data' % ('matches' if same else 'differs from'))
        return 0 if same else 1
    with open(TARGET, 'w', encoding='utf-8', newline='') as fileobj:
        fileobj.write(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
