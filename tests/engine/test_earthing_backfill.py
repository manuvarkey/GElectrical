# SPDX-License-Identifier: GPL-3.0-or-later
"""Backfill of electrodes in the earthing design (ADR 0104): resistances against a calculation without the ``earthing``
library, limiting cases, what cannot be calculated, and the current density at the metal and at the edge of the soil"""

import json
import math

import earthing as library
import numpy as np
import pytest
import scipy.sparse
import scipy.sparse.linalg

from gelectrical.design.earthing import backfill, geometry, layout as layouts, results, soilsection, solver, voltagemaps
from .test_earthing_two_layers import _resistance, _site

OWN = {'backfill': 'Own value'}


def _filled(rho, **values):
    return dict(OWN, backfill_rho=rho, **values)


# A calculation without the library -------------------------------------------
# Finite volumes: the soil is divided into boxes, and the potential of their corners is solved for 1 V at the metal and 0 V far
# away. It has the true shape of the backfill, where the library has a series resistance.

def _axis(marks, step, far, growth):
    """Places of the corners: through all ``marks``, at most ``step`` apart between them and further and further apart beyond"""
    marks, places = sorted(set(marks)), [min(marks)]
    for a, b in zip(marks, marks[1:]):
        places += list(np.linspace(a, b, max(1, math.ceil((b - a)/step - 1e-9)) + 1)[1:])
    while places[-1] < far:
        step *= growth
        places.append(places[-1] + step)
    return np.array(places)


def _current(axes, resistivity, is_metal):
    """Current from the metal at 1 V to the far end of each axis. Nothing flows through the near ends: these are the ground
    surface and planes of symmetry. ``resistivity`` is a function of the middle of the boxes, ``is_metal`` of the corners."""
    # Step 1: conductance of each edge between two corners, from the part of the boxes around it
    sizes, shape = [np.diff(axis) for axis in axes], [len(axis) for axis in axes]
    conductivity = 1/resistivity(*np.meshgrid(*[(axis[1:] + axis[:-1])/2 for axis in axes], indexing='ij'))
    numbers = np.arange(np.prod(shape)).reshape(shape)
    ends, values = [], []
    for k in range(len(axes)):
        edges = conductivity
        for j, size in enumerate(sizes):
            size = size.reshape([-1 if n == j else 1 for n in range(len(axes))])
            edges = edges/size if j == k else edges*size/2
            if j != k:
                edges = np.pad(edges, [(1, 1) if n == j else (0, 0) for n in range(len(axes))])
                edges = np.take(edges, range(1, shape[j] + 1), j) + np.take(edges, range(shape[j]), j)
        ends.append([np.take(numbers, range(1, shape[k]), k).ravel(), np.take(numbers, range(shape[k] - 1), k).ravel()])
        values.append(edges.ravel())
    (a, b), g = np.concatenate(ends, axis=1), np.concatenate(values)
    matrix = scipy.sparse.coo_matrix((np.r_[-g, -g, g, g], (np.r_[a, b, a, b], np.r_[b, a, a, b])), shape=(numbers.size,)*2).tocsr()

    # Step 2: the potentials that are not known, and the current that leaves the metal
    metal = is_metal(*np.meshgrid(*axes, indexing='ij'))
    far = np.zeros(shape, bool)
    for k in range(len(axes)):
        far[tuple(-1 if n == k else slice(None) for n in range(len(axes)))] = True
    metal, free = metal.ravel(), ~(metal | far).ravel()
    system, right = matrix[free][:, free], -matrix[free][:, metal] @ np.ones(metal.sum())
    if len(axes) == 2:
        found = scipy.sparse.linalg.spsolve(system.tocsc(), right)
    else:
        found, failed = scipy.sparse.linalg.cg(system, right, rtol=1e-7, maxiter=10000,
                                               M=scipy.sparse.diags(1/system.diagonal()))
        assert not failed
    potential = metal.astype(float)
    potential[free] = found
    return float((matrix[metal] @ potential).sum())


def _own_rod(rho, upper, lower=None, depth=None):
    """Rod of 3 m x 20 mm, 0.5 m deep, in a hole of 150 mm. All around it is the same, so radius and depth are enough"""
    marks = [0, .5, 3.5] + ([depth] if depth else [])

    def resistivity(r, z):
        soil = np.where(z > depth, lower, upper) if depth else np.full(r.shape, upper)
        return np.where((r < .075) & (z > .5) & (z < 3.5), rho or soil, soil)/r     # the boxes are rings of 2 pi r

    return 1/(2*math.pi*_current((_axis([0, .01, .075], .0025, 300, 1.25), _axis(marks, .025, 300, 1.25)), resistivity,
                                 lambda r, z: (r < .0101) & (z > .499) & (z < 3.501)))


@pytest.mark.parametrize('soil', [(100.0,), (100.0, 400.0, 1.5), (100.0, 20.0, 1.5)])
@pytest.mark.parametrize('rho', [None, 2.5, 90.0])
def test_rod_against_an_own_calculation(soil, rho):
    """The library is 1 to 5 % higher, which is the safe side: it has no current through the ends of the rod. The highest
    difference is that of a backfill that conducts worse than the soil"""
    r = _resistance([('rod', dict(_filled(rho) if rho else {}, element_size=.05))], *soil)
    assert 1.0 < r/_own_rod(rho, *soil) < 1.055


@pytest.mark.parametrize('rho', [2.5, 90.0, 300.0])
def test_rod_against_the_formula_of_ieee_80(rho):
    """Eq. (58) is for a rod whose top is at the ground surface. The formula is an estimate, a few percent higher"""
    r = _resistance([('rod', dict(_filled(rho), depth=0.0, element_size=.05))], 100.0)
    formula = 1/(2*math.pi*3)*(rho*math.log(.15/.02) + 100*(math.log(8*3/.15) - 1))
    assert formula == pytest.approx(library.resistance_rod_backfill(100, rho, 3, .02, .15))
    assert .93 < r/formula < 1.0


@pytest.mark.parametrize('rho, most', [(2.5, .03), (90.0, .02), (300.0, .04)])
def test_strip_against_an_own_calculation(rho, most):
    """A long strip in a trench of 300 mm x 200 mm: what the backfill changes for each metre, from the cross-section"""
    def across(filling):
        def resistivity(x, z):
            return np.where((x < .15) & (abs(z - .5) < .1), filling, 100.0)
        # Half of the cross-section
        return 1/(2*_current((_axis([0, .025, .15], .00625, 300, 1.35), _axis([0, .4, .5, .6], .00625, 300, 1.35)), resistivity,
                             lambda x, z: (x < .0251) & (abs(z - .5) < 1e-6)))

    def strip(values):
        project, layout = _site((), 100.0)
        layout['electrodes'] = [layouts.make_electrode(layout, {'type': 'strip', 'network': 'A', 'values': values,
                                                                'points': [[0, 0], [30, 0]]})]
        return solver.solve(project, layout).model.resistance_matrix()[0, 0]

    change = (across(rho) - across(100.0))/30
    plain, r = strip({}), strip(_filled(rho))
    assert r == pytest.approx(plain + change, rel=most)


@pytest.mark.parametrize('rho, soil, low, high', [
    (2.5, (100.0,), -.03, .02), (2.5, (100.0, 400.0, 1.5), -.03, .03)])
def test_plate_against_an_own_calculation(rho, soil, low, high):
    """Plate of 0.6 m x 0.6 m in a pit of 0.9 x 0.9 x 0.3 m, a quarter of it. The error of the own calculation at the edges of the
    plate goes with the size of the boxes, so two sizes give the value for very small ones."""
    upper, lower, depth = (*soil, None, None)[:3]

    def resistivity(x, y, z):
        around = np.where(z > depth, lower, upper) if depth else np.full(x.shape, upper)
        return np.where((x < .45) & (y < .15) & (abs(z - 1.5) < .45), rho, around)

    def own(step):
        return 1/(4*_current((_axis([0, .3, .45], step, 100, 1.4), _axis([0, .15], step, 100, 1.4),
                              _axis([0, 1.05, 1.2, 1.5, 1.8, 1.95], step, 100, 1.4)), resistivity,
                             lambda x, y, z: (x < .301) & (y < 1e-6) & (abs(z - 1.5) < .301)))

    coarse, fine = own(.075), own(.05)
    r = _resistance([('plate', _filled(rho))], *soil)
    assert low < r/(fine - 2*(coarse - fine)) - 1 < high


# Limiting cases ---------------------------------------------------------------

@pytest.mark.parametrize('kind', ['rod', 'mesh', 'plate'])
@pytest.mark.parametrize('soil', [(100.0,), (100.0, 100.0, 1.6)])
def test_backfill_like_the_soil_changes_nothing(kind, soil):
    plain = _resistance([(kind, {})], *soil)
    # The parts around the metal are larger, so the numbers are not quite the same
    assert _resistance([(kind, _filled(100.0))], *soil) == pytest.approx(plain, rel=.03)


def test_backfill_that_conducts_very_well_acts_as_metal():
    # A rod as thick as the hole
    assert _resistance([('rod', _filled(1e-6))], 100.0) == pytest.approx(_resistance([('rod', {'diameter': 150.0})], 100.0), rel=1e-4)
    # A pit is a box of metal: more than a sphere inside it, less than one around it, and less than a bare plate of its size
    r, deep = _resistance([('plate', _filled(1e-6, depth=20.0))], 100.0), 100/(4*math.pi*40)
    assert 100/(4*math.pi*math.hypot(.45, .45, .15)) + deep < r < 100/(4*math.pi*.15) + deep
    assert r < _resistance([('plate', {'depth': 20.0, 'width': .9, 'height': .9})], 100.0)


@pytest.mark.parametrize('kind', ['rod', 'mesh', 'plate'])
def test_resistance_rises_with_that_of_the_backfill(kind):
    r = [_resistance([(kind, _filled(rho))], 100.0) for rho in (1.0, 10.0, 90.0, 300.0)]
    assert r == sorted(r) and r[0] < _resistance([(kind, {})], 100.0) < r[-1]


def test_pit_through_both_layers_has_no_jump():
    r = [_resistance([('plate', _filled(2.5, depth=depth))], 100.0, 400.0, 2.0) for depth in (1.5, 1.55, 1.6, 2.0, 2.4, 2.45, 2.5)]
    assert all(b > a for a, b in zip(r, r[1:])) and max(b - a for a, b in zip(r, r[1:])) < .35*r[0]


# Inputs ------------------------------------------------------------------------

def test_material_keeps_its_own_resistivity():
    _project, layout = _site([('rod', {'backfill': 'Bentonite'})])
    item, = layout['electrodes']
    assert layouts.backfill_of(item) == layouts.Backfill('Bentonite', 2.5, (.15,))
    item = layouts.make_electrode(layout, {'values': {'bentonite_rho': 5.0, 'backfill': 'Concrete'}}, item)
    assert layouts.backfill_of(item).rho == 90.0
    item = layouts.make_electrode(layout, {'values': {'backfill': 'Bentonite'}}, item)
    assert layouts.backfill_of(item).rho == 5.0
    # No value is assumed for another material
    assert layouts.backfill_of(layouts.make_electrode(layout, {'values': OWN}, item)).rho == 0


def test_fields_are_shown_only_with_backfill():
    def shown(kind, **values):
        _project, layout = _site([(kind, values)])
        return [code for code, field in backfill.fields(layout['electrodes'][0]).items()
                if field['status_enable'] and code in layouts._BACKFILL_CODES]
    assert shown('rod') == ['backfill']
    assert shown('rod', backfill='Concrete') == ['backfill', 'concrete_rho', 'hole_diameter']
    assert shown('mesh', **OWN) == ['backfill', 'backfill_rho', 'trench_width', 'trench_height']
    assert shown('plate', backfill='Bentonite') == ['backfill', 'bentonite_rho', 'pit_width', 'pit_height', 'pit_thickness']


@pytest.mark.parametrize('kind, values, text', [
    ('rod', OWN, 'Enter the resistivity'),
    ('rod', _filled(2.5, hole_diameter=20.0), 'hole must be wider'),
    ('mesh', _filled(2.5, trench_width=50.0), 'wider and higher than the conductor'),
    ('mesh', _filled(2.5, conductor='Round', diameter=30.0, trench_height=20.0), 'wider and higher than the conductor'),
    ('mesh', _filled(2.5, width=100.0, trench_width=110.0, trench_height=50.0), 'trench is too small'),
    ('mesh', _filled(2.5, depth=.09), 'trench reaches above the ground'),
    ('mesh', _filled(2.5, depth=.11), 'trench is too large for its depth'),
    ('plate', _filled(2.5, pit_height=.5), 'at least as wide and as high as the plate'),
    ('plate', _filled(2.5, depth=.4), 'pit reaches above the ground'),
    ('plate', _filled(2.5, depth=.1, position='Horizontal'), 'pit reaches above the ground')])
def test_backfill_that_cannot_be_calculated(kind, values, text):
    project, layout = _site([(kind, values)])
    item, = layout['electrodes']
    (message, uids), = backfill.problems(layout)
    assert text in message and uids == [item['uid']]
    field = backfill.fields(item, layouts.soil(project, layout), [1, 2])
    assert field['backfill']['message']['status'] == 'failed' and text in field['backfill']['message']['text']
    assert not any(row.get('message') for code, row in field.items() if code != 'backfill')
    assert solver.alone_at_once(layout, item, layouts.soil(project, layout)) is None
    with pytest.raises(layouts.LayoutError, match=text):
        solver.solve(project, layout)


@pytest.mark.parametrize('kind, values', [
    ('rod', _filled(2.5, hole_diameter=21.0, depth=0.0)), ('mesh', _filled(2.5, width=100.0, trench_width=110.0, trench_height=80.0)),
    ('mesh', _filled(2.5, depth=.14)), ('mesh', _filled(2.5, conductor='Round', diameter=30.0, trench_height=31.0)),
    ('plate', _filled(2.5, pit_width=.6, pit_height=.6)), ('plate', _filled(2.5, depth=.45)),
    ('plate', _filled(2.5, depth=.15, position='Horizontal'))])
def test_smallest_backfill_is_calculated(kind, values):
    """What is accepted, the library can calculate"""
    assert 0 < _resistance([(kind, values)]) < _resistance([(kind, {key: value for key, value in values.items()
                                                                    if key in ('depth', 'width', 'position', 'conductor', 'diameter')})])


def _two_networks(first, second):
    project, layout = _site([first])
    project.earth_networks['B'] = {'name': 'B', 'r_earth': 1.0}
    layout['networks'].append('B')
    layout['electrodes'].append(layouts.make_electrode(layout, dict({'network': 'B'}, **second)))
    return project, layout


@pytest.mark.parametrize('first, second, overlap', [
    # A rod of another network at the corner of a pit: the library finds only elements whose middle is inside
    (('plate', _filled(2.5)), {'type': 'rod', 'values': {'x': .44, 'y': .14}}, True),
    (('plate', _filled(2.5)), {'type': 'rod', 'values': {'x': .5, 'y': 0.0}}, False),
    (('plate', _filled(2.5)), {'type': 'rod', 'values': {'x': 0.0, 'y': 0.0, 'depth': 1.96}}, False),    # below it
    (('plate', _filled(2.5, angle=90.0)), {'type': 'rod', 'values': {'x': .44, 'y': .14}}, False),
    (('rod', _filled(2.5)), {'type': 'strip', 'values': _filled(2.5), 'points': [[.2, -3], [.2, 3]]}, True),
    (('rod', _filled(2.5)), {'type': 'strip', 'values': _filled(2.5), 'points': [[.3, -3], [.3, 3]]}, False)])
def test_backfill_and_another_earth_network(first, second, overlap):
    project, layout = _two_networks(first, second)
    found = backfill.problems(layout)
    assert bool(found) == overlap
    if overlap:
        text, uids = found[0]
        assert 'belongs to another earth network' in text and uids == [item['uid'] for item in layout['electrodes']]
        assert layouts.electrode_name(layout['electrodes'][0]) in text and second['type'] in text
        with pytest.raises(layouts.LayoutError, match='another earth network'):
            solver.solve(project, layout)
    else:
        solver.solve(project, layout)


def test_electrode_in_the_backfill_of_another_one_is_named():
    """In one earth network it is calculated: the library counts the place once"""
    project, layout = _site([('plate', _filled(2.5)), ('rod', {'depth': 1.2, 'length': .5}), ('rod', {'x': 5.0})])
    layout['solution'] = solver.solve(project, layout).record()
    (text, uids), = backfill.left_out(layout)
    assert text.startswith('rod or pipe: in the backfill') and uids == [layout['electrodes'][1]['uid']]


def test_warnings():
    def texts(kind, values, *soil):
        project, layout = _site([(kind, values)], *soil)
        return [text for text, _uids in backfill.layout_warnings(layout, layouts.soil(project, layout))]
    assert texts('rod', _filled(90.0), 100.0) == texts('rod', _filled(100.0), 100.0) == []
    assert 'conducts worse than the soil around it (90 against 50 Ω·m)' in texts('rod', _filled(90.0), 50.0)[0]
    # The rod reaches the layer that conducts better, or does not
    assert '90 against 20' in texts('rod', _filled(90.0), 100.0, 20.0, 1.5)[0]
    assert texts('rod', _filled(90.0), 100.0, 20.0, 4.0) == []
    # Only a trench is calculated as if it were in one layer
    assert 'both soil layers' in texts('mesh', _filled(2.5), 100.0, 400.0, .55)[0]
    assert texts('mesh', _filled(2.5), 100.0, 400.0, .7) == texts('plate', _filled(2.5), 100.0, 400.0, 1.5) == []


def test_electrodes_with_the_same_name_are_counted():
    project, layout = _site([('rod', _filled(90.0, x=x)) for x in (0.0, 5.0)] + [('plate', _filled(90.0, x=9.0))], 50.0)
    (text, uids), = backfill.layout_warnings(layout, layouts.soil(project, layout))
    assert text.startswith('rod or pipe (2), plate: ') and len(uids) == 3


@pytest.mark.parametrize('kind, rho, soil, said', [
    ('plate', 2.5, (100.0,), True), ('plate', 100.0, (100.0,), False), ('plate', 300.0, (100.0,), False),
    # It is enough that it conducts better than one of the layers that the pit reaches
    ('plate', 200.0, (100.0, 400.0, 1.5), True), ('plate', 200.0, (100.0, 400.0, 3.0), False), ('rod', 2.5, (100.0,), False)])
def test_plate_that_can_be_too_low_says_so(kind, rho, soil, said):
    project, layout = _site([(kind, _filled(rho))], *soil)
    item, ground = layout['electrodes'][0], layouts.soil(project, layout)
    # Also if the line on the electrode alone comes only with the calculation
    for alone in (None, [20.0, 30.0]):
        messages = [row['message']['text'] for row in backfill.fields(item, ground, alone).values() if row.get('message')]
        assert any('can be up to 6 % too low' in text for text in messages) == said


def test_line_on_the_electrode_alone():
    project, layout = _site([('rod', _filled(2.5)), ('mesh', {})], 100.0)
    ground, rod = layouts.soil(project, layout), layout['electrodes'][0]
    alone = solver.alone_at_once(layout, rod, ground)
    assert alone == [_resistance([('rod', _filled(2.5))], 100.0), _resistance([('rod', {})], 100.0)]
    text = backfill.fields(rod, ground, alone)['hole_diameter']['message']['text']
    assert text == 'This rod alone: 20.4 Ω, against 30.9 Ω without backfill. The effect on the whole layout is smaller.'
    # The calculation keeps the same values; other electrodes have none
    assert solver.solve(project, layout).record()['alone'] == {rod['uid']: alone}
    # A large mesh would take too long while the user types
    project, layout = _site([('mesh', _filled(2.5, length_x=100.0, length_y=100.0, n_x=20, n_y=20))])
    assert solver.alone_at_once(layout, layout['electrodes'][0], ground) is None


# Current density ----------------------------------------------------------------

def _solved(electrodes, *soil, current=50.0, **values):
    project, layout = _site(electrodes, *soil, **values)
    layout['currents'] = {'A': current}
    solved = solver.solve(project, layout)
    layout['solution'] = solved.record()
    return project, layout, solved


def test_density_in_concrete_by_ieee_142():
    """Concrete has a limit of its own, but its edge is soil. Another backfill counts as soil"""
    for material, k, rho in (('Concrete', 12760, 90), ('Own value', 36300, 90), ('Bentonite', 36300, 2.5)):
        project, layout, _solved_layout = _solved([('rod', _filled(rho, backfill=material))], 100.0)
        layout['values']['density_limit'] = layouts.DENSITY_IEEE142
        checks = results.densities(project, layout, layout['currents'])['checks'][layout['electrodes'][0]['uid']]
        limits = {check['where']: check['limit'] for check in checks}
        assert limits['at the metal'] == pytest.approx(k/math.sqrt(rho*.5))
        assert limits['at the edge of the backfill'] == pytest.approx(36300/math.sqrt(100*.5))


@pytest.mark.parametrize('kind, values, edge, metal', [
    ('rod', {}, math.pi*.15*3, math.pi*.02*3),
    ('mesh', {}, 6*10*2*math.pi*math.sqrt(.06/math.pi), 6*10*.1),
    ('plate', {}, 2*(.81 + 2*.27), .72),
    ('plate', {'position': 'Horizontal', 'depth': .15}, .81 + 4*.27, .72)])     # the top of the pit is at the ground
def test_density_at_the_edge_of_the_soil_and_at_the_metal(kind, values, edge, metal):
    project, layout, solved = _solved([(kind, _filled(2.5, **values))], 100.0)
    uid, density = layout['electrodes'][0]['uid'], results.densities(project, layout, layout['currents'])
    checks = {check['where']: check for check in density['checks'][uid]}
    soil_side, inside = checks['at the edge of the backfill'], checks['at the metal']
    # Where the conductors of a mesh cross, their pieces are counted once
    assert soil_side['surface'] == pytest.approx(edge, rel=.05 if kind == 'mesh' else 1e-6)
    assert soil_side['value'] == pytest.approx(50/soil_side['surface']) and inside['value'] == pytest.approx(50/metal)
    # Each against the limit of its own material
    assert soil_side['limit'] == pytest.approx(7570/math.sqrt(100*.5)) and inside['limit'] == pytest.approx(7570/math.sqrt(2.5*.5))
    assert density['ok'] and not soil_side['metal'] and inside['metal']
    peaks = results.highest_element_densities(layout, solved, layout['currents'])
    rows = {row['caption']: row['value'] for row in results.electrode_results(layout, {'A': 'A'}, density, peaks)[uid]}
    # The highest value is not that of the metal, so its row names the place
    assert rows['Highest density, at the edge of the backfill'] >= soil_side['value'] and 'Highest density' not in rows
    assert rows['Current density, at the metal'] == inside['value'] and rows['Limit, at the metal'] == inside['limit']


@pytest.mark.parametrize('values, ohm_m, ground, where', [
    # Bentonite around the small metal takes a little less current than the larger edge in soil of 100 Ohm.m, but more than in 200
    (_filled(2.5), 2.5, 100.0, 'at the metal'), (_filled(2.5), 2.5, 200.0, 'at the edge of the backfill'),
    ({'backfill': 'Concrete'}, 90.0, 100.0, 'at the metal'), (_filled(300.0), 300.0, 100.0, 'at the metal')])
def test_the_worst_place_decides(values, ohm_m, ground, where):
    limit = 7570/math.sqrt(.5)*np.array([math.pi*.15*3/math.sqrt(ground), math.pi*.02*3/math.sqrt(ohm_m)])     # A: edge, metal
    for factor in (.99, 1.01):
        project, layout, _model = _solved([('rod', values)], ground, current=factor*limit.min())
        density = results.densities(project, layout, layout['currents'])
        assert density['where'] == where and density['ok'] == (factor < 1)
        assert density['over'] == ([] if factor < 1 else [layout['electrodes'][0]['uid']])


def test_density_in_two_layers():
    project, layout, _model = _solved([('plate', _filled(2.5))], 100.0, 400.0, 1.5)
    density = results.densities(project, layout, layout['currents'])
    checks = {check['where']: check for check in density['checks'][layout['electrodes'][0]['uid']]}
    # The pit is 0.9 m high, less than the length that is judged: half of it in each layer, so the limit is the average
    assert set(checks) == {'at the edge of the backfill over the whole electrode', 'at the metal over the whole electrode'}
    edge, metal = checks['at the edge of the backfill over the whole electrode'], checks['at the metal over the whole electrode']
    assert edge['surface'] == pytest.approx(2.7) and edge['limit'] == pytest.approx(.75*7570/math.sqrt(50))
    assert metal['surface'] == pytest.approx(.72) and metal['limit'] == pytest.approx(7570/math.sqrt(1.25))
    assert edge['value']*edge['surface'] == pytest.approx(metal['value']*metal['surface']) == pytest.approx(50, abs=1e-6)


def test_density_at_the_metal_of_a_rod_in_two_layers():
    """More current leaves the metal in the layer that conducts better, as it does at the edge of the backfill"""
    project, layout, _model = _solved([('rod', _filled(2.5, length=6.0))], 400.0, 100.0, 3.5)
    density = results.densities(project, layout, layout['currents'])
    checks = {check['where']: check for check in density['checks'][layout['electrodes'][0]['uid']]}
    for layer in ('upper', 'lower'):
        edge, metal = checks['at the edge of the backfill in the %s layer' % layer], checks['at the metal in the %s layer' % layer]
        assert metal['value'] == pytest.approx(edge['value']*.15/.02) and metal['surface'] == pytest.approx(math.pi*.02*3)
    assert checks['at the metal in the lower layer']['value'] > 2*checks['at the metal in the upper layer']['value']


def test_other_electrodes_keep_their_surface():
    """One electrode with backfill changes how the solution is stored for all of them"""
    items = [('mesh', {}), ('plate', {'x': 20.0}), ('rod', {'x': 25.0})]
    project, layout, _model = _solved(items + [('rod', _filled(2.5, x=30.0))], 100.0)
    checks = results.densities(project, layout, layout['currents'])['checks']
    for item in layout['electrodes'][:3]:
        check, = checks[item['uid']]
        assert check['surface'] == pytest.approx(geometry.surface(item), rel=.02)


def test_pieces_of_the_pit_are_marked():
    _project, layout, solved = _solved([('plate', _filled(2.5)), ('rod', dict(_filled(2.5), x=5.0)), ('rod', {'x': 8.0})], 100.0)
    found = results.elements(layout, solved)
    plate, filled, bare = (item['uid'] for item in layout['electrodes'])
    kinds = {(uid, kind, mark, round(float(radius), 4)) for uid, kind, mark, radius in zip(
        found['electrode'], found['kind'], found['backfill'], found['radius'])}
    assert kinds == {(plate, 'plate', True, 0.0), (filled, 'round', True, .075), (bare, 'round', False, .01)}
    # The metal stays what it is for the plan and the reach of the touch voltage
    assert geometry.display(layout['electrodes'][0]) == geometry.display(backfill.without(layout['electrodes'][0]))


def test_reach_of_the_touch_voltage_does_not_depend_on_the_backfill():
    """It is 1 m from the metal above the ground. The potential of the metal is that of the metal, not of the edge of the pit"""
    highest = []
    for values in ({}, _filled(2.5)):
        project, layout = _site([('plate', values)], 100.0)
        layout['outlines'] = [layouts.make_outline(layout, {'kind': 'equipment', 'network': 'A', 'points': [[2, 0], [3, 0], [3, 1]]})]
        solved = solver.solve(project, layout)
        found = voltagemaps.voltage_map(project, layout, solved, {'A': 10.0}, 'touch')
        value, = found['outlines'].values()
        assert value['metal'] == pytest.approx(10*solved.model.resistance_matrix()[0, 0])
        highest.append((np.count_nonzero(~np.isnan(found['values'])), found['nx'], found['ny']))
    assert highest[0] == highest[1]


# Stored data ---------------------------------------------------------------------

def test_solution_is_kept_and_out_of_date_with_the_backfill():
    project, layout, _model = _solved([('rod', {'backfill': 'Bentonite'})], 100.0)
    data = json.loads(json.dumps({'layouts': [layout]}))
    loaded, = layouts.load(layouts.SCHEMA, data, project)['layouts']
    assert loaded == layout and layouts.is_current(project, loaded)

    def current(**values):
        changed = dict(layout, electrodes=[layouts.make_electrode(layout, {'values': values}, layout['electrodes'][0])])
        return layouts.is_current(project, changed)
    assert not current(bentonite_rho=3.0) and not current(hole_diameter=100.0) and not current(backfill='None')
    # What is not used does not matter, nor does the name of the material
    assert current(concrete_rho=50.0) and current(backfill='Own value', backfill_rho=2.5)
    for key in ('layers', 'alone'):
        broken = json.loads(json.dumps(data))
        del broken['layouts'][0]['solution'][key]
        assert not layouts.is_current(project, layouts.load(layouts.SCHEMA, broken, project)['layouts'][0])


def test_file_without_backfill():
    project, layout, _model = _solved([('rod', {}), ('mesh', {}), ('plate', {'x': 20.0})], 100.0)
    data = json.loads(json.dumps({'layouts': [layout]}))
    for item in data['layouts'][0]['electrodes']:
        for code in layouts._BACKFILL_CODES:
            item['values'].pop(code, None)
    del data['layouts'][0]['solution']['alone']
    loaded, = layouts.load(1, data, project)['layouts']
    assert loaded == layout and layouts.is_current(project, loaded)


# Views ---------------------------------------------------------------------------

@pytest.mark.parametrize('kind, values, pieces, bounds, depths', [
    ('rod', {'x': 1.0}, 1, (.925, -.075, 1.075, .075), (.5, 3.5)),
    ('mesh', {'n_x': 2, 'n_y': 2}, 4, (-.15, -.15, 10.15, 10.15), (.4, .6)),
    ('plate', {}, 1, (-.45, -.15, .45, .15), (1.05, 1.95)),
    ('plate', {'angle': 90.0}, 1, (-.15, -.45, .15, .45), (1.05, 1.95)),
    ('plate', {'position': 'Horizontal', 'pit_width': 1.2}, 1, (-.6, -.45, .6, .45), (1.35, 1.65))])
def test_shape_for_the_views(kind, values, pieces, bounds, depths):
    _project, layout = _site([(kind, _filled(2.5, **values))])
    shape = backfill.display(layout['electrodes'][0])
    points = np.array([point for piece in shape['plan'] for point in piece])
    assert len(shape['plan']) == pieces and (shape['top'], shape['bottom']) == depths
    assert (*points.min(axis=0), *points.max(axis=0)) == pytest.approx(bounds, abs=1e-3)
    for piece in np.array(shape['plan']):       # all in the same direction
        x, y = piece.T
        assert np.sum(x*np.roll(y, -1) - y*np.roll(x, -1)) > 0
    assert backfill.display(backfill.without(layout['electrodes'][0])) is None


def test_section_through_the_soil():
    project, layout = _site([('rod', _filled(2.5)), ('mesh', {})])
    drawing = soilsection.drawing(layout, layouts.soil(project, layout))
    tones = [layer['tone'] for layer in drawing['layers']]
    assert tones.index('area-1') < tones.index('area-3') < tones.index('series-1')
    assert drawing['description'].endswith('1 of 2 electrodes have backfill.')
