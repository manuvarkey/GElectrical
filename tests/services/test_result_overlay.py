"""Results overlay and network graph exports (ADR 0067)."""

import html
import json
import os
import re
import time

import pytest

from conftest import MULTISHEET, ROOT, wait_job
from gelectrical.model import resultoverlay
from gelectrical.reports import earthdiagram, networkchecks, networkgraphs, powerdiagram, svgparts
from gelectrical.reports.earthdiagram import signs
from gelectrical.reports.earthdiagram.canvas import Canvas, Stroke

EARTH_CASES = os.path.join(ROOT, 'tests', 'projects', 'cov_earth_cases.gepro')
SETTINGS = {'diagnostics': False, 'powerflow': True, 'pf_method': 'Power flow', 'three_phase': False, 'sc_sym': True,
            'sc_gf': True, 'export': False}


def analyse(runtime, path, rules=True, **settings):
    runtime.call('project.open', {'path': path})
    started = runtime.call('analysis.start', {'settings': dict(SETTINGS, **settings), 'rules_check': rules})
    assert wait_job(runtime, started['job'])['status'] == 'finished'
    for _attempt in range(100):     # the results are stored just after the job ends
        if runtime.call('analysis.status')['results']:
            break
        time.sleep(0.02)
    session = runtime.call('project.state')['session']
    return runtime.sessions[session].analysis


def quantities(runtime):
    return {item['id']: item for item in runtime.call('analysis.overlay')['quantities']}


def over(quantity):
    return {uid for value in quantity['values'] if value['state'] == 'over' for uid in ([value['key']] + value['uids'])}


# Overlay

@pytest.mark.parametrize('path', [EARTH_CASES, MULTISHEET])
def test_overlay_agrees_with_the_rules_check(runtime, path):
    """An element that fails a rule is over the limit in the overlay of the
    same quantity, and no other element is"""
    analyse(runtime, path)
    found = quantities(runtime)
    rules = runtime.call('analysis.results')['rules']

    def verdict(rule, severity):
        return {uid for m in rules if m['severity'] == severity and m['text'].startswith(rule + ' ') for uid in m['uids']}

    checked = 0
    for rule, name in (('L-02', 'loading'), ('L-03', 'line_loss'), ('P-03', 'breaking'), ('P-04', 'selectivity'),
                       ('E-14', 'earth_potential'), ('E-15', 'fault_voltage'), ('E-22', 'stress_voltage')):
        failed, passed = verdict(rule, 'error'), verdict(rule, 'success')
        shown = {uid for value in found[name]['values'] for uid in ([value['key']] + value['uids'])}
        assert failed & shown <= over(found[name]), rule
        assert not passed & over(found[name]), rule
        checked += len((failed | passed) & shown)
    assert checked > 10


def test_overlay_values_are_the_shown_results(runtime):
    analyse(runtime, EARTH_CASES)
    found = quantities(runtime)
    nodes = {node['key']: {f['code']: f['value'] for f in node['results']}
             for node in runtime.call('analysis.results')['nodes']}
    values = found['ik3_max']['values']
    assert {v['key']: v['value'] for v in values} == {k: r['ikss_ka_3ph_max'] for k, r in nodes.items()
                                                      if 'ikss_ka_3ph_max' in r}
    # No limit: bands from the lowest to the highest value, highest first
    assert values[0]['band'] == 4 and values[-1]['band'] == 0 and len(found['ik3_max']['bands']) == 5
    assert all(v['state'] is None for v in values)
    # Every node has a place on a sheet
    assert all(v['at'] for v in values)
    assert found['voltage_drop']['limit_caption'] and all(v['state'] for v in found['voltage_drop']['values'])


def test_overlay_rules_need_a_rules_check(runtime):
    analyse(runtime, EARTH_CASES, rules=False)
    assert quantities(runtime)['rules']['missing'] == 'Run the rules check first.'
    wait_job(runtime, runtime.call('analysis.rules_check')['job'])
    for _attempt in range(100):
        found = quantities(runtime)
        if found['rules']['values']:
            break
        time.sleep(0.02)
    assert found['rules']['values'][0]['state'] == 'over'
    assert re.match(r'^[A-Z]-\d\d', found['rules']['values'][0]['text'])
    assert all(v['text'] == 'Passed' or v['text'].startswith('E-') for v in found['rules_e']['values'])


def test_stale_results_have_no_overlay_values(runtime):
    analyse(runtime, EARTH_CASES)
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    runtime.call('drawing.insert', {'sheet': sheet, 'code': 'element_load', 'x': 48, 'y': 48})
    result = runtime.call('analysis.overlay')
    assert result['summary']['stale']
    assert not any(item['values'] for item in result['quantities'])


def test_limit_states():
    assert resultoverlay.limit_state(80, 100) == 'ok'
    assert resultoverlay.limit_state(80.1, 100) == resultoverlay.limit_state(100, 100) == 'near'
    assert resultoverlay.limit_state(100.1, 100) == 'over'


# Graph exports

@pytest.mark.parametrize('name', ['cov_earth_cases', 'cov_multisheet', 'cov_generation', 'cov_static_generation',
                                  'cov_impedance', 'cov_trafo3w'])
def test_power_graph_rows_are_those_of_pandapower(runtime, name):
    # pandapower has no line to earth fault for these two (baseline status.json)
    earth_faults = name not in ('cov_impedance', 'cov_trafo3w')
    project = analyse(runtime, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'), rules=False,
                      sc_gf=earth_faults).project
    net = project.powermodel.power_model
    buses, rows = project.powermodel.loadflow_buses, project.powermodel.loadflow_rows
    assert sorted(buses.values()) == sorted(net.bus.index)
    count = 0
    for ekey, entries in rows.items():
        for table, index in entries:
            assert net[table].at[index, 'name'] == project.networkmodel.base_elements[ekey].fields['ref']['value']
            count += 1
    assert count == sum(len(net[table]) for table in {table for entries in rows.values() for table, _index in entries})
    graph = networkgraphs.power_graph(project)
    assert {key for key in graph.items if key[0] != 'n'} == set(rows)
    # The earth network is drawn without the earth fault results too
    assert '</html>' in networkgraphs.earth_page(project)


def test_earth_graph_shows_the_earth_model(runtime):
    project = analyse(runtime, EARTH_CASES, rules=False).project
    model = project.analysis.earthing.return_path
    graph = networkgraphs.earth_graph(project)
    names = {item.title: item for item in graph.items.values()}
    for uid, network in model.earth_model.networks.items():
        item = graph.items[('e', uid)]
        assert item.title == network.name
        assert ('R %.4g Ω' % network.r_earth if network.r_earth else 'ideal earth') in item.lines[0]
    assert names['RA B4'].lines[0].startswith('RA ')
    # The conductor and the fault loop are those of the line section
    line = next(e for e in project.networkmodel.base_elements.values() if e.fields.get('ref', {}).get('value') == 'W1')
    section = line.return_path_section(model.f_hz, model.rho_ohm_m)
    assert names['W1'].lines == ['Phase Z ' + networkgraphs.impedance(section.z_cc - section.z_cs),
                                 'PE Z ' + networkgraphs.impedance(section.z_ss - section.z_cs)]
    assert names['W1'].phase_z and names['W1'].return_z
    assert section.z_cc - section.z_cs + section.z_ss - section.z_cs == pytest.approx(section.z_loop)
    # A line without a return through a conductor is one loop, on the phase side
    assert names['W5'].phase_z and not names['W5'].return_z and names['W5'].lines[-1].endswith('phase and ground')
    # One earth link, drawn between its two networks
    link = model.earth_model.links[0]
    assert (graph.items[('l', link.uid)].a, graph.items[('l', link.uid)].b) == (link.a, link.b)
    # Return conductors connected at one end, and a line without one
    assert names['W2'].state in (earthdiagram.OPEN_A, earthdiagram.OPEN_B) and 'not connected at node' in names['W2'].lines[0]
    assert names['W5'].state in (earthdiagram.NONE, earthdiagram.FLOATING)


def test_earth_graph_keeps_the_return_conductor_of_open_devices(runtime):
    project = analyse(runtime, os.path.join(ROOT, 'tests', 'projects', 'cov_earth_topology.gepro'), rules=False).project
    graph = networkgraphs.earth_graph(project)
    opened = [item for item in graph.items.values() if isinstance(item, earthdiagram.Branch) and not item.closed]
    assert {item.title for item in opened} == {'S1', 'K1'}   # an open switch, the free way of a changeover switch
    assert all(item.state == earthdiagram.CONNECTED for item in opened)
    # The branches that close a loop are drawn too: every branch reaches both of its nodes
    body = earthdiagram.svg(earthdiagram.plan(graph)).body
    numbers = {key: i for i, key in enumerate(graph.items)}
    for key, item in graph.items.items():
        if isinstance(item, earthdiagram.Branch):
            for node in (item.a, item.b):
                assert 'class="join ret%s" data-ends="%d %d"' % (' pen' if item.pen else '', numbers[key], numbers[('r', node)]) in body
    assert ('info', 'Open switching devices: S1.') in networkchecks.power_checks(project)


def _boxes(body):
    """``[(text, x0, y0, x1, y1)]`` of the captions of an earth graph"""
    found = re.findall(r'<text class="(title|line)" x="([-\d.]+)" y="([-\d.]+)">(.*?)</text>', body)
    wide = {'title': svgparts.TITLE_CHAR, 'line': svgparts.LINE_CHAR}
    return [(text, float(x), float(y) - 8, float(x) + len(html.unescape(text))*wide[kind], float(y) + 1) for kind, x, y, text in found]


@pytest.mark.parametrize('name', ['cov_earth_topology', 'cov_earth_faults', 'cov_earth_cases', 'cov_trafo3w'])
def test_earth_graph_draws_each_earth_network_once(runtime, name):
    project = analyse(runtime, os.path.join(ROOT, 'tests', 'projects', name + '.gepro'), rules=False,
                      sc_gf=name != 'cov_trafo3w').project
    graph = networkgraphs.earth_graph(project)
    plan = earthdiagram.plan(graph)
    body, width, height, _root = earthdiagram.svg(plan)
    earths = graph.of(earthdiagram.Earth)
    # One earth symbol per network, and a resistance where it has one
    assert body.count('<path class="earth"') == len(earths)
    assert body.count('<path class="electrode"') == sum(not item.ideal for item in earths.values())
    # Every point of a network has a conductor to it, or to an arrow with its name
    numbers = {key: i for i, key in enumerate(graph.items)}
    ends = [set(map(int, found.split())) for found in re.findall(r'data-ends="([\d ]+)"', body)]
    points = [(('r', node), uid) for node, uid in graph.taps]
    points += [(key, uid) for key, item in graph.of(earthdiagram.Source).items() for uid, _z in item.neutrals if uid is not None]
    for key, uid in points:
        assert any({numbers[key], numbers[('e', uid)]} <= found for found in ends), (key, uid)
    # Two ends of a connection that is not drawn through name each other
    for uid in earths:
        for group in plan.points.far(uid[1]):
            assert 'to %s<' % html.escape(earths[uid].title) in body and 'to %s<' % html.escape(plan.group_name(group)) in body
    # No caption on top of another, none outside the drawing
    boxes = _boxes(body)
    for i, (text, x0, y0, x1, y1) in enumerate(boxes):
        assert x0 >= 0 and y0 >= 0 and x1 <= width and y1 <= height, text
        for other, ox0, oy0, ox1, oy1 in boxes[i + 1:]:
            assert not (x0 < ox1 and x1 > ox0 and y0 < oy1 and y1 > oy0), (text, other)


def test_a_conductor_passes_behind_a_bar_that_it_is_not_connected_to():
    canvas = Canvas()
    canvas.across(50, 0, 100, Stroke('bar', '#000', 5))
    canvas.across(80, 0, 100, Stroke('ret', '#000'))
    canvas.down(20, 0, 100, Stroke('phase', '#000'))
    canvas.down(60, 0, 100, Stroke('phase', '#000'))
    canvas.dot(60, 50, '#000')
    body = ''.join(canvas.svg())
    assert 'd="M20.0 0.0V44.5M20.0 55.5V100.0"' in body    # a gap on both sides of the bar
    assert 'd="M60.0 0.0V100.0"' in body                   # connected: through to the dot
    assert body.count('class="over"') == 2                 # both cross the other line


def test_bars_are_drawn_as_thick_as_the_layout_takes_them():
    with open(os.path.join(ROOT, 'gelectrical', 'templates', 'graph', 'earth.css'), encoding='utf-8') as file:
        style = file.read()
    for name, width in (('bar', signs.BAR_WIDTH), ('pebar', signs.PE_WIDTH)):
        assert re.search(r'^\.%s \{\s*stroke-width: ([\d.]+);' % name, style, re.M).group(1) == '%g' % width


def test_earth_networks_joined_only_to_each_other_are_drawn():
    diagram = earthdiagram.EarthDiagram('t', 'n', {('r', 1): earthdiagram.Node('Node 1')})
    for uid in 'ab':
        diagram.items[('e', uid)] = earthdiagram.Earth('Earth ' + uid)
    diagram.items[('l', 'x')] = earthdiagram.Link('Link', a='a', b='b')
    assert earthdiagram.svg(earthdiagram.plan(diagram)).body.count('<path class="earth"') == 2


def test_tooltips_have_every_value_and_the_results_first(runtime):
    """The page shortens a tooltip to the window, so nothing is cut before"""
    project = analyse(runtime, os.path.join(ROOT, 'sample_files', 'sample.gepro'), rules=False).project
    graph = networkgraphs.power_graph(project)
    longest = 0
    for ekey, element in project.networkmodel.base_elements.items():
        if ekey in graph.items:
            groups = dict(graph.items[ekey].details)
            assert list(groups) == ['', 'Results', 'Data']
            captions = [name for name, _value in groups['Data']]
            longest = max(longest, len(captions))
            if element.code == 'element_line_cable':
                assert 'Return conductor' in captions
    assert longest > 30
    results = [name for item in graph.items.values() if item.kind == 'bus' for name, _value in dict(item.details)['Results']]
    assert any(name.startswith('UE permissible') for name in results)


def test_loop_line_leaves_a_symbol_at_its_free_end():
    # A supply above two nodes; W joins them, so it closes a loop
    graph = powerdiagram.Graph('t', 'n')
    for key, kind in (('g', 'grid'), ('a', 'bus'), ('b', 'bus'), ('k', 'load'), ('w', 'load')):
        graph.add(powerdiagram.Item(key, kind, key))
    for a, b in ('ga', 'ak', 'kb', 'aw', 'wb'):
        graph.join(a, b)
    graph.roots = ['g']
    body, _width, height, _root = powerdiagram.svg(graph)
    (x, y), number = powerdiagram.layout(graph)[0]['w'], list(graph.items).index
    path = re.search(r'data-ends="(?:%d %d|%d %d)" d="([^"]+)"' % (number('w'), number('b'), number('b'), number('w')), body).group(1)
    points = [tuple(map(float, point.split())) for point in path[1:].split('L')]
    assert (x, y + powerdiagram.SYMBOL/2) in (points[0], points[-1])     # below the symbol; its other line comes from above
    assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(points, points[1:]))   # right angles only
    assert max(point[1] for point in points) < height


def test_graph_files_need_no_connection_and_escape_names(runtime, tmp_path):
    runtime.call('project.open', {'path': EARTH_CASES})
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    line = next(e for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements'] if e['code'] == 'element_line_cable')
    runtime.call('drawing.set_fields', {'uids': [line['uid']], 'values': {'name': '</script><b>x</b>'}})
    job = runtime.call('analysis.start', {'settings': SETTINGS})
    assert wait_job(runtime, job['job'])['status'] == 'finished'
    for _attempt in range(100):
        if runtime.call('analysis.status')['results']:
            break
        time.sleep(0.02)
    for method, name in (('export.network_html', 'power.html'), ('export.earth_html', 'earth.html')):
        done = wait_job(runtime, runtime.call(method, {'path': str(tmp_path / name)})['job'])
        assert done['status'] == 'finished', done
        text = (tmp_path / name).read_text(encoding='utf-8')
        assert 'src=' not in text and 'cdn' not in text and '<b>x</b>' not in text
        details = json.loads(re.search(r'id="details">(.*?)</script>', text, re.S).group(1))
        assert len(details) == text.count('<g class="item')


def test_layout_gives_every_caption_its_own_place():
    graph = powerdiagram.Graph('t', 'n')
    for key, kind in (('a', 'grid'), ('b', 'bus'), ('c', 'load'), ('d', 'load'), ('e', 'load'), ('x', 'load')):
        graph.add(powerdiagram.Item(key, kind, 'A long caption of ' + key, ['line']))
    for a, b in ('ab', 'bc', 'bd', 'be', 'ce'):
        graph.join(a, b)
    graph.roots = ['a']
    positions, tree, loops, _ports = powerdiagram.layout(graph)
    assert set(positions) == set(graph.items)          # 'x' has no connection but is drawn
    assert len(tree) == 4 and len(loops) == 1
    row = sorted(positions[key][0] for key in 'cde')
    width = svgparts.caption_width(graph.items['c'])
    assert all(b - a > width for a, b in zip(row, row[1:]))
