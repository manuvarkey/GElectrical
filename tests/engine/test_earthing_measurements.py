# SPDX-License-Identifier: GPL-3.0-or-later
"""Soil measurements with four pins in the earthing design (ADR 0103): the two layers found, against a calculation without
the ``earthing`` library and against published examples, the messages, and the loading of old and damaged data"""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from gelectrical.design.earthing import layout as layouts, measurements


def _wenner(a, upper, lower, h, terms=4000):
    """Apparent resistivity of soil in two layers from the image series (Tagg), written out here without the library"""
    k = (lower - upper)/(lower + upper)
    n = np.arange(1, terms + 1)
    x = 2*n*h/a
    return upper*(1 + 4*np.sum(k**n*(1/np.sqrt(1 + x**2) - 1/np.sqrt(4 + x**2))))


def _layout(spacings, resistivities, off=(), pin_depth=0.0):
    layout = layouts.new_layout('Site')
    layout['measurements'] = layouts.check_measurements(
        None, {'reading': layouts.READING_RESISTIVITY, 'pin_depth': pin_depth},
        [{'use': a not in off, 'spacing': a, 'resistivity': rho} for a, rho in zip(spacings, resistivities)])
    return layout


def _found(*args, **kwargs):
    return measurements.evaluate(_layout(*args, **kwargs))


def _values(found):
    return tuple(found['soil'].values())


def _texts(found):
    return ' '.join(message['text'] for message in found['messages'])


SPACINGS = (1.0, 2.0, 4.0, 8.0, 16.0, 32.0)


@pytest.mark.parametrize('soil', [(100, 450, 3), (400, 80, 3), (50, 1000, 2), (1000, 200, 5)])
def test_soil_of_own_readings_is_found(soil):
    """Readings calculated without the library, with both signs of the contrast, give their soil back"""
    found = _found(SPACINGS, [_wenner(a, *soil) for a in SPACINGS])
    assert _values(found) == pytest.approx(soil, rel=5e-3)
    assert found['largest'] < .05 and found['messages'] == []
    # The curve is that of the soil found
    for a, rho in found['curve'][::10]:
        assert rho == pytest.approx(_wenner(a, *_values(found)), rel=2e-3)


@pytest.mark.parametrize('soil', [(100, 450, 3), (400, 80, 3)])
def test_noise_moves_the_soil_a_little(soil):
    noise = (1.02, .98, 1.01, .97, 1.03, .99)
    found = _found(SPACINGS, [n*_wenner(a, *soil) for a, n in zip(SPACINGS, noise)])
    assert _values(found) == pytest.approx(soil, rel=.25)
    assert .5 < found['largest'] < 5


# Published measurements: spacings, apparent resistivities, published soil, tolerance
PUBLISHED = [
    # Field readings of Dawalibi and Blattner (1984), with the result of Pereira, Alves and Marinho, Revista de Engenharia
    # e Tecnologia 10 (2018) no. 1. They fit relative differences too; their second method gives 347.12, 143.74, 2.88 m
    ((2.5, 5, 7.5, 10, 12.5, 15), (320, 245, 182, 162, 168, 152), (371.83, 145.04, 2.70), .01),
    # He et al. (2013), "Case II" of the same paper
    ((2, 4, 6, 8, 10), (102.26, 113.07, 129.77, 147.52, 163.95), (100.01, 300.01, 5.0), .002),
    # Baric, Boras and Glavas, Technical Gazette 19 (2012) no. 2: soil of 100, 200 Ohm.m and 10 m with noise of 3 to 5 %
    ((1, 3, 5, 10, 20, 30), (95.247, 105.686, 105.742, 110.036, 145.086, 156.954), (100, 200, 10), .02),
]


@pytest.mark.parametrize('spacings, readings, soil, tolerance', PUBLISHED)
def test_published_examples(spacings, readings, soil, tolerance):
    assert _values(_found(spacings, readings)) == pytest.approx(soil, rel=tolerance)


def test_several_soils_fit_when_the_curve_still_rises():
    """Readings up to 16 m over soil that changes at 10 m: lower layers of 500 to 10000 Ohm.m are all within 2.5 % of them,
    so the lower layer found is not certain. This is why the window says so and never calls a fit good."""
    spacings = np.array(SPACINGS[:5])
    readings = np.array([_wenner(a, 100, 1000, 10) for a in spacings])
    for lower, h in ((500, 8.7), (10000, 11.3)):
        best = min(max(abs(_wenner(a, 100, lower, depth)/rho - 1) for a, rho in zip(spacings, readings))
                   for depth in np.linspace(.8*h, 1.2*h, 41))
        assert best < .025


def test_readings_that_are_off_do_not_count():
    readings = [_wenner(a, 100, 450, 3) for a in SPACINGS]
    readings[2] *= 3
    found = _found(SPACINGS, readings, off=(4.0,))
    assert _values(found) == pytest.approx((100, 450, 3), rel=5e-3)
    # Its difference is given, but is not the largest one
    assert found['readings'][2]['difference'] == pytest.approx(100*(1 - 1/3), abs=.5) and found['largest'] < .05


def test_messages():
    assert 'at least 3 different spacings' in _texts(_found((1, 2, 2, 1), (100, 120, 118, 99)))
    assert _found((1, 2, 2, 1), (100, 120, 118, 99))['soil'] is None
    assert measurements.evaluate(layouts.new_layout('Site'))['messages'] == []
    readings = [_wenner(a, 100, 450, 3) for a in SPACINGS]
    assert 'spacing at 1, 2 m' in _texts(_found(SPACINGS, readings, pin_depth=.3))
    assert _found(SPACINGS, readings, pin_depth=.1)['messages'] == []       # exactly a tenth of the smallest one
    assert 'spacing at 2 m' in _texts(_found(SPACINGS, readings, pin_depth=.3, off=(1.0,)))
    # Uniform soil, exactly and with small differences
    assert 'Use one value' in _texts(_found(SPACINGS, [100]*6))
    assert 'Use one value' in _texts(_found(SPACINGS, (101, 99, 100, 101, 99, 100)))


def test_result_at_the_end_of_the_search():
    """The library tries depths from half of the smallest to the largest spacing"""
    found = _found((4, 8, 16, 32), [_wenner(a, 100, 1000, .5) for a in (4, 8, 16, 32)])
    assert found['soil']['layer_depth'] == 2 and 'upper layer can be thinner' in _texts(found)
    found = _found((1, 2, 4), [_wenner(a, 100, 1000, 8) for a in (1, 2, 4)])
    assert 'can start deeper' in _texts(found)


def test_readings_change_their_kind():
    layout = _layout(SPACINGS, [_wenner(a, 100, 450, 3) for a in SPACINGS])
    changed = layouts.check_measurements(layout['measurements'], {'reading': layouts.READING_RESISTANCE})
    for before, after in zip(layout['measurements']['readings'], changed['readings']):
        assert after['resistance'] == pytest.approx(before['resistivity']/(2*math.pi*before['spacing']), rel=1e-4)
    # A resistivity is not taken for a resistance
    with pytest.raises(layouts.LayoutError):
        layouts.check_measurements(changed, {}, [{'spacing': 1, 'resistivity': 5}])


def test_largest_spacing_against_the_size_of_the_layout():
    layout = _layout((1.0, 2.0, 4.0, 8.0), [_wenner(a, 100, 450, 3) for a in (1, 2, 4, 8)], off=(8.0,))
    layout['networks'] = ['A']

    def messages():
        return [(item['status'], item['text']) for item in measurements.evaluate(layout)['messages']]
    assert messages() == []         # no electrodes yet
    layout['electrodes'] = [layouts.make_electrode(layout, {
        'type': 'mesh', 'network': 'A', 'values': {'length_x': 20.0, 'length_y': 10.0}})]
    # Outlines do not count, as they are no part of the earth
    layout['outlines'] = [layouts.make_outline(layout, {'kind': 'fence', 'points': [[-50, 0], [50, 0]]})]
    (status, text), = messages()
    assert status == 'info' and 'largest spacing used is 4 m, and the electrodes of the layout extend over 20 m' in text
    layout['electrodes'][0]['values'].update(length_x=4.0, length_y=4.0)
    assert messages() == []


def test_measurements_are_loaded_as_far_as_possible():
    assert layouts._load_measurements(None) == layouts.new_layout('Site')['measurements']
    loaded = layouts._load_measurements({
        'values': {'reading': 'Unknown', 'pin_depth': .2}, 'used': {'rho_upper': 100},
        'readings': [{'use': False, 'spacing': 1, 'resistance': 5}, {'spacing': 0, 'resistance': 5}, 'text', {'spacing': 2}]})
    assert loaded == {'values': {'reading': 'Resistance', 'pin_depth': .2, 'conditions': ''}, 'used': None,
                      'readings': [{'use': False, 'spacing': 1.0, 'resistance': 5.0}]}


def test_measurements_do_not_change_the_result_of_a_layout():
    project = SimpleNamespace(fields={'Earthing': {'soil_resistivity': {'value': 100.0}}})
    layout = _layout(SPACINGS, [100]*6)
    assert layouts.geometry_hash(project, layout) == layouts.geometry_hash(project, layouts.new_layout('Site'))
