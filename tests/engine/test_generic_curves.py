# SPDX-License-Identifier: GPL-3.0-or-later
"""The trip curves of all generic devices can be read over their range of rated currents and
breaking capacities (backlog C131)."""

import itertools
import math

import numpy as np
import pytest

from gelectrical.model.project import ProjectModel  # noqa: F401 (import order of the engine)
from gelectrical.elementmodel import switch
from gelectrical.model.analysiscontext import AnalysisContext
from gelectrical.model.protection import SHORTEST_TRIP_TIME
from gelectrical.model.rulescheck import check_rules

from .test_conventional_times import breaker, fuse
from .test_line_protection import line_with, pvc
from .test_rule_errors import ALL_RULES
from .test_selectivity import _Node

CLASSES = {'Class 10A': 93, 'Class 10': 186, 'Class 20': 279, 'Class 30': 418.5}     # time constant (s) of the lower curve
RATINGS = (0.16, 1, 2.5, 6, 10, 16, 32, 63, 125, 250, 630, 1600, 6300)     # A, where the element has no list of its own
CAPACITIES = (1, 5, 10, 16, 25, 50, 100, 150)                              # kA
_BREAKER, _FUSE = switch.CircuitBreaker(), switch.Fuse()


def generic_curves():
    """``(element, fields, rated currents, side)`` of all generic curves that the elements offer"""
    for element, curves, side in ((_BREAKER, _BREAKER.dict_prot_curve_type, 'line'), (_BREAKER, _BREAKER.dict_prot_0_curve_type, 'ground'),
                                  (_FUSE, _FUSE.dict_prot_curve_type, 'line')):
        for (kind, subtype), names in curves.items():
            for name in names:
                if name != 'None':
                    code = 'prot_curve_type' if side == 'line' else 'prot_0_curve_type'
                    yield type(element), {'type': kind, 'subtype': subtype, code: name}, side
    for name in switch.Contactor().prottypes_ol:
        yield switch.Contactor, {'trip_unit': True, 'prot_curve_type': name}, 'line'


def rated_currents(cls, given):
    if cls is switch.Contactor:
        return RATINGS
    element = _FUSE if cls is switch.Fuse else _BREAKER
    kind, subtype, name = given['type'], given['subtype'], given.get('prot_curve_type')
    return element.dict_in.get((kind, subtype, name)) or element.dict_in.get((kind, subtype, '*')) or RATINGS


def protection_model(cls, given, i_n, i_sc, side):
    element = cls()
    for code, value in {**given, 'In': i_n, 'Isc': i_sc}.items():
        element.fields[code]['value'] = value
    element.calculate_parameters()
    return element.line_protection_model if side == 'line' else element.ground_protection_model


@pytest.mark.parametrize('cls, given, side', generic_curves(), ids=lambda value: ' '.join(map(str, value.values()))
                         if isinstance(value, dict) else getattr(value, '__name__', value))
def test_every_generic_curve_can_be_read(cls, given, side):
    count = 0
    for i_n, i_sc in itertools.product(rated_currents(cls, given), CAPACITIES):
        if i_sc*1000 < 30*i_n:
            continue     # the breaking capacity is below the magnetic trip: there is no such device
        model = protection_model(cls, given, i_n, i_sc, side)
        first, t_min, last, _t_max = model.polygon.bounds
        assert t_min >= SHORTEST_TRIP_TIME*(1 - 1e-9), (i_n, i_sc)
        for current in np.geomspace(first*1.0001, last*0.9999, 25):
            times = model.get_time(current)
            assert times and all(math.isfinite(t) and t >= t_min*(1 - 1e-6) for t in times), (i_n, i_sc, current)
        count += 1
    assert count


@pytest.mark.parametrize('name', CLASSES)
def test_lower_curve_of_an_overload_relay(name):
    """By hand, IEC 60255-8 without load before: t = T ln(I²/(I² - Ir²)) with Ir = 1.05 In. At 1600 times In it would be
    40 µs for class 10A, and the curve ends at 1 ms."""
    for model in (breaker('MPCB', name, 10).line_protection_model,
                  protection_model(switch.Contactor, {'trip_unit': True, 'prot_curve_type': name}, 10, 50, 'line')):
        for multiple in (2, 7.2, 50, 200, 1600):
            by_formula = CLASSES[name]*math.log(multiple**2/(multiple**2 - 1.05**2))
            assert model.tripping_time(multiple*10) == pytest.approx(max(by_formula, 1e-3), rel=0.01), multiple
    assert CLASSES['Class 10A']*math.log(1600**2/(1600**2 - 1.05**2)) == pytest.approx(40e-6, rel=0.01)


@pytest.mark.parametrize('kind', ['Thermal Magnetic', 'Magnetic', 'Microprocessor'])
def test_a_tolerance_as_long_as_the_delay(kind):
    # A delay of 10 ms with a fixed tolerance of 10 ms: the device may trip at once, which takes 1 ms and not 10 µs
    model = breaker('MCCB', kind, 100, t_m=0.01, tol_tmf_m=0.01).line_protection_model
    assert model.polygon.bounds[1] == SHORTEST_TRIP_TIME
    assert model.tripping_time(5000) == pytest.approx(SHORTEST_TRIP_TIME)


def test_rules_of_a_line_behind_a_small_motor_breaker():
    """MPCB 10 A, 16 kA, class 10 without an instantaneous trip, line of 12.5 A. Its longest time is 0.1 s at 0.5 kA.
    By hand: the line of 1.5 mm² with twice the rating of PVC (2 x 0.115 x 1.5 = 0.345 kA for 1 s) withstands
    (345/500)² = 0.48 s. The time could not be read before, so all of these failed."""
    device = breaker('MPCB', 'Class 10', 10)
    device.set_text_field_value('Isc', 16)
    net, k, nodes = line_with(device, 12.5, 2*pvc(12.5), 0.4, 0.5)
    net.model.node_elements = {(0, gnode): _Node(results) for gnode, results in nodes.items()}
    results = check_rules(AnalysisContext(net.model), {}, {}, ALL_RULES, {k['W1']})
    status = {result.rule.id: result.status for result in results}
    assert device.line_protection_model.clearing_time(500) < 0.48
    assert {status[code] for code in ('L-04', 'L-05', 'L-06', 'L-09')} == {'passed'}, status


def test_fuses_keep_their_shortest_time():
    assert fuse(16).line_protection_model.polygon.bounds[1] == pytest.approx(0.01)
