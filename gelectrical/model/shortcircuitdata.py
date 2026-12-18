# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Short-circuit data of a protection device: the ``let_through`` block of
its line protection curve file (ADR 0059).

A library curve file (``pcurve_l``) may carry, beside the trip curves, the
maker's short-circuit data of the device::

    "let_through": {
        "version": 1,
        "source": "Catalogue, edition and page",
        "limiting": true,             # the device limits the current
        "icw": {"ka": 50, "t_s": 1},  # short-time withstand, or null
        "ii_min": null,               # lowest instantaneous trip (kA rms), or null
        "charts": [
            {"in_a": [20, 25, 32],        # ratings the chart covers (A)
             "un_kv": [0.38, 0.415],      # chart voltage: value, [low, high] or null (any)
             "i2t": [[1, 2500], ...],     # [prospective kA rms, let-through A²s]
             "ipk": [[1, 1.4], ...],      # [prospective kA rms, cut-off peak kA]
             "i2t_prearc": 1200}          # fuses: minimum pre-arcing A²s
        ]
    }

The block travels with the curve file: applying a library item copies the
whole file into the element, so nothing else stores or links it. One file
often serves every rating of a series, so each chart lists the ratings it
covers and the chart is picked by the element's rating and the system
voltage.

A ``null`` value in a chart is a placeholder (data still to be entered): a
chart quantity with a placeholder is treated as not given.

This module only reads the data. The checks that use it are in
``model/selectivity.py``.
"""

import math

LET_THROUGH_VERSION = 1
# A chart for a lower voltage may be used up to this fraction below the
# system voltage (let-through rises with voltage, so it is marked)
LOWER_VOLTAGE_TOLERANCE = 0.05
# Relative tolerance of a voltage or rating match
MATCH_TOLERANCE = 1e-6

_BLOCK_KEYS = {'version', 'source', 'limiting', 'icw', 'ii_min', 'charts'}
_CHART_KEYS = {'in_a', 'un_kv', 'i2t', 'ipk', 'i2t_prearc'}


# Validation

def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_points(points, where, errors):
    """Points are ``[[kA, value], ...]`` with rising, positive currents; a
    value may be null (placeholder)"""
    if not isinstance(points, list):
        errors.append('%s must be a list of [kA, value] points' % where)
        return
    last = 0
    for index, point in enumerate(points):
        if not (isinstance(point, (list, tuple)) and len(point) == 2):
            errors.append('%s point %d must be [kA, value]' % (where, index + 1))
            continue
        current, value = point
        if not _is_number(current) or current <= 0:
            errors.append('%s point %d: the current must be a positive number' % (where, index + 1))
            continue
        if current <= last:
            errors.append('%s point %d: currents must rise from point to point' % (where, index + 1))
        last = current
        if value is not None and (not _is_number(value) or value <= 0):
            errors.append('%s point %d: the value must be a positive number or null' % (where, index + 1))


def validate_let_through(block):
    """List of problems of a ``let_through`` block (empty when valid)"""
    errors = []
    if not isinstance(block, dict):
        return ['The let-through data must be an object']
    unknown = set(block) - _BLOCK_KEYS
    if unknown:
        errors.append('Unknown let-through keys: %s' % ', '.join(sorted(unknown)))
    if block.get('version') != LET_THROUGH_VERSION:
        errors.append('Let-through data version must be %d' % LET_THROUGH_VERSION)
    if 'source' in block and not isinstance(block['source'], str):
        errors.append('The source must be text')
    if not isinstance(block.get('limiting'), bool):
        errors.append('"limiting" must be true or false')
    icw = block.get('icw')
    if icw is not None:
        if not isinstance(icw, dict) or set(icw) - {'ka', 't_s'}:
            errors.append('"icw" must be {"ka": value, "t_s": value} or null')
        else:
            for key in ('ka', 't_s'):
                if icw.get(key) is not None and (not _is_number(icw[key]) or icw[key] <= 0):
                    errors.append('icw %s must be a positive number or null' % key)
    ii_min = block.get('ii_min')
    if ii_min is not None and (not _is_number(ii_min) or ii_min <= 0):
        errors.append('"ii_min" must be a positive number (kA) or null')
    charts = block.get('charts', [])
    if not isinstance(charts, list):
        errors.append('"charts" must be a list')
        charts = []
    for number, chart in enumerate(charts, 1):
        where = 'Chart %d' % number
        if not isinstance(chart, dict):
            errors.append('%s must be an object' % where)
            continue
        unknown = set(chart) - _CHART_KEYS
        if unknown:
            errors.append('%s: unknown keys %s' % (where, ', '.join(sorted(unknown))))
        in_a = chart.get('in_a')
        if not (isinstance(in_a, list) and in_a and all(_is_number(x) and x > 0 for x in in_a)):
            errors.append('%s: "in_a" must list the ratings (A) it covers' % where)
        un_kv = chart.get('un_kv')
        if un_kv is not None:
            if _is_number(un_kv):
                if un_kv <= 0:
                    errors.append('%s: "un_kv" must be positive' % where)
            elif not (isinstance(un_kv, list) and len(un_kv) == 2 and all(_is_number(x) and x > 0 for x in un_kv)
                      and un_kv[0] <= un_kv[1]):
                errors.append('%s: "un_kv" must be a voltage, a [low, high] range or null' % where)
        for key in ('i2t', 'ipk'):
            if key in chart:
                _check_points(chart[key], '%s %s' % (where, key), errors)
        prearc = chart.get('i2t_prearc')
        if prearc is not None and (not _is_number(prearc) or prearc <= 0):
            errors.append('%s: "i2t_prearc" must be a positive number (A²s) or null' % where)
    return errors


# Chart choice

def chart_voltage_range(un_kv):
    """``(low, high)`` kV of a chart, or None for a chart valid at any voltage"""
    if un_kv is None:
        return None
    if isinstance(un_kv, (list, tuple)):
        return float(un_kv[0]), float(un_kv[1])
    return float(un_kv), float(un_kv)


def _covers_rating(chart, in_a):
    return any(abs(rating - in_a) <= MATCH_TOLERANCE*max(1, in_a) for rating in chart.get('in_a') or [])


def select_chart(charts, in_a, un_kv):
    """Chart of ``charts`` for the rating ``in_a`` (A) at the system voltage
    ``un_kv`` (kV). Returns ``(chart, note)``; ``note`` is None unless a
    chart for a lower voltage is used.

    Order (ADR 0059 §2): a chart covering the voltage; else the next higher
    voltage (let-through rises with voltage, so the result stays on the safe
    side); else a lower voltage within 5 %, marked in the results."""
    candidates = [chart for chart in charts if isinstance(chart, dict) and _covers_rating(chart, in_a)]
    if not candidates:
        return None, None
    if not un_kv or un_kv <= 0:
        # No system voltage: only a chart valid at any voltage can be used
        for chart in candidates:
            if chart_voltage_range(chart.get('un_kv')) is None:
                return chart, None
        return None, None
    tol = MATCH_TOLERANCE*un_kv
    # Step 1: a chart that covers the voltage (or any voltage)
    for chart in candidates:
        span = chart_voltage_range(chart.get('un_kv'))
        if span is None or span[0] - tol <= un_kv <= span[1] + tol:
            return chart, None
    # Step 2: the nearest higher voltage
    higher = [(chart_voltage_range(c.get('un_kv'))[0], index, c) for index, c in enumerate(candidates)
              if chart_voltage_range(c.get('un_kv'))[0] > un_kv]
    if higher:
        return min(higher)[2], None
    # Step 3: the nearest lower voltage within the tolerance, marked
    lower = [(chart_voltage_range(c.get('un_kv'))[1], index, c) for index, c in enumerate(candidates)]
    high, _index, chart = max(lower)
    if high >= un_kv*(1 - LOWER_VOLTAGE_TOLERANCE) - tol:
        note = '%g V chart used at %g V' % (round(high*1000, 3), round(un_kv*1000, 3))
        return chart, note
    return None, None


def log_interpolate(points, i_ka):
    """Value of ``points`` (``[[kA, value], ...]``) at ``i_ka``, interpolated
    on log-log axes. None outside the points (nothing is guessed beyond the
    chart) or where a neighbouring value is a placeholder."""
    if not points or i_ka is None or i_ka <= 0:
        return None
    # A chart point itself
    for current, value in points:
        if current == i_ka:
            return None if value is None else float(value)
    # Between two points
    for (i0, v0), (i1, v1) in zip(points, points[1:]):
        if i0 < i_ka < i1:
            if v0 is None or v1 is None:
                return None
            fraction = math.log(i_ka/i0)/math.log(i1/i0)
            return math.exp(math.log(v0) + fraction*(math.log(v1) - math.log(v0)))
    return None


def _given_points(points):
    """True if ``points`` has at least one point with a value"""
    return bool(points) and any(value is not None for _current, value in points)


class ShortCircuitData:
    """Short-circuit data of one device at its rating and system voltage.

    ``block`` is the ``let_through`` block, ``in_a`` the rated current (A)
    and ``un_kv`` the system voltage at the device (kV). Currents are kA
    rms prospective at the device, I²t is A²s, peaks are kA."""

    def __init__(self, block, in_a, un_kv):
        self.block = block
        self.source = block.get('source', '')
        self.limiting = bool(block.get('limiting'))
        icw = block.get('icw') or {}
        self.icw_ka = icw.get('ka')
        self.icw_t_s = icw.get('t_s') or 1
        self.ii_min_ka = block.get('ii_min')
        self.chart, self.note = select_chart(block.get('charts') or [], in_a, un_kv)

    @property
    def has_i2t(self):
        """The device limits the current and the chart gives let-through I²t"""
        return self.limiting and self.chart is not None and _given_points(self.chart.get('i2t'))

    @property
    def has_ipk(self):
        """The device limits the current and the chart gives cut-off peaks"""
        return self.limiting and self.chart is not None and _given_points(self.chart.get('ipk'))

    def i2t(self, i_ka):
        """Let-through (operating) I²t in A²s at ``i_ka`` prospective, or None"""
        if not self.has_i2t:
            return None
        return log_interpolate(self.chart['i2t'], i_ka)

    def ipk(self, i_ka):
        """Cut-off peak current in kA at ``i_ka`` prospective, or None"""
        if not self.has_ipk:
            return None
        return log_interpolate(self.chart['ipk'], i_ka)

    @property
    def i2t_prearc(self):
        """Minimum pre-arcing I²t of a fuse in A²s, or None"""
        if self.chart is None:
            return None
        value = self.chart.get('i2t_prearc')
        return float(value) if _is_number(value) and value > 0 else None


def let_through_block(element):
    """The ``let_through`` block of an element's line protection curve, or
    the one the element builds itself (generic gG fuses: the IEC 60269-1
    pre-arcing I²t), or None"""
    field = element.fields.get('pcurve_l') if hasattr(element, 'fields') else None
    value = field.get('value') if isinstance(field, dict) else None
    block = value.get('let_through') if isinstance(value, dict) else None
    if block is None:
        generic = getattr(element, 'generic_let_through', None)
        block = generic() if callable(generic) else None
    if block is None or validate_let_through(block):
        return None
    return block


def device_sc_data(element, un_kv):
    """``ShortCircuitData`` of a protection element at the system voltage
    ``un_kv`` (kV), or None without data"""
    block = let_through_block(element)
    if block is None:
        return None
    try:
        in_a = float(element.fields['In']['value'])
    except (KeyError, TypeError, ValueError):
        return None
    return ShortCircuitData(block, in_a, un_kv)
