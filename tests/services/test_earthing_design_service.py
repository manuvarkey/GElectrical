"""Earthing design through the services (ADR 0080)"""

import base64
import json
import os
import threading
import zipfile
from types import SimpleNamespace

import earthing as library
import numpy as np
import pytest

from conftest import RADIAL, ROOT, SAMPLE, wait_job
from gelectrical.core import constants
from gelectrical.core.standards import permissible_touch_voltage
from gelectrical.design.earthing import layout as layouts, permissible, solver
from modern.backend.protocol import ServiceError


def _value(runtime, method, **params):
    return runtime.call(method, params)['value']


def _layout(runtime, uid):
    return runtime.call('earthing_design.layout', {'layout': uid})


def _networks(runtime):
    return {item['uid']: item for item in runtime.call('earthnetworks.get')}


def _finished(runtime, method, **params):
    job = runtime.call(method, params)
    state = wait_job(runtime, job['job'])
    return state


MESH = {'x': 0, 'y': 0, 'length_x': 10, 'length_y': 10, 'conductor': 'Strip', 'width': 50}
ROD = {'x': 15, 'y': 5, 'depth': .5, 'length': 3, 'diameter': 16}


@pytest.fixture
def site(runtime):
    """The sample with a layout: a mesh on one earth network, a rod on another"""
    runtime.call('project.open', {'path': SAMPLE})
    networks = [{'uid': uid, 'name': n['name'], 'r_earth': n['r_earth'], 'notes': ''}
                for uid, n in _networks(runtime).items()]
    networks += [{'name': 'Mesh', 'r_earth': 2}, {'name': 'Rod', 'r_earth': 50}]
    runtime.call('earthnetworks.set', {'networks': networks})
    a, b = [uid for uid, n in _networks(runtime).items() if n['name'] in ('Mesh', 'Rod')]
    uid = _value(runtime, 'earthing_design.add_layout', name='Site')
    for network in (a, b):
        runtime.call('earthing_design.add_network', {'layout': uid, 'network': network})
    mesh, rod = _value(runtime, 'earthing_design.add', layout=uid, electrodes=[
        {'type': 'mesh', 'network': a, 'values': MESH}, {'type': 'rod', 'network': b, 'values': ROD}])
    return {'uid': uid, 'a': a, 'b': b, 'mesh': mesh, 'rod': rod}


def _solve(runtime, site):
    state = _finished(runtime, 'earthing_design.solve', layout=site['uid'])
    assert state['status'] == 'finished', state
    return state['result']


def test_solve_writes_the_resistances(runtime, site):
    before = _networks(runtime)
    assert _solve(runtime, site) == {'layout': site['uid'], 'applied': True}
    # The same geometry entered in the library
    network = library.Network(100, 1)
    network.add_mesh([0, 0, -.5], 10, 10, 3, 3, .05)
    network.add_subnet(0)
    network.add_rod([15, 5, -.5], .008, 3, size=.3)     # 10 pieces, as 0.5 m is long for it
    network.generate_model(.5)
    network.solve_model()
    r = network.resistance_matrix()
    result = _layout(runtime, site['uid'])['result']
    assert result['current'] and result['networks'] == [site['a'], site['b']]
    assert np.array(result['r']) == pytest.approx(r)
    assert 0 < result['check'] < .02
    after = _networks(runtime)
    assert after[site['a']]['r_earth'] == pytest.approx(r[0, 0], abs=1e-6)
    assert after[site['b']]['r_earth'] == pytest.approx(r[1, 1], abs=1e-6)
    assert after[site['a']]['basis'] == 'Earthing design'
    # One undo entry for the whole result
    runtime.call('history.undo')
    assert _networks(runtime) == before
    assert _layout(runtime, site['uid'])['result'] is None
    runtime.call('history.redo')
    assert _layout(runtime, site['uid'])['result']['current']


def test_progress_in_whole_percents(runtime, site, events):
    """The library reports each of its elements, up to thousands"""
    _solve(runtime, site)
    parts = [e['fraction'] for e in events if e.get('event') == 'progress' and e['kind'] == 'earthing_solve']
    whole = [int(100*part) for part in parts]
    assert 10 < len(whole) == len(set(whole)) and whole == sorted(whole)


def test_geometry_change_makes_the_result_out_of_date(runtime, site):
    _solve(runtime, site)
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [site['mesh']],
                                         'changes': {'values': {'name': 'Main mesh'}}})
    assert _layout(runtime, site['uid'])['result']['current']      # only a name
    runtime.call('earthing_design.move', {'layout': site['uid'], 'uids': [site['rod']], 'dx': 1, 'dy': 0})
    assert not _layout(runtime, site['uid'])['result']['current']
    with pytest.raises(ServiceError, match='Run the earthing calculation first'):
        runtime.call('earthing_design.map', {'layout': site['uid'], 'kind': 'step', 'currents': {site['a']: 100}})
    runtime.call('history.undo')
    assert _layout(runtime, site['uid'])['result']['current']


def test_networks_of_a_layout_are_locked(runtime, site):
    items = [{k: n[k] for k in ('uid', 'name', 'r_earth', 'notes')} for n in _networks(runtime).values()]
    changed = [dict(n, r_earth=9) if n['uid'] == site['a'] else n for n in items]
    with pytest.raises(ServiceError, match='worked out in the earthing layout Site'):
        runtime.call('earthnetworks.set', {'networks': changed})
    with pytest.raises(ServiceError, match='used in the earthing layout Site'):
        runtime.call('earthnetworks.set', {'networks': [n for n in items if n['uid'] != site['a']]})
    renamed = [dict(n, name='Renamed') if n['uid'] == site['a'] else n for n in items]
    runtime.call('earthnetworks.set', {'networks': renamed})
    # In one layout only
    other = _value(runtime, 'earthing_design.add_layout')
    with pytest.raises(ServiceError, match='already in the layout Site'):
        runtime.call('earthing_design.add_network', {'layout': other, 'network': site['a']})
    # Out of the layout it keeps the value and can be changed
    _solve(runtime, site)
    r = _networks(runtime)[site['a']]['r_earth']
    runtime.call('earthing_design.remove_network', {'layout': site['uid'], 'network': site['a']})
    network = _networks(runtime)[site['a']]
    assert (network['r_earth'], network['basis'], network['layout']) == (r, 'Entered', None)
    assert [e['uid'] for e in _layout(runtime, site['uid'])['electrodes']] == [site['rod']]


def test_drawing_keeps_the_analysis_results(runtime, site):
    job = runtime.call('analysis.start', {})
    assert wait_job(runtime, job['job'])['status'] == 'finished'
    runtime.call('earthing_design.move', {'layout': site['uid'], 'uids': [site['rod']], 'dx': 1, 'dy': 0})
    assert not runtime.call('analysis.status')['results']['stale']
    # New resistances change the network that was analysed
    _solve(runtime, site)
    assert runtime.call('analysis.status')['results']['stale']


def _map(runtime, site, kind, **params):
    state = _finished(runtime, 'earthing_design.map', layout=site['uid'], kind=kind, **params)
    assert state['status'] == 'finished', state
    result = state['result']
    values = np.frombuffer(base64.b64decode(result['values']), '<f4').reshape(result['ny'], result['nx'])
    return result, values


def test_maps(runtime, site):
    _solve(runtime, site)
    with pytest.raises(ServiceError, match='Enter the earth current'):
        runtime.call('earthing_design.map', {'layout': site['uid'], 'kind': 'touch'})
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100}})
    layout = _layout(runtime, site['uid'])
    assert layout['result']['current'] and layout['result']['voltages'][site['a']] == pytest.approx(
        100*layout['result']['r'][0][0])
    potential, v = _map(runtime, site, 'potential')
    rise = layout['result']['voltages'][site['a']]
    assert .5*rise < potential['max'] < rise
    # No earthed metal: touch voltage everywhere against the first network
    touch, t = _map(runtime, site, 'touch')
    assert touch['everywhere'] and np.allclose(t, abs(rise - v), atol=.05)
    assert touch['limit'] == pytest.approx(permissible_touch_voltage(.5))     # IS 3043
    # Earthed metal in the middle of a mesh window: only around it, and on the other network the transferred voltage
    box = {'kind': 'equipment', 'points': [[2, 2], [3, 2], [3, 3], [2, 3]], 'network': site['a']}
    outline, = _value(runtime, 'earthing_design.add', layout=site['uid'], outlines=[box])
    assert _layout(runtime, site['uid'])['result']['current']     # an outline is not an electrode
    near, n = _map(runtime, site, 'touch')
    assert not near['everywhere'] and np.isnan(n).any() and near['max'] < touch['max']
    x, y = near['at']
    assert 1 <= x <= 4 and 1 <= y <= 4
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [outline],
                                         'changes': {'network': site['b']}})
    assert _map(runtime, site, 'touch')[0]['max'] > near['max']
    step, _s = _map(runtime, site, 'step')
    assert 0 < step['max'] < rise and step['limit'] is None


def _area(path):
    """Area (m²) and bounds of a path of the map, from its millimetre steps"""
    total, points = 0, []
    for ring in path.replace('z', '').split('M')[1:]:
        start, _l, steps = ring.partition('l')
        moves = np.array([start.split()] + [step.split() for step in _pairs(steps)], dtype=float)/1000
        corners = np.cumsum(moves, axis=0)
        x, y = corners.T
        total += (x @ np.roll(y, -1) - y @ np.roll(x, -1))/2
        points += corners.tolist()
    points = np.array(points)
    return abs(total), (*points.min(axis=0), *points.max(axis=0))


def _pairs(text):
    numbers = text.split()
    return [' '.join(numbers[k:k+2]) for k in range(0, len(numbers), 2)]


def test_bands_and_contour_lines(runtime, site):
    """The shapes that are drawn agree with the values of the map"""
    _solve(runtime, site)
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100}})
    result, values = _map(runtime, site, 'potential')
    nx, ny, spacing = result['nx'], result['ny'], result['spacing']
    values = values.reshape(ny, nx)
    bands = result['bands']
    assert bands[0]['from'] == 0 and bands[-1]['to'] >= result['max'] > bands[-1]['from']
    assert [band['to'] for band in bands[:-1]] == [band['from'] for band in bands[1:]]
    assert _area(bands[0]['path'])[0] == pytest.approx((nx - 1)*(ny - 1)*spacing**2, rel=1e-3)
    for band in bands[1:]:
        # The area above a value, against a count of the points above it
        cells = (values > band['from'])*np.pad(np.ones((ny - 2, nx - 2)), 1, constant_values=.5)
        assert _area(band['path'])[0] == pytest.approx(cells.sum()*spacing**2, rel=.05, abs=1)
    assert [line['value'] for line in result['lines']] == [band['from'] for band in bands[1:]]
    for line in result['lines']:
        column, row = [round((c - o)/spacing) for c, o in zip(line['label'], (result['x0'], result['y0']))]
        near = values[max(row - 1, 0):row + 2, max(column - 1, 0):column + 2]
        assert near.min() <= line['value'] <= near.max()

    # More steps and a larger area, as set in the layout; neither changes the resistances
    x0 = result['x0']
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'values': {'map_steps': 20, 'map_margin': 12}})
    assert _layout(runtime, site['uid'])['result']['current']
    more, _values = _map(runtime, site, 'potential')
    assert len(bands) < len(more['bands']) <= 21
    assert more['x0'] == pytest.approx(x0 - 7, abs=1) and more['max'] == pytest.approx(result['max'], rel=.02)


def test_touch_bands_stop_at_the_limit(runtime, site):
    _solve(runtime, site)
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 400}})
    box = {'kind': 'equipment', 'points': [[2, 2], [3, 2], [3, 3], [2, 3]], 'network': site['a']}
    outline, = _value(runtime, 'earthing_design.add', layout=site['uid'], outlines=[box])
    result, _values = _map(runtime, site, 'touch')
    limit = permissible_touch_voltage(.5)
    assert result['limit'] == pytest.approx(limit) and result['max'] > limit
    assert [band['over'] for band in result['bands']] == [band['from'] >= limit for band in result['bands']]
    assert limit in [pytest.approx(band['from']) for band in result['bands']]
    # Only within 1 m of the equipment, and its highest value is that of the map
    bounds = _area(result['bands'][0]['path'])[1]
    assert bounds == pytest.approx((1, 1, 4, 4), abs=.05)
    assert result['outlines'][outline]['value'] == pytest.approx(result['max'])
    assert result['outlines'][outline]['ok'] is False and result['within_limit'] is False


def test_isolated_metal(runtime, site):
    """A fence without a connection to earth has the average voltage of the ground along it"""
    _solve(runtime, site)
    before = _layout(runtime, site['uid'])['result']
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 400}})
    fence = {'kind': 'fence', 'points': [[-1, -1], [11, -1], [11, 11], [-1, 11], [-1, -1]]}
    box = {'kind': 'equipment', 'points': [[2, 2], [3, 2], [3, 3], [2, 3]]}
    uids = _value(runtime, 'earthing_design.add', layout=site['uid'],
                  outlines=[fence, box, dict(box, kind='building'), dict(box, kind='area', isolated=True)])
    layout = _layout(runtime, site['uid'])
    assert [item['isolated'] for item in layout['outlines']] == [True, True, False, False]
    assert [item['uids'] for item in layout['warnings']] == [[uids[1]]]     # equipment must be earthed
    assert layout['result']['current'] and layout['result']['r'] == before['r']

    # Nothing is connected: the network everywhere, and the isolated metal as well
    potential, v = _map(runtime, site, 'potential')
    touch, _t = _map(runtime, site, 'touch')
    assert touch['everywhere'] and set(touch['outlines']) == set(uids[:2])
    result = touch['outlines'][uids[0]]
    column, row = [round((c - o)/touch['spacing']) for c, o in zip(result['at'], (touch['x0'], touch['y0']))]
    assert result['value'] == pytest.approx(abs(result['metal'] - v[row, column]), abs=.1)
    places = [(x, y) for x in range(-1, 12) for y in (-1, 11)] + [(x, y) for x in (-1, 11) for y in range(0, 11)]
    along = [v[round((y - potential['y0'])/potential['spacing']), round((x - potential['x0'])/potential['spacing'])]
             for x, y in places]
    assert min(along) < result['metal'] < max(along)
    assert result['metal'] == pytest.approx(np.mean(along), rel=.03)

    # Only for reference: left out. Another kind gets its own default
    change = lambda uid, **changes: runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [uid],
                                                                         'changes': changes})
    change(uids[1], isolated=False)
    layout = _layout(runtime, site['uid'])
    assert layout['warnings'] == [] and set(_map(runtime, site, 'touch')[0]['outlines']) == {uids[0]}
    change(uids[2], kind='fence')
    assert _layout(runtime, site['uid'])['outlines'][2]['isolated']
    change(uids[2], isolated=False)
    # With earthed metal the map is limited to the metal, isolated or not
    change(uids[1], network=site['a'])
    touch, t = _map(runtime, site, 'touch')
    assert not touch['everywhere'] and np.isnan(t).any() and set(touch['outlines']) == set(uids[:2])
    assert touch['outlines'][uids[1]]['metal'] == pytest.approx(400*before['r'][0][0], rel=1e-6)
    bounds = _area(touch['bands'][0]['path'])[1]
    assert bounds == pytest.approx((-2, -2, 12, 12), abs=.1)


def _outlines(runtime, site):
    state = _finished(runtime, 'earthing_design.outlines', layout=site['uid'])
    assert state['status'] == 'finished', state
    return state['result']


def test_touch_voltage_of_outlines_without_the_map(runtime, site):
    """The results of the outlines come without the map, with its values: earthed, isolated and transferred metal,
    and currents with an angle"""
    _solve(runtime, site)
    fence = {'kind': 'fence', 'points': [[-1, -1], [11, -1], [11, 11], [-1, 11], [-1, -1]]}
    box = {'kind': 'equipment', 'points': [[2, 2], [3, 2], [3, 3], [2, 3]]}
    uids = _value(runtime, 'earthing_design.add', layout=site['uid'], outlines=[
        fence, dict(box, network=site['a']), dict(box, network=site['b'], points=[[6, 6], [7, 6], [7, 7], [6, 7]]),
        dict(box, kind='area', network=site['a'], points=[[12, 0], [18, 0], [18, 8], [12, 8]]),
        dict(box, kind='building')])
    with pytest.raises(ServiceError, match='Enter the earth current'):
        runtime.call('earthing_design.outlines', {'layout': site['uid']})
    for currents in ({site['a']: 400}, {site['a']: [300, -200], site['b']: [0, 40]}):
        runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': currents})
        found = _outlines(runtime, site)
        touch = _map(runtime, site, 'touch')[0]
        # The building is only for reference
        assert set(found['outlines']) == set(touch['outlines']) == set(uids[:4])
        assert found['limit'] == touch['limit']
        for uid in uids[:4]:
            mine, theirs = found['outlines'][uid], touch['outlines'][uid]
            assert mine['at'] == theirs['at'] and mine['ok'] == theirs['ok']
            assert mine['value'] == pytest.approx(theirs['value'], rel=1e-9)
            assert mine['metal'] == pytest.approx(theirs['metal'], rel=1e-9)
    # Out of date after a change of the electrodes
    runtime.call('earthing_design.move', {'layout': site['uid'], 'uids': [site['rod']], 'dx': 1, 'dy': 0})
    with pytest.raises(ServiceError, match='Run the earthing calculation first'):
        runtime.call('earthing_design.outlines', {'layout': site['uid']})


def test_voltages_along_a_line(runtime, site):
    """The profile has the values of the maps at their points, and the step voltage nearly so"""
    _solve(runtime, site)
    with pytest.raises(ServiceError, match='Enter the earth current'):
        runtime.call('earthing_design.profile', {'layout': site['uid'], 'start': [-2, 5], 'end': [12, 5]})
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100, site['b']: 10}})
    with pytest.raises(ServiceError, match='2 different points'):
        runtime.call('earthing_design.profile', {'layout': site['uid'], 'start': [1, 1], 'end': [1, 1]})
    state = _finished(runtime, 'earthing_design.profile', layout=site['uid'], start=[-2, 5], end=[12, 5])
    assert state['status'] == 'finished', state
    line = state['result']
    distance = np.array(line['distance'])
    assert distance[0] == 0 and distance[-1] == pytest.approx(14) and len(distance) == 141
    # The touch voltage is that of the earth network with the highest voltage
    voltages = _layout(runtime, site['uid'])['result']['voltages']
    assert line['network'] == max(voltages, key=voltages.get) and line['limits']['touch'] is not None
    potential, v = _map(runtime, site, 'potential')
    step, s = _map(runtime, site, 'step')
    row = round((5 - potential['y0'])/potential['spacing'])
    for k in range(0, 141, 10):
        column = round((-2 + distance[k] - potential['x0'])/potential['spacing'])
        assert line['potential'][k] == pytest.approx(v[row, column], rel=1e-4)
        # The map takes 16 directions on its grid, the line exact points one step away
        assert line['step'][k] == pytest.approx(s[row, column], rel=.05, abs=.5)
    # Without an angle between the currents the voltages add up as numbers
    rise = voltages[line['network']]
    assert np.allclose(line['touch'], np.abs(rise - np.array(line['potential'])), atol=.01)
    # The places of the electrodes and outlines along the line: the edges of the mesh at 2 m and 12 m from A
    marks = {item['at'] for item in line['crossings']['electrodes'] if item['uid'] == site['mesh']}
    assert {2.0, 12.0} <= marks and not any(item['uid'] == site['rod'] for item in line['crossings']['electrodes'])


def test_saved_lines(runtime, site, tmp_path):
    """Lines of the voltages along them are items of the layout: added, changed, moved, deleted with undo, and
    saved in the file"""
    uid, = _value(runtime, 'earthing_design.add', layout=site['uid'],
                  lines=[{'name': 'Across the gate', 'points': [[-2, 5], [12, 5]]}])
    assert _layout(runtime, site['uid'])['lines'] == [{'uid': uid, 'name': 'Across the gate',
                                                       'points': [[-2.0, 5.0], [12.0, 5.0]]}]
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [uid], 'changes': {'name': 'Gate'}})
    runtime.call('earthing_design.move', {'layout': site['uid'], 'uids': [uid], 'dx': 1, 'dy': 0})
    assert _layout(runtime, site['uid'])['lines'][0] == {'uid': uid, 'name': 'Gate', 'points': [[-1.0, 5.0], [13.0, 5.0]]}
    with pytest.raises(ServiceError, match='Unknown change'):
        runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [uid], 'changes': {'network': site['a']}})
    with pytest.raises(ServiceError, match='two points'):
        runtime.call('earthing_design.add', {'layout': site['uid'], 'lines': [{'points': [[0, 0], [1, 0], [2, 1]]}]})
    path = str(tmp_path / 'lines.gepro')
    runtime.call('project.save_as', {'path': path})
    runtime.call('project.open', {'path': path})
    assert _layout(runtime, site['uid'])['lines'][0]['name'] == 'Gate'
    runtime.call('earthing_design.delete', {'layout': site['uid'], 'uids': [uid]})
    assert _layout(runtime, site['uid'])['lines'] == []
    runtime.call('history.undo')
    assert len(_layout(runtime, site['uid'])['lines']) == 1


def test_isolated_fence_against_its_posts(runtime, site):
    """The average along the fence, against a model with each post as an electrode without a current"""
    currents = {site['a']: 400}
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': currents})
    corners = [[-1, -1], [11, -1], [11, 11], [-1, 11], [-1, -1]]
    fence, = _value(runtime, 'earthing_design.add', layout=site['uid'], outlines=[{'kind': 'fence', 'points': corners}])
    _solve(runtime, site)
    average = _map(runtime, site, 'touch')[0]['outlines'][fence]
    networks = [{'uid': uid, 'name': n['name'], 'r_earth': n['r_earth'], 'notes': ''}
                for uid, n in _networks(runtime).items()]
    runtime.call('earthnetworks.set', {'networks': networks + [{'name': 'Fence', 'r_earth': 20}]})
    own, = [uid for uid, n in _networks(runtime).items() if n['name'] == 'Fence']
    runtime.call('earthing_design.add_network', {'layout': site['uid'], 'network': own})
    posts = [(x, y) for x in range(-1, 12, 3) for y in (-1, 11)] + [(x, y) for x in (-1, 11) for y in (2, 5, 8)]
    runtime.call('earthing_design.add', {'layout': site['uid'], 'electrodes': [
        {'type': 'rod', 'network': own, 'values': dict(ROD, x=float(x), y=float(y), length=.6, depth=.05)}
        for x, y in posts]})
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [fence], 'changes': {'network': own}})
    _solve(runtime, site)
    exact = _map(runtime, site, 'touch')[0]['outlines'][fence]
    assert average['metal'] == pytest.approx(exact['metal'], rel=.05)
    assert average['value'] == pytest.approx(exact['value'], rel=.07)      # ADR 0080 D6: 4 % low here


def test_results_of_components(runtime, site, tmp_path):
    """The currents of the electrodes add up to those of their networks, also after opening"""
    rod, = _value(runtime, 'earthing_design.add', layout=site['uid'], electrodes=[
        {'type': 'rod', 'network': site['a'], 'values': dict(ROD, x=0, y=0)}])
    _solve(runtime, site)
    assert _layout(runtime, site['uid'])['result']['electrode_results'] == {}
    runtime.call('earthing_design.set_layout', {'layout': site['uid'],
                                                'currents': {site['a']: 100, site['b']: -40}})
    path = str(tmp_path/'site.gepro')
    runtime.call('project.save_as', {'path': path})
    runtime.call('project.open', {'path': path})
    result = _layout(runtime, site['uid'])['result']
    rows = {uid: {row['caption']: row['value'] for row in rows} for uid, rows in result['electrode_results'].items()}
    assert rows[site['mesh']]['IE'] + rows[rod]['IE'] == pytest.approx(100, rel=1e-6)
    assert rows[site['rod']]['IE'] == pytest.approx(-40) and rows[site['rod']]['Share'] == pytest.approx(100)
    assert rows[site['rod']]['IE per metre'] == pytest.approx(40/3)
    r = result['r']
    assert rows[rod]['UE'] == pytest.approx(100*r[0][0] - 40*r[0][1])
    networks = {row['caption']: row['value'] for row in result['network_results'][site['b']]}
    assert networks['RE'] == pytest.approx(r[1][1]) and networks['RT to Mesh'] == pytest.approx(r[0][1])
    assert networks['UE'] == pytest.approx(abs(100*r[0][1] - 40*r[1][1]))


def test_electrode_on_another_one_is_reported(runtime, site):
    assert _layout(runtime, site['uid'])['warnings'] == []
    copy, = _value(runtime, 'earthing_design.add', layout=site['uid'], electrodes=[
        {'type': 'rod', 'network': site['b'], 'values': ROD}])
    warning, = _layout(runtime, site['uid'])['warnings']
    assert copy in warning['uids'] and 'no effect' in warning['text']


def test_soil_coupling_and_the_analysis_results(runtime, site):
    """The transfer resistance goes to the network analysis: a change of it makes the results out of date"""
    assert runtime.call('earthnetworks.couplings') == []
    _solve(runtime, site)
    r = _layout(runtime, site['uid'])['result']['r']
    assert runtime.call('earthnetworks.couplings') == [
        {'a': site['a'], 'b': site['b'], 'r_ohm': pytest.approx(r[0][1]), 'layout': 'Site'}]

    def stale():
        return runtime.call('analysis.status')['results']['stale']

    def analyse():
        job = runtime.call('analysis.start', {})
        assert wait_job(runtime, job['job'])['status'] == 'finished' and not stale()

    analyse()
    # Drawing changes neither the resistances nor the coupling that the analysis uses
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [site['rod']],
                                         'changes': {'values': {'length': 4}}})
    assert not stale() and runtime.call('earthnetworks.couplings')
    # Without the layout the networks are independent, though their resistances stay
    before = {uid: n['r_earth'] for uid, n in _networks(runtime).items()}
    runtime.call('earthing_design.remove_layout', {'layout': site['uid']})
    assert {uid: n['r_earth'] for uid, n in _networks(runtime).items()} == before
    assert runtime.call('earthnetworks.couplings') == [] and stale()
    runtime.call('history.undo')
    assert runtime.call('earthnetworks.couplings')


def test_fault_duration_of_the_analysis_and_an_own_value(runtime):
    runtime.call('project.open', {'path': os.path.join(ROOT, 'tests', 'projects', 'cov_earth_cases.gepro')})
    uid = _value(runtime, 'earthing_design.add_layout', name='Site')
    for network, item in _networks(runtime).items():
        if item['r_earth']:
            runtime.call('earthing_design.add_network', {'layout': uid, 'network': network})

    def fields():
        return {item['code'] for item in _layout(runtime, uid)['field_schema'] if item.get('enabled', True)}

    # Without a fault the entered value counts
    layout = _layout(runtime, uid)
    assert layout['duration']['text'] == '0.5 s' and 'fault_time' in fields()
    assert layout['limits']['touch'] == pytest.approx(permissible_touch_voltage(.5))

    assert wait_job(runtime, runtime.call('analysis.start', {})['job'])['status'] == 'finished'
    nodes = {node['key']: {row['caption']: row['value'] for row in node['results']}
             for node in runtime.call('analysis.results')['nodes']}
    compared = 0
    for fault in runtime.call('earthing_design.faults', {'layout': uid})['faults']:
        rows = nodes[fault['node']]
        if not rows.get('UE permissible'):
            continue
        # The limit is the one that the network analysis has for UE of the same fault
        runtime.call('earthing_design.use_fault', {'layout': uid, 'node': fault['node']})
        layout = _layout(runtime, uid)
        assert layout['limits']['touch'] == pytest.approx(rows['UE permissible'])
        assert layout['duration'] == {'text': fault['duration'], 'basis': rows['tF basis (UE permissible)']}
        assert layout['fault']['current'] and 'fault_time' not in fields()
        compared += 1
    assert compared >= 3

    # An own value overrides it, and the fault stays
    runtime.call('earthing_design.set_layout', {'layout': uid, 'values': {'fault_time_from': 'Value entered here'}})
    runtime.call('earthing_design.set_layout', {'layout': uid, 'values': {'fault_time': .2}})
    layout = _layout(runtime, uid)
    assert layout['duration']['text'] == '0.2 s' and layout['fault'] and 'fault_time' in fields()
    assert layout['limits']['touch'] == pytest.approx(permissible_touch_voltage(.2))


def test_limits_for_long_and_short_faults(runtime, site):
    def limits(standard, t_s):
        runtime.call('earthing_design.set_layout', {'layout': site['uid'],
                                                    'values': {'limit': standard, 'fault_time': t_s}})
        return _layout(runtime, site['uid'])['limits']
    # IEEE 80 is for faults of up to 3 s
    assert limits('IEEE 80, 70 kg', 3.0)['touch'] > 50
    long = limits('IEEE 80, 70 kg', 5.0)
    assert long['touch'] is None and long['step'] is None and 'up to 3 s' in long['note']
    assert limits('IEEE 80, 70 kg', .02) == limits('IEEE 80, 70 kg', .03)
    # IS 3043 has a value for any duration
    assert limits('IS 3043 / IEC 61936-1', 100.0)['touch'] == 75
    # A fault that is never cleared
    fault = {'node': 'N[1]', 'name': 'B1', 'i_k1_ka': 1.5, 't_s': constants.NEVER_CLEARED_S, 'basis': 'Q1, not cleared'}
    layout = dict(layouts.new_layout('Site'), fault=layouts.check_fault(fault))
    assert layouts.fault_time(layout) == (constants.NEVER_CLEARED_S, 'Q1, not cleared')
    assert layouts.time_text(constants.NEVER_CLEARED_S) == 'not cleared'
    # A fault of an older file has no duration
    del fault['t_s']
    layout['fault'] = layouts.check_fault(fault)
    assert layouts.fault_time(layout)[0] == .5


def test_saved_and_opened(runtime, site, tmp_path):
    _solve(runtime, site)
    path = str(tmp_path/'site.gepro')
    runtime.call('project.save_as', {'path': path})
    before, networks = _layout(runtime, site['uid']), _networks(runtime)
    runtime.call('project.open', {'path': path})
    assert _layout(runtime, site['uid']) == before and _networks(runtime) == networks
    # A map after opening solves again first
    assert _map(runtime, site, 'step', currents={site['a']: 10})[0]['max'] > 0

    # A module of a newer program is kept as stored and not edited
    with zipfile.ZipFile(path) as archive:
        members = {name: json.loads(archive.read(name)) for name in archive.namelist()}
    members['proj_design_earthing.json']['schema'] = 99
    members['proj_design_future.json'] = {'module': 'future', 'schema': 1, 'data': {'a': [1]}}
    members['document.json']['_files'].append('proj_design_future.json')
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, json.dumps(data))
    runtime.call('project.open', {'path': path})
    assert runtime.call('earthing_design.layouts')['editable'] is False
    with pytest.raises(ServiceError, match='newer version'):
        runtime.call('earthing_design.add_layout')
    again = str(tmp_path/'again.gepro')
    runtime.call('project.save_as', {'path': again})
    with zipfile.ZipFile(again) as archive:
        for name in ('proj_design_earthing.json', 'proj_design_future.json'):
            assert json.loads(archive.read(name)) == members[name]


def test_projects_without_layouts_have_no_member(runtime, tmp_path):
    runtime.call('project.open', {'path': RADIAL})
    uid = _value(runtime, 'earthing_design.add_layout')
    runtime.call('earthing_design.remove_layout', {'layout': uid})
    path = str(tmp_path/'plain.gepro')
    runtime.call('project.save_as', {'path': path})
    with zipfile.ZipFile(path) as archive:
        assert not [name for name in archive.namelist() if name.startswith('proj_design_')]


def test_damaged_layout_is_read_as_far_as_possible(runtime, site, tmp_path):
    path = str(tmp_path/'site.gepro')
    runtime.call('project.save_as', {'path': path})
    with zipfile.ZipFile(path) as archive:
        members = {name: json.loads(archive.read(name)) for name in archive.namelist()}
    layout = members['proj_design_earthing.json']['data']['layouts'][0]
    layout['electrodes'][0]['values']['n_x'] = 1e9
    layout['values']['element_size'] = 'x'
    layout['networks'].append('N999')
    layout['solution'] = {'networks': 'x'}
    members['proj_design_earthing.json']['data']['layouts'] += [None, 5]
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, json.dumps(data))
    runtime.call('project.open', {'path': path})
    loaded = _layout(runtime, site['uid'])
    assert [e['uid'] for e in loaded['electrodes']] == [site['rod']]
    assert loaded['values']['element_size'] == .5 and loaded['result'] is None


def test_input_errors(runtime, site):
    def fails(text, method, **params):
        with pytest.raises(ServiceError, match=text):
            runtime.call('earthing_design.' + method, dict(params, layout=site['uid']))
    revision = runtime.call('project.state')['revision']
    rod = {'type': 'rod', 'network': site['a'], 'values': {}}
    fails('Length: must be at least', 'add', electrodes=[dict(rod, values={'length': 0})])
    fails('Unknown value', 'add', electrodes=[dict(rod, values={'colour': 1})])
    fails('Choose an earth network', 'add', electrodes=[dict(rod, network='N999')])
    fails('Unknown electrode type', 'add', electrodes=[dict(rod, type='ring')])
    fails('At least 2', 'add', electrodes=[{'type': 'strip', 'network': site['a'], 'points': [[0, 0], [0, 0]]}])
    fails('above the ground', 'add', electrodes=[{'type': 'plate', 'network': site['a'],
                                                 'values': {'depth': .2, 'height': 1}}])
    fails('At least 3', 'add', outlines=[{'kind': 'building', 'points': [[0, 0], [1, 1]]}])
    fails('Unknown electrode', 'delete', uids=[site['uid']])
    assert runtime.call('project.state')['revision'] == revision
    # Electrodes of two networks that touch: found by the calculation
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [site['rod']], 'changes': {
        'values': {'x': 5, 'y': 5}}})
    state = _finished(runtime, 'earthing_design.solve', layout=site['uid'])
    assert state['status'] == 'failed' and 'touch at x = 5.00 m' in state['error']['message']


def test_change_during_the_calculation(runtime, site, monkeypatch):
    """A result of an earlier geometry is not written"""
    # The calculation is held until the edit is made, so that the edit always comes in between
    started, edited, solve = threading.Event(), threading.Event(), solver.solve

    def held(*args):
        started.set()
        assert edited.wait(60)
        return solve(*args)

    monkeypatch.setattr(solver, 'solve', held)
    job = runtime.call('earthing_design.solve', {'layout': site['uid']})
    assert started.wait(60)
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'values': {'soil': 'Own value', 'rho': 50}})
    edited.set()
    state = wait_job(runtime, job['job'])
    assert state['result']['applied'] is False
    assert _layout(runtime, site['uid'])['result'] is None


def test_copies(runtime, site):
    new, = _value(runtime, 'earthing_design.copy', layout=site['uid'], uids=[site['rod']], dx=2, dy=0,
                  network=site['a'])
    copied = next(e for e in _layout(runtime, site['uid'])['electrodes'] if e['uid'] == new)
    assert (copied['values']['x'], copied['network']) == (17, site['a'])
    other = _layout(runtime, _value(runtime, 'earthing_design.add_layout', copy_from=site['uid']))
    assert len(other['electrodes']) == 3 and other['name'] == 'Site copy'
    assert not {n['uid'] for n in other['networks']} & {site['a'], site['b']}
    assert {n['name'] for n in other['networks']} == {'Mesh copy', 'Rod copy'}


def test_mesh_for_the_3d_view(runtime, site):
    with pytest.raises(ServiceError, match='Run the earthing calculation'):
        runtime.call('earthing_design.mesh', {'layout': site['uid']})
    _solve(runtime, site)
    data = runtime.call('earthing_design.mesh', {'layout': site['uid']})
    assert len(data['loc']) == len(data['network']) and data['current'] is None and data['electrode_currents'] is None
    # Each element names its electrode; an electrode that is alone on its network leads all of the current
    assert set(zip(data['electrode'], data['network'])) == {(site['mesh'], site['a']), (site['rod'], site['b'])}
    # The pieces of the rod follow each other over its whole length, with its radius
    rod = [k for k, uid in enumerate(data['electrode']) if uid == site['rod']]
    ends = sorted(tuple(sorted(data['loc'][k][2] + side*data['along'][k][2]/2 for side in (-1, 1))) for k in rod)
    assert ends[0][0] == pytest.approx(-3.5) and ends[-1][1] == pytest.approx(-.5)
    assert all(a[1] == pytest.approx(b[0], abs=2e-4) for a, b in zip(ends, ends[1:]))
    assert {(data['kind'][k], data['radius'][k]) for k in rod} == {('round', .008)}
    strips = [k for k, uid in enumerate(data['electrode']) if uid == site['mesh']]
    assert {data['kind'][k] for k in strips} == {'strip'}
    assert all(np.linalg.norm(data['across'][k]) == pytest.approx(.05) and data['across'][k][2] == 0 for k in strips)
    assert data['density'] is None and data['bands'] is None
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100, site['b']: 7}})
    data = runtime.call('earthing_design.mesh', {'layout': site['uid']})
    assert data['electrode_currents'] == pytest.approx({site['mesh']: 100, site['rod']: 7})


EARTH_CASES = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_topology.gepro')


def test_current_density_against_the_limit(runtime, site):
    """The current of each electrode over its surface, and the elements that add up to both"""
    plate, wire = _value(runtime, 'earthing_design.add', layout=site['uid'], electrodes=[
        {'type': 'plate', 'network': site['b'], 'values': {'x': 20, 'y': 5, 'width': .8, 'height': .5}},
        {'type': 'strip', 'network': site['b'], 'values': {'conductor': 'Round', 'diameter': 12},
         'points': [[15, 8], [15, 14]]}])
    _solve(runtime, site)
    assert _layout(runtime, site['uid'])['result']['density'] is None      # no currents
    currents = {site['a']: 100, site['b']: -60}
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': currents})
    result = _layout(runtime, site['uid'])['result']
    density = result['density']
    surface = {site['rod']: 2*np.pi*.008*3, plate: 2*.8*.5, wire: np.pi*.012*6, site['mesh']: 2*.05*60}
    data = runtime.call('earthing_design.mesh', {'layout': site['uid']})
    for uid, area in surface.items():
        check, = density['checks'][uid]
        assert check['value'] == pytest.approx(data['electrode_currents'][uid]/area, rel=1e-5), uid
        rows = {row['caption']: row['value'] for row in result['electrode_results'][uid]}
        mine = [k for k, other in enumerate(data['electrode']) if other == uid]
        assert rows['Current density'] == check['value'] and rows['Limit'] == check['limit']
        assert rows['Highest density'] == pytest.approx(max(data['density'][k] for k in mine), abs=1e-3)
        assert rows['Highest density'] >= rows['Current density']
        # Elements: current = density times surface. A mesh has fewer pieces where its strips cross
        each = [2*np.pi*data['radius'][k]*np.linalg.norm(data['along'][k]) if data['kind'][k] == 'round'
                else 2*np.linalg.norm(data['along'][k])*np.linalg.norm(data['across'][k]) for k in mine]
        assert sum(each) == pytest.approx(area, rel=.1 if uid == site['mesh'] else 1e-3)
        assert [data['density'][k]*a for k, a in zip(mine, each)] == pytest.approx(
            [data['current'][k] for k in mine], rel=1e-2)
    assert {data['kind'][k] for k, uid in enumerate(data['electrode']) if uid == plate} == {'plate'}
    assert {data['kind'][k] for k, uid in enumerate(data['electrode']) if uid == wire} == {'round'}

    # IS 3043 clause 15.3: 7.57e3/sqrt(rho t); 0.5 s and 100 Ohm.m
    assert density['limit'] == pytest.approx(7570/50**.5) and density['ok'] and density['over'] == []
    assert density['value'] == max(found[0]['value'] for found in density['checks'].values())
    # A longer fault has a lower limit; the bands of the 3D view then have an edge there
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'values': {'fault_time': 100.0}})
    density = _layout(runtime, site['uid'])['result']['density']
    limit = 7570/1e4**.5
    assert density['limit'] == pytest.approx(limit)
    assert density['over'] == [uid for uid, found in density['checks'].items() if found[0]['value'] > limit]
    assert not density['ok'] and density['electrode'] in density['over']
    bands = runtime.call('earthing_design.mesh', {'layout': site['uid']})['bands']
    assert [band['over'] for band in bands] == [band['from'] >= limit for band in bands]
    assert pytest.approx(limit) in [band['from'] for band in bands]
    # The standard is an input of its own. ENA EREC S34 is 0.3 % higher, IEEE 142 is 4.8 times as high and says what it allows
    for standard, k in ((layouts.DENSITY_S34, 1e3*57.7**.5), (layouts.DENSITY_IEEE142, 36300)):
        runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'values': {'density_limit': standard}})
        density = _layout(runtime, site['uid'])['result']['density']
        assert density['limit'] == pytest.approx(k/1e4**.5) and density['standard'] == standard
        assert ('can still dry out' in density['note']) == (standard == layouts.DENSITY_IEEE142)


def test_fault_with_a_worse_current_density(runtime, monkeypatch):
    """The panel names another fault if it is above the limit, and further above it than the chosen one"""
    runtime.call('project.open', {'path': EARTH_CASES})
    uid = _value(runtime, 'earthing_design.add_layout', name='Site')
    networks = [n for n, record in _networks(runtime).items() if record['r_earth']]
    for k, network in enumerate(networks):
        runtime.call('earthing_design.add_network', {'layout': uid, 'network': network})
        _value(runtime, 'earthing_design.add', layout=uid, electrodes=[
            {'type': 'rod', 'network': network, 'values': dict(ROD, x=10*k)}])
    _solve(runtime, {'uid': uid})
    assert wait_job(runtime, runtime.call('analysis.start', {})['job'])['status'] == 'finished'

    def read():
        listed = runtime.call('earthing_design.faults', {'layout': uid})
        return listed['worse_density'], {row['node']: row['density']['value']/row['density']['limit']
                                         for row in listed['faults'] if row['density']}
    worse, share = read()
    low, high = min(share, key=share.get), max(share, key=share.get)
    assert worse is None and share[low] < share[high] < 1
    runtime.call('earthing_design.use_fault', {'layout': uid, 'node': low})
    assert read()[0] is None        # all within the limit
    # The same faults with a limit that is so low that the worst one is above it
    monkeypatch.setitem(permissible.DENSITY_K, layouts.DENSITY_IS3043, (7570*share[high]/2, 7570, 0))
    assert read()[0] == high
    runtime.call('earthing_design.use_fault', {'layout': uid, 'node': high})
    assert read()[0] is None


def test_current_density_of_a_fault_that_is_not_cleared():
    layout = layouts.new_layout('Site')
    # The limit for a current that flows for long, in every material
    for standard in permissible.DENSITY_K:
        layout['values']['density_limit'] = standard
        limit = permissible.density(layout, constants.NEVER_CLEARED_S)
        assert limit.at(100.0) == limit.at(2.5) == limit.at(90.0, concrete=True) == 40
        assert limit.standard == 'ENA TS 41-24' and 'IS 3043:1987' in limit.note and 'No protection' in limit.note
    layout['values']['density_limit'] = layouts.DENSITY_IS3043
    assert permissible.density(layout, 1.0).note == ''


def test_standards_of_the_current_density():
    layout = layouts.new_layout('Site')

    def limit(standard, rho, t_s=1.0, concrete=False):
        layout['values']['density_limit'] = standard
        return permissible.density(layout, t_s).at(rho, concrete)
    # The formulas of the library, for soil and for concrete
    for standard, method in ((layouts.DENSITY_IS3043, 'IS3043'), (layouts.DENSITY_S34, 'S34')):
        for concrete in (False, True):
            assert limit(standard, 90.0, .5, concrete) == pytest.approx(library.max_current_density(90.0, .5, method), rel=1e-9)
    # IEEE 142 equation (4.2): 1140 d/sqrt(rho t) A per metre of rod, d in mm and rho in Ohm.cm
    d, rho, t_s = 16.0, 100.0, .5
    assert limit(layouts.DENSITY_IEEE142, rho, t_s)*np.pi*d/1000 == pytest.approx(1140*d/(rho*100*t_s)**.5, rel=1e-3)
    # IEEE 142 Table 4-7, for 1 s: never above its lowest value (bar of 34.93 mm, 78 A per foot), also in wet concrete. The table
    # gives whole amperes, so its values are known to 0.5/78
    lowest = 78/.3048/(np.pi*.03493)
    assert limit(layouts.DENSITY_IEEE142, 30.0, concrete=True) == pytest.approx(lowest, rel=.5/78)
    assert limit(layouts.DENSITY_IEEE142, 5.0, concrete=True) == limit(layouts.DENSITY_IEEE142, 30.0, concrete=True)
    assert limit(layouts.DENSITY_IEEE142, 90.0, concrete=True) == pytest.approx(12760/90**.5)


def test_standard_of_the_current_density_of_older_files(runtime, tmp_path):
    """It followed the limits of the voltages before it was an input"""
    path = str(tmp_path/'site.gepro')
    runtime.call('project.new')
    cases = ((layouts.LIMIT_IS3043, None, layouts.DENSITY_IS3043), (layouts.LIMIT_IEEE80_50, None, layouts.DENSITY_IS3043),
             (layouts.LIMIT_TS4124, None, layouts.DENSITY_S34),
             (layouts.LIMIT_TS4124, layouts.DENSITY_IEEE142, layouts.DENSITY_IEEE142))      # a stored choice is kept
    for limit, _stored, _expected in cases:
        uid = _value(runtime, 'earthing_design.add_layout', name=limit)
        runtime.call('earthing_design.set_layout', {'layout': uid, 'values': {'limit': limit}})
    runtime.call('project.save_as', {'path': path})
    with zipfile.ZipFile(path) as archive:
        members = {name: json.loads(archive.read(name)) for name in archive.namelist()}
    for layout, (_limit, stored, _expected) in zip(members['proj_design_earthing.json']['data']['layouts'], cases):
        del layout['values']['density_limit']
        if stored:
            layout['values']['density_limit'] = stored
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, json.dumps(data))
    runtime.call('project.open', {'path': path})
    found = [item['values']['density_limit'] for item in runtime.sessions[runtime.active].project.designs['earthing']['data']['layouts']]
    assert found == [expected for _limit, _stored, expected in cases]


def test_currents_of_a_fault_of_the_analysis(runtime):
    """The currents of one fault go into the layout; the voltages follow from the resistance matrix"""
    runtime.call('project.open', {'path': EARTH_CASES})
    # Networks that a fault sends current into, from the analysis
    uid = _value(runtime, 'earthing_design.add_layout', name='Site')
    networks = [n for n in _networks(runtime) if _networks(runtime)[n]['r_earth']]
    for k, network in enumerate(networks):
        runtime.call('earthing_design.add_network', {'layout': uid, 'network': network})
        _value(runtime, 'earthing_design.add', layout=uid, electrodes=[
            {'type': 'rod', 'network': network, 'values': dict(ROD, x=10*k)}])
    assert runtime.call('earthing_design.faults', {'layout': uid}) == {'faults': [], 'worse_density': None, 'stale': False}
    _solve(runtime, {'uid': uid})
    job = runtime.call('analysis.start', {})
    assert wait_job(runtime, job['job'])['status'] == 'finished'
    listed = runtime.call('earthing_design.faults', {'layout': uid})
    assert not listed['stale'] and listed['faults']
    fault = listed['faults'][0]
    # A fault without a current in these networks has no density
    assert [row['density'] is not None for row in listed['faults']] == [any(row['currents'].values()) for row in listed['faults']]
    assert fault['density']['value'] > 0 and fault['density']['limit'] > 0
    # The worst first: against the touch voltage that is permissible for the time each fault lasts
    times = {row['node']: row['t_s'] for row in runtime.sessions[next(iter(runtime.sessions))].analysis.network_faults}
    margins = [max(row['voltages'].values())/permissible_touch_voltage(times[row['node']])
               for row in listed['faults']]
    assert margins == sorted(margins, reverse=True) and margins[0] > 0
    assert fault['name'] and not fault['name'].startswith('N[')

    runtime.call('earthing_design.use_fault', {'layout': uid, 'node': fault['node']})
    layout = _layout(runtime, uid)
    assert layout['fault']['name'] == fault['name'] and layout['fault']['current']
    assert layout['currents'] == fault['currents']
    assert layout['result']['voltages'] == pytest.approx(fault['voltages'])
    # The analysis results are still up to date, and the map can be drawn
    assert not runtime.call('analysis.status')['results']['stale']
    result, _values = _map(runtime, {'uid': uid}, 'potential')
    assert result['max'] < max(fault['voltages'].values())

    # The report has the layout as it is now, and says when the analysis has moved on from the currents in the layout
    html = _report(runtime)
    assert 'Earth currents: line-to-earth fault' in html and 'earlier network analysis' not in html
    runtime.call('earthing_design.set', {'layout': uid, 'uids': [e['uid'] for e in layout['electrodes']],
                                         'changes': {'values': {'length': 6}}})
    _solve(runtime, {'uid': uid})
    job = runtime.call('analysis.start', {})
    assert wait_job(runtime, job['job'])['status'] == 'finished'
    assert _layout(runtime, uid)['fault']['current'] is False and 'earlier network analysis' in _report(runtime)

    # Values typed by the user replace those of the fault
    runtime.call('earthing_design.set_layout', {'layout': uid, 'currents': {networks[0]: 5}})
    layout = _layout(runtime, uid)
    assert layout['fault'] is None and layout['currents'] == {networks[0]: 5}
    with pytest.raises(ServiceError, match='no earth current'):
        runtime.call('earthing_design.use_fault', {'layout': uid, 'node': 'N[x]'})


def test_currents_of_a_fault_are_stored(runtime, site, tmp_path):
    """Phasors and the fault survive saving; copies of the layout start without them"""
    project = runtime.sessions[runtime.active].project
    data = json.loads(json.dumps(project.designs['earthing']['data']))
    data['layouts'][0]['currents'] = {site['a']: [3, -4]}
    data['layouts'][0]['fault'] = {'node': 'N[1]', 'name': 'B1', 'i_k1_ka': 1.5}
    loaded = layouts.load(1, data, project)['layouts'][0]
    assert loaded['currents'] == {site['a']: [3.0, -4.0]} and loaded['fault']['name'] == 'B1'
    assert layouts.shown_currents(loaded['currents']) == {site['a']: 5}
    # Current that comes back out of the soil is negative
    assert layouts.shown_currents({'x': [-3, 4], 'y': -2.5}) == {'x': -5, 'y': -2.5}


def _two_layers(runtime, site, **values):
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'values': dict(
        {'soil': 'Two layers', 'rho_upper': 103, 'rho_lower': 462, 'layer_depth': 2}, **values)})


def test_two_soil_layers(runtime, site):
    """One edit is one undo step; the stored resistance and the soil coupling of the analysis are those of the layers"""
    _solve(runtime, site)
    uniform = _layout(runtime, site['uid'])
    assert uniform['soil'] == {'rho': 100.0, 'rho_lower': None, 'layer_depth': None, 'text': 'Uniform soil of 100 Ω·m'}
    _two_layers(runtime, site)
    layout = _layout(runtime, site['uid'])
    assert layout['soil']['text'] == 'Soil in two layers: 103 Ω·m down to 2 m, 462 Ω·m below'
    assert not layout['result']['current']
    runtime.call('history.undo')
    assert _layout(runtime, site['uid']) == uniform
    runtime.call('history.redo')

    _solve(runtime, site)
    network = library.Network(103, 1, 462, 2)
    network.add_mesh([0, 0, -.5], 10, 10, 3, 3, .05)
    network.add_subnet(0)
    network.add_rod([15, 5, -.5], .008, 3, size=.3)
    network.generate_model(.5)
    network.solve_model()
    r = network.resistance_matrix()
    assert np.array(_layout(runtime, site['uid'])['result']['r']) == pytest.approx(r)
    assert _networks(runtime)[site['a']]['r_earth'] == pytest.approx(r[0, 0], abs=1e-6)
    couplings = runtime.call('earthnetworks.couplings')
    assert [item['r_ohm'] for item in couplings] == [pytest.approx(r[0, 1], abs=1e-6)]


def test_soil_fields_and_their_section(runtime, site):
    fields = {field['code']: field for field in _layout(runtime, site['uid'])['field_schema']}
    shown = [code for code in ('rho', 'rho_upper', 'rho_lower', 'layer_depth', 'soil_section') if fields[code]['enabled']]
    assert shown == ['soil_section'] and 'message' not in fields['soil_section']
    assert 'project settings' in fields['soil']['message']['text']
    _two_layers(runtime, site)
    fields = {field['code']: field for field in _layout(runtime, site['uid'])['field_schema']}
    assert not fields['rho']['enabled'] and fields['rho_lower']['enabled']
    section = fields['soil_section']
    assert section['type'] == 'drawing' and section['message']['text'] == '1 of 2 electrodes reach the lower layer.'
    assert [layer['tone'] for layer in section['drawing']['layers']] == [
        'area-1', 'area-2', 'normal', 'series-1', 'series-2', 'normal', 'inactive']
    # The other fields have neither
    assert not {'message', 'drawing'} & set(fields['map_steps'])


def test_plate_in_both_soil_layers_is_calculated(runtime, site):
    _value(runtime, 'earthing_design.add', layout=site['uid'], electrodes=[
        {'type': 'plate', 'network': site['a'], 'values': {'x': -5, 'y': 0, 'depth': 2}}])
    _two_layers(runtime, site)
    assert _layout(runtime, site['uid'])['warnings'] == []
    _solve(runtime, site)


def test_report_of_two_soil_layers(runtime, site):
    _two_layers(runtime, site)
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 200, site['b']: 5}})
    _solve(runtime, site)
    html = _report(runtime)
    for text in ('Soil resistivity of the upper layer', 'Depth of the upper layer', 'Section through the soil',
                 '1 of 2 electrodes reach the lower layer.', 'calculated for soil in two layers',
                 'Permissible current density at electrodes in the lower layer', 'each layer is judged by itself', 'In the lower layer'):
        assert text in html, text
    assert 'uniform soil' not in html and 'Soil resistivity (uniform)' not in html


def _fields(runtime, site, uid):
    item, = (item for item in _layout(runtime, site['uid'])['electrodes'] if item['uid'] == uid)
    return item, {field['code']: field for field in item['field_schema']}


def test_backfill(runtime, site):
    """Fields, messages, warnings, results and views of an electrode with backfill"""
    def change(**values):
        runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [site['rod']], 'changes': {'values': values}})

    # Step 1: without backfill nothing is said, and only the choice is shown
    _solve(runtime, site)
    before = _layout(runtime, site['uid'])
    item, fields = _fields(runtime, site, site['rod'])
    assert item['shape']['backfill'] is None and item['alone'] is None
    assert not fields['hole_diameter']['enabled'] and 'message' not in fields['backfill']
    # Step 2: one edit is one undo step, and makes the result out of date
    change(backfill='Bentonite')
    assert not _layout(runtime, site['uid'])['result']['current']
    runtime.call('history.undo')
    assert _layout(runtime, site['uid']) == before
    runtime.call('history.redo')
    item, fields = _fields(runtime, site, site['rod'])
    assert item['shape']['backfill']['top'] == .5 and len(item['shape']['backfill']['plan']) == 1
    assert fields['hole_diameter']['enabled'] and fields['bentonite_rho']['enabled'] and not fields['concrete_rho']['enabled']
    text = fields['hole_diameter']['message']['text']
    assert text.startswith('This rod alone: ') and text.endswith('The effect on the whole layout is smaller.')
    # Step 3: the calculation keeps the line, and gives the values at the edge of the soil and at the metal
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100, site['b']: 10}})
    _solve(runtime, site)
    assert _fields(runtime, site, site['rod'])[1]['hole_diameter']['message']['text'] == text
    result = _layout(runtime, site['uid'])['result']
    assert result['r'][1][1] < before['result']['r'][1][1] and result['r'][0][0] == pytest.approx(before['result']['r'][0][0], rel=1e-3)
    values = {check['where']: check['value'] for check in result['density']['checks'][site['rod']]}
    assert values == {'at the edge of the backfill': pytest.approx(10/(np.pi*.15*3), rel=1e-5),
                      'at the metal': pytest.approx(10/(np.pi*.016*3), rel=1e-5)}
    assert 'alone' not in result
    data = runtime.call('earthing_design.mesh', {'layout': site['uid']})
    assert {uid for uid, edge in zip(data['electrode'], data['backfill']) if edge} == {site['rod']}
    # Step 4: concrete is judged as any backfill. 7570/sqrt(90 x 0.5) = 1128 A/m² at the metal, which has 0.151 m²
    change(backfill='Concrete')
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100, site['b']: 180}})
    _solve(runtime, site)
    density = _layout(runtime, site['uid'])['result']['density']
    assert density['over'] == [site['rod']] and density['where'] == 'at the metal' and density['limit'] == pytest.approx(7570/45**.5)


def test_backfill_that_is_wrong_is_named(runtime, site):
    # Another earth network inside the pit
    plate, = _value(runtime, 'earthing_design.add', layout=site['uid'], electrodes=[
        {'type': 'plate', 'network': site['a'], 'values': {'x': 15.4, 'y': 5, 'backfill': 'Bentonite'}}])
    warning, = _layout(runtime, site['uid'])['warnings']
    assert 'belongs to another earth network' in warning['text'] and set(warning['uids']) == {plate, site['rod']}
    state = _finished(runtime, 'earthing_design.solve', layout=site['uid'])
    assert state['status'] == 'failed' and 'another earth network' in state['error']['message']
    # A new electrode is checked before it is placed
    shape = runtime.call('earthing_design.shape', {'type': 'strip', 'values': {'backfill': 'Own value'}})
    field, = (field for field in shape['field_schema'] if field['code'] == 'backfill')
    assert 'Enter the resistivity' in field['message']['text'] and shape['shape']['backfill'] is None
    with pytest.raises(ServiceError):
        runtime.call('earthing_design.shape', {'type': 'rod', 'values': {'hole_diameter': -1}})


def test_report_of_backfill(runtime, site):
    _solve(runtime, site)
    assert 'Backfill' not in _report(runtime)
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [site['rod']], 'changes': {'values': {'backfill': 'Concrete'}}})
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 100, site['b']: 100}})
    _solve(runtime, site)
    html = _report(runtime)
    for text in ('Backfill', 'Concrete', 'At the metal', 'At the edge of the backfill', 'the current density is judged twice'):
        assert text in html, text


READINGS = [{'use': True, 'spacing': a, 'resistance': r} for a, r in (
    (1, 16.4), (2, 9.2), (4, 5.95), (8, 4.35), (16, 3.1), (32, 1.94))]


def _measure(runtime, site, **params):
    runtime.call('earthing_design.set_measurements', dict(params, layout=site['uid']))
    return _layout(runtime, site['uid'])['measurements']


def _origin(runtime, site):
    fields = {field['code']: field for field in _layout(runtime, site['uid'])['field_schema']}
    return fields['measurements'].get('message')


def test_soil_measurements(runtime, site):
    """The readings change nothing in the soil; the two layers are taken from them as one undo step"""
    before = _layout(runtime, site['uid'])
    assert before['measurements']['soil'] is None and _origin(runtime, site) is None
    found = _measure(runtime, site, readings=READINGS)
    after = _layout(runtime, site['uid'])
    assert after['values'] == before['values'] and after['soil'] == before['soil']
    assert found['soil'] == pytest.approx({'rho_upper': 103.1, 'rho_lower': 461.7, 'layer_depth': 3.14}, rel=2e-3)
    assert found['largest'] == pytest.approx(1.9, abs=.05) and found['messages'] == []
    assert found['readings'][0]['resistivity'] == pytest.approx(2*np.pi*16.4)
    assert '6 readings' in _origin(runtime, site)['text']

    runtime.call('earthing_design.use_measurements', {'layout': site['uid']})
    values = _layout(runtime, site['uid'])['values']
    assert values['soil'] == 'Two layers' and {code: values[code] for code in found['soil']} == found['soil']
    assert _origin(runtime, site) == {'status': 'info', 'text': 'The soil values are from the soil measurements.'}
    runtime.call('history.undo')
    assert _layout(runtime, site['uid']) == after
    runtime.call('history.undo')
    assert _layout(runtime, site['uid']) == before
    runtime.call('history.redo'), runtime.call('history.redo')

    # A soil value changed by hand, and set back
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'values': {'layer_depth': 3}})
    message = _origin(runtime, site)
    assert message['status'] == 'warning' and 'changed by hand' in message['text']
    runtime.call('history.undo')
    # A reading that is switched off changes the soil found, but not the soil of the layout
    _measure(runtime, site, readings=[dict(item, use=item['spacing'] != 32) for item in READINGS])
    assert _layout(runtime, site['uid'])['values'] == values
    assert 'have changed since' in _origin(runtime, site)['text']


def test_soil_measurements_are_a_table_field(runtime, site):
    found = _measure(runtime, site, readings=READINGS, values={'pin_depth': .1})
    fields = {field['code']: field for field in found['field_schema']}
    assert found['values'] == {'reading': 'Resistance', 'pin_depth': .1, 'conditions': ''} and fields['readings']['type'] == 'table'
    table = fields['readings']['table']
    assert [(c['code'], c['editable']) for c in table['columns']] == [
        ('use', True), ('spacing', True), ('resistance', True), ('resistivity', False), ('difference', False)]
    assert table['rows'][0]['resistivity'] == 103.0 and len(table['rows']) == 6
    # The same readings as resistivities
    found = _measure(runtime, site, values={'reading': 'Resistivity'})
    assert found['readings'][0]['resistivity'] == pytest.approx(103.044)
    assert found['soil'] == pytest.approx({'rho_upper': 103.1, 'rho_lower': 461.7, 'layer_depth': 3.14}, rel=2e-3)
    table = {field['code']: field for field in found['field_schema']}['readings']['table']
    assert [c['editable'] for c in table['columns']] == [True, True, False, True, False]


def test_wrong_soil_measurements_are_all_reported(runtime, site):
    before = _measure(runtime, site, readings=READINGS)
    wrong = [{'spacing': 0, 'resistance': 1}, {'spacing': 1, 'resistance': -2}, {'spacing': 'abc', 'resistance': '1,5'},
             {'spacing': 2}]
    with pytest.raises(ServiceError) as error:
        _measure(runtime, site, readings=wrong)
    errors = error.value.details['errors']
    assert set(errors) == {'readings[0].spacing', 'readings[1].resistance', 'readings[2].spacing', 'readings[2].resistance',
                           'readings[3].resistance'}
    assert 'point as the decimal sign' in errors['readings[2].resistance'] and error.value.field == 'readings[0].spacing'
    with pytest.raises(ServiceError):
        _measure(runtime, site, readings=[{'spacing': 1, 'resistance': float('nan')}])
    with pytest.raises(ServiceError):
        _measure(runtime, site, readings=READINGS*20)
    assert _layout(runtime, site['uid'])['measurements'] == before
    _measure(runtime, site, readings=READINGS[:2]*2)
    with pytest.raises(ServiceError, match='at least 3 different spacings'):
        runtime.call('earthing_design.use_measurements', {'layout': site['uid']})


def test_soil_measurements_are_saved_and_copied(runtime, site, tmp_path):
    readings = [dict(item, use=item['spacing'] != 32) for item in READINGS]
    _measure(runtime, site, readings=readings, values={'pin_depth': .1})
    runtime.call('earthing_design.use_measurements', {'layout': site['uid']})
    before = _layout(runtime, site['uid'])
    copy = _value(runtime, 'earthing_design.add_layout', name='Copy', copy_from=site['uid'])
    path = str(tmp_path/'measured.gepro')
    runtime.call('project.save_as', {'path': path})
    runtime.call('project.open', {'path': path})
    assert _layout(runtime, site['uid'])['measurements'] == before['measurements']
    assert _layout(runtime, copy)['measurements'] == before['measurements']
    assert _origin(runtime, {'uid': copy})['text'] == 'The soil values are from the soil measurements.'


def test_report_of_soil_measurements(runtime, site):
    assert 'Soil measurements' not in _report(runtime)
    _measure(runtime, site, readings=[dict(item, use=item['spacing'] != 32) for item in READINGS],
             values={'pin_depth': .5, 'conditions': 'March, dry'})
    html = _report(runtime)
    for text in ('Soil measurements', 'Four-pin test', 'Depth of the pins: 0.5 m', 'Date and condition of the soil: March, dry.',
                 'Upper layer found', 'Difference from curve',
                 'Largest difference between readings and curve', 'squared relative differences',
                 'deeper than a tenth of the spacing at 1, 2, 4 m', 'is not taken from them'):
        assert text in html, text


def _report(runtime):
    state = _finished(runtime, 'report.preview')
    assert state['status'] == 'finished', state
    return state['result']['html']


def test_report_section(runtime, site):
    # Without a calculation the report has the design data and the plan alone
    html = _report(runtime)
    assert 'Earthing Design' in html and 'have not been calculated' in html
    assert 'Transfer resistance' not in html

    _solve(runtime, site)
    html = _report(runtime)
    r = _layout(runtime, site['uid'])['result']['r']
    assert '%.3f' % r[0][0] in html and '%.3f' % r[0][1] in html
    assert 'uniform soil' in html and 'Highest (V)' not in html
    assert 'Soil coupling between earth networks' in html

    # With earth currents: the highest voltages are those of the maps on the screen
    runtime.call('earthing_design.set_layout', {'layout': site['uid'], 'currents': {site['a']: 200, site['b']: 5}})
    html = _report(runtime)
    for kind in ('potential', 'touch', 'step'):
        result, _values = _map(runtime, site, kind)
        assert '>%.0f<' % result['max'] in html.replace(' ', '').replace('\n', ''), kind

    # A line kept in the layout gets its own chart, with the places of the electrodes along it
    runtime.call('earthing_design.add', {'layout': site['uid'], 'lines': [{'name': 'Gate', 'points': [[-2, 5], [12, 5]]}]})
    html = _report(runtime)
    assert 'Voltages along Gate' in html and 'From A (-2.0, 5.0) to B (12.0, 5.0), 14.0 m' in html
    assert 'Along the line: Mesh at 2.0 m' in html

    # Results of an earlier state of the layout are not printed
    runtime.call('earthing_design.set', {'layout': site['uid'], 'uids': [site['rod']], 'changes': {'values': {'length': 4}}})
    html = _report(runtime)
    assert 'has changed since the last calculation' in html and 'Highest (V)' not in html


def test_report_without_a_layout_has_no_section(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    assert 'Earthing Design' not in _report(runtime)


def _design_messages(runtime, settings=None):
    """Messages of the design module after an analysis"""
    job = runtime.call('analysis.start', {'settings': settings} if settings else {})
    assert wait_job(runtime, job['job'])['status'] == 'finished'
    messages = runtime.call('analysis.results')['diagnostics']
    return [message for message in messages if message['category'] == 'Earthing Design']


def test_analysis_warns_of_resistances_that_are_out_of_date(runtime):
    runtime.call('project.open', {'path': EARTH_CASES})
    networks = _networks(runtime)
    network = next(uid for uid in networks if networks[uid]['r_earth'])
    uid = _value(runtime, 'earthing_design.add_layout', name='Site')
    runtime.call('earthing_design.add_network', {'layout': uid, 'network': network})
    # Without electrodes the entered value is the right one
    assert _design_messages(runtime) == []

    rod, = _value(runtime, 'earthing_design.add', layout=uid, electrodes=[
        {'type': 'rod', 'network': network, 'values': ROD}])
    message, = _design_messages(runtime)
    assert message['severity'] == 'warning' and networks[network]['name'] in message['text']
    assert 'has not been calculated' in message['text'] and message['uids']

    _solve(runtime, {'uid': uid})
    assert _design_messages(runtime) == []

    # Also with the diagnostics switched off
    runtime.call('earthing_design.set', {'layout': uid, 'uids': [rod], 'changes': {'values': {'length': 5}}})
    message, = _design_messages(runtime, {'diagnostics': False})
    assert 'out of date' in message['text']
