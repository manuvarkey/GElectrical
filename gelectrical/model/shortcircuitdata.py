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
             "i2t_prearc": 1200,          # fuses: minimum pre-arcing A²s
             "i2t_operating": 5750,       # fuses: maximum operating A²s
             "i2t_max_by_icn": [[6, 35000], ...]}  # MCBs: [Icn kA, maximum A²s]
        ]
    }

The block travels with the curve file: applying a library item copies the
whole file into the element, so nothing else stores or links it. One file
often serves every rating of a series, so each chart lists the ratings it
covers and the chart is picked by the element's rating and the system
voltage.

A ``null`` value in a chart is a placeholder (data still to be entered): a
chart quantity with a placeholder is treated as not given.

Besides the maker's charts (ADR 0059 addendum A1 to A7):

- ``i2t_max_by_icn`` holds the EN 60898-1 energy class limits of an MCB:
  one row per rated short-circuit capacity Icn. The row equal to the
  breaker's own Icn gives a flat I²t at every current up to Icn; there is
  no interpolation between rows.
- ``i2t_operating`` is the maximum operating I²t of a fuse, a constant
  over its current-limiting range (from the start of its cut-off chart, or
  else from where Ik² x 0.01 s reaches it, up to its breaking capacity).
  As a downstream device the fuse lets this through; a breaker lets
  through its ``i2t`` chart value.
- A fuse with a cut-off chart and still no pre-arcing I²t gets one derived
  at run time from the chart (IEC 60269-1 Annex C). Derived values are
  never written to files, and are marked as derived.
- Every let-through value used in a check is limited to the prospective
  value (``*_limited`` methods): a device cannot let through more than the
  fault itself.

This module only reads the data. The checks that use it are in
``model/selectivity.py`` and ``model/letthrough.py``.
"""

import math

LET_THROUGH_VERSION = 1
# Half a cycle of the network (s). A device limits the current only if it clears the fault
# within this time. So the maker's let-through data describes it up to this time, and its trip
# curve above. The trip curves of the makers end at this time, for 60 Hz too.
HALF_CYCLE = 0.01
# From this time (s) on, the DC part of a fault current no longer counts for the heating of a
# conductor (IEC 60364-4-43 434.5.2). An overlap of two trip curves below it can still be selective.
CURVE_TIME_LIMIT = 0.1
# A chart for a lower voltage may be used up to this fraction below the
# system voltage (let-through rises with voltage, so it is marked)
LOWER_VOLTAGE_TOLERANCE = 0.05
# Relative tolerance of a voltage or rating match
MATCH_TOLERANCE = 1e-6

_BLOCK_KEYS = {'version', 'source', 'limiting', 'icw', 'ii_min', 'charts'}
_CHART_KEYS = {'in_a', 'un_kv', 'i2t', 'ipk', 'i2t_prearc', 'i2t_operating', 'i2t_max_by_icn'}

# The largest kappa there can be: a fault without any resistance
KAPPA_MAX = 2

# Prospective peak factor n by the rms current (kA, upper bound): IEC
# 60947-2 Table 2 from 4.5 kA; below it IEC 60947-1 Table 16 (addendum A8)
N_FACTOR = ((1.5, 1.41), (3, 1.42), (4.5, 1.47), (6, 1.5), (10, 1.7), (20, 2.0), (50, 2.1),
            (math.inf, 2.2))

# Pre-arcing I²t from the cut-off chart (IEC 60269-1 Annex C, addendum A5):
# the sine rise holds for pre-arcing times in this range (s)
DERIVED_PREARC_TIMES = (1e-3, 5e-3)
DERIVED_PREARC_SAMPLES = 200
NOTE_DERIVED_PREARC = 'pre-arcing I²t derived from the cut-off chart'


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
        for key in ('i2t', 'ipk', 'i2t_max_by_icn'):
            if key in chart:
                _check_points(chart[key], '%s %s' % (where, key), errors)
        for key in ('i2t_prearc', 'i2t_operating'):
            value = chart.get(key)
            if value is not None and (not _is_number(value) or value <= 0):
                errors.append('%s: "%s" must be a positive number (A²s) or null' % (where, key))
    return errors


# Chart choice

def chart_voltage_range(un_kv):
    """``(low, high)`` kV of a chart, or None for a chart valid at any voltage"""
    if un_kv is None:
        return None
    if isinstance(un_kv, (list, tuple)):
        return float(un_kv[0]), float(un_kv[1])
    return float(un_kv), float(un_kv)


def covers_rating(chart, in_a):
    return any(abs(rating - in_a) <= MATCH_TOLERANCE*max(1, in_a) for rating in chart.get('in_a') or [])


def select_chart(charts, in_a, un_kv):
    """Chart of ``charts`` for the rating ``in_a`` (A) at the system voltage
    ``un_kv`` (kV). Returns ``(chart, note)``; ``note`` is None unless a
    chart for a lower voltage is used. The voltage is chosen by
    :func:`select_voltage`."""
    candidates = [chart for chart in charts if isinstance(chart, dict) and covers_rating(chart, in_a)]
    return select_voltage(candidates, un_kv, lambda chart: chart.get('un_kv'), 'chart')


def select_voltage(candidates, un_kv, voltage_of, name):
    """The one of ``candidates`` for the system voltage ``un_kv`` (kV), as
    ``(candidate, note)``. ``voltage_of(candidate)`` is its voltage as in a
    chart: a value, ``[low, high]`` or None (any). ``name`` is what the note
    calls it. Used for the let-through charts and the makers' selectivity tables.

    Order (ADR 0059 §2): a chart covering the voltage; else the next higher
    voltage (let-through rises with voltage, so the result stays on the safe
    side); else a lower voltage within 5 %, marked in the results."""
    if not candidates:
        return None, None
    if not un_kv or un_kv <= 0:
        # No system voltage: only a chart valid at any voltage can be used
        for chart in candidates:
            if chart_voltage_range(voltage_of(chart)) is None:
                return chart, None
        return None, None
    tol = MATCH_TOLERANCE*un_kv
    # Step 1: a chart that covers the voltage (or any voltage)
    for chart in candidates:
        span = chart_voltage_range(voltage_of(chart))
        if span is None or span[0] - tol <= un_kv <= span[1] + tol:
            return chart, None
    # Step 2: the nearest higher voltage
    higher = [(chart_voltage_range(voltage_of(c))[0], index, c) for index, c in enumerate(candidates)
              if chart_voltage_range(voltage_of(c))[0] > un_kv]
    if higher:
        return min(higher)[2], None
    # Step 3: the nearest lower voltage within the tolerance, marked
    lower = [(chart_voltage_range(voltage_of(c))[1], index, c) for index, c in enumerate(candidates)]
    high, _index, chart = max(lower)
    if high >= un_kv*(1 - LOWER_VOLTAGE_TOLERANCE) - tol:
        note = '%g V %s used at %g V' % (round(high*1000, 3), name, round(un_kv*1000, 3))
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


def _same(a, b):
    return abs(a - b) <= MATCH_TOLERANCE*max(1, abs(a), abs(b))


# Prospective (non-limiting) values (addendum A1)

def n_factor(i_ka):
    """Factor n of IEC 60947-2 Table 2 (IEC 60947-1 Table 16 below 4.5 kA) for the
    fault current ``i_ka``: the peak divided by the rms value, so sqrt 2 is in it"""
    for limit, factor in N_FACTOR:
        if i_ka <= limit*(1 + MATCH_TOLERANCE):
            return factor
    return N_FACTOR[-1][1]


def prospective_peak_ka(i_ka, kappa=None):
    """Prospective peak (kA) of a fault of ``i_ka`` rms: kappa x sqrt 2 x
    Ik with the kappa of the short-circuit result at the node, else n x Ik"""
    return i_ka*(kappa*math.sqrt(2) if kappa else n_factor(i_ka))


def dc_time(t_s, kappa, frequency_hz):
    """t_dc (s): the DC part of a fault of ``t_s`` seconds heats a conductor like the
    symmetrical current does in this time"""
    if kappa <= 1:
        return 0.0          # no DC part
    if kappa >= KAPPA_MAX:
        return 2*t_s        # the DC part does not die away
    log = math.log(kappa - 1)
    return math.expm1(4*frequency_hz*t_s*log)/(2*frequency_hz*log)


def prospective_i2t(i_ka, kappa, frequency_hz):
    """The largest I²t (A²s) that a fault of ``i_ka`` rms can carry in half a cycle, with its DC
    part. If ``kappa`` is None (not known), with the largest DC part there can be: Ik² x 0.03 s"""
    return (i_ka*1000)**2*(HALF_CYCLE + dc_time(HALF_CYCLE, kappa or KAPPA_MAX, frequency_hz))


def prospective_peak_points(i_lo_a, i_hi_a):
    """``(xval, yval)`` in A of the n x Ik line from ``i_lo_a`` to
    ``i_hi_a``, with a vertical step at each change of n"""
    xval, yval = [i_lo_a], [prospective_peak_ka(i_lo_a/1000)*1000]
    for limit, factor in N_FACTOR[:-1]:
        current = limit*1000
        if i_lo_a < current < i_hi_a:
            next_factor = n_factor(limit*(1 + 10*MATCH_TOLERANCE))
            xval += [current, current]
            yval += [factor*current, next_factor*current]
    xval.append(i_hi_a)
    yval.append(prospective_peak_ka(i_hi_a/1000)*1000)
    return xval, yval


def _rating_value(points, in_a):
    """Value of ``[[In, value], ...]`` for the rating ``in_a``, or None"""
    for rating, value in points or []:
        if _same(rating, in_a):
            return float(value) if _is_number(value) and value > 0 else None
    return None


# Pre-arcing I²t from a cut-off chart (IEC 60269-1 Annex C, addendum A5)

def _annex_c(ips_ka, ic_ka, omega):
    """``(ts, I²t)`` of one cut-off chart point: the pre-arcing time ts (s)
    at which the sine rise Ips x sqrt 2 x sin(wt) reaches the cut-off
    current Ic, and the pre-arcing I²t (A²s) up to ts. None where Ic is at
    or above the prospective peak (no cut-off)."""
    ratio = ic_ka/(math.sqrt(2)*ips_ka)
    if ratio >= 1:
        return None
    ts = math.asin(ratio)/omega
    ips = ips_ka*1000
    i2t = 2*ips**2*(ts/2 - math.sin(2*omega*ts)/(4*omega))
    return ts, i2t


def derived_prearc_i2t(points, frequency_hz):
    """Minimum pre-arcing I²t (A²s) of a fuse from its cut-off chart
    ``points`` (``[[prospective kA rms, cut-off kA], ...]``), or None.

    Step 1: walk the chart (log-log, as it is read elsewhere) in small
            steps and find the pre-arcing time ts and I²t at each current.
    Step 2: keep the currents with ts from 1 ms to 5 ms, where the sine
            rise of Annex C holds; where the chart crosses 1 ms or 5 ms
            the crossing itself is found by halving the step.
    Step 3: the lowest I²t of those (the safe side for an upstream fuse).
            Chart parts below 1 ms are left out: their I²t is taken as
            the value at 1 ms."""
    given = [(i, v) for i, v in points or [] if _is_number(i) and _is_number(v) and i > 0 and v > 0]
    if not given or not frequency_hz or frequency_hz <= 0:
        return None
    omega = 2*math.pi*frequency_hz
    t_lo, t_hi = DERIVED_PREARC_TIMES

    def at(i_ka):
        ic = log_interpolate(given, i_ka)
        return _annex_c(i_ka, ic, omega) if ic is not None else None

    # Step 1: chart currents on a log grid, the chart points included
    first, last = given[0][0], given[-1][0]
    if last > first:
        steps = DERIVED_PREARC_SAMPLES
        currents = sorted(set([first*(last/first)**(k/steps) for k in range(steps + 1)] + [i for i, _v in given]))
    else:
        currents = [first]
    samples = [(i, at(i)) for i in currents]

    # Step 2: values in the time range, and the crossings of its ends
    values = [r[1] for _i, r in samples if r is not None and t_lo*(1 - 1e-9) <= r[0] <= t_hi*(1 + 1e-9)]
    for (i0, r0), (i1, r1) in zip(samples, samples[1:]):
        if r0 is None or r1 is None:
            continue
        for bound in (t_lo, t_hi):
            if (r0[0] - bound)*(r1[0] - bound) < 0:
                lo, hi = i0, i1
                for _step in range(40):
                    middle = math.sqrt(lo*hi)
                    r = at(middle)
                    if r is None:
                        break
                    if (r0[0] - bound)*(r[0] - bound) <= 0:
                        hi = middle
                    else:
                        lo = middle
                r = at(math.sqrt(lo*hi))
                if r is not None:
                    values.append(r[1])
    # Step 3: the lowest value
    return min(values) if values else None


class ShortCircuitData:
    """Short-circuit data of one device at its rating and system voltage.

    ``block`` is the ``let_through`` block, ``in_a`` the rated current (A)
    and ``un_kv`` the system voltage at the device (kV). ``icn_ka`` is the
    breaking capacity (MCB Icn, fuse breaking capacity), ``fuse`` says the
    device is a fuse (only a fuse gets a pre-arcing I²t derived from its
    cut-off chart) and ``frequency_hz`` is the system frequency. Currents
    are kA rms prospective at the device, I²t is A²s, peaks are kA.

    The I²t sources, in order: the ``i2t`` chart; the energy class row of
    the breaker's Icn (``i2t_max_by_icn``); the maximum operating I²t
    (``i2t_operating``). ``i2t_source`` says which one is used."""

    def __init__(self, block, in_a, un_kv, icn_ka=None, fuse=False, frequency_hz=50):
        self.block = block
        self.source = block.get('source', '')
        self.limiting = bool(block.get('limiting'))
        icw = block.get('icw') or {}
        self.icw_ka = icw.get('ka')
        self.icw_t_s = icw.get('t_s') or 1
        self.ii_min_ka = block.get('ii_min')
        self.in_a = in_a
        self.un_kv = un_kv
        self.icn_ka = icn_ka if _is_number(icn_ka) and icn_ka > 0 else None
        self.fuse = fuse
        self.frequency_hz = frequency_hz or 50
        self.chart, self.note = select_chart(block.get('charts') or [], in_a, un_kv)
        self._prearc = None

    # Step 1: where the operating I²t comes from

    def _scalar(self, key):
        value = self.chart.get(key) if self.chart is not None else None
        return float(value) if _is_number(value) and value > 0 else None

    @property
    def class_i2t(self):
        """Energy class limit (A²s) of the row equal to the breaker's Icn,
        or None"""
        if self.chart is None or self.icn_ka is None:
            return None
        return _rating_value(self.chart.get('i2t_max_by_icn'), self.icn_ka)

    @property
    def operating_i2t(self):
        """Maximum operating I²t (A²s) of a fuse, or None. It holds over the
        current-limiting range, so a breaking capacity is needed."""
        return self._scalar('i2t_operating') if self.icn_ka is not None else None

    @property
    def i2t_source(self):
        """``'chart'``, ``'class'``, ``'operating'`` or None"""
        if not self.limiting:
            return None
        if self.chart is not None and _given_points(self.chart.get('i2t')):
            return 'chart'
        if self.class_i2t is not None:
            return 'class'
        if self.operating_i2t is not None:
            return 'operating'
        return None

    @property
    def has_i2t(self):
        """The device limits the current and an I²t value is given"""
        return self.i2t_source is not None

    @property
    def has_ipk(self):
        """The device limits the current and the chart gives cut-off peaks"""
        return self.limiting and self.chart is not None and _given_points(self.chart.get('ipk'))

    def _flat_range(self):
        """``(low, high)`` kA where a flat class or operating I²t holds.
        Class limit: up to Icn. Operating I²t: the current-limiting range,
        from the start of the cut-off chart (else from where Ik² x 0.01 s
        reaches the value) up to the breaking capacity."""
        if self.i2t_source == 'class':
            return 0, self.icn_ka
        value = self.operating_i2t
        given = [i for i, v in (self.chart.get('ipk') or []) if v is not None] if self.has_ipk else []
        low = given[0] if given else math.sqrt(value/HALF_CYCLE)/1000
        return low, self.icn_ka

    # Step 2: values at a prospective current

    def i2t(self, i_ka):
        """Let-through (operating) I²t in A²s at ``i_ka`` prospective, or
        None. A flat class or operating limit holds only in its range."""
        source = self.i2t_source
        if source == 'chart':
            return log_interpolate(self.chart['i2t'], i_ka)
        if source is None or i_ka is None or i_ka <= 0:
            return None
        low, high = self._flat_range()
        if i_ka < low*(1 - MATCH_TOLERANCE) or i_ka > high*(1 + MATCH_TOLERANCE):
            return None
        return self.class_i2t if source == 'class' else self.operating_i2t

    def ipk(self, i_ka):
        """Cut-off peak current in kA at ``i_ka`` prospective, or None"""
        if not self.has_ipk:
            return None
        return log_interpolate(self.chart['ipk'], i_ka)

    def i2t_limited(self, i_ka, kappa=None):
        """:meth:`i2t` limited to the prospective I²t, or None"""
        value = self.i2t(i_ka)
        return None if value is None else min(value, prospective_i2t(i_ka, kappa, self.frequency_hz))

    def ipk_limited(self, i_ka, kappa=None):
        """:meth:`ipk` limited to the prospective peak, or None. If ``kappa`` is None (not known),
        to the largest peak there can be: n is a value for tests, and the real peak can be higher"""
        value = self.ipk(i_ka)
        return None if value is None else min(value, prospective_peak_ka(i_ka, kappa or KAPPA_MAX))

    def i2t_points(self):
        """``[(kA, A²s)]`` of the I²t to draw: the chart points, or a flat
        class or operating limit over its range, from where it is below the
        prospective I²t. Empty without I²t."""
        source = self.i2t_source
        if source == 'chart':
            return [(i, v) for i, v in self.chart['i2t'] if v is not None]
        if source is None:
            return []
        value = self.class_i2t if source == 'class' else self.operating_i2t
        low, high = self._flat_range()
        start = max(low, math.sqrt(value/HALF_CYCLE)/1000)
        return [(start, value), (high, value)] if start < high else []

    # Step 3: pre-arcing I²t of a fuse

    @property
    def prearc_source(self):
        """``'chart'``, ``'derived'`` or None"""
        return self._prearc_value()[1]

    @property
    def i2t_prearc(self):
        """Minimum pre-arcing I²t of a fuse in A²s, or None"""
        return self._prearc_value()[0]

    def _prearc_value(self):
        if self._prearc is None:
            value = self._scalar('i2t_prearc')
            if value is not None:
                self._prearc = (value, 'chart')
            elif self.fuse and self.has_ipk:
                derived = derived_prearc_i2t(self.chart['ipk'], self.frequency_hz)
                self._prearc = (derived, 'derived') if derived else (None, None)
            else:
                self._prearc = (None, None)
        return self._prearc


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


def device_sc_data(element, un_kv, frequency_hz):
    """``ShortCircuitData`` of a protection element at the system voltage
    ``un_kv`` (kV) and the grid frequency, or None without data"""
    block = let_through_block(element)
    if block is None:
        return None
    try:
        in_a = float(element.fields['In']['value'])
    except (KeyError, TypeError, ValueError):
        return None
    icn = element.fields.get('Isc', {}).get('value')
    return ShortCircuitData(block, in_a, un_kv, icn_ka=icn if _is_number(icn) else None,
                            fuse=getattr(element, 'code', None) == 'element_fuse', frequency_hz=frequency_hz)
