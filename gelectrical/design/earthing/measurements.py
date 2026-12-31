#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Soil measurements with four pins (Wenner) of an earthing layout: the two soil layers found from them, how far the
readings are from the curve of this soil, and the messages for the user (ADR 0103).

The fit is that of the ``earthing`` library. The window, the report and MCP all take it from :func:`evaluate`."""

import functools
import math

import earthing as library
import numpy as np

from ...core.fields import get_field_dict
from . import geometry
from .layout import (LayoutError, MAX_READINGS, MEASUREMENT_FIELDS, READING_RESISTANCE, RESISTANCE, RESISTIVITY,
                     SOIL_TWO_LAYERS, SPACING, USE, both_values, fields_of, plain)

MIN_SPACINGS = 3        # different ones, as the soil has three unknown values
PIN_SHARE = 0.1         # deepest pins, as a share of the spacing (IEEE 80 takes them as short up to here)
# Layers closer than this are called almost equal. The resistance of any earth is between those in uniform soil of
# either layer, so it differs from that in uniform soil by less than this too.
EQUAL_RATIO = 1.1
# The library looks for soils in this range only: see Soil.from_measurements
MAX_RATIO = 100.0
CURVE_POINTS = 60

FIT_NOTE = ('The soil is the one whose curve is closest to the readings that are used: the sum of the squared relative '
            'differences is the smallest. A reading of 20 Ω·m therefore counts as much as one of 2000 Ω·m.')
JUDGE_NOTE = ('Different soils can fit the same readings almost equally well, mainly if the curve still rises or falls at the '
              'largest spacing. Switch readings off to see how much the result depends on them.')


@functools.lru_cache(maxsize=16)
def _fit(spacings, resistivities):
    """The two layers that fit the readings, with four digits as they are shown and used. The search takes about 0.5 s, so
    the last results are kept."""
    soil = library.Soil.from_measurements(spacings, resistivities)
    return library.Soil(*(float('%.4g' % value) for value in (soil.rho, soil.rho_lower, soil.layer_depth)))


def _used(layout):
    """``(spacings, resistivities)`` of the readings that are switched on"""
    readings = [item for item in layout['measurements']['readings'] if item['use']]
    return (tuple(item['spacing'] for item in readings),
            tuple(both_values(item)['resistivity'] for item in readings))


def _soil(layout):
    """The soil found, or None with too few different spacings"""
    spacings, resistivities = _used(layout)
    return _fit(spacings, resistivities) if len(set(spacings)) >= MIN_SPACINGS else None


def found_soil(layout):
    """The soil found; raises LayoutError with too few different spacings"""
    soil = _soil(layout)
    if soil is None:
        raise LayoutError('Use readings of at least %d different spacings' % MIN_SPACINGS, 'readings')
    return soil


def evaluate(layout):
    """Everything that follows from the readings:

    * ``readings``: ``{use, spacing, resistance, resistivity, difference}``. ``difference`` (%): how far the reading
      is above (+) or below (-) the curve, as a share of the reading; None without a result
    * ``soil``: ``{rho_upper, rho_lower, layer_depth}``, or None with too few different spacings
    * ``largest``: largest difference (%) of the readings that are used, without its sign
    * ``curve``: ``[[spacing, resistivity]]`` of the soil found
    * ``ranges``: ``{spacing, resistivity}``, each ``[from, to]`` for a chart, None without readings
    * ``messages``: ``[{status, text}]``"""
    readings = [dict(use=item['use'], spacing=item['spacing'], **both_values(item))
                for item in layout['measurements']['readings']]
    soil = _soil(layout)
    curve, differences = [], [None]*len(readings)
    if soil is not None:
        spacings = [item['spacing'] for item in readings]
        x = np.geomspace(min(spacings)/1.5, max(spacings)*1.5, CURVE_POINTS)
        curve = np.column_stack([x, soil.predict_measurements(x)]).tolist()
        measured = np.array([item['resistivity'] for item in readings])
        differences = (100*(1 - soil.predict_measurements(spacings)/measured)).tolist()
    for item, difference in zip(readings, differences):
        item['difference'] = difference
    return {'readings': readings, 'curve': curve, 'ranges': _ranges(readings, curve),
            'soil': None if soil is None else
            {'rho_upper': soil.rho, 'rho_lower': soil.rho_lower, 'layer_depth': soil.layer_depth},
            'largest': None if soil is None else max(abs(item['difference']) for item in readings if item['use']),
            'messages': _messages(layout, soil), 'notes': [FIT_NOTE, JUDGE_NOTE]}


def _ranges(readings, curve):
    """Ranges of the axes, with some room around the readings and the curve"""
    if not readings:
        return None
    spacings = [item['spacing'] for item in readings]
    values = [item['resistivity'] for item in readings] + [value for _spacing, value in curve]
    return {'spacing': [min(spacings)/1.5, max(spacings)*1.5], 'resistivity': [min(values)/1.3, max(values)*1.3]}


def _messages(layout, soil):
    """What the user should know about the readings and the result. The program does not call a fit good or bad."""
    readings = layout['measurements']['readings']
    if not readings:
        return []
    texts = []

    # Step 1: the pins
    pin_depth = layout['measurements']['values']['pin_depth']
    deep = sorted({item['spacing'] for item in readings if item['use'] and pin_depth > PIN_SHARE*item['spacing']*(1 + 1e-9)})
    if deep:
        texts.append('The pins are deeper than a tenth of the spacing at %s m. The resistivity of these readings is less '
                     'accurate.' % ', '.join(map(plain, deep)))
    if soil is None:
        texts.append('Use readings of at least %d different spacings. With fewer, two layers cannot be found.' % MIN_SPACINGS)
    # Step 2: equal layers. Where one layer ends has no meaning then, so nothing more is said
    elif max(soil.rho_lower/soil.rho, soil.rho/soil.rho_lower) < EQUAL_RATIO:
        texts.append('Both layers have almost the same resistivity (less than 10 % apart). Use one value for uniform soil '
                     'instead.')
    # Step 3: a result at the end of the range of the search is not found, it is only the last value that was tried
    else:
        texts += _at_the_end(soil, _used(layout)[0])
    messages = [{'status': 'warning', 'text': text} for text in texts]
    # Step 4: the size of the layout. IEEE 80 and IEEE 81 give no limit that could be confirmed, so both lengths are
    # stated and nothing is judged (ADR 0103)
    widest = max((item['spacing'] for item in readings if item['use']), default=None)
    size = geometry.electrode_size(layout)
    if soil is not None and widest < size:
        messages.append({'status': 'info', 'text': 'The largest spacing used is %s m, and the electrodes of the layout extend '
                         'over %s m. The readings say less about the soil deeper than the spacing, which also decides the '
                         'resistance of a large earth.' % (plain(widest), plain(size))})
    return messages


def _at_the_end(soil, spacings):
    def same(value, end):
        return math.isclose(value, end, rel_tol=1e-3)   # the soil has four digits

    if same(soil.layer_depth, min(spacings)/2):
        yield ('The depth found is half of the smallest spacing, the smallest one that is tried. The upper layer can be '
               'thinner. Measure with smaller spacings.')
    if same(soil.layer_depth, max(spacings)):
        yield ('The depth found is the largest spacing, the largest one that is tried. The lower layer can start deeper. '
               'Measure with larger spacings.')
    ratio = soil.rho_lower/soil.rho
    if same(ratio, MAX_RATIO) or same(ratio, 1/MAX_RATIO):
        yield ('One layer has 100 times the resistivity of the other one, the largest difference that is tried. The real '
               'difference can be larger. Measure with more spacings.')


def origin(layout):
    """Message of the design data: whether the soil of the layout is that of the measurements. None without any"""
    measurements, values = layout['measurements'], layout['values']
    used, count = measurements['used'], len(measurements['readings'])
    if used is None or values['soil'] != SOIL_TWO_LAYERS:
        if not count:
            return None
        text = '%s. The soil above is not taken from %s.' % (
            ('1 reading', 'it') if count == 1 else ('%d readings' % count, 'them'))
        return {'status': 'info', 'text': text}
    if any(values[code] != value for code, value in used.items()):
        return {'status': 'warning', 'text': 'The soil values were changed by hand after they were taken from the soil '
                'measurements (%s and %s Ω·m, %s m).' % tuple(map(plain, used.values()))}
    soil = _soil(layout)
    if soil is None or (soil.rho, soil.rho_lower, soil.layer_depth) != tuple(used.values()):
        return {'status': 'warning', 'text': 'The soil measurements have changed since the soil values were taken from them.'}
    return {'status': 'info', 'text': 'The soil values are from the soil measurements.'}


def fields(layout, found):
    """Fields of the window; ``found`` is the result of :func:`evaluate`. What is not entered in the table of the readings
    is calculated and read-only."""
    values = layout['measurements']['values']
    resistance = values['reading'] == READING_RESISTANCE
    difference = {'code': 'difference', 'type': 'float', 'caption': 'Difference from curve', 'unit': '%', 'decimal': 1,
                  'editable': False, 'tooltip': '+: the reading is above the curve of the soil found. -: it is below.'}
    rows = []
    for item in found['readings']:
        calculated = 'resistivity' if resistance else 'resistance'
        rows.append(dict(item, **{calculated: float(plain(item[calculated]))}))
    table = {'columns': [dict(USE.column(), dims=True), SPACING.column(), RESISTANCE.column(resistance),
                         RESISTIVITY.column(not resistance), difference],
             'rows': rows, 'max_rows': MAX_READINGS}
    return dict(fields_of(MEASUREMENT_FIELDS, values),
                readings=dict(get_field_dict('table', 'Readings', '', None, status_inactivate=False), table=table))
