#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# interpolation
#
#  Copyright 2014 Manu Varkey <manuvarkey@gmail.com>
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

"""Curve interpolation helpers (protection and damage curves)."""

import math

import numpy as np

# scipy.interpolate is imported in the functions (about 0.8 s): it is not needed
# to open a project, so it stays off the backend start path (packaging section 6).

def log_interpolate(points, num=10, prefix='point'):
    from scipy.interpolate import interp1d
    x = [x for x,y in points]
    y = [y for x,y in points]
    fit_func = interp1d(np.log10(x), np.log10(y), kind='quadratic')
    fit_func_mod = lambda x: list(10**(fit_func(np.log10(np.array(x)))))
    X = np.geomspace(min(x), max(x), num=num)
    Y = fit_func_mod(X)
    if prefix:
        points_int = [(prefix,x,y) for x,y in zip(X,Y)]
    else:
        points_int = [(x,y) for x,y in zip(X,Y)]
    return points_int

def log_interpolate_piecewise(points):
    from scipy.interpolate import interp1d
    
    def log_interpolate(x, y, num):
        fit_func = interp1d(np.log10(x), np.log10(y))
        fit_func_mod = lambda x: list(10**(fit_func(np.log10(np.array(x)))))
        X = np.geomspace(min(x), max(x), num=num)
        Y = fit_func_mod(X)
        return tuple(X), tuple(Y)

    I0, t0 = points[0]
    curve_i = [I0]
    curve_t = [t0]
    for I,t in points[1:]:
        if I0 != 0 and t0 != 0 and I !=0 and t != 0:
            deli = I/I0
            delt = t/t0
            dist_norm = max(deli, delt)
            if dist_norm > 1.5:
                num = int(20*np.log10(dist_norm))
                i_vals = [I0, I]
                t_vals = [t0, t]
                i_array_int, t_array_int = log_interpolate(i_vals, t_vals, num)
                curve_i += i_array_int[1:]
                curve_t += t_array_int[1:]
            else:
                curve_i += [I]
                curve_t += [t]
        else:
            curve_i += [I]
            curve_t += [t]
        I0, t0 = I, t
    points_int = tuple([(x,y) for x, y in zip(curve_i, curve_t)])
    return points_int


def _pchip_slopes(x, y):
    """Slope of the PCHIP curve at each point (Fritsch and Butland, as
    ``scipy.interpolate.PchipInterpolator``)."""
    h = np.diff(x)
    delta = np.diff(y)/h
    if len(x) == 2:
        return np.array([delta[0], delta[0]])

    def end_slope(h0, h1, delta0, delta1):
        # Slope from the first three points, limited so that the curve does
        # not turn back or overshoot
        slope = ((2*h0 + h1)*delta0 - h0*delta1)/(h0 + h1)
        if np.sign(slope) != np.sign(delta0):
            return 0.0
        if np.sign(delta0) != np.sign(delta1) and abs(slope) > 3*abs(delta0):
            return 3*delta0
        return slope

    slopes = np.zeros(len(x))
    # Inner points: weighted harmonic mean of the slopes on both sides, and 0
    # where the points turn or are level
    for k in range(1, len(x) - 1):
        if delta[k-1]*delta[k] > 0:
            w1, w2 = 2*h[k] + h[k-1], h[k] + 2*h[k-1]
            slopes[k] = (w1 + w2)/(w1/delta[k-1] + w2/delta[k])
    slopes[0] = end_slope(h[0], h[1], delta[0], delta[1])
    slopes[-1] = end_slope(h[-1], h[-2], delta[-1], delta[-2])
    return slopes


def trip_curve_points(gates, per_decade=20):
    """Points of a smooth trip curve through ``gates`` (``[(A, s), ...]``, the
    time falling from each to the next), as ``[(A, s), ...]``.

    The gates are joined by a piecewise cubic Hermite polynomial (PCHIP) that
    gives log I from log t (ADR 0072). It does not overshoot, so the current
    rises steadily as the time falls. The gates themselves are kept exactly.
    ``per_decade`` is the number of points for each decade of time.

    Written out here because importing ``scipy.interpolate`` is slow and
    fuses are evaluated when a project is opened."""
    # Step 1: the polynomial, with log t rising
    x = np.log10([t for _i, t in reversed(gates)])
    y = np.log10([i for i, _t in reversed(gates)])
    if not np.all(np.diff(x) > 0):
        raise ValueError('The time of the gates must fall from each to the next')
    slopes = _pchip_slopes(x, y)
    # Step 2: points between each pair of gates
    points = [gates[-1]]
    for k in range(len(x) - 1):
        h = x[k+1] - x[k]
        count = max(1, math.ceil(h*per_decade))
        for step in range(1, count):
            s = step/count
            log_i = ((1 + 2*s)*(1 - s)**2*y[k] + s*(1 - s)**2*h*slopes[k]
                     + s**2*(3 - 2*s)*y[k+1] + s**2*(s - 1)*h*slopes[k+1])
            points.append((float(10**log_i), float(10**(x[k] + s*h))))
        points.append(gates[-2-k])
    return points[::-1]
