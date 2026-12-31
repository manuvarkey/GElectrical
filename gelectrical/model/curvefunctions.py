# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""The functions of the trip and damage curves (:data:`CURVE_FUNCTIONS`).

A curve (:class:`protection.ProtectionModel`) is a list of parts, each with the name of a function
here and its parameters. A function returns the points of its part as ``(currents, times)``.
Most of them take the same parameters:

* ``tms``: time multiplier, ``i_n``: pickup current,
* ``i1``, ``i2``: the currents from and to which the part goes, with ``n`` points,
* ``t_min``: shortest time of the device,
* ``i_tol``, ``t_tol``: tolerance (%) of the pickup current and of the time, ``t_tol_f``: fixed tolerance (s)
  of the time,
* ``curve_type``: :data:`PROT_UPPER` or :data:`PROT_LOWER`, None for a curve without tolerances.

Parameters that a function does not use are allowed, as the user can choose another function for
the same part. So each has ``**_other``."""

import numpy as np

PROT_LOWER = -1
PROT_UPPER = 1
SHORTEST_TIME = 0.00001  # no point of a curve lies below this time (s)


def _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type, pole_compensation=True):
    """The curve ``time_of(tms, i_n, currents)`` with its tolerances and the shortest time ``t_min``"""
    if not i2 > i1 or curve_type == PROT_LOWER and (abs(i_tol) > 100 or abs(t_tol) > 100):
        return [], []
    currents = np.geomspace(i1, i2, num=n)
    if curve_type is None or (i_tol == 0 and t_tol == 0 and t_tol_f == 0):
        times = time_of(tms, i_n, currents)
    else:
        k_i = round(1 + i_tol/100, 4)
        k_t = round(1 + t_tol/100, 4)
        for_time, for_current = np.copy(currents), np.copy(currents)
        if pole_compensation:
            # The formulas have no value at the pickup current and below
            for_time[currents <= i_n] = i_n*1.001
            for_current[currents <= i_n*k_i] = i_n*k_i*1.001
        # Each tolerance by itself, and the worst of them
        times = [time_of(k_t*tms, i_n, for_time), time_of(tms, i_n, for_time) + t_tol_f,
                 time_of(tms, k_i*i_n, for_current)]
        times = np.max(times, axis=0) if curve_type == PROT_UPPER else np.min(times, axis=0)
        times = np.maximum(times, SHORTEST_TIME)
    return list(currents), list(np.maximum(times, t_min))


def point(i1, t1, **_other):
    return (i1,), (t1,)


def points(tms, i_n, i1, i2, t_min, d_i_points=(), d_t_points=(), **_other):
    """The given points between ``i1`` and ``i2``"""
    if not i2 > i1:
        return [], []
    currents, times = np.array(d_i_points)*i_n, np.array(d_t_points)*tms
    within = (currents >= i1) & (currents <= i2)
    return list(currents[within]), list(np.maximum(times[within], t_min))


def iec(tms, i_n, i1, i2, t_min, n, k_iec=0.14, c_iec=0, alpha_iec=0.02, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None,
        **_other):
    def time_of(tms, i_n, i):
        return tms*(k_iec/((i/(i_n))**alpha_iec - 1) + c_iec)
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type)


def _standard(k, c, alpha, divisor=1):
    """The function :func:`iec` with the constants of a standard. The time dial of the IEEE and
    US curves is seven times the multiplier of the formula"""
    def curve(tms, i_n, i1, i2, t_min, n, **parameters):
        return iec(**{**parameters, 'k_iec': k, 'c_iec': c, 'alpha_iec': alpha},
                   tms=tms/divisor, i_n=i_n, i1=i1, i2=i2, t_min=t_min, n=n)
    return curve


def thermal(tms, i_n, i1, i2, t_min, n, i_p_thermal=0, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None, **_other):
    """As per IEC 60255-8"""
    def time_of(tms, i_n, i):
        return tms*np.log((i**2 - i_p_thermal**2)/(i**2 - i_n**2))
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type)


def i2t(tms, i_n, i1, i2, t_min, n, k_i2t=1, alpha_i2t=2, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None, **_other):
    def time_of(tms, i_n, i):
        return tms*(k_i2t/((i/i_n)**alpha_i2t))
    # Without i_tol, as the pickup current does not change this curve
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, 0, t_tol, t_tol_f, curve_type, pole_compensation=False)


def ri_inverse(tms, i_n, i1, i2, t_min, n, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None, **_other):
    """As per P114S/EN OP/B11 catalogue"""
    def time_of(tms, i_n, i):
        return tms*1/(0.339 - 0.236/(i/i_n))
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type)


def hv_fuse(tms, i_n, i1, i2, t_min, n, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None, **_other):
    """As per P114S/EN OP/B11 catalogue"""
    def time_of(tms, i_n, i):
        return (tms/0.1)*10**(np.log10(2*(i/i_n))*(-3.832) + 3.66)
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type)


def fr_fuse(tms, i_n, i1, i2, t_min, n, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None, **_other):
    """As per P114S/EN OP/B11 catalogue"""
    def time_of(tms, i_n, i):
        ranges = [i < 2*i_n, i <= 2.66*i_n]
        slope, constant = np.select(ranges, [-7.16, -5.4], -4.24), np.select(ranges, [3.0, 2.47], 1.98)
        return (tms/0.1)*10**(np.log10(i/i_n)*slope + constant)
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type)


def polylog(tms, i_n, i1, i2, t_min, n, kn_polylog=(1, 1), c_polylog=1, i_tol=0, t_tol=0, t_tol_f=0, curve_type=None,
            **_other):
    """log10 T = k0 + k1*log10(M-C) + k2*log10(M-C)**2 + ... with M = i/i_n"""
    def time_of(tms, i_n, i):
        log_t = np.zeros_like(i)
        for order, k in enumerate(kn_polylog):
            log_t += k*np.log10(i/i_n - c_polylog)**order
        return tms*10**log_t
    return _with_tolerances(time_of, tms, i_n, i1, i2, t_min, n, i_tol, t_tol, t_tol_f, curve_type)


# The names are stored in the curves of projects and library files, so they stay
CURVE_FUNCTIONS = {
    'point': point, 'POINT': point, 'POINTS': points,
    'IEC': iec,
    # IEC 60255-3
    'IEC_S_INV_3.0': _standard(0.14, 0, 0.02), 'IEC_S_INV_1.3': _standard(0.06, 0, 0.02),
    'IEC_V_INV': _standard(13.5, 0, 1), 'IEC_E_INV': _standard(80, 0, 2), 'IEC_LT_INV': _standard(120, 0, 1),
    # IEEE C37.112-1996
    'IEEE_M_INV': _standard(0.0515, 0.1140, 0.02, 7), 'IEEE_V_INV': _standard(19.61, 0.491, 2, 7),
    'IEEE_E_INV': _standard(28.2, 0.1217, 2, 7),
    'US_CO8_INV': _standard(5.95, 0.18, 2, 7), 'US_CO2_INV': _standard(0.02394, 0.01694, 0.02, 7),
    'THERMAL': thermal, 'I2T': i2t, 'RI_INV': ri_inverse, 'HV_FUSE': hv_fuse, 'FR_FUSE': fr_fuse, 'POLYLOG': polylog}


def limit_time(i_start, currents, times, t_max):
    """A curve that starts at ``i_start`` with ``t_max``.

    The formulas have no end at their pickup current, so just above it they give hours or
    days. ``i_start`` is the conventional tripping current, and ``t_max`` the longest
    time that the standard allows there. A larger current does not take longer,
    so the points above ``t_max`` are left out. All others stay as they are."""
    kept = [(i, t) for i, t in zip(currents, times) if t <= t_max]
    if currents and not kept:
        kept = [(currents[-1], t_max)]
    return [i_start] + [i for i, _t in kept], [t_max] + [t for _i, t in kept]
