#  
#  Copyright 2019 Manu Varkey <manuvarkey@gmail.com>
#  
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#  
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#  
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#  
# 

import copy, logging
import numpy as np
from shapely import Polygon, LineString
from shapely.affinity import translate

# local files import
from . import constants
from .expressions import ExpressionNotAllowed, evaluate
from .fields import FieldDict, FIELD_POLICY, get_fields_from_params, update_params_from_params
from .curvefunctions import CURVE_FUNCTIONS, PROT_LOWER, PROT_UPPER, limit_time

# Get logger object
log = logging.getLogger(__name__)

# Module constants
# Shortest time (s) in which a generic device may trip, for its lower curve. The formulas of
# the thermal releases have only the heating: far above the setting they give microseconds.
# But the trip also needs the mechanism to unlatch and the contacts to part. 1 ms is the
# shortest time of the instantaneous releases of these devices (Ti min, MCB) too (C131).
SHORTEST_TRIP_TIME = 0.001

def _cut(shape, shape_log, value, axis):
    """The ends of the cut of a line at ``value`` on the axis ``axis`` (0: current, 1: time) through a
    curve or area. ``shape_log`` is the same shape on logarithmic axes."""
    other = 1 - axis
    ends = np.full((2, 2), float(value))
    ends[:, other] = shape.bounds[other] - 0.0001, shape.bounds[other + 2] + 0.0001
    bounds = shape_log.intersection(LineString(np.log10(ends))).bounds
    return 10**bounds[other], 10**bounds[other + 2]


def only_earth_faults(device):
    """True for an RCCB: it trips on earth fault current and has no overcurrent
    protection"""
    return device.code == 'element_circuitbreaker' and device.fields['subtype']['value'] == 'RCCB'


def releases(device):
    """The trip curves of a device: the line curve and the earth fault release. A release that
    is switched off is not there (``Switch.release``)."""
    models = (getattr(device, code, None) for code in ('line_protection_model', 'ground_protection_model'))
    return [model for model in models if model is not None]


class ProtectionModel():
    """Generic protection base element"""

    def __init__(self, title, parameters, curves, element_type='protection', let_through=None, library=None):
        """
            data_struct: Protection datastructure of following format
            
            { 
                'type': 'protection' | 'damage'
                'parameters': { 'var_1': [caption, unit, value, value_list], 
                                'var_2': [caption, unit, value, value_list] ... },
                'data': {{'select_expr_list' : ['selection_criterion_1', 'selection_criterion_1', 'selection_criterion_1'] 
                          'curve_u1': [('point', i1, t1), 
                                        ('POINTS', tms, i_n, i1, i2, t_min, d_i, d_t), 
                                        ('IEC', tms, i_n, i1, i2, t_min, n, k, c, alpha), 
                                        ('IEC_S_INV_3.0', tms, i_n, t_min, i1, i2, n), 
                                        ('IEC_S_INV_1.3', tms, i_n, t_min, i1, i2, n), 
                                        ('IEC_V_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('IEC_E_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('IEC_LT_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('IEEE_M_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('IEEE_V_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('IEEE_E_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('US_CO8_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('US_CO2_INV', tms, i_n, t_min, i1, i2, n), 
                                        ('THERMAL', tms, i_n, t_min, i1, i2, n), 
                                        ('I2T', tms, i_n, t_min, i1, i2, n, k, alpha), 
                                        ('POLYLOG', tms, i_n, t_min, i1, i2, n, [k0, k1, k2, k3, k4], c), 
                                            ... ],
                                        'curve_l1': ...,
                        'selection_criterion_2' :  ...
                        }}
                        OR
                'data': {'curve_u': [('point', i1, t1), 
                                    ('POINTS', tms, i_n, i1, i2, t_min, d_i, d_t), 
                                    ('IEC', tms, i_n, i1, i2, t_min, n, k, c, alpha), 
                                    ('IEC_S_INV_3.0', tms, i_n, t_min, i1, i2, n), 
                                    ('IEC_S_INV_1.3', tms, i_n, t_min, i1, i2, n), 
                                    ('IEC_V_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('IEC_E_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('IEC_LT_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('IEEE_M_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('IEEE_V_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('IEEE_E_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('US_CO8_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('US_CO2_INV', tms, i_n, t_min, i1, i2, n), 
                                    ('THERMAL', tms, i_n, t_min, i1, i2, n), 
                                    ('I2T', tms, i_n, t_min, i1, i2, n, k, c, alpha),
                                    ('POLYLOG', tms, i_n, t_min, i1, i2, n, [k0, k1, k2, k3, k4], c),  
                                                                ... ],
                         'curve_l': ...,
                        }
                'graph_model'      : (title, models)}
                'let_through'      : {...}   (optional, ADR 0059)
                'library'          : 'mcb_lnt/lnt_mcb_b.json'   (optional, ADR 0079)
            }

            ``let_through`` is the maker's short-circuit data of the device
            (``core/shortcircuitdata.py``). It is kept as it is, beside the
            curves, and only present when the curve file has it, so files
            and projects without it keep their stored form.

            ``library`` is the library curve file the curves came from. The
            selectivity tables of the makers know a device by it. It is only
            present in curves applied from the library.
        """
        self.title = title
        self.data_struct = {'type'          : element_type,
                            'parameters'    : parameters,
                            'data'          : curves,
                            'graph_model'   : []}
        if let_through is not None:
            self.data_struct['let_through'] = copy.deepcopy(let_through)
        if library is not None:
            self.data_struct['library'] = library
        # Generated variables
        self.has_error = False   # a part of the curve cannot be worked out
        self.polygon = None
        self.linestring_upper = None
        self.linestring_lower = None
        self.polygon_log = None
        self.linestring_upper_log = None
        self.linestring_lower_log = None

    @classmethod
    def new_from_data(cls, data_struct):
        if data_struct and data_struct['type'] in ('protection', 'damage'):
            if data_struct['graph_model']:
                title = data_struct['graph_model'][0]
            else:
                title = ''
            parameters = copy.deepcopy(data_struct['parameters'])
            curves = copy.deepcopy(data_struct['data'])
            element_type = data_struct['type']
            return cls(title, parameters, curves, element_type, data_struct.get('let_through'),
                       data_struct.get('library'))
        else:
            raise ValueError('Wrong data structure passed')

    def copy(self):
        new_obj = self.new_from_data(self.data_struct)
        # Copy generated data
        new_obj.title = self.title
        new_obj.polygon = Polygon(self.polygon)
        new_obj.linestring_upper = LineString(self.linestring_upper)
        new_obj.linestring_lower = LineString(self.linestring_lower)
        new_obj.polygon_log = Polygon(self.polygon_log)
        new_obj.linestring_upper_log = LineString(self.linestring_upper_log)
        new_obj.linestring_lower_log = LineString(self.linestring_lower_log)
        return new_obj

    @property
    def library(self):
        """The library curve file the curves came from, or '' if not known"""
        return self.data_struct.get('library') or ''

    @property
    def has_curve(self):
        """False for a release that is switched off or has no curve yet"""
        return not self.linestring_upper.is_empty

    def get_data_fields(self, modify_code=''):
        fields = get_fields_from_params(self.data_struct['parameters'], modify_code)
        return fields

    def update_graph(self):
        if self.data_struct['type'] == 'protection':
            polygon_pnts = np.array((self.polygon.exterior.coords))
            xval = list(polygon_pnts[:,0])
            yval = list(polygon_pnts[:,1])
            graph_model = [self.title, [{'mode':constants.GRAPH_DATATYPE_POLYGON, 
                                            'title':self.title, 
                                            'xval':xval, 
                                            'yval': yval},]]
            self.data_struct['graph_model'] = graph_model
        elif self.data_struct['type'] == 'damage':
            xval1 = list(self.linestring_upper.xy[0])
            yval1 = list(self.linestring_upper.xy[1])
            xval2 = list(self.linestring_lower.xy[0])
            yval2 = list(self.linestring_lower.xy[1])
            graphs = []
            damage_flag = False
            starting_flag = False

            if xval1 and yval1:
                graphs.append({'mode':constants.GRAPH_DATATYPE_PROFILE, 
                                            'title': self.title + ' - Damage', 
                                            'xval':xval1, 
                                            'yval': yval1})
                damage_flag = True
            else:
                graphs.append({'mode':constants.GRAPH_DATATYPE_PROFILE, 
                                            'title': '', 
                                            'xval':[], 
                                            'yval': []})
            if xval2 and yval2:
                graphs.append({'mode':constants.GRAPH_DATATYPE_PROFILE, 
                                            'title':self.title + ' - Starting', 
                                            'xval':xval2, 
                                            'yval': yval2})
                starting_flag = True
            else:
                graphs.append({'mode':constants.GRAPH_DATATYPE_PROFILE, 
                                            'title': '', 
                                            'xval':[], 
                                            'yval': []})

            if damage_flag and not starting_flag:
                title = self.title + ' - Damage curve'
            elif starting_flag and not damage_flag:
                title = self.title + ' - Starting curve'
            else:
                title = self.title

            graph_model = [title, graphs]
            self.data_struct['graph_model'] = graph_model
            
    def update_parameters(self, parameters):
        update_params_from_params(self.data_struct['parameters'], parameters)

    def evaluate_curves(self, fields, data_fields=None, scale=1):
        """Work out the points of the upper and lower curve, with the currents times ``scale``. Their
        parameters are numbers, lists and dicts as stored, or text: a safe expression over ``f``,
        the element ``fields``, and ``d``, the parameters of the curve (``data_fields``, ADR 0011).

        With an error in any part there is no curve, as the rest of it would be a wrong one (ADR 0107).
        An expression that is not allowed is reported, as it may be an attempt to run code."""
        self.has_error = False
        try:
            lower, upper = self._points(fields, data_fields, scale)
        except ExpressionNotAllowed:
            raise
        except Exception:   # the data is from a file, so any error is possible
            log.exception('Trip curve of %s has an error and is not used', self.title)
            self.has_error = True
            lower = upper = []
        # The lines and the area between them, also on logarithmic axes
        self.linestring_upper, self.linestring_upper_log = LineString(upper), LineString(np.log10(upper))
        self.linestring_lower, self.linestring_lower_log = LineString(lower), LineString(np.log10(lower))
        if self.linestring_upper and self.linestring_lower:
            self.polygon = Polygon(list(reversed(self.linestring_upper.coords)) + list(self.linestring_lower.coords))
            self.polygon_log = Polygon(list(reversed(self.linestring_upper_log.coords)) + list(self.linestring_lower_log.coords))
        else:
            self.polygon = Polygon()
            self.polygon_log = Polygon()

    def _points(self, fields, data_fields, scale):
        """``(lower, upper)``: the points of the two curves. Empty for a release that is switched off"""
        names = {'f': FieldDict(fields), 'd': FieldDict(data_fields or self.get_data_fields())}
        curves = self.data_struct['data']
        # Step 1: the curves that apply. With select_expr_list these are the ones, numbered
        # from 1, of the first expression that is true
        number = ''
        if 'select_expr_list' in curves:
            number = next((str(position) for position, expression in enumerate(curves['select_expr_list'], 1)
                           if evaluate(expression, names, FIELD_POLICY)), None)
        if number is None:
            return [], []
        # Step 2: their points
        lower = self._points_of(curves['curve_l' + number], names, scale)
        return lower, self._points_of(curves['curve_u' + number], names, scale, lower)

    @staticmethod
    def _points_of(curve, names, scale, lower=None):
        """The points of a ``curve``, a list of parts ``(function, *parameters)`` with the parameters
        one by one or as one dict. ``lower``: the points of the lower curve, for an upper one"""
        def value(parameter):
            if isinstance(parameter, (int, float, list, dict)):
                return parameter
            return evaluate(parameter, names, FIELD_POLICY)

        def limited(t_max, i_reached):
            """True if the conventional time ``t_max`` ends the curve at the current it has
            reached. Not with a time setting so long that even the fastest device takes
            longer: the curve is then shown as it is set."""
            x, y = np.log10(np.array(lower)/[scale, 1]).T
            return np.interp(np.log10(i_reached), x, y) <= np.log10(t_max)

        currents, times = [], []
        for name, *parameters in curve:
            if name not in CURVE_FUNCTIONS:
                # The function is given by an expression, for example the choice of the user
                name = evaluate(name, names, FIELD_POLICY)
            function = CURVE_FUNCTIONS[name]
            if len(parameters) == 1 and isinstance(parameters[0], dict):
                values = {key: value(parameter) for key, parameter in parameters[0].items()}
                part_i, part_t = function(**values)
                t_max = values.get('t_max')
                if t_max is not None and lower is not None and currents and limited(t_max, currents[-1]):
                    part_i, part_t = limit_time(currents[-1], part_i, part_t, t_max)
            else:
                part_i, part_t = function(*map(value, parameters))
            currents += part_i
            times += part_t
        points = np.array([currents, times]).T*[scale, 1]
        if not np.isfinite(points).all():
            raise ValueError('A point of the curve is not a number')
        return points

    def get_graph_model(self):
        return copy.deepcopy(self.data_struct['graph_model'])

    def get_evaluated(self, fields, data_fields=None, scale=1):
        obj = self.copy()
        obj.evaluate_curves(fields, data_fields, scale)  # Evaluate curves
        obj.update_graph()  # Update graph
        return obj

    def get_evaluated_model(self, fields, data_fields=None):
        self.evaluate_curves(fields, data_fields)  # Evaluate curves
        self.update_graph()  # Update graph
        return copy.deepcopy(self.data_struct)

    def get_current(self, t, mode='protection'):
        """The smallest and largest current (A) at which the curves reach the time ``t`` (s): those of
        both curves, or for the ``mode`` *damage* of the upper and for *starting* of the lower one"""
        if mode == 'protection' and self.polygon:
            if t > self.polygon.bounds[3]:
                values = (min(self.linestring_lower.xy[0]), min(self.linestring_upper.xy[0]))
            elif t < self.polygon.bounds[1]:
                values = (max(self.linestring_lower.xy[0]), max(self.linestring_upper.xy[0]))
            else:
                values = _cut(self.polygon, self.polygon_log, t, 1)
        else:
            values = self._cut_curve(mode, t, 1)
        return tuple(sorted(set(values)))

    def get_time(self, I, mode='protection'):
        """The shortest and longest time (s) of the curves at the current ``I`` (A), as in :meth:`get_current`"""
        if mode == 'protection' and self.polygon:
            if I > self.polygon.bounds[2]:
                # Above the end of the curves: the shortest time of the device, and the
                # time at the end of the upper curve as the longest one
                values = (self.polygon.bounds[1], self.linestring_upper.coords[-1][1])
            elif I < self.polygon.bounds[0]:
                values = (1000000,)
            else:
                values = _cut(self.polygon, self.polygon_log, I, 0)
        else:
            values = self._cut_curve(mode, I, 0)
        return tuple(sorted(set(values)))

    def _cut_curve(self, mode, value, axis):
        """:func:`_cut` for one curve. Empty beyond its ends or without the curve"""
        curves = {'damage': (self.linestring_upper, self.linestring_upper_log),
                  'starting': (self.linestring_lower, self.linestring_lower_log)}
        curve, curve_log = curves.get(mode, (None, None))
        if not curve or value > curve.bounds[axis + 2] or value < curve.bounds[axis]:
            return ()
        return _cut(curve, curve_log, value, axis)

    def clearing_time(self, I):
        """Longest time (s) the device takes to clear the current ``I`` (A):
        its upper curve; 1e6 below the curve (the device does not trip)"""
        values = self.get_time(I)
        return max(values) if values else None

    def tripping_time(self, I):
        """Shortest time (s) in which the device may trip at ``I`` (A): its
        lower curve; 1e6 below the curve (the device does not trip)"""
        values = self.get_time(I)
        return min(values) if values else None

    def instantaneous_pickup(self):
        """``(current A, time s)`` where the lower curve reaches its shortest
        time: the instantaneous (or shortest delayed) trip at its low
        tolerance, for example Im - 20 % of a thermal magnetic breaker.
        None without a lower curve."""
        if self.linestring_lower is None or self.linestring_lower.is_empty:
            return None
        xs, ys = self.linestring_lower.xy
        t_min = min(ys)
        for x, y in zip(xs, ys):
            if y <= t_min*(1 + 1e-9):
                return float(x), float(t_min)
        return None

    def contains(self, geometry, curve='upper', direction='right', i_max=None, scale=1, below_start=False):
        """
        Check if geometry lies completely to the given direction of selected curve

        With direction 'right', only the part up to the current i_max (A) counts. A
        geometry that starts above i_max has no such part. The result is then
        below_start: True where the caller knows that such a small current does no
        damage.
        """
        lim_min = -6
        lim_max = 6
        
        if curve == 'upper':
            linestring = self.linestring_upper_log
        elif curve == 'lower':
            linestring = self.linestring_lower_log

        # Scale data
        ls_x = np.array(linestring.xy[0])
        ls_y = np.array(linestring.xy[1])
        linestring = LineString((np.vstack((ls_x + np.log10(scale), ls_y))).T)

        if linestring and geometry:
            i0 = linestring.xy[0][0]
            i1 = linestring.xy[0][-1]
            t1 = linestring.xy[1][-1]
            if direction == 'right':
                if i_max and np.log10(i_max) < geometry.bounds[0]:
                    return below_start
                # A little wider than the curve, as the shifted geometry below needs it
                i_edge = i1 + 1e-6
                check_geom = Polygon(list(linestring.coords) + 
                                        [(i_edge, t1), (i_edge, lim_max), (i0, lim_max)])
                if i_max:
                    lim_i_max = min(np.log10(i_max), i1)
                else:
                    lim_i_max = i1
                geom_mask = Polygon([   (lim_min, lim_max), 
                                        (lim_i_max, lim_max), 
                                        (lim_i_max, lim_min), 
                                        (lim_min, lim_min),
                                        (lim_min, lim_max)  ])
                geometry_masked = geometry.intersection(geom_mask)
                # The two curves can start at the same point, as for a device with
                # I2 = 1.45 Iz. Rounding must not decide then, so the geometry may also
                # lie to the right by a few parts in 1e9
                shifted = translate(geometry_masked, 1e-9, 1e-9)
                return check_geom.contains(geometry_masked) or check_geom.contains(shifted)
            elif direction == 'left':
                check_geom = Polygon(list(linestring.coords) + 
                                        [(i1, lim_min), 
                                         (lim_min, lim_min), 
                                         (lim_min, lim_max), 
                                         (i0, lim_max)])
                geometry_masked = geometry
            return check_geom.contains(geometry_masked)
        

## Get commonly used protection models
        
def _thermal_part(Ir, I1, Tr, i2, t_min, i_tol, t_tol, t_tol_f, curve_type, t_max=None):
    """The thermal part of a curve, from the conventional current ``I1`` to ``i2``. The function is the choice
    of the user. ``t_max``: the conventional time, for an upper curve"""
    curve_vars = {'tms': Tr, 'i_n': Ir,
                  'i1': I1 + " if d.curve_l == 'I2T' else " + I1 + "*1.01", 'i2': i2,
                  't_min': t_min, 'n': 100,
                  'i_tol': i_tol, 't_tol': t_tol, 't_tol_f': t_tol_f, 'curve_type': curve_type,
                  'k_i2t': '((d.ir_i2t)**2)*d.tr_i2t',
                  'k_iec': 'd.k_iec', 'c_iec': 'd.c_iec', 'alpha_iec': 'd.alpha_iec'}
    if curve_type == PROT_UPPER and t_max is not None:
        curve_vars['t_max'] = t_max
    return [('point', I1, 1e5), ('d.curve_l', curve_vars)]


def get_protection_model(protection_type, ground_model=False, conventional_time=None):
    """``(parameters, curves)`` of a generic release.

    ``conventional_time`` (s, or an expression): the time in which the standard asks the
    release to trip at its conventional tripping current If. None where no standard gives it."""

    curve_u = []
    curve_l = []
    curves = {}
    parameters = dict()

    # Thermal trip constants
    long_trip_curves = ['IEC', 'IEC_S_INV_3.0', 'IEC_S_INV_1.3', 'IEC_V_INV', 'IEC_E_INV', 'IEC_LT_INV', 
                                'IEEE_M_INV', 'IEEE_V_INV', 'IEEE_E_INV', 
                                'US_CO8_INV', 'US_CO2_INV', 
                                'THERMAL', 'I2T', 
                                'RI_INV', 'HV_FUSE', 'FR_FUSE']
    curves_default_values_dict = {curve: {'tr_i2t': None, 'ir_i2t': None, 'k_iec': None, 'c_iec': None, 'alpha_iec': None} for curve in long_trip_curves}
    curves_default_values_dict['I2T'] = {'tr_i2t': 16, 'ir_i2t': 6, 'k_iec': None, 'c_iec': None, 'alpha_iec': None}
    curves_default_values_dict['IEC'] = {'tr_i2t': None, 'ir_i2t': None, 'k_iec': 800, 'c_iec': 0, 'alpha_iec':2}
    # Magnetic trip constants
    i2t_default_values_dict = { True   : {'t_i2t': 0.1, 'i_i2t': 10, 'tol_m_i2t_p': 20,'tol_m_i2t_m': 20}, 
                                False   : {'t_i2t': None, 'i_i2t': None, 'tol_m_i2t_p': None,'tol_m_i2t_m': None}}
    # Instantaneous trip constants
    ii_default_values_dict = {  True    : {'i_i': 15, 't_i_p': 0.02, 't_i_m': 0.001, 'tol_ii_p': 20, 'tol_ii_m': 20}, 
                                False   : {'i_i': None, 't_i_p': None, 't_i_m': None, 'tol_ii_p': None, 'tol_ii_m': None}}
    if ground_model is True:
        In = 'f.I0'
        xIn = 'xI0'
    else:
        In = 'f.In'
        xIn = 'xIn'
    Isc = '1000*f.Isc'
        
    if protection_type in ('Thermal',):

        # Upper curve
        Ir = 'd.i_r*' + In
        Tr = 'd.t_r'
        i_tol = 'd.tol_ir_p'
        t_tol = 'd.tol_tr_p'
        t_tol_f = 'd.tol_trf_p'
        t_min = 'd.t_min'
        I1 = '(100+d.tol_ir_p)/100*' + Ir
        curve_type = PROT_UPPER
        curve_u = _thermal_part(Ir, I1, Tr, Isc, t_min, i_tol, t_tol, t_tol_f, curve_type)
        # Lower curve
        Ir = 'd.i_r*' + In
        Tr = 'd.t_r'
        i_tol = '-d.tol_ir_m'
        t_tol = '-d.tol_tr_m'
        t_tol_f = '-d.tol_trf_m'
        t_min = SHORTEST_TRIP_TIME
        I1 = '(100-d.tol_ir_m)/100*' + Ir
        curve_type = PROT_LOWER
        curve_l = _thermal_part(Ir, I1, Tr, Isc, t_min, i_tol, t_tol, t_tol_f, curve_type)
        
        parameters = {'head_t'  : ['Thermal protection', '', '', None, '', 'heading'],
                    'curve_l'   : ['Thermal trip curve', '', 'IEC_S_INV_3.0', long_trip_curves, '', 'str', True, curves_default_values_dict],
                    'i_r'       : ['Ir', xIn, 1, None, 'Thermal protection pickup current'],
                    't_r'       : ['Tr', '', 1, None, 'Time multiplier setting: TMS for IEC curves, time dial TD for IEEE and US curves (applied as TD/7)'],
                    'k_iec'     : ['k', '', 800, None, '', 'float', False],
                    'c_iec'     : ['c', '', 0, None, '', 'float', False],
                    'alpha_iec' : ['alpha', '', 2, None, '', 'float', False],
                    'ir_i2t'    : ['Ir i2t', 'xIr', 6, None, '', 'float', False],
                    'tr_i2t'    : ['Tr i2t', 's', 16, None, 'Operation time @ Ir i2t', 'float', False],
                    't_min'     : ['Tmin', 's', 0.1, None, 'Minimum trip time'],
                    'tol_ir_p'  : ['Ir tol (+)', '%', 10, None, 'Current pickup tolerance (+)', [1,0,None]],
                    'tol_ir_m'  : ['Ir tol (-)', '%', 10, None, 'Current pickup tolerance (-)', [1,0,99]],
                    'tol_tr_p'  : ['Tr tol (+)', '%', 10, None, 'Time delay tolerance (+)', [1,0,None]],
                    'tol_tr_m'  : ['Tr tol (-)', '%', 10, None, 'Time delay tolerance (-)', [1,0,99]],
                    'tol_trf_p' : ['Tr tol fixed (+)', 's', 0, None, 'Time delay tolerance fixed (+)', [3,0,None]],
                    'tol_trf_m' : ['Tr tol fixed (-)', 's', 0, None, 'Time delay tolerance fixed (-)', [3,0,None]]}
        curves = {'curve_u': curve_u, 'curve_l': curve_l}

    elif protection_type in ('Magnetic',):
        select_expr_list = ['d.i_i_on is False and d.i2t_on is False',
                            'd.i_i_on is True and d.i2t_on is False',
                            'd.i_i_on is False and d.i2t_on is True',
                            'd.i_i_on is True and d.i2t_on is True']
        
        def get_curves(Im, Tm, Ii, Ti, i2t_tol):
            T_conv = 1e5
            k_I2T = '((d.i_i2t)**2)*d.t_i2t'
            # M
            curve1 = [('point', Im, T_conv),
                        ('point', Im, Tm),
                        ('point', Isc, Tm),]
            # M, I
            curve2 = [('point', Im, T_conv),
                        ('point', Im, Tm),
                        ('point', Ii, Tm),
                        ('point', Ii, Ti),
                        ('point', Isc, Ti),]
            # M, I2t
            curve3 = [('point', Im, T_conv),
                        ('I2T', i2t_tol, In, Im, Isc, Tm, 50, k_I2T, 2),
                        ('point', Isc, Tm),]
            # M, I, I2t
            curve4 = [('point', Im, T_conv),
                        ('I2T', i2t_tol, In, Im, Ii, Tm, 50, k_I2T, 2),
                        ('point', Ii, Tm),
                        ('point', Ii, Ti),
                        ('point', Isc, Ti),]
            return curve1, curve2, curve3, curve4

        # Upper curves
        Im = '(d.i_m*(100+d.tol_im_p)/100)*' + In
        Tm = 'max(d.t_m*(100+d.tol_tm_p)/100, d.t_m+d.tol_tmf_p)'
        Ii = '(d.i_i*(100+d.tol_ii_p)/100)*' + In
        Ti = 'd.t_i_p'
        i2t_tol = '(100+d.tol_m_i2t_p)/100'
        curve_u1, curve_u2, curve_u3, curve_u4 = get_curves(Im, Tm, Ii, Ti, i2t_tol)
        # Lower curves
        Im = '(d.i_m*(100-d.tol_im_m)/100)*' + In
        Tm = 'max(%s, min(d.t_m*(100-d.tol_tm_m)/100, d.t_m-d.tol_tmf_m))' % SHORTEST_TRIP_TIME
        Ii = '(d.i_i*(100-d.tol_ii_m)/100)*' + In
        Ti = 'd.t_i_m'
        i2t_tol = '(100-d.tol_m_i2t_m)/100'
        curve_l1, curve_l2, curve_l3, curve_l4 = get_curves(Im, Tm, Ii, Ti, i2t_tol)

        parameters = {  'head_m'        : ['Magnetic protection', '', '', None, '', 'heading'],
                        'i_m'           : ['Im', xIn, 10, None, 'Magnetic pickup current'],
                        't_m'           : ['Tm', 's', 0.1, None, 'Magnetic trip time delay'],
                        'tol_im_p'      : ['Im tol (+)', '%', 10, None, 'Current pickup tolerance (+)', [1,0,None]],
                        'tol_im_m'      : ['Im tol (-)', '%', 10, None, 'Current pickup tolerance (-)', [1,0,99]],
                        'tol_tm_p'      : ['Tm tol (+)', '%', 20, None, 'Time delay tolerance % (+)', [1,0,None]],
                        'tol_tm_m'      : ['Tm tol (-)', '%', 20, None, 'Time delay tolerance % (-)', [1,0,99]],
                        'tol_tmf_p'     : ['Tm tol fixed (+)', 's', 0, None, 'Time delay tolerance fixed (+)', [3,0,None]],
                        'tol_tmf_m'     : ['Tm tol fixed (-)', 's', 0, None, 'Time delay tolerance fixed (-)', [3,0,None]],
                        
                        'head_i2t'      : ['I2t protection', '', '', None, '', 'heading'],
                        'i2t_on'        : ['Enable I2t protection', '', False, [True, False], '', 'bool', True, i2t_default_values_dict],
                        'i_i2t'         : ['I i2t', xIn, 10, None, '', 'float', False],
                        't_i2t'         : ['T i2t', 's', 0.1, None, 'Operation time @ I i2t', 'float', False],
                        'tol_m_i2t_p'  : ['Tm (I2t) tol (+)', '%', 20, None, 'Time delay tolerance (+)', [1,0,None], False],
                        'tol_m_i2t_m'  : ['Tm (I2t) tol (-)', '%', 20, None, 'Time delay tolerance (-)', [1,0,99], False],
                        
                        'head_i'        : ['Instantaneous protection', '', '', None, '', 'heading'],
                        'i_i_on'        : ['Enable instantaneous protection', '', False, [True, False], '', 'bool', True, ii_default_values_dict],
                        'i_i'           : ['Ii', xIn, 15, None, 'Instantaneous pickup current', 'float', False],
                        't_i_p'         : ['Ti (max)', 's', 0.02, None, 'Instantaneous trip time delay (max)', 'float', False],
                        't_i_m'         : ['Ti (min)', 's', 0.001, None, 'Instantaneous trip time delay (min)', 'float', False],
                        'tol_ii_p'      : ['Ii tol (+)', '%', 20, None, 'Current pickup tolerance (+)', [1,0,None], False],
                        'tol_ii_m'      : ['Ii tol (-)', '%', 20, None, 'Current pickup tolerance (-)', [1,0,99], False]}
        curves = {'select_expr_list': select_expr_list,
                    'curve_u1': curve_u1, 'curve_l1': curve_l1,
                    'curve_u2': curve_u2, 'curve_l2': curve_l2,
                    'curve_u3': curve_u3, 'curve_l3': curve_l3,
                    'curve_u4': curve_u4, 'curve_l4': curve_l4,}

    elif protection_type in ('Thermal Magnetic',):

        def get_curves(Ir, I1, Tr, Im, Tm, i_tol, t_tol, t_tol_f, curve_type):
            thermal = _thermal_part(Ir, I1, Tr, Im, Tm, i_tol, t_tol, t_tol_f, curve_type, conventional_time)
            return [*thermal, ('point', Im, Tm), ('point', Isc, Tm)]
        
        # Upper curve
        Ir = 'd.i_r*' + In
        I1 = 'd.i_f*d.i_r*' + In
        Tr = 'd.t_r'
        Im = '(d.i_m*(100+d.tol_im_p)/100)*' + In
        Tm = 'max(d.t_m*(100+d.tol_tm_p)/100, d.t_m+d.tol_tmf_p)'
        i_tol = 'd.i_f*100-100'
        t_tol = 'd.tol_tr_p'
        t_tol_f = 'd.tol_trf_p'
        curve_type = PROT_UPPER
        curve_u = get_curves(Ir, I1, Tr, Im, Tm, i_tol, t_tol, t_tol_f, curve_type)
        # Lower curve
        Ir = 'd.i_r*' + In
        I1 = 'd.i_nf*d.i_r*' + In
        Tr = 'd.t_r'
        Im = '(d.i_m*(100-d.tol_im_m)/100)*' + In
        Tm = 'max(%s, min(d.t_m*(100-d.tol_tm_m)/100, d.t_m-d.tol_tmf_m))' % SHORTEST_TRIP_TIME
        i_tol = 'd.i_nf*100-100'
        t_tol = '-d.tol_tr_m'
        t_tol_f = '-d.tol_trf_m'
        curve_type = PROT_LOWER
        curve_l = get_curves(Ir, I1, Tr, Im, Tm, i_tol, t_tol, t_tol_f, curve_type)
        
        parameters = {'head_t'  : ['Thermal protection', '', '', None, '', 'heading'],
                    'curve_l'   : ['Thermal trip curve', '', 'IEC', long_trip_curves, '', 'str', True, curves_default_values_dict],
                    'i_r'       : ['Ir', xIn, 1, None, 'Thermal protection pickup current'],
                    'i_nf'      : ['Inf', 'xIr', 1.05, None, 'Conventional non-tripping current'],
                    'i_f'       : ['If', 'xIr', 1.3, None, 'Conventional tripping current'],
                    't_r'       : ['Tr', '', 1, None, 'Time multiplier setting: TMS for IEC curves, time dial TD for IEEE and US curves (applied as TD/7)'],
                    'k_iec'     : ['k', '', 800, None, '', 'float', True],
                    'c_iec'     : ['c', '', 0, None, '', 'float', True],
                    'alpha_iec' : ['alpha', '', 2, None, '', 'float', True],
                    'ir_i2t'    : ['Ir i2t', 'xIr', 6, None, '', 'float', False],
                    'tr_i2t'    : ['Tr i2t', 's', 16, None, 'Operation time @ Ir i2t', 'float', False],
                    'tol_tr_p'  : ['Tr tol (+)', '%', 50, None, 'Time delay tolerance (+)', [1,0,None]],
                    'tol_tr_m'  : ['Tr tol (-)', '%', 50, None, 'Time delay tolerance (-)', [1,0,99]],
                    'tol_trf_p' : ['Tr tol fixed (+)', 's', 0, None, 'Time delay tolerance fixed (+)', [3,0,None]],
                    'tol_trf_m' : ['Tr tol fixed (-)', 's', 0, None, 'Time delay tolerance fixed (-)', [3,0,None]],
                    
                    'head_m'        : ['Magnetic protection', '', '', None, '', 'heading'],
                    'i_m'           : ['Im', xIn, 10, None, 'Magnetic pickup current'],
                    't_m'           : ['Tm', 's', 0.02, None, 'Magnetic trip time delay'],
                    'tol_im_p'      : ['Im tol (+)', '%', 20, None, 'Current pickup tolerance (+)', [1,0,None]],
                    'tol_im_m'      : ['Im tol (-)', '%', 20, None, 'Current pickup tolerance (-)', [1,0,99]],
                    'tol_tm_p'      : ['Tm tol (+)', '%', 0, None, 'Time delay tolerance % (+)', [1,0,None]],
                    'tol_tm_m'      : ['Tm tol (-)', '%', 0, None, 'Time delay tolerance % (-)', [1,0,99]],
                    'tol_tmf_p'     : ['Tm tol fixed (+)', 's', 0, None, 'Time delay tolerance fixed (+)', [3,0,None]],
                    'tol_tmf_m'     : ['Tm tol fixed (-)', 's', 0.019, None, 'Time delay tolerance fixed (-)', [3,0,None]],}
        curves = {'curve_u': curve_u, 'curve_l': curve_l}

    elif protection_type in ('Microprocessor',):
        select_expr_list = ['d.i_i_on is False and d.i2t_on is False',
                            'd.i_i_on is True and d.i2t_on is False',
                            'd.i_i_on is False and d.i2t_on is True',
                            'd.i_i_on is True and d.i2t_on is True']
        
        def get_curves(Ir, I1, Tr, Im, Tm, Ii, Ti, i_tol, t_tol, t_tol_f, curve_type, i2t_tol):
            k_I2T = '((d.i_i2t)**2)*d.t_i2t'
            thermal = _thermal_part(Ir, I1, Tr, Im, Tm, i_tol, t_tol, t_tol_f, curve_type, conventional_time)
            # M
            curve1 = [*thermal,
                        ('point', Im, Tm),
                        ('point', Isc, Tm),]
            # M, I
            curve2 = [*thermal,
                        ('point', Im, Tm),
                        ('point', Ii, Tm),
                        ('point', Ii, Ti),
                        ('point', Isc, Ti),]
            # M, I2t
            curve3 = [*thermal,
                        ('I2T', i2t_tol, Ir, Im, Isc, Tm, 100, k_I2T, 2),
                        ('point', Isc, Tm),]
            # M, I, I2t
            curve4 = [*thermal,
                        ('I2T', i2t_tol, Ir, Im, Ii, Tm, 100, k_I2T, 2),
                        ('point', Ii, Tm),
                        ('point', Ii, Ti),
                        ('point', Isc, Ti),]
            return curve1, curve2, curve3, curve4
        
        # Upper curves
        Ir = 'd.i_r*' + In
        I1 = 'd.i_f*d.i_r*' + In
        Tr = 'd.t_r'
        Im = '(d.i_m*(100+d.tol_im_p)/100)*' + Ir
        Tm = 'max(d.t_m*(100+d.tol_tm_p)/100, d.t_m+d.tol_tmf_p)'
        Ii = '(d.i_i*(100+d.tol_ii_p)/100)*' + In
        Ti = 'd.t_i_p'
        i_tol = 'd.i_f*100-100'
        t_tol = 'd.tol_tr_p'
        t_tol_f = 'd.tol_trf_p'
        curve_type = PROT_UPPER
        i2t_tol = '(100+d.tol_m_i2t_p)/100'
        curve_u1, curve_u2, curve_u3, curve_u4 = get_curves(Ir, I1, Tr, Im, Tm, Ii, Ti, i_tol, t_tol, t_tol_f, curve_type, i2t_tol)
        # Lower curves
        Ir = 'd.i_r*' + In
        I1 = 'd.i_nf*d.i_r*' + In
        Tr = 'd.t_r'
        Im = '(d.i_m*(100-d.tol_im_m)/100)*' + Ir
        Tm = 'max(%s, min(d.t_m*(100-d.tol_tm_m)/100, d.t_m-d.tol_tmf_m))' % SHORTEST_TRIP_TIME
        Ii = '(d.i_i*(100-d.tol_ii_m)/100)*' + In
        Ti = 'd.t_i_m'
        i_tol = 'd.i_nf*100-100'
        t_tol = '-d.tol_tr_m'
        t_tol_f = '-d.tol_trf_m'
        curve_type = PROT_LOWER
        i2t_tol = '(100-d.tol_m_i2t_m)/100'
        curve_l1, curve_l2, curve_l3, curve_l4 = get_curves(Ir, I1, Tr, Im, Tm, Ii, Ti, i_tol, t_tol, t_tol_f, curve_type, i2t_tol)

        parameters = {  'head_l'    : ['Long time protection', '', '', None, '', 'heading'],
                        'curve_l'   : ['Long time trip curve', '', 'I2T', long_trip_curves, '', 'str', True, curves_default_values_dict],
                        'i_r'       : ['Ir', xIn, 1, None, 'Thermal protection pickup current'],
                        'i_nf'      : ['Inf', 'xIr', 1.05, None, 'Conventional non-tripping current'],
                        'i_f'       : ['If', 'xIr', 1.3, None, 'Conventional tripping current'],
                        't_r'       : ['Tr', '', 1, None, 'Time multiplier setting: TMS for IEC curves, time dial TD for IEEE and US curves (applied as TD/7)'],
                        'k_iec'     : ['k', '', 800, None, '', 'float', False],
                        'c_iec'     : ['c', '', 0, None, '', 'float', False],
                        'alpha_iec' : ['alpha', '', 2, None, '', 'float', False],
                        'ir_i2t'    : ['Ir i2t', 'xIr', 6, None, '', 'float', True],
                        'tr_i2t'    : ['Tr i2t', 's', 16, None, 'Operation time @ Ir i2t', 'float', True],
                        'tol_tr_p'  : ['Tr tol (+)', '%', 20, None, 'Time delay tolerance (+)', [1,0,None]],
                        'tol_tr_m'  : ['Tr tol (-)', '%', 20, None, 'Time delay tolerance (-)', [1,0,99]],
                        'tol_trf_p' : ['Tr tol fixed (+)', 's', 0, None, 'Time delay tolerance fixed (+)', [3,0,None]],
                        'tol_trf_m' : ['Tr tol fixed (-)', 's', 0, None, 'Time delay tolerance fixed (-)', [3,0,None]],

                        'head_s'        : ['Short time protection', '', '', None, '', 'heading'],
                        'i_m'           : ['Isd', 'xIr', 8, None, 'Short time pickup current'],
                        't_m'           : ['Tsd', 's', 0.1, None, 'Short time time delay'],
                        'tol_im_p'      : ['Isd tol (+)', '%', 10, None, 'Current pickup tolerance (+)', [1,0,None]],
                        'tol_im_m'      : ['Isd tol (-)', '%', 10, None, 'Current pickup tolerance (-)', [1,0,99]],
                        'tol_tm_p'      : ['Tsd tol (+)', '%', 20, None, 'Time delay tolerance % (+)', [1,0,None]],
                        'tol_tm_m'      : ['Tsd tol (-)', '%', 20, None, 'Time delay tolerance % (-)', [1,0,99]],
                        'tol_tmf_p'     : ['Tsd tol fixed (+)', 's', 0, None, 'Time delay tolerance fixed (+)', [3,0,None]],
                        'tol_tmf_m'     : ['Tsd tol fixed (-)', 's', 0, None, 'Time delay tolerance fixed (-)', [3,0,None]],
                        
                        'i2t_on'        : ['Enable I2t protection', '', False, [True, False], '', 'bool', True, i2t_default_values_dict],
                        'i_i2t'         : ['I i2t', 'xIr', 10, None, '', 'float', False],
                        't_i2t'         : ['T i2t', 's', 0.1, None, 'Operation time @ I i2t', 'float', False],
                        'tol_m_i2t_p'  : ['Tm (I2t) tol (+)', '%', 20, None, 'Time delay tolerance (+)', [1,0,None], False],
                        'tol_m_i2t_m'  : ['Tm (I2t) tol (-)', '%', 20, None, 'Time delay tolerance (-)', [1,0,99], False],
                        
                        'head_i'        : ['Instantaneous protection', '', '', None, '', 'heading'],
                        'i_i_on'        : ['Enable instantaneous protection', '', False, [True, False], '', 'bool', True, ii_default_values_dict],
                        'i_i'           : ['Ii', xIn, 15, None, 'Instantaneous pickup current', 'float', False],
                        't_i_p'         : ['Ti (max)', 's', 0.02, None, 'Instantaneous trip time delay (max)', 'float', False],
                        't_i_m'         : ['Ti (min)', 's', 0.001, None, 'Instantaneous trip time delay (min)', 'float', False],
                        'tol_ii_p'      : ['Ii tol (+)', '%', 20, None, 'Current pickup tolerance (+)', [1,0,None], False],
                        'tol_ii_m'      : ['Ii tol (-)', '%', 20, None, 'Current pickup tolerance (-)', [1,0,99], False]
                        }

        curves = {'select_expr_list': select_expr_list,
                    'curve_u1': curve_u1, 'curve_l1': curve_l1,
                    'curve_u2': curve_u2, 'curve_l2': curve_l2,
                    'curve_u3': curve_u3, 'curve_l3': curve_l3,
                    'curve_u4': curve_u4, 'curve_l4': curve_l4,}
    
    return parameters, curves

def get_thermal_protection_models(prot_class, magnetic=False):
    """``(parameters, curves)`` of an overload relay of a motor, by its trip class"""
    # At 1.2 times the setting the relay trips within 2 h (IEC 60947-4-1)
    T_conv_u = 7200
    curves = {}
    parameters = dict()

    # Thermal trip curves
    # trip_curves = ['Class 10A', 'Class 10', 'Class 20', 'Class 30']
    tms_dict = {'Class 10A': [93,355],
                'Class 10': [186,355],
                'Class 20': [279,710],
                'Class 30': [418.5,1065]}

    # Instantaneous trip constants
    ii_default_values_dict = {  True    : {'i_i': 13, 't_i_p': 0.02, 't_i_m': 0.001, 'tol_ii_p': 20, 'tol_ii_m': 20}, 
                                False   : {'i_i': None, 't_i_p': None, 't_i_m': None, 'tol_ii_p': None, 'tol_ii_m': None}}
        
    In = 'f.In'
    xIn = 'xIn'
    Isc = '1000*f.Isc'

    if magnetic is False:

        def get_curves(Ir, Tr, t_min, start=()):
            T_conv = '1e5'
            curve = [   ('point', Ir, T_conv),
                        *(('point', Ir, t) for t in start),
                        ('THERMAL', Tr, Ir, Ir + '*1.05', Isc, t_min, 100)]
            return curve
        
        # Upper curve
        Ir = '1.2*d.i_r*' + In
        Tr = tms_dict[prot_class][1]
        t_min = 'd.t_min'
        curve_u = get_curves(Ir, Tr, t_min, (T_conv_u,))
        # Lower curve
        Ir = '1.05*d.i_r*' + In
        Tr = tms_dict[prot_class][0]
        t_min = SHORTEST_TRIP_TIME
        curve_l = get_curves(Ir, Tr, t_min)
        
        parameters = {'head_t'  : ['Thermal protection', '', '', None, '', 'heading'],
                    'i_r'       : ['Ir', xIn, 1, None, 'Thermal protection pickup current'],
                    't_min'     : ['Tmin', 's', 0.1, None, 'Minimum trip time']}
        curves = {'curve_u': curve_u, 'curve_l': curve_l}
    
    elif magnetic is True:
        select_expr_list = ['d.i_i_on is False',
                            'd.i_i_on is True']

        def get_curves(Ir, Tr, t_min, Ii, Ti, start=()):
            T_conv = '1e5'
            start = [('point', Ir, T_conv), *(('point', Ir, t) for t in start)]
            curve1 = [   *start,
                        ('THERMAL', Tr, Ir, Ir + '*1.01', Isc, t_min, 100)]
            curve2 = [   *start,
                        ('THERMAL', Tr, Ir, Ir + '*1.01', Ii, Ti, 100),
                        ('point', Ii, Ti),
                        ('point', Isc, Ti)]
            return curve1, curve2
        
        # Upper curve
        Ir = '1.2*d.i_r*' + In
        Tr = tms_dict[prot_class][1]
        t_min = 'd.t_min'
        Ii = '(d.i_i*(100+d.tol_ii_p)/100)*' + In
        Ti = 'd.t_i_p'
        curve_u1, curve_u2 = get_curves(Ir, Tr, t_min, Ii, Ti, (T_conv_u,))
        # Lower curve
        Ir = '1.05*d.i_r*' + In
        Tr = tms_dict[prot_class][0]
        t_min = SHORTEST_TRIP_TIME
        Ii = '(d.i_i*(100-d.tol_ii_m)/100)*' + In
        Ti = 'd.t_i_m'
        curve_l1, curve_l2 = get_curves(Ir, Tr, t_min, Ii, Ti)
        
        parameters = {'head_t'  : ['Thermal protection', '', '', None, '', 'heading'],
                    'i_r'       : ['Ir', xIn, 1, None, 'Thermal protection pickup current'],
                    't_min'     : ['Tmin', 's', 0.1, None, 'Minimum trip time'],
                    'head_i'        : ['Instantaneous protection', '', '', None, '', 'heading'],
                    'i_i_on'        : ['Enable instantaneous protection', '', False, [True, False], '', 'bool', True, ii_default_values_dict],
                    'i_i'           : ['Ii', xIn, 13, None, 'Instantaneous pickup current', 'float', False],
                    't_i_p'         : ['Ti (max)', 's', 0.02, None, 'Instantaneous trip time delay (max)', 'float', False],
                    't_i_m'         : ['Ti (min)', 's', 0.001, None, 'Instantaneous trip time delay (min)', 'float', False],
                    'tol_ii_p'      : ['Ii tol (+)', '%', 20, None, 'Current pickup tolerance (+)', [1,0,None], False],
                    'tol_ii_m'      : ['Ii tol (-)', '%', 20, None, 'Current pickup tolerance (-)', [1,0,99], False]}
        
        curves = {'select_expr_list': select_expr_list,
                    'curve_u1': curve_u1, 'curve_l1': curve_l1,
                    'curve_u2': curve_u2, 'curve_l2': curve_l2}
        
    return parameters, curves
