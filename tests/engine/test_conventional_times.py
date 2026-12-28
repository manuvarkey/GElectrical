# SPDX-License-Identifier: GPL-3.0-or-later
"""Conventional times of fuses, breakers and lines, and rule L-04 at the limit of the overload
protection: In = Iz, and I2 = 1.45 Iz (ADR 0091 part 5)"""

import math

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel.conventionaltime import fuse_conventional_time, line_conventional_time
from gelectrical.elementmodel.line import LTCableIEC
from gelectrical.elementmodel.switch import CircuitBreaker, Fuse

HOUR = 3600
# Copper cables with PVC insulation: (highest current rating in A, size in mm2). k = 115 (IEC 60364-4-43)
SIZES = [(17.5, 1.5), (24, 2.5), (32, 4), (41, 6), (57, 10), (76, 16), (96, 25), (119, 35), (144, 50), (184, 70),
         (223, 95), (259, 120), (299, 150), (341, 185), (403, 240), (464, 300)]
SETTINGS = {'Simulation': {'grid_frequency': {'value': 50}}}


def line(i_z, parallel=1):
    """A line of ``parallel`` cables that carry ``i_z`` (A) together, in the size this needs"""
    size = next(size for rating, size in SIZES if rating >= i_z/parallel)
    cable = LTCableIEC(project_settings=SETTINGS)
    for code, value in (('max_i_ka', i_z/parallel/1000), ('df', 1), ('parallel', parallel),
                        ('phase_sc_current_rating', 0.115*size)):
        cable.fields[code]['value'] = value
    cable.calculate_damage_curve()
    return cable


def device(cls, i_n, **fields):
    element = cls()
    for code, value in dict(fields, In=i_n, Isc=50).items():
        element.set_text_field_value(code, value)
    assert element.fields['In']['value'] == i_n
    return element


def fuse(i_n):
    return device(Fuse, i_n, type='LV fuses', subtype='gG', prot_curve_type='gG IEC')


def protects(element, cable, i_max=1e6):
    """The comparison of the curves in L-04"""
    return element.line_protection_model.contains(cable.damage_model.linestring_upper_log, curve='upper',
                                                  direction='right', i_max=i_max, below_start=True)


def test_conventional_time_of_a_fuse():
    for i_n, hours in ((2, 1), (63, 1), (63*(1 + 1e-15), 1), (64, 2), (160, 2), (200, 3), (400, 3), (500, 4), (1250, 4)):
        assert fuse_conventional_time(i_n) == hours*HOUR


@pytest.mark.parametrize('i_n', [2, 4, 6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250])
def test_a_gg_fuse_never_takes_longer_than_the_line_allows(i_n):
    """With I2 = 1.45 Iz the fuse is rated below the line: 1.6 In = 1.45 Iz gives In = 0.91 Iz"""
    i_2, t_2 = fuse(i_n).line_protection_model.linestring_upper.coords[0]
    i_z = i_2/1.45
    assert i_n < i_z and t_2 == fuse_conventional_time(i_n) <= line_conventional_time(i_z)


def test_start_of_the_damage_curve():
    # By hand: 3 x 100 A carry 300 A together, and a fuse of 300 A has 3 h. The device protects the sum
    for i_z, parallel, hours in ((63, 1, 1), (100, 1, 2), (300, 3, 3), (441, 1, 4)):
        cable = line(i_z, parallel)
        i_a, t_s = cable.damage_model.linestring_upper.coords[0]
        assert (i_a, t_s) == (pytest.approx(1.45*i_z), hours*HOUR)
        assert cable.withstand_time(1.45*i_z*(1 - 1e-6)) == hours*HOUR
        # Above it, the value is on the curve
        assert cable.withstand_time(2*i_z) == pytest.approx(min(cable.damage_model.get_time(2*i_z, 'damage')))


def test_a_smaller_neutral_has_the_time_of_its_own_rating():
    """By hand: a line of 100 A has 2 h. Half a neutral carries 50 A and has 1 h, at 72.5 A. A
    straight line goes from there to 10 s at the current of its short-time rating over sqrt(10)."""
    cable = line(100)
    assert (cable.withstand_time(72, 1), cable.withstand_time(72, 0.5)) == (2*HOUR, HOUR)
    i_10 = 0.5*0.115*35*1000/math.sqrt(10)
    expected = 10*(HOUR/10)**(math.log(i_10/100)/math.log(i_10/72.5))
    assert cable.withstand_time(100, 0.5) == pytest.approx(expected)


@pytest.mark.parametrize('i_n', [16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630])
def test_a_gg_fuse_at_the_limit_of_the_overload_protection(i_n):
    # I2 = 1.6 In = 1.45 Iz: both curves start at the same current. Before, a fuse above 63 A
    # failed, as the line had 1 h whatever its rating is
    i_z = 1.6*i_n/1.45
    assert protects(fuse(i_n), line(i_z, 1 if i_z <= 464 else 2))
    # Rounding of the last digits does not decide, a real difference does
    assert protects(fuse(i_n), line(i_z*(1 - 1e-12), 1 if i_z <= 464 else 2))
    assert not protects(fuse(i_n), line(i_z*(1 - 1e-4), 1 if i_z <= 464 else 2))
