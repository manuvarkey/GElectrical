# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Work out the solar profiles of ``solar_profiles.csv`` from NASA POWER data.

Needs network access and two packages that the project does not use, so run it
in an environment of its own::

    pip install pvlib==0.16.2 requests
    python tools/library/solar_profiles.py CACHE_FOLDER

``load_profiles.py`` copies the result into the library.

Model: fixed panels that face the equator, tilt equal to the latitude,
Hay-Davies sky, albedo 0.2, PVWatts with 14 % losses, 96 % inverter, -0.4 %/K,
open rack; no inverter clipping. 1.0 is the installed kWp.

*Average day* is the mean of all days, *Clear day* the mean of the 10 % of
days with the most energy, both averaged over the places. The climate bands
are given in solar time (the sun is highest at 12:00), because places with
different clocks are averaged. India, in Indian standard time, is worked out
as a check only: the India rows of the library were made with the same model
and differ by 0.01 at most.
"""

import concurrent.futures
import csv
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, 'solar_profiles.csv')
YEARS = (2014, 2023)
PARAMETERS = 'ALLSKY_SFC_SW_DWN,ALLSKY_SFC_SW_DNI,ALLSKY_SFC_SW_DIFF,T2M,WS10M'

# Places (latitude, longitude). Bands by latitude: tropical up to 23.5 deg,
# subtropical up to 35 deg, temperate up to 55 deg
PLACES = {
    'India': {'Delhi': (28.6, 77.2), 'Jaipur': (26.9, 75.8), 'Ahmedabad': (23.0, 72.6), 'Mumbai': (19.1, 72.9),
              'Hyderabad': (17.4, 78.5), 'Bengaluru': (13.0, 77.6), 'Chennai': (13.1, 80.3), 'Kolkata': (22.6, 88.4)},
    'Tropical': {'Mumbai': (19.1, 72.9), 'Chennai': (13.1, 80.3), 'Bangkok': (13.8, 100.5), 'Singapore': (1.35, 103.8),
                 'Nairobi': (-1.3, 36.8), 'Lagos': (6.5, 3.4), 'Fortaleza': (-3.7, -38.5), 'Mexico City': (19.4, -99.1)},
    'Subtropical': {'Delhi': (28.6, 77.2), 'Riyadh': (24.7, 46.7), 'Cairo': (30.0, 31.2), 'Shanghai': (31.2, 121.5),
                    'Houston': (29.8, -95.4), 'Brisbane': (-27.5, 153.0), 'Johannesburg': (-26.2, 28.0),
                    'Buenos Aires': (-34.6, -58.4)},
    'Temperate': {'Madrid': (40.4, -3.7), 'Rome': (41.9, 12.5), 'Paris': (48.9, 2.4), 'Berlin': (52.5, 13.4),
                  'London': (51.5, -0.1), 'New York': (40.7, -74.0), 'Tokyo': (35.7, 139.7), 'Melbourne': (-37.8, 145.0)},
}
CLOCK = {'India': 5.5}  # hours ahead of UTC; other groups use solar time


def fetch(folder, lat, lon):
    """Hourly NASA POWER data in UTC, kept in ``folder``. The service gives
    only a few years in one reply"""
    import requests
    path = os.path.join(folder, '%g_%g.json' % (lat, lon))
    if not os.path.exists(path):
        merged = {}
        for year in range(YEARS[0], YEARS[1] + 1, 2):
            for attempt in range(5):
                reply = requests.get('https://power.larc.nasa.gov/api/temporal/hourly/point', timeout=120, params={
                    'parameters': PARAMETERS, 'community': 'RE', 'latitude': lat, 'longitude': lon, 'format': 'JSON',
                    'start': '%d0101' % year, 'end': '%d1231' % (year + 1), 'time-standard': 'UTC'})
                if reply.status_code < 429:
                    break
                time.sleep(5*(attempt + 1))
            reply.raise_for_status()
            for code, values in reply.json()['properties']['parameter'].items():
                merged.setdefault(code, {}).update(values)
        with open(path, 'w', encoding='utf-8') as fileobj:
            json.dump(merged, fileobj)
    with open(path, encoding='utf-8') as fileobj:
        return json.load(fileobj)


def output(data, lat, lon):
    """AC output per kWp for each hour (UTC)"""
    import numpy as np
    import pandas as pd
    import pvlib
    frame = pd.DataFrame(data).replace(-999, np.nan)
    frame.index = pd.to_datetime(frame.index, format='%Y%m%d%H', utc=True)
    frame = frame.interpolate(limit=3).fillna(0)
    # The values are means of the hour, so the sun is taken at its middle
    middle = frame.index + pd.Timedelta(minutes=30)
    sun = pvlib.solarposition.get_solarposition(middle, lat, lon)
    sun.index = frame.index
    tilt, azimuth = abs(lat), 180 if lat >= 0 else 0
    plane = pvlib.irradiance.get_total_irradiance(
        tilt, azimuth, sun['apparent_zenith'], sun['azimuth'], dni=frame['ALLSKY_SFC_SW_DNI'], ghi=frame['ALLSKY_SFC_SW_DWN'],
        dhi=frame['ALLSKY_SFC_SW_DIFF'], dni_extra=pvlib.irradiance.get_extra_radiation(frame.index), albedo=0.2,
        model='haydavies')['poa_global'].fillna(0).clip(lower=0)
    model = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS['sapm']['open_rack_glass_glass']
    # The model takes the wind at 10 m
    cell = pvlib.temperature.sapm_cell(plane, frame['T2M'], frame['WS10M'], **model)
    dc = pvlib.pvsystem.pvwatts_dc(plane, cell, 1, -0.004)*(1 - 0.14)
    return (dc*0.96).clip(lower=0)


def local_days(series, shift):
    """Array (days, 24) with the hours moved by ``shift`` hours"""
    import numpy as np
    values = series.to_numpy()
    whole = int(np.floor(shift))
    part = shift - whole
    moved = (1 - part)*np.roll(values, whole) + part*np.roll(values, whole + 1)
    return moved[:len(moved)//24*24].reshape(-1, 24)


def profiles(folder):
    import numpy as np
    names = {place for group in PLACES.values() for place in group.values()}
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        data = dict(zip(names, pool.map(lambda place: fetch(folder, *place), names)))
    rows = []
    for group, places in PLACES.items():
        average, clear = [], []
        for name, place in places.items():
            days = local_days(output(data[place], *place), CLOCK.get(group, place[1]/15))
            energy = days.sum(axis=1)
            average.append(days.mean(axis=0))
            clear.append(days[energy >= np.quantile(energy, 0.9)].mean(axis=0))
            print('%-12s %-13s %5.0f kWh/kWp a year, peak hour %.2f' % (group, name, energy.mean()*365, average[-1].max()))
        for day, values in (('Average Day', average), ('Clear Day', clear)):
            rows.append([group, day] + ['%.2f' % value for value in np.mean(values, axis=0)])
            print(' '.join(rows[-1]))
    return rows


def main():
    folder = sys.argv[1]
    os.makedirs(folder, exist_ok=True)
    rows = profiles(folder)
    with open(TARGET, 'w', encoding='utf-8', newline='') as fileobj:
        writer = csv.writer(fileobj, delimiter=';', lineterminator='\n')
        writer.writerow(['group', 'day', *range(24)])
        writer.writerows(row for row in rows if row[0] != 'India')
    return 0


if __name__ == '__main__':
    sys.exit(main())
