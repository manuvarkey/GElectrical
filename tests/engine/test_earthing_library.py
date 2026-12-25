"""Local copy of the ``earthing`` library: the changes made for GElectrical
(gelectrical/vendor/earthing/README.md). Its standards validation is in
``tests/earthing_validation``."""

import subprocess
import sys

import numpy as np
import pytest

from gelectrical.vendor import earthing as library


def _solved(build, size, rho=100):
    network = library.Network(rho, 1)
    build(network)
    network.generate_model_fast(size)
    network.solve_model()
    return network


def test_import_does_not_load_matplotlib():
    code = 'import sys; import gelectrical.vendor.earthing; assert "matplotlib" not in sys.modules'
    subprocess.run([sys.executable, '-c', code], check=True)


@pytest.mark.parametrize('angle', [90, 45, 26.565, 10])
def test_crossing_strips(angle):
    """Crossing strips gave elements on top of each other: 0.224 Ohm at size
    0.4 and -642 Ohm at 0.22 for the right angle, in place of about 31"""
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))

    def build(network):
        network.add_strip([-1, 0, -.5], [1, 0, -.5], .05)
        network.add_strip([-c, -s, -.5], [c, s, -.5], .05)

    results = [_solved(build, size).V[0] for size in (.4, .33, .25, .22, .2, .15, .1)]
    assert max(results)/min(results) < 1.2
    assert np.all(np.diff(results) < 0.02*results[0])   # settles from above


def test_mesh_at_any_spacing():
    for spacing in (0.7, 0.8, 1.0, 2.9, 3.9):
        results = [_solved(lambda n: n.add_mesh([0, 0, -.5], 2*spacing, 2*spacing, 3, 3, .05), size).V[0]
                   for size in (.25, .23, .21)]
        assert max(results)/min(results) < 1.03


@pytest.mark.parametrize('method', ['generate_model', 'generate_model_fast'])
def test_turned_plate_has_the_same_resistance(method):
    results = []
    for angle in (0, 30, 45, 90):
        a = np.radians(angle)
        network = library.Network(100, 1)
        network.add_plate([0, 0, -1.5], 1.2, 1.2, n_cap=[np.cos(a), np.sin(a), 0])
        getattr(network, method)(.15)
        network.solve_model()
        results.append(network.V[0])
    assert results == pytest.approx([results[0]]*4, rel=1e-6)


def test_short_electrodes_have_an_element():
    assert _solved(lambda n: n.add_strip([0, 0, -.5], [.2, 0, -.5], .05), .25).V[0] > 0
    assert _solved(lambda n: n.add_plate([0, 0, -1.5], .6, .6), .4).V[0] > 0


def _two_networks():
    network = library.Network(100, 1)
    network.add_mesh([0, 0, -.5], 10, 10, 3, 3, .05, id='mesh')
    network.add_subnet(0)
    network.add_rod([15, 5, -.5], .008, 3, size=.1, id='rod')
    network.generate_model_fast(.25)
    network.solve_model()
    return network


def test_resistance_matrix_and_superposition():
    network = _two_networks()
    r = network.resistance_matrix()
    assert r == pytest.approx(r.T)
    # A rod with no net current changes little: its resistance is that of the rod alone
    alone = _solved(lambda n: n.add_rod([15, 5, -.5], .008, 3), .1).V[0]
    assert r[1, 1] == pytest.approx(alone, rel=.02)
    # Any currents: the matrix gives what a solve with these currents gives
    network.set_currents([100, -30])
    direct = library.Network(100, 100)
    direct.elements, direct.Ig = network.elements, [100, -30]
    direct.generate_model_fast(.25)
    direct.solve_model()
    assert network.V == pytest.approx(direct.V)
    x = np.arange(-2, 18, .5)
    assert network.surface_potential_map(x, x) == pytest.approx(direct.surface_potential_map(x, x))
    # Phasors
    network.set_currents([100j, -30j])
    assert np.abs(network.V) == pytest.approx(np.abs(direct.V))


def test_mesh_data_by_electrode():
    data = _two_networks().get_mesh()
    assert set(data['id']) == {'mesh', 'rod'}
    assert data['id'].count('rod') == 30   # its own element size
    assert data['current'][data['subnet'] == 0].sum() == pytest.approx(1)
    assert data['current'][data['subnet'] == 1].sum() == pytest.approx(0)
    # Each element has the sides of its piece of the electrode
    for name, (along, across), radius in zip(data['id'], data['sides'], data['line_radius']):
        assert (across is None) == (name == 'rod')
        if across is not None:
            assert np.linalg.norm(across) == pytest.approx(.05) and along @ across == 0 and radius == .05/4


def test_step_map_agrees_with_step_voltage():
    network = _solved(lambda n: n.add_mesh([0, 0, -.5], 10, 10, 3, 3, .05), .25)
    network.set_currents([1000])
    corner = library.rectangle((-1, -1), 2, 2)
    _place, expected = network.step_voltage(corner, mesh_no=10)
    x = np.linspace(-1, 1, 21)
    assert network.step_voltage_map(x, x).max() == pytest.approx(expected, abs=.001)


def test_networks_that_touch_are_an_error():
    network = library.Network(100, 1)
    network.add_mesh([0, 0, -.5], 10, 10, 3, 3, .05, id='mesh')
    network.add_subnet(0)
    network.add_rod([10, 5, 0], .008, 3, id='rod')
    with pytest.raises(library.ElectrodesTouchError) as info:
        network.generate_model_fast(.25)
    assert info.value.ids == ('mesh', 'rod')


def test_points_in_polygon():
    points = [[.5, .5], [1, 1], [0, .5], [1.5, .5], [1.5, 1.5], [-1, 1]]
    corners = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
    assert library.points_in_polygon(points, corners).tolist() == [True, True, True, True, False, False]


def test_progress_can_stop_the_calculation():
    class Stop(Exception):
        pass

    def progress(part):
        raise Stop

    network = library.Network(100, 1)
    network.add_strip([0, 0, -.5], [10, 0, -.5], .05)
    with pytest.raises(Stop):
        network.generate_model_fast(.25, progress=progress)


def _line_model(build, size, current=1):
    network = library.Network(100, current)
    build(network)
    network.generate_model_fast(size, lines=True)
    network.solve_model()
    return network


@pytest.mark.parametrize('diameter', [.016, .05, .1])
def test_line_sources_agree_with_the_rod_formula_at_any_size(diameter):
    expected = library.resistance_pipe(100, 3, diameter)
    for size in (1, .5, .25, .1, .05):
        network = _line_model(lambda n: n.add_rod([0, 0, 0], diameter/2, 3), size)
        assert network.V[0] == pytest.approx(expected, rel=.02)


def test_line_sources_agree_with_the_strip_formula():
    expected = library.resistance_strip(100, 20, .5, .05)
    for size in (1, .5, .25, .1):
        network = _line_model(lambda n: n.add_strip([0, 0, -.5], [20, 0, -.5], .05), size)
        assert network.V[0] == pytest.approx(expected, rel=.03)


@pytest.mark.parametrize('rods, resistance, mesh_voltage', [(False, 2.67, 984.3), (True, 2.52, 756.2)])
def test_line_sources_agree_with_ieee_80_annex_b(rods, resistance, mesh_voltage):
    """Examples 1 and 2: 70 m x 70 m grid, with 20 rods of 7.5 m in the second"""
    network = library.Network(400, 1908)
    network.add_mesh([0, 0, -.5], 70, 70, 11, 11, .02)
    if rods:
        places = {(x, y) for x in range(0, 71, 14) for y in range(0, 71, 14) if x in (0, 70) or y in (0, 70)}
        for x, y in sorted(places):
            network.add_rod([x, y, -.5], .008, 7.5)
    network.generate_model_fast(1, lines=True)
    network.solve_model()
    assert network.V[0]/1908 == pytest.approx(resistance, rel=.02)
    assert network.mesh_voltage(library.rectangle((0, 0), 7, 7))[1] == pytest.approx(mesh_voltage, rel=.07)


def test_surface_potential_over_a_shallow_strip_is_even():
    """Long elements near the surface are lines on the map too"""
    network = _line_model(lambda n: n.add_strip([0, 0, -.1], [20, 0, -.1], .05), 1, 100)
    v = network.surface_potential_map(np.arange(8, 12, .1), [0.0])[0]
    assert v.max()/v.min() < 1.02
    assert v.max() < network.V[0]
