# SPDX-License-Identifier: GPL-3.0-or-later
"""Conventional times of fuses, breakers and lines, and rule L-04 at the limit of the overload
protection: In = Iz, and I2 = 1.45 Iz (ADR 0091 part 5)"""

import copy
import math

import pytest

from gelectrical.model import project  # noqa: F401  (import order: model before elementmodel)
from gelectrical.elementmodel.conventionaltime import fuse_conventional_time, line_conventional_time
from gelectrical.elementmodel.line import LTCableIEC
from gelectrical.elementmodel.switch import CircuitBreaker, Contactor, Fuse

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


# Generic breakers

def breaker(subtype, curve, i_n, kind='LV breakers', **parameters):
    element = device(CircuitBreaker, i_n, type=kind, subtype=subtype, prot_curve_type=curve)
    for name, value in parameters.items():
        element.fields['pcurve_l']['value']['parameters'][name][2] = value
    element.calculate_parameters()
    return element


@pytest.mark.parametrize('subtype', ['MCB', 'RCBO'])
@pytest.mark.parametrize('curve', ['B Curve', 'C Curve', 'D Curve'])
@pytest.mark.parametrize('i_n, hours, k', [(6, 1, 125), (32, 1, 125), (40, 1, 250), (63, 1, 250), (80, 2, 250), (100, 2, 250)])
def test_trip_curve_of_an_mcb(subtype, curve, i_n, hours, k):
    """IEC 60898-1: trips at 1.45 In within 1 h, above 63 A within 2 h, and at 2.55 In within 60 s, above
    32 A within 120 s. By hand from the formula of the curve: k/((2.55/1.45)^2 - 1) = 59.8 s and 119.6 s."""
    model = breaker(subtype, curve, i_n).line_protection_model
    points = list(model.linestring_upper.coords)
    assert points[:2] == [(pytest.approx(1.45*i_n), 1e5), (pytest.approx(1.45*i_n), hours*HOUR)]
    # The rest is the formula, which only gets faster
    times = [t for _i, t in points]
    assert times == sorted(times, reverse=True)
    for i, t in points[2:-2]:
        assert t == pytest.approx(k/((i/(1.45*i_n))**2 - 1))
    assert model.clearing_time(1.4501*i_n) <= hours*HOUR
    assert model.clearing_time(2.55*i_n) == pytest.approx(k/((2.55/1.45)**2 - 1), rel=2e-2)
    assert model.clearing_time(1.4499*i_n) == pytest.approx(1e5)


@pytest.mark.parametrize('i_n', [6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100])
@pytest.mark.parametrize('curve', ['B Curve', 'C Curve', 'D Curve'])
def test_an_mcb_rated_as_the_line(i_n, curve):
    """In = Iz is allowed (433.1), so the overload part of L-04 passes: both curves start at 1.45 In with
    the same time. Before, the breaker took up to 1e5 s there and always failed."""
    cable = line(i_n)
    assert protects(breaker('MCB', curve, i_n), cable, i_max=1.45*i_n*1.2)
    # The short circuit part, with a cable that is large enough for it: 2 times the short-time rating
    cable.fields['phase_sc_current_rating']['value'] *= 2
    cable.calculate_damage_curve()
    assert protects(breaker('MCB', curve, i_n), cable)
    assert not protects(breaker('MCB', curve, i_n), line(i_n*0.99), i_max=1.45*i_n*1.2)


def test_the_short_circuit_part_can_still_fail_a_breaker_rated_as_the_line():
    """C16 above 1.5 mm2 with 16 A. By hand: 172.5 A for 1 s, so 10 s at 54.5 A. The upper curve of the breaker takes
    125/((54.5/23.2)^2 - 1) = 27.6 s. This has nothing to do with the conventional time."""
    cable, mcb = line(16), breaker('MCB', 'C Curve', 16)
    assert min(cable.damage_model.get_time(54.5, 'damage')) == pytest.approx(10, rel=1e-2)
    assert mcb.line_protection_model.clearing_time(54.5) == pytest.approx(27.6, rel=1e-2)
    assert not protects(mcb, cable)


@pytest.mark.parametrize('i_n, hours', [(63, 1), (80, 2)])
@pytest.mark.parametrize('subtype, curve, law', [
    ('MCCB', 'Thermal Magnetic', 'IEC'), ('ACB', 'Thermal Magnetic', 'IEC'), ('MCCB', 'Microprocessor', 'I2T'),
    ('MCCB', 'Microprocessor', 'IEC_V_INV'), ('CB', 'Thermal Magnetic', 'THERMAL')])
def test_conventional_time_of_breakers_of_iec_60947_2(subtype, curve, law, i_n, hours):
    """Trips at 1.30 Ir within 1 h, above 63 A within 2 h"""
    if subtype == 'ACB':
        i_n, hours = 1000, 2
    parameters = {'curve_l': law}
    if law == 'IEC':
        parameters.update(k_iec=800, c_iec=0, alpha_iec=2)
    model = breaker(subtype, curve, i_n, **parameters).line_protection_model
    points = list(model.linestring_upper.coords)
    assert points[:2] == [(pytest.approx(1.3*i_n), 1e5), (pytest.approx(1.3*i_n), hours*HOUR)]
    assert all(t <= hours*HOUR for _i, t in points[1:])


def test_a_time_setting_that_is_longer_than_the_standard_allows():
    """By hand: with a time multiplier of 20 even the fastest device takes 0.5 x 20 x 800/(1.3^2 - 1) = 11594 s at
    1.3 In. The curve is then left as it is set. With 2 it takes 1159 s, and the longest time is 1 h."""
    for t_r, limited in ((2, True), (20, False)):
        model = breaker('MCCB', 'Thermal Magnetic', 63, t_r=t_r).line_protection_model
        assert min(model.get_time(1.3001*63)) == pytest.approx(0.5*t_r*800/(1.3**2 - 1), rel=2e-2)
        assert (model.linestring_upper.coords[1][1] == HOUR) == limited
        assert model.polygon.is_valid and model.polygon_log.is_valid


def test_no_conventional_time_where_the_standard_gives_none():
    # Relays of MV breakers (IEC 60255)
    model = breaker('VCB', 'Thermal Magnetic', 630, 'MV breakers').line_protection_model
    assert 2*HOUR < model.linestring_upper.coords[1][1] < 1e5


def test_overload_relay_of_a_motor():
    # IEC 60947-4-1: trips at 1.2 times the setting within 2 h
    contactor = Contactor()
    contactor.set_text_field_value('trip_unit', True)
    contactor.set_text_field_value('In', 16)
    for element in (contactor, breaker('MPCB', 'Class 10', 16)):
        points = list(element.line_protection_model.linestring_upper.coords)
        assert points[1] == (pytest.approx(1.2*16), 2*HOUR) and points[2][1] < 2*HOUR


def test_stored_curves():
    """A project keeps the curve of each device. The curve of a generic device is made again when the project is
    loaded, with the parameters that were stored. A custom or library curve stays as it is."""
    old = breaker('MCB', 'C Curve', 16, t_m_max=0.008)
    stored = copy.deepcopy(old.fields['pcurve_l']['value'])
    stored['data']['curve_u'] = [('point', '1.45*f.In', '1e5'), ('IEC', 1, '1.45*f.In', '1.46*f.In', '10*f.In', 0, 50, 125, 0, 2),
                                 ('point', '10*f.In', 'd.t_m_max'), ('point', '1000*f.Isc', 'd.t_m_max')]
    for custom, second in ((False, HOUR), (True, 125/((1.46/1.45)**2 - 1))):
        element = CircuitBreaker()
        element.model_loading = True
        for code, value in dict(type='LV breakers', subtype='MCB', prot_curve_type='C Curve', In=16, Isc=50, custom=custom).items():
            element.fields[code]['value'] = value
        element.fields['pcurve_l']['value'] = copy.deepcopy(stored)
        element.set_model_cleanup()
        points = list(element.line_protection_model.linestring_upper.coords)
        assert points[1][1] == pytest.approx(second) and points[-1][1] == 0.008
