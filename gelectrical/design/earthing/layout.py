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

"""Layouts of the earthing design (ADR 0080): stored data and its checks.

A *layout* is one site plan. It is solved as one problem: all electrodes in
it affect each other through the soil. A layout holds:

* ``values``: name, soil and design data (:data:`LAYOUT_FIELDS`)
* ``networks``: uids of earth networks of the project (ADR 0047). An earth
  network is in at most one layout, so it has one calculated resistance.
* ``electrodes``: ``{uid, type, network, values}`` (:data:`ELECTRODE_TYPES`)
* ``outlines``: ``{uid, kind, points, name, network, isolated}``: buildings,
  equipment, fences, and areas to check. ``network`` is the earth network the
  metal is connected to. Without one (None), ``isolated`` tells whether it is
  metal without a connection to earth, which is checked too, or no metal.
* ``lines``: ``{uid, name, points}``: lines of the voltages along them, from
  the first point A to the second B (ADR 0089 D13), shown in the report too
* ``currents``: ``{network uid: A}`` for touch and step: numbers typed by the
  user, or phasors ``[real, imaginary]`` taken from a fault of the analysis
* ``fault``: the fault the currents are from (:func:`check_fault`), or None
* ``measurements``: readings of the soil with four pins (:func:`check_measurements`, ADR 0103)
* ``solution``: result of the last solve, None before the first

Lengths are in metres. x is to the right and y upwards on the plan; depths
are positive downwards from the ground surface. Coordinates are rounded to
1 mm.
"""

import copy
import hashlib
import json
import logging
import math
import numbers
from dataclasses import dataclass

import earthing as library
import numpy as np

from ...core import constants
from ...core.fields import get_field_dict
from ...core.ids import is_uid, new_uid

log = logging.getLogger(__name__)

MODULE = 'earthing'
TITLE = 'Earthing Design'
SCHEMA = 2      # 2: backfill (ADR 0104). A program that knows only 1 would leave out all electrodes, as it refuses inputs it does not know

MAX_LAYOUTS = 100
MAX_ITEMS = 5000        # electrodes and outlines of a layout
MAX_LINES = 50          # lines of the voltages along them
MAX_POINTS = 500        # of a strip or an outline
MAX_READINGS = 100      # of the soil measurements
MAX_COORDINATE = 1e5    # m
MAX_NAME = 100

BASIS_DESIGN = 'Earthing design'   # basis of a calculated earth resistance

SOIL_PROJECT = 'Project value'
SOIL_OWN = 'Own value'
SOIL_TWO_LAYERS = 'Two layers'
LAYERS = ('upper', 'lower')
READING_RESISTANCE = 'Resistance'
READING_RESISTIVITY = 'Resistivity'
TIME_FAULT = 'Fault of the analysis'
TIME_OWN = 'Value entered here'
CONDUCTOR_STRIP = 'Strip'
CONDUCTOR_ROUND = 'Round'
PLATE_VERTICAL = 'Vertical'
PLATE_HORIZONTAL = 'Horizontal'
BACKFILL_NONE = 'None'
BACKFILL_BENTONITE = 'Bentonite'
BACKFILL_CONCRETE = 'Concrete'
BACKFILL_OWN = 'Own value'

LIMIT_IS3043 = 'IS 3043 / IEC 61936-1'
LIMIT_IEEE80_50 = 'IEEE 80, 50 kg'
LIMIT_IEEE80_70 = 'IEEE 80, 70 kg'
LIMIT_TS4124 = 'ENA TS 41-24, shoes on soil'
LIMITS = (LIMIT_IS3043, LIMIT_IEEE80_50, LIMIT_IEEE80_70, LIMIT_TS4124)
DENSITY_IS3043 = 'IS 3043'
DENSITY_S34 = 'ENA EREC S34'
DENSITY_IEEE142 = 'IEEE 142'

OUTLINE_KINDS = {'building': 'Building', 'equipment': 'Equipment', 'fence': 'Fence', 'area': 'Area to check'}
# Kinds that are taken as metal unless the user says otherwise, so that a
# missing connection to earth does not leave them out of the check
METAL_KINDS = ('equipment', 'fence')


class LayoutError(ValueError):
    """The data of a layout is not valid. ``field``: path of the value. ``errors``: ``{path: message}`` where several
    values are wrong, as in a table"""

    def __init__(self, message, field=None, errors=None):
        ValueError.__init__(self, message)
        self.field = field
        self.errors = errors


@dataclass(frozen=True)
class Value:
    """One input: its field in the inspector and the values it accepts"""
    code: str
    kind: str                # 'float', 'int', 'str', 'bool'
    caption: str
    unit: str
    default: object
    tooltip: str = ''
    minimum: float = None
    maximum: float = None
    choices: tuple = None
    # Function of the other values: is the input used?
    used: object = None

    def check(self, value, path):
        """``value`` in its stored form; raises :class:`LayoutError`"""
        path = '%s.%s' % (path, self.code)
        if self.kind == 'bool':
            if not isinstance(value, bool):
                raise LayoutError('%s: expected yes or no' % self.caption, path)
            return value
        if self.kind == 'str':
            if not isinstance(value, str) or len(value) > MAX_NAME:
                raise LayoutError('%s: expected text of at most %d characters' % (self.caption, MAX_NAME), path)
            if self.choices is not None and value not in self.choices:
                raise LayoutError('%s: expected one of %s' % (self.caption, ', '.join(self.choices)), path)
            return value.strip() if self.choices is None else value
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
            raise LayoutError('%s: expected a number' % self.caption, path)
        if self.kind == 'int':
            if value != int(value):
                raise LayoutError('%s: expected a whole number' % self.caption, path)
            value = int(value)
        else:
            value = round(float(value), 6)
        if self.minimum is not None and value < self.minimum:
            raise LayoutError('%s: must be at least %g %s' % (self.caption, self.minimum, self.unit), path)
        if self.maximum is not None and value > self.maximum:
            raise LayoutError('%s: must be at most %g %s' % (self.caption, self.maximum, self.unit), path)
        return value

    def field(self, value, values):
        """Field dictionary of the inspector"""
        return get_field_dict(self.kind, self.caption, self.unit, value, tooltip=self.tooltip,
                              selection_list=list(self.choices) if self.choices is not None else None,
                              max_chars=MAX_NAME if self.kind == 'str' and self.choices is None else None,
                              status_enable=self.used is None or bool(self.used(values)),
                              status_inactivate=False)

    def column(self, editable=True):
        """Description of the input as a column of a table field"""
        return {'code': self.code, 'type': self.kind, 'caption': self.caption, 'unit': self.unit,
                'minimum': self.minimum, 'maximum': self.maximum,
                'selection_list': list(self.choices) if self.choices is not None else None,
                'default': self.default, 'editable': editable, 'tooltip': self.tooltip}


def _length(code, caption, default, tooltip='', minimum=0.001, maximum=1000.0, unit='m'):
    return Value(code, 'float', caption, unit, default, tooltip, minimum, maximum)


def _own_time(values):
    # The service adds this: only it knows whether a fault is chosen
    return values.get('own_time', True)


def _own_soil(values):
    return values['soil'] == SOIL_OWN


def _two_layers(values):
    return values['soil'] == SOIL_TWO_LAYERS


def _ieee80(values):
    return values['limit'] in (LIMIT_IEEE80_50, LIMIT_IEEE80_70)


LAYOUT_FIELDS = (
    Value('name', 'str', 'Name', '', 'Layout'),
    Value('soil', 'str', 'Soil resistivity from', '', SOIL_PROJECT, 'The project value is on the Earthing page of the '
          'project settings.\nTwo layers: the resistivity changes at a depth, as soil measurements often show.',
          choices=(SOIL_PROJECT, SOIL_OWN, SOIL_TWO_LAYERS)),
    Value('rho', 'float', 'Soil resistivity', 'Ω·m', 100.0, 'Resistivity of the soil at the depth of the electrodes. '
          'The soil is taken as uniform.', 0.1, 1e5, used=_own_soil),
    # Both layers start with the same value, so that no difference is assumed that nobody has measured
    Value('rho_upper', 'float', 'Upper layer', 'Ω·m', 100.0, 'Resistivity of the soil from the '
          'ground surface down to the depth below. The limits of IEEE 80 use it, because people stand on this layer.',
          0.1, 1e5, used=_two_layers),
    Value('rho_lower', 'float', 'Lower layer', 'Ω·m', 100.0, 'Resistivity of all the soil below the '
          'upper layer.', 0.1, 1e5, used=_two_layers),
    Value('layer_depth', 'float', 'Upper layer depth', 'm', 3.0, 'Depth below the ground surface at which the '
          'lower layer starts.', 0.1, 1000.0, used=_two_layers),
    Value('element_size', 'float', 'Element size', 'm', 0.5, 'Length of the pieces the electrodes are divided into for '
          'the calculation. A short electrode gets smaller ones, about 10 along it.', 0.05, 10.0),
    Value('limit', 'str', 'Limits', '', LIMIT_IS3043, 'Standard of the permissible touch and step voltage.',
          choices=LIMITS),
    Value('density_limit', 'str', 'Current density limit', '', DENSITY_IS3043, 'Standard of the permissible current density at the '
          'electrodes.\nIS 3043, ENA EREC S34: the soil does not dry out during the fault.\nIEEE 142: allows about five times as '
          'much in soil and only prevents steam at the rods. The soil can still dry out, and the resistance can rise.',
          choices=(DENSITY_IS3043, DENSITY_S34, DENSITY_IEEE142)),
    Value('fault_time_from', 'str', 'Fault duration from', '', TIME_FAULT, 'Fault of the analysis: the time in which the '
          'protection clears the chosen fault. If no fault is chosen, the value entered here is used.',
          choices=(TIME_FAULT, TIME_OWN)),
    Value('fault_time', 'float', 'Fault duration', 's', 0.5, 'Time until the earth fault is cleared.', 0.02, 100.0,
          used=_own_time),
    Value('surface_layer', 'bool', 'Surface layer', '', False, 'Layer of crushed rock or similar on the ground.',
          used=_ieee80),
    Value('surface_rho', 'float', 'Surface layer resistivity', 'Ω·m', 2500.0, 'Resistivity of the wet surface layer.',
          1.0, 1e6, used=lambda v: _ieee80(v) and v['surface_layer']),
    Value('surface_thickness', 'float', 'Surface layer thickness', 'm', 0.1, '', 0.01, 1.0,
          used=lambda v: _ieee80(v) and v['surface_layer']),
    Value('map_margin', 'float', 'Area around the layout', 'm', 5.0, 'The voltages are calculated up to this distance '
          'around the electrodes and outlines.', 1.0, 200.0),
    Value('map_steps', 'int', 'Voltage steps', '', 8, 'Largest number of colours and contour lines of the voltages on '
          'the plan, in the 3D view and in the report. The limit is always one of the steps.', 2, 30),
    Value('density_steps', 'int', 'Current density steps', '', 8, 'Largest number of colours of the current density of '
          'the electrodes in the 3D view. The limit is always one of the steps.', 2, 30),
)

# Soil measurements with four pins (ADR 0103)
MEASUREMENT_FIELDS = (
    Value('reading', 'str', 'Readings are', '', READING_RESISTANCE, 'What the instrument shows. The other value is '
          'calculated.', choices=(READING_RESISTANCE, READING_RESISTIVITY)),
    Value('pin_depth', 'float', 'Depth of the pins', 'm', 0.0, 'How deep the pins are in the ground. It is only used to check '
          'that it is at most a tenth of each spacing.\n0: not given', 0.0, 10.0),
    Value('conditions', 'str', 'Date and condition of the soil', '', '', 'For example "March, dry". Wet soil conducts better, '
          'so readings taken in it can make the earth look better than it is in the dry season.'),
)
USE = Value('use', 'bool', 'Use', '', True, 'Readings that are off are kept, but do not count for the result.')
SPACING = Value('spacing', 'float', 'Spacing', 'm', None, 'Distance between two neighbouring pins. The same spacing can be '
                'entered more than once, for example for two directions.', 0.2, 1000.0)
RESISTANCE = Value('resistance', 'float', 'Resistance', 'Ω', None, 'Voltage between the inner pins divided by the current '
                   'through the outer pins.', 0.0001, 1e6)
RESISTIVITY = Value('resistivity', 'float', 'Resistivity', 'Ω·m', None, 'Resistivity that uniform soil with this reading '
                    'would have (apparent resistivity).', 0.01, 1e6)
_SOIL_LAYERS = tuple(item for item in LAYOUT_FIELDS if item.code in ('rho_upper', 'rho_lower', 'layer_depth'))

_NAME = Value('name', 'str', 'Name', '', '')
_X = Value('x', 'float', 'X', 'm', 0.0, '', -MAX_COORDINATE, MAX_COORDINATE)
_Y = Value('y', 'float', 'Y', 'm', 0.0, '', -MAX_COORDINATE, MAX_COORDINATE)
_ANGLE = Value('angle', 'float', 'Angle', '°', 0.0, 'Rotation on the plan, anticlockwise.', -360.0, 360.0)
_SIZE = Value('element_size', 'float', 'Element size', 'm', 0.0, 'Element size of this electrode. 0: as set for the '
              'layout, or smaller for a short electrode.', 0.0, 10.0)
_DEPTH = _length('depth', 'Depth', 0.5, 'Depth of the conductor below the ground surface.', 0.05, 100.0)
_CONDUCTOR = (
    Value('conductor', 'str', 'Conductor', '', CONDUCTOR_STRIP, choices=(CONDUCTOR_STRIP, CONDUCTOR_ROUND)),
    Value('width', 'float', 'Width', 'mm', 50.0, 'Width of the strip.', 1.0, 1000.0,
          used=lambda v: v['conductor'] == CONDUCTOR_STRIP),
    Value('diameter', 'float', 'Diameter', 'mm', 10.0, 'Diameter of the round conductor.', 1.0, 1000.0,
          used=lambda v: v['conductor'] == CONDUCTOR_ROUND),
)


# Backfill: the material around an electrode in place of the soil (ADR 0104). The choice and the resistivities are the
# same for all electrodes; only the size depends on what is dug: a hole, a trench or a pit. Each material keeps its own
# resistivity, so that choosing another one never takes over a number that belongs to the last one
_BACKFILL_RHO = {BACKFILL_BENTONITE: 'bentonite_rho', BACKFILL_CONCRETE: 'concrete_rho', BACKFILL_OWN: 'backfill_rho'}


def _backfilled(values):
    return values['backfill'] != BACKFILL_NONE


def _backfill_rho(material, default, tooltip):
    return Value(_BACKFILL_RHO[material], 'float', 'Backfill resistivity', 'Ω·m', default, tooltip, 0.0, 1e5,
                 used=lambda values: values['backfill'] == material)


_BACKFILL = (
    Value('backfill', 'str', 'Backfill', '', BACKFILL_NONE, 'Material around the electrode in place of the soil.',
          choices=(BACKFILL_NONE, *_BACKFILL_RHO)),
    _backfill_rho(BACKFILL_BENTONITE, 2.5, 'IEEE 80 gives 2.5 Ω·m for wet bentonite. It is higher when the bentonite dries out.'),
    _backfill_rho(BACKFILL_CONCRETE, 90.0, 'IEEE 80 gives 30 to 90 Ω·m for concrete in the ground. The upper end is on the '
                  'safe side.'),
    _backfill_rho(BACKFILL_OWN, 0.0, 'From the data sheet of the material.\n0: not given'),
)


def _backfill_size(code, caption, default, tooltip, unit='m', maximum=100.0):
    return Value(code, 'float', caption, unit, default, tooltip, 0.001, maximum, used=_backfilled)


_HOLE = (*_BACKFILL, _backfill_size('hole_diameter', 'Hole diameter', 150.0, 'Diameter of the filled hole around the rod.',
                                    'mm', 10000.0))
_TRENCH = (*_BACKFILL,
           _backfill_size('trench_width', 'Trench width', 300.0, 'Width of the filled part of the trench.', 'mm', 10000.0),
           _backfill_size('trench_height', 'Trench height', 200.0, 'Height of the filled part of the trench, with the '
                          'conductor in the middle.', 'mm', 10000.0))
_PIT = (*_BACKFILL,
        _backfill_size('pit_width', 'Pit width', 0.9, 'Size of the filled pit along the width of the plate, with the plate in '
                       'the middle.'),
        _backfill_size('pit_height', 'Pit height', 0.9, 'Size of the filled pit along the height of the plate.'),
        _backfill_size('pit_thickness', 'Pit thickness', 0.3, 'Size of the filled pit at right angles to the plate.'))
_BACKFILL_CODES = {item.code for item in (*_HOLE, *_TRENCH, *_PIT)}


@dataclass(frozen=True)
class Backfill:
    """The backfill of an electrode. ``rho`` (Ω·m) is 0 if it has not been entered. ``size`` (m): diameter of a hole, width
    and height of a trench, or width, height and thickness of a pit"""
    material: str
    rho: float
    size: tuple

    @property
    def radius(self):
        """Radius of the backfill of a rod or conductor (m). A trench counts as a round one with the same cross-section.
        None for a pit, which is calculated with its own shape."""
        if len(self.size) == 3:
            return None
        return self.size[0]/2 if len(self.size) == 1 else float(library.trench_radius(*self.size))


def backfill_of(electrode):
    """The :class:`Backfill` of an electrode, or None"""
    values = electrode['values']
    if not _backfilled(values):
        return None
    if electrode['type'] == 'rod':
        size = (values['hole_diameter']/1000,)
    elif electrode['type'] == 'plate':
        size = (values['pit_width'], values['pit_height'], values['pit_thickness'])
    else:
        size = (values['trench_width']/1000, values['trench_height']/1000)
    return Backfill(values['backfill'], values[_BACKFILL_RHO[values['backfill']]], size)


@dataclass(frozen=True)
class ElectrodeType:
    name: str
    icon: str                # icon name of the interface
    tooltip: str
    values: tuple
    drawn: bool = False      # drawn point by point (``points``)


ELECTRODE_TYPES = {
    'rod': ElectrodeType('Rod or pipe', 'earth-rod', 'Vertical rod or pipe', (
        _NAME, _X, _Y, Value('depth', 'float', 'Depth of top', 'm', 0.5, 'Depth of the top end below the ground '
                             'surface.', 0.0, 100.0),
        _length('length', 'Length', 3.0, minimum=0.1, maximum=200.0),
        Value('diameter', 'float', 'Diameter', 'mm', 20.0, 'Outer diameter.', 1.0, 2000.0), *_HOLE, _SIZE)),
    'plate': ElectrodeType('Plate', 'earth-plate', 'Buried plate', (
        _NAME, _X, _Y, _length('depth', 'Depth of centre', 1.5, 'Depth of the centre of the plate below the ground '
                               'surface.', 0.05, 100.0),
        Value('position', 'str', 'Position', '', PLATE_VERTICAL, choices=(PLATE_VERTICAL, PLATE_HORIZONTAL)),
        _length('width', 'Width', 0.6, minimum=0.05, maximum=50.0),
        _length('height', 'Height', 0.6, 'Height of a vertical plate, length of a horizontal one.', 0.05, 50.0),
        _ANGLE, *_PIT, _SIZE)),
    'strip': ElectrodeType('Strip', 'earth-strip', 'Buried strip or round conductor, drawn point by point', (
        _NAME, _DEPTH, *_CONDUCTOR, *_TRENCH, _SIZE), drawn=True),
    'mesh': ElectrodeType('Mesh', 'earth-mesh', 'Rectangular mesh of buried conductors', (
        _NAME, _X, _Y, _length('length_x', 'Length', 10.0, minimum=0.1, maximum=2000.0),
        _length('length_y', 'Width', 10.0, minimum=0.1, maximum=2000.0),
        Value('n_x', 'int', 'Conductors along the length', '', 3, 'Number of parallel conductors that run along the '
              'length.', 2, 200),
        Value('n_y', 'int', 'Conductors along the width', '', 3, 'Number of parallel conductors that run along the '
              'width.', 2, 200),
        _ANGLE, _DEPTH, *_CONDUCTOR, *_TRENCH, _SIZE)),
}


# Values with the size of an electrode, for the size of its pieces
_EXTENT = {'rod': ('length',), 'plate': ('width', 'height'), 'mesh': ('length_x', 'length_y')}
MIN_PIECES = 10
# Shortest piece of a rod or conductor, in times its radius. Two pieces shorter than the radius count as lying on each
# other, and one of them would be left out of the calculation. 1.5 gives 0.2 to 3 % too much for pipes 1 to 10 times
# as long as wide (ADR 0100).
SHORTEST_PIECE = 1.5


# Records -------------------------------------------------------------------

def check_values(specification, values, current=None, path='values'):
    """Complete values of ``specification``: ``values`` over ``current`` (the
    defaults if None)"""
    if not isinstance(values, dict):
        raise LayoutError('Expected an object of values', path)
    known = {item.code for item in specification}
    for code in values:
        if code not in known:
            raise LayoutError('Unknown value %r' % code, '%s.%s' % (path, code))
    current = current or {}
    return {item.code: item.check(values[item.code], path) if item.code in values
            else current.get(item.code, item.default) for item in specification}


def check_points(points, least, path='points'):
    """Points ``[[x, y], ...]`` rounded to 1 mm, repeated ones left out"""
    if not isinstance(points, (list, tuple)) or len(points) > MAX_POINTS:
        raise LayoutError('Expected at most %d points' % MAX_POINTS, path)
    checked = []
    for point in points:
        if (not isinstance(point, (list, tuple)) or len(point) != 2
                or any(isinstance(v, bool) or not isinstance(v, numbers.Real) or not math.isfinite(v)
                       or abs(v) > MAX_COORDINATE for v in point)):
            raise LayoutError('Expected points [x, y] in metres', path)
        point = [round(float(v), 3) + 0.0 for v in point]
        if not checked or point != checked[-1]:
            checked.append(point)
    if len(checked) < least:
        raise LayoutError('At least %d different points are needed' % least, path)
    return checked


def new_layout(name):
    return {'uid': new_uid(), 'values': check_values(LAYOUT_FIELDS, {'name': name}), 'networks': [],
            'electrodes': [], 'outlines': [], 'lines': [], 'currents': {}, 'fault': None, 'solution': None,
            'measurements': check_measurements(None, {})}


def reading_columns(values):
    """The inputs of a reading: ``(the switch, the spacing, the measured value)``"""
    return USE, SPACING, RESISTANCE if values['reading'] == READING_RESISTANCE else RESISTIVITY


def check_measurements(current, values, readings=None, used=None):
    """Checked soil measurements ``{'values', 'readings', 'used'}``.

    ``values`` are those of MEASUREMENT_FIELDS. A reading is ``{'use', 'spacing', 'resistance'}``, or ``'resistivity'`` in
    place of the resistance if the readings are resistivities. ``used`` are the soil values that were taken from them
    (``rho_upper``, ``rho_lower``, ``layer_depth``), or None. What is not given stays as in ``current``. All wrong
    values of the readings are reported together."""
    current = current or {'values': None, 'readings': [], 'used': None}
    values = check_values(MEASUREMENT_FIELDS, values, current['values'])
    if readings is None:
        readings = current['readings']
        if current['values'] and current['values']['reading'] != values['reading']:
            readings = _converted(readings, values)
    if not isinstance(readings, list) or len(readings) > MAX_READINGS:
        raise LayoutError('Expected at most %d readings' % MAX_READINGS, 'readings')
    checked, errors = [], {}
    columns = reading_columns(values)
    for index, reading in enumerate(readings):
        path = 'readings[%d]' % index
        if not isinstance(reading, dict):
            raise LayoutError('Expected an object', path)
        for code in set(reading) - {column.code for column in columns}:
            errors['%s.%s' % (path, code)] = 'Not an input: the readings are entered as %s' % columns[2].caption.lower()
        row = {}
        for column in columns:
            value = reading.get(column.code, column.default)
            try:
                row[column.code] = column.check(value, path)
            except LayoutError as exc:
                # A comma could be a decimal or a thousands sign, so it is not guessed here
                comma = isinstance(value, str) and ',' in value
                errors[exc.field] = str(exc) + (' with a point as the decimal sign' if comma else '')
        checked.append(row)
    if errors:
        field, message = next(iter(errors.items()))
        raise LayoutError(message, field, errors)
    return {'values': values, 'readings': checked, 'used': used if used is not None else current['used']}


def _converted(readings, values):
    """The same readings as resistances or as resistivities, whichever ``values`` ask for"""
    wanted = reading_columns(values)[2].code
    return [{'use': reading['use'], 'spacing': reading['spacing'], wanted: float('%.6g' % both_values(reading)[wanted])}
            for reading in readings]


def both_values(reading):
    """``{'resistance', 'resistivity'}`` of a reading: the measured one, and the other one calculated from it. The pins
    are taken as points on the ground surface (IEEE 80, Eq. (45)). For driven pins this is closer than Eq. (44), which
    takes them as points at the depth of their tips (ADR 0103)."""
    per_ohm = float(library.apparent_resistivity(reading['spacing'], 1.0))
    if 'resistance' in reading:
        return {'resistance': reading['resistance'], 'resistivity': per_ohm*reading['resistance']}
    return {'resistance': reading['resistivity']/per_ohm, 'resistivity': reading['resistivity']}


def electrode_name(electrode):
    return electrode['values']['name'] or ELECTRODE_TYPES[electrode['type']].name.lower()


def make_electrode(layout, item, current=None, path='electrode'):
    """Checked electrode from ``item``: a new one, or ``current`` with the
    values, points or network in ``item`` changed"""
    if not isinstance(item, dict):
        raise LayoutError('Expected an object', path)
    code = current['type'] if current else item.get('type')
    if code not in ELECTRODE_TYPES or item.get('type', code) != code:
        raise LayoutError('Unknown electrode type', path + '.type')
    kind = ELECTRODE_TYPES[code]
    network = item.get('network', current['network'] if current else None)
    if network not in layout['networks']:
        raise LayoutError('Choose an earth network of this layout', path + '.network')
    record = {'uid': current['uid'] if current else item.get('uid') or new_uid(), 'type': code, 'network': network,
              'values': check_values(kind.values, item.get('values', {}), current and current['values'],
                                     path + '.values')}
    if kind.drawn:
        record['points'] = check_points(item.get('points', current['points'] if current else None), 2,
                                        path + '.points')
    values = record['values']
    if code == 'plate' and values['position'] == PLATE_VERTICAL and values['depth'] < values['height']/2:
        raise LayoutError('The plate is above the ground: its centre must be at least half its height deep',
                          path + '.values.depth')
    return record


def make_outline(layout, item, current=None, path='outline'):
    """Checked outline, as :func:`make_electrode`"""
    if not isinstance(item, dict):
        raise LayoutError('Expected an object', path)

    def value(code, default):
        return item.get(code, current[code] if current else default)

    kind, name, network = value('kind', 'equipment'), value('name', ''), value('network', None)
    if kind not in OUTLINE_KINDS:
        raise LayoutError('Unknown kind of outline', path + '.kind')
    if network is not None and network not in layout['networks']:
        raise LayoutError('Choose an earth network of this layout', path + '.network')
    if not isinstance(name, str) or len(name) > MAX_NAME:
        raise LayoutError('Name: expected text of at most %d characters' % MAX_NAME, path + '.name')
    # Another kind starts from its own default. Older files have no value
    same = current is not None and current['kind'] == kind
    isolated = item.get('isolated', current['isolated'] if same else kind in METAL_KINDS)
    if not isinstance(isolated, bool):
        raise LayoutError('Isolated metal: expected true or false', path + '.isolated')
    points = check_points(value('points', None), 2 if kind == 'fence' else 3, path + '.points')
    if kind != 'fence' and points[0] == points[-1]:
        points = points[:-1]
        if len(points) < 3:
            raise LayoutError('At least 3 different points are needed', path + '.points')
    return {'uid': current['uid'] if current else item.get('uid') or new_uid(), 'kind': kind, 'name': name.strip(),
            'network': network, 'isolated': isolated and kind != 'area', 'points': points}


def make_line(layout, item, current=None, path='line'):
    """Checked line of the voltages along it, as :func:`make_electrode`: a
    name and two different points, A and B"""
    if not isinstance(item, dict):
        raise LayoutError('Expected an object', path)
    name = item.get('name', current['name'] if current else '')
    if not isinstance(name, str) or len(name) > MAX_NAME:
        raise LayoutError('Name: expected text of at most %d characters' % MAX_NAME, path + '.name')
    points = check_points(item.get('points', current['points'] if current else None), 2, path + '.points')
    if len(points) != 2:
        raise LayoutError('A line has two points', path + '.points')
    return {'uid': current['uid'] if current else item.get('uid') or new_uid(), 'name': name.strip(),
            'points': points}


# The kinds of item of a layout: the function that checks a record, and what
# a change may set. Commands and the loader treat them all alike
ITEMS = {
    'electrodes': (make_electrode, {'values', 'network', 'points'}),
    'outlines': (make_outline, {'kind', 'name', 'network', 'isolated', 'points'}),
    'lines': (make_line, {'name', 'points'}),
}


def check_counts(layout):
    """Raises LayoutError if a layout has too many items"""
    if len(layout['electrodes']) + len(layout['outlines']) > MAX_ITEMS:
        raise LayoutError('A layout has at most %d electrodes and outlines' % MAX_ITEMS)
    if len(layout['lines']) > MAX_LINES:
        raise LayoutError('A layout has at most %d lines' % MAX_LINES)


def unearthed_equipment(layout):
    """uids of the equipment that is checked as isolated metal. Electrical
    equipment must be connected to earth, so the user is told"""
    return [item['uid'] for item in layout['outlines']
            if item['kind'] == 'equipment' and item['network'] is None and item['isolated']]


def _is_current(value):
    return (not isinstance(value, bool) and isinstance(value, numbers.Real) and math.isfinite(value)
            and abs(value) <= 1e7)


def check_currents(layout, currents, path='currents'):
    """``{network uid: A}`` for networks of the layout: a number, or a phasor
    ``[real, imaginary]``"""
    if not isinstance(currents, dict):
        raise LayoutError('Expected an object of currents', path)
    results = {}
    for uid, value in currents.items():
        if uid not in layout['networks']:
            raise LayoutError('Unknown earth network', '%s.%s' % (path, uid))
        if isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_current(v) for v in value):
            results[uid] = [float(v) for v in value]
        elif _is_current(value):
            results[uid] = float(value)
        else:
            raise LayoutError('Expected a current in A', '%s.%s' % (path, uid))
    return results


def check_fault(fault, path='fault'):
    """``{'node', 'name', 'i_k1_ka', 't_s', 'basis'}``: key and name of the node with the earth fault, its fault current,
    how long it lasts and which device gives this time; or None. Without a time (files of the first version) ``t_s``
    is None."""
    if fault is None:
        return None
    if (not isinstance(fault, dict) or not all(isinstance(fault.get(key), str) for key in ('node', 'name'))
            or not _is_current(fault.get('i_k1_ka'))):
        raise LayoutError('Expected a fault', path)
    t_s, basis = fault.get('t_s'), fault.get('basis')
    timed = _is_current(t_s) and t_s > 0 and isinstance(basis, str)
    return {'node': fault['node'], 'name': fault['name'], 'i_k1_ka': float(fault['i_k1_ka']),
            't_s': float(t_s) if timed else None, 'basis': basis if timed else ''}


def own_fault_time(layout):
    """True if the fault duration is the value entered in the layout, and not that of the chosen fault"""
    fault = layout['fault']
    return layout['values']['fault_time_from'] == TIME_OWN or fault is None or fault['t_s'] is None


def fault_time(layout):
    """``(t_s, basis)``: the fault duration (s) that the limits of the layout are for, and where it comes from"""
    if own_fault_time(layout):
        return layout['values']['fault_time'], 'Entered in the layout'
    return layout['fault']['t_s'], layout['fault']['basis']


def time_text(t_s):
    return 'not cleared' if t_s >= constants.NEVER_CLEARED_S else '%.3g s' % t_s


def phasors(currents):
    """``{network uid: complex}``"""
    return {uid: complex(*value) if isinstance(value, list) else complex(value) for uid, value in currents.items()}


def signed(value):
    """Magnitude of a current with its direction: positive into the soil,
    negative back out of it. The phasors of a fault are relative to the fault
    current, so the sign is that of the real part."""
    value = complex(value)
    return -abs(value) if value.real < 0 else abs(value)


def shown_currents(currents):
    """``{network uid: A}``: typed values as they are, phasors as magnitudes
    with a sign (:func:`signed`)"""
    return {uid: signed(complex(*value)) if isinstance(value, list) else value for uid, value in currents.items()}


def duplicates(layout):
    """Uids of electrodes that lie exactly on an earlier one of the same type
    and earth network. The calculation counts such conductors once, so the
    copy has no effect."""
    from . import geometry      # geometry imports this module
    seen, found = set(), []
    for item in layout['electrodes']:
        key = (item['network'], item['type'], repr(geometry.display(item)))
        if key in seen:
            found.append(item['uid'])
        seen.add(key)
    return found


def moved(record, dx, dy):
    """An electrode, outline or line moved by (dx, dy)"""
    record = copy.deepcopy(record)
    if 'points' in record:
        record['points'] = [[round(x + dx, 3) + 0.0, round(y + dy, 3) + 0.0] for x, y in record['points']]
    else:
        record['values']['x'] = round(record['values']['x'] + dx, 3) + 0.0
        record['values']['y'] = round(record['values']['y'] + dy, 3) + 0.0
    return record


# Project data --------------------------------------------------------------

def is_empty(data):
    return not data.get('layouts')


def layouts(project):
    """Layouts of the project (not to be changed in place). None if they
    are of a newer version of the program."""
    entry = project.designs.get(MODULE)
    if entry is None:
        return []
    return entry['data']['layouts'] if entry['schema'] <= SCHEMA else []


def locked_networks(project):
    """``{earth network uid: layout}`` of the networks used by a layout. Their
    resistance is calculated there, so it is not typed by the user."""
    return {uid: layout for layout in layouts(project) for uid in layout['networks']}


def soil(project, layout):
    """Soil of a layout, as the ``Soil`` of the library. ``rho`` (Ohm.m) is that of the upper layer, or of uniform soil.
    ``rho_lower`` and ``layer_depth`` (m) are None for uniform soil."""
    values = layout['values']
    if values['soil'] == SOIL_TWO_LAYERS:
        return library.Soil(values['rho_upper'], values['rho_lower'], values['layer_depth'])
    if values['soil'] == SOIL_OWN:
        return library.Soil(values['rho'])
    return library.Soil(float(project.fields['Earthing']['soil_resistivity']['value']))


def is_layered(soil):
    return soil.layer_depth is not None


def layer_resistivities(soil):
    """``{layer: Ω·m}``. Uniform soil counts as the upper layer, and has None for the lower one"""
    return dict(zip(LAYERS, (soil.rho, soil.rho_lower)))


def soil_text(soil):
    """The soil in words"""
    if not is_layered(soil):
        return 'Uniform soil of %s Ω·m' % plain(soil.rho)
    return 'Soil in two layers: %s Ω·m down to %s m, %s Ω·m below' % tuple(
        plain(value) for value in (soil.rho, soil.layer_depth, soil.rho_lower))


def plain(value):
    """A number with four digits, never with an exponent such as 1e+04"""
    return '%.6g' % float('%.4g' % value)


def element_size(layout, electrode):
    """Length (m) of the pieces an electrode is divided into: its own value, or that of the layout with at least about
    MIN_PIECES along the electrode (along the shorter side of a plate or mesh). A 0.6 m plate would else have only
    4 pieces of 0.5 m, and a resistance that is 3 % high. A thick conductor has a least size, SHORTEST_PIECE. With backfill
    the pieces are at the edge of the soil, so its size counts."""
    values, backfill = electrode['values'], backfill_of(electrode)
    if electrode['type'] == 'strip':
        extent = sum(math.dist(a, b) for a, b in zip(electrode['points'], electrode['points'][1:]))
    else:
        extent = min(values[code] for code in _EXTENT[electrode['type']])
    if electrode['type'] == 'plate' and backfill:
        extent = min(backfill.size[:2])
    size = values['element_size'] or min(layout['values']['element_size'], extent/MIN_PIECES)
    if electrode['type'] == 'plate':
        # The library makes no pieces larger than the thickness of the pit. Half of it leaves room for the check with
        # pieces twice as large (solver.solve)
        return min(size, min(backfill.size)/2) if backfill else size
    if backfill:
        radius = backfill.radius
    else:
        # A thin strip acts as a round conductor with a quarter of its width as radius
        radius = values['width']/4000 if values.get('conductor') == CONDUCTOR_STRIP else values['diameter']/2000
    return max(size, SHORTEST_PIECE*radius)


def geometry_hash(project, layout):
    """Identifies everything the resistances depend on. A solution with
    another hash is out of date."""
    electrodes = []
    for item in layout['electrodes']:
        # Of the backfill only what is used. Without backfill nothing, so that the solutions stored before there was
        # backfill stay valid
        backfill = backfill_of(item)
        electrodes.append(dict(item, values={k: v for k, v in item['values'].items() if k != 'name' and k not in _BACKFILL_CODES},
                               **({'backfill': [backfill.rho, *backfill.size]} if backfill else {})))
    ground = soil(project, layout)
    # Uniform soil is one number, as before there were layers, so that the stored solutions stay valid
    data = [[ground.rho, ground.rho_lower, ground.layer_depth] if is_layered(ground) else ground.rho,
            sorted(([record, element_size(layout, item)] for record, item in zip(electrodes, layout['electrodes'])),
                   key=lambda pair: pair[0]['uid'])]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode('utf-8')).hexdigest()


def is_current(project, layout):
    """True if the layout has a solution of its present geometry"""
    return bool(layout['solution']) and layout['solution']['hash'] == geometry_hash(project, layout)


def analysis_warnings(project):
    """``[(text, [earth network uid])]``: earth networks whose resistance does not belong to the electrodes drawn
    now. The network analysis uses the resistance of the project, so its results do not fit the layout."""
    found = []
    for layout in layouts(project):
        if is_current(project, layout):
            continue
        solution = layout['solution']
        solved = set(solution['networks']) if solution else set()
        drawn = {electrode['network'] for electrode in layout['electrodes']}
        for uid in layout['networks']:
            name = project.earth_networks[uid]['name']
            if uid in solved:
                text = ('The earth resistance of %s is out of date: the layout %s has changed since it was calculated. '
                        'This analysis used the old value.' % (name, layout['values']['name']))
            elif uid in drawn:
                text = ('The earth resistance of %s has not been calculated from its electrodes in the layout %s. '
                        'This analysis used the value entered before.' % (name, layout['values']['name']))
            else:
                continue    # no electrodes: the entered value is all there is
            found.append((text + ' Calculate the layout on the Design tab, then run the analysis again.', [uid]))
    return found


def soil_couplings(project):
    """Earth networks that act on each other through the soil, for the network analysis (ADR 0081):
    ``[(uids, rows of the resistance matrix in Ohm)]``, one entry for each layout with two or more calculated networks.

    The values are those of the last calculation, also when the layout has changed since: the resistances of the
    project are from it too, and :func:`analysis_warnings` tells the user. A network that has left the layout, or has
    another resistance in the project, is left out."""
    results = []
    for layout in layouts(project):
        solution = layout['solution'] or {'networks': [], 'r': []}
        # The project has the resistances with six decimals. They are the diagonal here, so both agree exactly.
        own = {uid: project.earth_networks[uid]['r_earth'] for uid in layout['networks']}
        keep = [k for k, uid in enumerate(solution['networks'])
                if uid in own and math.isclose(own[uid], solution['r'][k][k], rel_tol=1e-6, abs_tol=2e-6)]
        uids = tuple(solution['networks'][k] for k in keep)
        if len(keep) > 1:
            results.append((uids, tuple(tuple(own[uid] if k == m else solution['r'][k][m] for m in keep)
                                        for k, uid in zip(keep, uids))))
    return results


def _physical(r):
    """True if real electrodes can have this resistance matrix: it is symmetric, 1 A in one network causes in another
    one a voltage of the same sign and no higher than in the first (2 % is left for the accuracy of the calculation),
    and any currents take power from the supply (positive definite)"""
    r = np.array(r)
    own = np.diag(r)
    return bool(np.all(own > 0) and np.allclose(r, r.T, atol=0) and np.all(r >= 0)
                and np.all(r <= 1.02*np.minimum.outer(own, own)) and np.linalg.eigvalsh(r)[0] > 0)


def _are_layer_shares(layers, size):
    """True for the parts of the electrodes in the soil layers, as ``solver.SolvedLayout.layer_shares`` gives them"""
    return isinstance(layers, dict) and all(
        isinstance(parts, dict) and parts and set(parts) <= set(LAYERS) and all(
            isinstance(part, dict) and _is_current(part.get('surface')) and part['surface'] > 0
            and isinstance(part.get('shares'), list) and len(part['shares']) == size
            and all(_is_current(value) for value in part['shares']) for part in parts.values())
        for parts in layers.values())


def _are_alone(alone, layout):
    """True for the resistances of all electrodes with backfill by themselves, as ``solver.SolvedLayout.alone``"""
    return isinstance(alone, dict) and {item['uid'] for item in layout['electrodes'] if backfill_of(item)} <= set(alone) and all(
        isinstance(row, list) and len(row) == 2 and all(_is_current(value) and value > 0 for value in row) for row in alone.values())


def in_parts(layout):
    """True if the solution needs the currents and surfaces of the electrodes in each soil layer: with two layers, and with
    backfill, whose surface in the soil is not that of the metal"""
    return layout['values']['soil'] == SOIL_TWO_LAYERS or any(backfill_of(item) for item in layout['electrodes'])


def _load_solution(solution, layout):
    """The stored solution of ``layout``, or None if it is not complete or not possible"""
    networks, needed = layout['networks'], in_parts(layout)
    try:
        uids, r = solution['networks'], solution['r']
        size = len(uids)
        if (size and all(uid in networks for uid in uids) and len(r) == size
                and all(len(row) == size and all(isinstance(v, float) and math.isfinite(v) for v in row) for row in r)
                and all(isinstance(solution[key], str) for key in ('hash', 'library'))
                and isinstance(solution['elements'], int) and _physical(r)):
            check = solution.get('check')
            shares = solution.get('electrodes')
            if not (isinstance(shares, dict) and all(
                    isinstance(row, list) and len(row) == size and all(_is_current(v) for v in row)
                    for row in shares.values())):
                shares = None       # not in files of the first version
            layers, alone = solution.get('layers') if needed else None, solution.get('alone', {})
            # Without these parts the current density cannot be checked: the solution is out of date
            complete = (not needed or _are_layer_shares(layers, size)) and _are_alone(alone, layout)
            return {'hash': solution['hash'] if complete else '', 'library': solution['library'], 'networks': list(uids),
                    'r': [list(row) for row in r], 'elements': solution['elements'],
                    'check': float(check) if isinstance(check, numbers.Real) else None, 'electrodes': shares,
                    'layers': layers if complete else None, 'alone': alone if complete else {}}
    except (KeyError, TypeError):
        pass
    return None


def load(schema, data, project):
    """Data of a project file, checked. What cannot be used is left out with a
    log message. An earth network that is not in the project, or is in two
    layouts, is left out with its electrodes."""
    results = []
    used = set()
    items = data.get('layouts') if isinstance(data, dict) else None
    for item in (items if isinstance(items, list) else [])[:MAX_LAYOUTS]:
        try:
            layout = new_layout('Layout')
            layout['uid'] = item['uid'] if is_uid(item.get('uid')) else new_uid()
            layout['values'] = _lenient(LAYOUT_FIELDS, item.get('values'))
            networks = [uid for uid in item.get('networks', []) if uid in project.earth_networks and uid not in used]
        except (AttributeError, TypeError):
            log.warning('earthing layout - load - layout not read')
            continue
        layout['networks'] = list(dict.fromkeys(networks))
        used.update(networks)
        for key, (make, _changes) in ITEMS.items():
            uids = set()
            records = item.get(key)
            for record in (records if isinstance(records, list) else [])[:MAX_ITEMS]:
                try:
                    checked = make(layout, record)
                except LayoutError as exc:
                    log.warning('earthing layout - load - %s left out: %s', key, exc)
                    continue
                if not is_uid(checked['uid']) or checked['uid'] in uids:
                    checked['uid'] = new_uid()
                uids.add(checked['uid'])
                layout[key].append(checked)
        try:
            layout['currents'] = check_currents(layout, item.get('currents') or {})
            layout['fault'] = check_fault(item.get('fault'))
        except LayoutError as exc:
            log.warning('earthing layout - load - currents left out: %s', exc)
        layout['measurements'] = _load_measurements(item.get('measurements'))
        if item.get('solution'):
            layout['solution'] = _load_solution(item['solution'], layout)
        results.append(layout)
    return {'layouts': results}


def _load_measurements(data):
    """Stored soil measurements. A reading with a wrong value is left out"""
    data = data if isinstance(data, dict) else {}
    values = _lenient(MEASUREMENT_FIELDS, data.get('values') if isinstance(data.get('values'), dict) else {})
    result = check_measurements(None, values)
    readings = data.get('readings')
    for reading in (readings if isinstance(readings, list) else [])[:MAX_READINGS]:
        try:
            result['readings'] += check_measurements(None, values, [reading])['readings']
        except LayoutError as exc:
            log.warning('earthing layout - load - reading left out: %s', exc)
    try:
        used = data.get('used')
        result['used'] = {item.code: item.check(used[item.code], 'used') for item in _SOIL_LAYERS} if used else None
    except (LayoutError, KeyError, TypeError):
        log.warning('earthing layout - load - soil values of the measurements left out')
    return result


def use_measurements(layout, found):
    """Takes the soil ``found`` from the measurements (the ``Soil`` of the library) as the two layers of the layout"""
    layers = {'rho_upper': found.rho, 'rho_lower': found.rho_lower, 'layer_depth': found.layer_depth}
    layout['values'] = check_values(LAYOUT_FIELDS, dict(layers, soil=SOIL_TWO_LAYERS), layout['values'])
    layout['measurements']['used'] = {code: layout['values'][code] for code in layers}


def _lenient(specification, values):
    """Stored values; a wrong or missing one gets its default"""
    results = {}
    for item in specification:
        try:
            results[item.code] = item.check(values[item.code], '') if item.code in values else item.default
        except (LayoutError, TypeError):
            results[item.code] = item.default
    return results


def fields_of(specification, values):
    """Field dictionaries for the inspector: ``{code: field}``"""
    return {item.code: item.field(values[item.code], values) for item in specification}
