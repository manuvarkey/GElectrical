# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Smooth trip curves of generic gG fuses (ADR 0072)"""

import csv
import os

import numpy as np
import pytest

from gelectrical.core.database import parse_data_reference
from gelectrical.core.interpolation import trip_curve_points
from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel.switch import GG_PREARC_I2T

from .test_earthing import new

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(ROOT, 'gelectrical', 'database')
GATES = [(100, 3600), (190, 5), (450, 0.1), (948, 0.01)]


def _curves(i_n, subtype='gG'):
    fuse = new('element_fuse')
    fuse.set_text_field_value('subtype', subtype)
    fuse.fields['prot_curve_type']['value'] = subtype + ' IEC'
    fuse.fields['In']['value'] = i_n
    fuse.calculate_parameters()
    data = fuse.line_protection_model.data_struct['data']
    return [np.array([row[1:] for row in data[code]], dtype=float) for code in ('curve_u', 'curve_l')]


def _current_at(points, log_t):
    """log10 of the current of ``points`` at ``log_t``, straight between them"""
    log_i, times = np.log10(np.array(points, dtype=float)).T
    return np.interp(log_t, times[::-1], log_i[::-1])


def test_points_equal_scipy_pchip():
    from scipy.interpolate import PchipInterpolator
    for gates in (GATES, GATES[:2], GATES[:3], [(400, 7200), (400, 60), (800, 0.5), (1000, 0.2), (1000, 0.01)]):
        points = trip_curve_points(gates)
        log_i, log_t = np.log10(np.array(gates, dtype=float)).T
        currents, times = np.log10(np.array(points)).T
        if len(gates) == 2:
            expected = np.interp(times, log_t[::-1], log_i[::-1])
        else:
            expected = PchipInterpolator(log_t[::-1], log_i[::-1])(times)
        assert currents == pytest.approx(expected, abs=1e-12)
        assert all(gate in points for gate in gates)


def test_enough_points_for_straight_lines_between_them():
    # The curves are read with straight lines between the points: with ten
    # times as many points the current changes by less than 0.1 %
    log_t = np.linspace(-2, np.log10(3600), 5000)
    coarse, fine = (_current_at(trip_curve_points(GATES, n), log_t) for n in (20, 200))
    assert np.max(np.abs(10**(coarse - fine) - 1)) < 1e-3


def test_gates_must_have_falling_times():
    with pytest.raises(ValueError):
        trip_curve_points([(100, 5), (200, 5)])


@pytest.mark.parametrize('i_n', sorted(GG_PREARC_I2T))
def test_generic_gg_curves_fall_and_do_not_cross(i_n):
    upper, lower = _curves(i_n)
    for curve in (upper, lower):
        assert np.all(np.diff(curve[:, 0]) > 0) and np.all(np.diff(curve[:, 1]) < 0)
    log_t = np.linspace(-2, np.log10(3600), 500)
    assert np.all(_current_at(upper, log_t) > _current_at(lower, log_t))


def test_generic_am_curves_keep_their_straight_gates():
    upper, lower = _curves(100, 'aM')
    assert len(upper) == len(lower) == 5


def test_smooth_curves_are_closer_to_manufacturer_curves():
    """Library gG curves cut down to the four gates and rebuilt: the smooth
    curve is closer to the original than straight lines, in both curves and
    above and below the 5 s (10 s) gate"""
    errors = {}
    with open(os.path.join(DATABASE, 'fuse.csv'), encoding='utf-8') as fp:
        rows = [row for row in csv.DictReader(fp, delimiter=';') if 'gG' in row['type'] + row['item_name']]
    for row in rows:
        folder, name, _params = parse_data_reference(row['pcurve_l'])
        table = np.loadtxt(os.path.join(DATABASE, folder, name), delimiter=',')
        for side, column, t_gate in (('upper', 0, 5), ('lower', 2, 10)):
            log_i, log_t = np.log10(table[:, column]), np.log10(table[:, column + 1])
            order = np.argsort(log_t)
            log_i, log_t = log_i[order], log_t[order]
            times = [log_t[-1], np.log10(t_gate), -1, max(-2, log_t[0])]
            currents = np.interp(times, log_t, log_i)
            # Curves that do not reach 0.01 s, or with two gates in one place
            if log_t[0] > -1.9 or np.any(np.diff(currents) < 1e-6):
                continue
            gates = [(10**i, 10**t) for i, t in zip(currents, times)]
            for zone, low, high in (('slow', times[1], times[0]), ('fast', times[3], times[1])):
                grid = np.linspace(low, high, 60)
                for kind, points in (('straight', gates), ('smooth', trip_curve_points(gates))):
                    error = 10**(_current_at(points, grid) - np.interp(grid, log_t, log_i)) - 1
                    errors.setdefault((side, zone, kind), []).append(np.sqrt(np.mean(error**2)))
    assert sum(len(v) for (_s, zone, kind), v in errors.items() if (zone, kind) == ('slow', 'smooth')) == 46
    mean = {key: float(np.mean(values)) for key, values in errors.items()}
    for side in ('upper', 'lower'):
        for zone in ('slow', 'fast'):
            assert mean[side, zone, 'smooth'] < mean[side, zone, 'straight']
        assert mean[side, 'slow', 'smooth'] < 0.06
