"""MCP server (milestone M13): official SDK client against the in-process
listener (Streamable HTTP on 127.0.0.1).

Covers the listener policies (off by default, token, Host/Origin, access
modes, generation), the ``tools/list`` contract and schema budget, every
tool, transactions (atomic, preview, stale revision, one undo entry, desktop
``changed`` events tagged ``mcp``), skills as resources, the legacy
handshake, and an assistant script that rebuilds ``voltage_test`` from
scratch and reproduces its regression baseline results.
"""

import asyncio
import json
import os

import pytest

from conftest import ROOT, SAMPLE, RADIAL, wait_job
from mcp_client import McpTestClient, free_port
from mcp_build import reference_script

TOOLS_SNAPSHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mcp_tools.json')
VOLTAGE_TEST = os.path.join(ROOT, 'sample_files', 'cable_voltage_drop_test', 'voltage_test.gepro')
READ_TOOLS = ['get_state', 'describe_elements', 'get_drawing', 'get_elements', 'get_topology', 'search_library',
              'get_results', 'get_messages', 'get_protection', 'get_earthing_design']
WRITE_TOOLS = ['edit_drawing', 'apply_library_item', 'edit_load_profiles', 'edit_earthing_design', 'batch', 'project',
               'history', 'run_analysis', 'run_rules_check', 'run_earthing_design', 'export']
# tools/list of the read-write mode, compact JSON (schemas are part of every
# assistant's context; grow this budget only deliberately)
SCHEMA_BUDGET = 10800
PF_BAL = {'diagnostics': True, 'powerflow': True, 'pf_method': 'Power flow', 'three_phase': False,
          'sc_sym': True, 'sc_gf': True}


def start(runtime, access='read-write'):
    status = runtime.call('mcp.configure', {'values': {'enabled': True, 'port': free_port(), 'access': access}})
    assert not status['running']
    return runtime.call('mcp.start')


@pytest.fixture
def server(runtime):
    status = start(runtime)
    yield status
    runtime.call('mcp.stop')


@pytest.fixture
def client(server):
    client = McpTestClient(server['url'], server['token'])
    yield client
    client.close()


def first_uid(runtime, code):
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    return next(e['uid'] for e in runtime.call('drawing.sheet', {'sheet': sheet})['elements'] if e['code'] == code)


# -- listener policies --------------------------------------------------------

def test_off_by_default_and_read_only_by_default(runtime):
    status = runtime.call('mcp.status')
    assert status['enabled'] is False and status['running'] is False and status['access'] == 'read'
    assert len(status['token']) >= 32
    with pytest.raises(Exception) as error:
        runtime.call('mcp.start')
    assert getattr(error.value, 'code', '') == 'CONFLICT'


def test_configuration_is_validated(runtime):
    for values, field in (({'port': 80}, 'port'), ({'access': 'all'}, 'access'), ({'token': 'short'}, 'token'),
                          ({'enabled': 'yes'}, 'enabled'), ({'skill_library': '../x'}, 'skill_library')):
        with pytest.raises(Exception) as error:
            runtime.call('mcp.configure', {'values': values})
        assert getattr(error.value, 'field', None) == field
    token = runtime.call('mcp.status')['token']
    assert runtime.call('mcp.configure', {'values': {'regenerate_token': True}})['token'] != token


def test_listener_settings_locked_while_running(runtime, server, events):
    with pytest.raises(Exception) as error:
        runtime.call('mcp.configure', {'values': {'access': 'read'}})
    assert getattr(error.value, 'code', '') == 'CONFLICT'
    status_events = [e for e in events if e['event'] == 'mcp_status']
    assert status_events and status_events[-1]['running'] is True
    assert all('token' not in e for e in status_events)   # the token never travels in events
    # Disabling stops the listener
    assert runtime.call('mcp.configure', {'values': {'enabled': False}})['running'] is False


def test_requests_need_token_host_and_origin(server):
    import httpx2
    body = {'jsonrpc': '2.0', 'id': 1, 'method': 'ping', 'params': {}}
    headers = {'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json',
               'MCP-Protocol-Version': '2025-11-25'}
    auth = {'Authorization': 'Bearer ' + server['token']}
    with httpx2.Client(timeout=10) as http:
        assert http.post(server['url'], json=body, headers=headers).status_code == 401
        assert http.post(server['url'], json=body, headers=dict(headers, Authorization='Bearer ' + 'x' * 43)
                         ).status_code == 401
        assert http.post(server['url'], json=body, headers=dict(headers, **auth, Host='evil.example')
                         ).status_code in (403, 421)
        assert http.post(server['url'], json=body, headers=dict(headers, **auth, Origin='http://evil.example')
                         ).status_code == 403
        assert http.post(server['url'], json=body, headers=dict(headers, **auth)).status_code == 200


def test_stopped_listener_refuses_queued_calls(runtime, server):
    mcp = runtime.mcp
    generation = mcp.generation
    runtime.call('mcp.stop')
    with pytest.raises(Exception) as error:
        asyncio.run(mcp.owner_call(lambda owner: owner.call('project.state'), generation=generation))
    assert error.value.detail['code'] == 'listener_stopped'
    # A restart is a new generation; the old one stays refused
    runtime.call('mcp.start')
    assert mcp.generation > generation
    with pytest.raises(Exception):
        asyncio.run(mcp.owner_call(lambda owner: owner.call('project.state'), generation=generation))


def test_runtime_close_stops_listener(events):
    import tempfile
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    runtime = Runtime(emit=events.append, settings=SettingsStore(tempfile.mkdtemp(), persist=False))
    status = start(runtime)
    thread = runtime.mcp.thread
    runtime.close()
    assert not thread.is_alive()
    assert status['running']


# -- contract ------------------------------------------------------------------------

def test_tools_list_contract_and_budget(runtime, client):
    from modern.backend.mcp import tools
    listed = client.list_tools()
    assert [t.name for t in listed] == READ_TOOLS + WRITE_TOOLS
    definitions = tools.definitions('read-write')
    text = json.dumps(definitions, separators=(',', ':'), sort_keys=True)
    assert len(text) <= SCHEMA_BUDGET, 'tools/list is %d characters (budget %d)' % (len(text), SCHEMA_BUDGET)
    for tool, definition in zip(listed, definitions):
        assert tool.input_schema == definition['inputSchema']
        assert tool.annotations.read_only_hint is (tool.name in READ_TOOLS)
    with open(TOOLS_SNAPSHOT, encoding='utf-8') as fp:
        assert definitions == json.load(fp), \
            'tools/list changed: review, then update tests/services/mcp_tools.json (see docs/architecture/mcp.md)'


def test_read_only_access_hides_write_tools(runtime):
    status = start(runtime, access='read')
    client = McpTestClient(status['url'], status['token'])
    try:
        assert [t.name for t in client.list_tools()] == READ_TOOLS
        error = client.error('edit_drawing', {'ops': [{'op': 'add_sheet'}]})
        assert error['code'] == 'unknown_tool' and 'read-write' in error['hint']
        assert client.call('get_state')['data']['access'] == 'read'
    finally:
        client.close()
        runtime.call('mcp.stop')


def test_legacy_handshake_client(runtime, server):
    client = McpTestClient(server['url'], server['token'], mode='legacy')
    try:
        assert len(client.list_tools()) == len(READ_TOOLS + WRITE_TOOLS)
        assert client.call('get_state')['data']['project']['revision'] == 0
    finally:
        client.close()


def test_errors_are_structured(client):
    error = client.error('get_elements', {'uids': []})
    assert error['code'] == 'invalid_arguments' and error['field'] == 'uids'
    error = client.error('no_such_tool')
    assert error['code'] == 'unknown_tool'
    result = client.raw('get_elements', {'uids': ['00000000-0000-4000-8000-000000000000']})
    assert result.is_error and 'Field: uid' in result.content[0].text   # text-only clients see the field


# -- skills ----------------------------------------------------------------------

def test_skills_are_resources(client):
    uris = [str(r.uri) for r in client.list_resources()]
    assert 'gelectrical://skills/generic/gelectrical-modelling' in uris
    assert 'gelectrical://skills/generic/rules-check-interpretation' in uris
    assert 'gelectrical://skills/generic/gelectrical-modelling/references/elements' in uris
    text = client.read('gelectrical://skills/generic/gelectrical-modelling')
    assert text.startswith('---\nname: gelectrical-modelling')
    skills = client.call('get_state')['data']['skills']
    assert {s['uri'] for s in skills} == {u for u in uris if u.count('/') == 4}
    with pytest.raises(Exception):
        client.read('gelectrical://skills/generic/../../etc/passwd')


def test_user_skill_library(runtime, tmp_path):
    from modern.backend.mcp.skills import SkillLibraries
    library = tmp_path / 'regional'
    (library / 'local-rules').mkdir(parents=True)
    (library / 'library.json').write_text(json.dumps({'schema_version': 1, 'id': 'regional', 'name': 'Regional'}),
                                          encoding='utf-8')
    (library / 'local-rules' / 'SKILL.md').write_text('---\nname: local-rules\ndescription: Local rules\n---\n# L\n',
                                                      encoding='utf-8')
    (tmp_path / 'broken').mkdir()
    libraries = SkillLibraries(user=tmp_path, requested='regional')
    status = libraries.status()
    assert status['active_library'] == 'regional'
    assert [i for i in status['issues'] if i.startswith('broken')]
    assert [s['uri'] for s in libraries.active.skills()] == ['gelectrical://skills/regional/local-rules']


# -- read tools ------------------------------------------------------------------------

def test_read_tools(runtime, client):
    runtime.call('project.open', {'path': SAMPLE})
    state = client.call('get_state')
    project = state['data']['project']
    assert project['name'] == 'sample.gepro' and project['revision'] == state['revision']
    assert project['sheets'][0]['elements'] > 0 and state['data']['project_epoch'] >= 1

    palette = client.call('describe_elements')['data']['elements']
    assert {'code': 'element_load', 'name': 'Load 3ph'}.items() <= next(
        e for e in palette if e['code'] == 'element_load').items()
    detail = client.call('describe_elements', {'codes': ['element_line_cable']})['data']['elements'][0]
    assert any(f['code'] == 'length_km' and f['unit'] for f in detail['fields'])
    assert any(f.get('readonly') for f in detail['fields'])

    drawing = client.call('get_drawing', {'geometry': True})['data']
    assert drawing['sheet']['uid'] == project['sheets'][0]['uid']
    cable = next(e for e in drawing['elements'] if e['code'] == 'element_line_cable')
    assert len(cable['ports']) == 2 and 'x' in cable

    elements = client.call('get_elements', {'uids': [cable['uid']], 'schema': True})['data']['elements']
    assert elements[0]['values']['length_km'] == runtime.call('drawing.element', {'uid': cable['uid']})[
        'fields']['length_km']
    assert elements[0]['fields'] and elements[0]['database'] is True

    topology = client.call('get_topology')['data']
    assert topology['nodes'] and all(len(n['members']) > 1 for n in topology['nodes'])
    assert cable['uid'] in topology['refs']

    library = client.call('search_library', {'uid': cable['uid'], 'limit': 5})['data']
    assert sum(len(c['items']) for c in library['categories']) <= 5
    category = library['categories'][0]
    item = client.call('search_library', {'uid': cable['uid'], 'category': category['category'],
                                          'item': category['items'][0]})['data']
    assert item['values']
    by_code = client.call('search_library', {'code': 'element_circuitbreaker', 'limit': 3})['data']
    assert by_code['categories']
    # The search of the app, by element type and by element
    for element in ({'code': 'element_line_cable'}, {'uid': cable['uid']}):
        found = client.call('search_library', {**element, 'search': 'armoured cu 16sq', 'limit': 1000})['data']
        assert found['categories'] and found == dict(found, categories=[
            {**entry, 'more': 0} for entry in
            runtime.call('library.catalogue', {'uid': cable['uid'], 'search': 'armoured cu 16sq'})['categories']])
    assert client.error('search_library', {})['field'] == 'uid'

    assert client.error('get_results')['code'] == 'not_found'
    breaker = next(e for e in drawing['elements'] if e['code'] == 'element_circuitbreaker')
    curves = client.call('get_protection', {'uids': [breaker['uid'], cable['uid']]})['data']['elements']
    assert curves[0]['protection'] and curves[1]['damage']


def test_analysis_tools(runtime, client, tmp_path):
    runtime.call('project.open', {'path': RADIAL})
    result = client.call('run_analysis', {'settings': PF_BAL, 'wait': 100})['data']
    assert result['job']['status'] == 'finished' and result['summary']['completed']
    assert result['messages']['rules'] is None
    rules = client.call('run_rules_check', {'wait': 100})['data']
    assert rules['job']['status'] == 'finished' and rules['messages']['rules'] is not None

    results = client.call('get_results')['data']
    dto = runtime.call('analysis.results')
    assert set(results['elements']) == set(dto['elements'])
    uid, records = next(iter(dto['elements'].items()))
    assert all(results['elements'][uid][r['code']] == r['value'] for r in records if r['type'] != 'graph')
    assert len(results['nodes']) == len(dto['nodes']) and results['units']

    messages = client.call('get_messages')['data']
    assert len(messages['rules']) == len(dto['rules'])
    failed = client.call('get_messages', {'severity': 'warning'})['data']['rules']
    assert all(m['severity'] == 'warning' for m in failed)

    # A short wait returns the job; get_results polls it
    started = client.call('run_analysis', {'wait': 0})['data']
    if started['job']['status'] in ('queued', 'running'):
        assert 'get_results' in started['hint']
        job = wait_job(runtime, started['job']['job'])
        assert client.call('get_results', {'job': job['job']})['data']['job']['status'] == 'finished'

    # Exports: absolute paths, no silent overwrite
    path = str(tmp_path / 'network')
    assert client.call('export', {'kind': 'network_json', 'path': path, 'wait': 100})['data']['job']['status'] \
        == 'finished'
    assert os.path.isfile(path + '.json')
    assert client.error('export', {'kind': 'network_json', 'path': path})['code'] == 'conflict'
    assert client.call('export', {'kind': 'network_json', 'path': path, 'overwrite': True, 'wait': 100})
    assert client.error('export', {'kind': 'drawing_pdf', 'path': 'relative.pdf'})['field'] == 'path'
    pdf = client.call('export', {'kind': 'drawing_pdf', 'path': str(tmp_path / 'drawing.pdf'), 'wait': 100})
    assert pdf['data']['job']['status'] == 'finished' and os.path.getsize(tmp_path / 'drawing.pdf') > 1000


# -- write tools and transactions ---------------------------------------------------------

def test_edit_drawing_is_one_transaction(runtime, client, events):
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    ops = [{'op': 'insert', 'code': 'element_grid', 'x': 400, 'y': 96, 'ref': 'grid'},
           {'op': 'insert', 'code': 'element_circuitbreaker', 'at': {'uid': '$grid', 'port': 0}, 'ref': 'q1'},
           {'op': 'insert', 'code': 'element_load', 'x': 600, 'y': 400, 'ref': 'load'},
           {'op': 'add_wire', 'from': {'uid': '$q1', 'port': 1}, 'to': {'uid': '$load', 'port': 0}},
           {'op': 'set_fields', 'uids': ['$load'], 'values': {'sn_kva': '2*25', 'ref': 'L1'}}]

    # Preview: change set reported, nothing applied
    preview = client.call('edit_drawing', {'ops': ops, 'preview': True})
    assert preview['data']['preview'] and preview['data']['changes'] and preview['revision'] == 0
    assert runtime.call('drawing.sheet', {'sheet': sheet})['elements'] == []

    # Atomic: a failing op leaves nothing behind
    def changed():
        return [e for e in events if e['event'] == 'changed']
    count = len(changed())
    error = client.error('edit_drawing', {'ops': ops + [{'op': 'delete', 'uids': ['$nothing']}]})
    assert error['field'] == 'ops[5].uids'
    error = client.error('edit_drawing', {'ops': ops[:2] + [{'op': 'set_fields', 'uids': ['$q1'],
                                                             'values': {'In': 'abc'}}]})
    assert error['code'] == 'validation_error' and error['field'].startswith('ops[2].values')
    assert runtime.call('project.state')['revision'] == 0 and len(changed()) == count

    # Stale revision
    assert client.error('edit_drawing', {'ops': ops, 'if_revision': 7})['code'] == 'stale_revision'

    done = client.call('edit_drawing', {'ops': ops, 'if_revision': 0})
    assert done['revision'] == 1 and done['data']['undo_label'] == 'AI: Change drawing (5 operations)'
    created = {entry['ref']: entry['uid'] for entry in done['data']['result']['ops'] if 'ref' in entry}
    load = runtime.call('drawing.element', {'uid': created['load']})['fields']
    assert load['sn_kva'] == 50 and load['ref'] == 'L1'
    topology = client.call('get_topology')['data']
    assert topology['unconnected_ports'] == []
    # The desktop is told, tagged as an AI change with its label
    changed = [e for e in events if e['event'] == 'changed'][-1]
    assert changed['source'] == 'mcp' and changed['label'] == 'AI: Change drawing (5 operations)'
    drawing_change = next(change for change in changed['changes'] if 'uids' in change)
    assert set(created.values()) <= set(drawing_change['uids'])

    # One undo entry removes the whole call
    history = client.call('history', {'action': 'undo'})
    assert history['data']['label'] == 'Undo AI: Change drawing (5 operations)'
    assert runtime.call('drawing.sheet', {'sheet': sheet})['elements'] == []
    assert client.call('history', {'action': 'redo'})['revision'] == 3
    assert len(runtime.call('drawing.sheet', {'sheet': sheet})['elements']) == 4


def test_single_op_has_the_label_of_its_command(runtime, client):
    load, grid = (client.call('edit_drawing', {'ops': [{'op': 'insert', 'code': code, 'x': x, 'y': 96, 'ref': 'a'}]})
                  ['data'] for code, x in (('element_load', 400), ('element_grid', 800)))
    assert load['undo_label'] == grid['undo_label'] == 'AI: Insert element'
    uids = [load['result']['ops'][0]['uid']]
    for op, label in (({'op': 'add_sheet'}, 'Add sheet'),
                      ({'op': 'set_fields', 'uids': uids, 'values': {'ref': 'L1', 'sn_kva': 50}}, 'Change 2 fields of Load 3ph'),
                      ({'op': 'move', 'uids': uids, 'dx': 16, 'dy': 0}, 'Move element')):
        done = client.call('edit_drawing', {'ops': [op]})
        assert done['data']['undo_label'] == 'AI: ' + label
        assert runtime.call('history.state')['undo_text'] == 'Undo AI: ' + label


def test_batch_shares_refs_and_undo(runtime, client):
    profiles = runtime.call('loadprofiles.get')
    key = next(iter(profiles))
    result = client.call('batch', {'ops': [
        {'tool': 'edit_drawing', 'arguments': {'ops': [
            {'op': 'insert', 'code': 'element_grid', 'x': 400, 'y': 96, 'ref': 'g'},
            {'op': 'insert', 'code': 'element_load', 'at': {'uid': '$g', 'port': 0}, 'ref': 'l'}]}},
        {'tool': 'edit_load_profiles', 'arguments': {'set': {'night': ['Night', profiles[key][1]]}}},
        {'tool': 'edit_drawing', 'arguments': {'ops': [
            {'op': 'set_fields', 'uids': ['$l'], 'values': {'load_profile': 'night'}}]}},
        {'tool': 'set_project_settings', 'arguments': {'values': {'Rules Check': {'max_voltage_drop': 4}}}}]})
    assert result['revision'] == 1 and result['data']['undo_label'] == 'AI: Change project (5 operations)'
    assert 'night' in runtime.call('loadprofiles.get')
    assert runtime.call('project.settings')['pages']['Rules Check']['values']['max_voltage_drop'] == 4
    client.call('history', {'action': 'undo'})
    assert 'night' not in runtime.call('loadprofiles.get')
    assert runtime.call('project.state')['history']['undo_count'] == 0

    error = client.error('batch', {'ops': [{'tool': 'project', 'arguments': {}}]})
    assert error['field'] == 'ops[0].tool' and 'edit_drawing' in error['allowed']
    error = client.error('edit_load_profiles', {'delete': ['missing']})
    assert error['code'] == 'not_found'


def test_batch_edits_earth_networks_with_refs(runtime, client):
    """A new earth network named by a ref and connected in the same batch"""
    result = client.call('batch', {'ops': [
        {'tool': 'edit_drawing', 'arguments': {'ops': [
            {'op': 'insert', 'code': 'element_busbar', 'x': 400, 'y': 96, 'ref': 'b'}]}},
        {'tool': 'edit_earth_networks', 'arguments': {'set': [{'name': 'RA B9', 'r_earth': 20, 'ref': 'ra'}]}},
        {'tool': 'edit_drawing', 'arguments': {'ops': [
            {'op': 'set_fields', 'uids': ['$b'], 'values': {'earth_network': '$ra'}}]}}]})
    created = result['data']['result'][1]['created']['ra']
    topology = client.call('get_topology')['data']
    network = next(n for n in topology['earth_networks'] if n['uid'] == created)
    assert network['name'] == 'RA B9' and network['r_earth'] == 20 and len(network['members']) == 1
    # Change the resistance, then delete: the busbar connection is cleared
    client.call('batch', {'ops': [{'tool': 'edit_earth_networks',
                                   'arguments': {'set': [{'uid': created, 'r_earth': 5}]}}]})
    assert client.call('get_topology')['data']['earth_networks'][0]['r_earth'] == 5
    client.call('batch', {'ops': [{'tool': 'edit_earth_networks', 'arguments': {'delete': [created]}}]})
    assert client.call('get_topology')['data']['earth_networks'] == []
    error = client.error('batch', {'ops': [{'tool': 'edit_earth_networks', 'arguments': {'delete': ['N99']}}]})
    assert error['code'] == 'not_found' and error['field'] == 'ops[0].arguments.delete'
    error = client.error('batch', {'ops': [{'tool': 'edit_earth_networks',
                                            'arguments': {'set': [{'name': 'RA', 'r_earth': -1}]}}]})
    assert error['code'] == 'invalid_arguments'


def test_batch_edits_earth_links(runtime, client):
    """Two new networks and an earth link between them in one op; the link
    is changed, then deleted"""
    result = client.call('batch', {'ops': [{'tool': 'edit_earth_networks', 'arguments': {
        'set': [{'name': 'Grid A', 'r_earth': 2, 'ref': 'a'}, {'name': 'Grid B', 'r_earth': 3, 'ref': 'b'}],
        'links': {'set': [{'a': '$a', 'b': '$b', 'r_ohm': 0.4, 'x_ohm': 0.1, 'name': 'Rung'}]}}}]})
    created = result['data']['result'][0]['created']
    links = client.call('get_topology')['data']['earth_links']
    assert links == [{'uid': 'L1', 'name': 'Rung', 'a': created['a'], 'b': created['b'], 'r_ohm': 0.4,
                      'x_ohm': 0.1, 'notes': ''}]
    client.call('batch', {'ops': [{'tool': 'edit_earth_networks',
                                   'arguments': {'links': {'set': [{'uid': 'L1', 'r_ohm': 1}]}}}]})
    assert client.call('get_topology')['data']['earth_links'][0]['r_ohm'] == 1
    error = client.error('batch', {'ops': [{'tool': 'edit_earth_networks', 'arguments': {
        'links': {'set': [{'a': created['a'], 'b': created['a'], 'r_ohm': 1}]}}}]})
    assert error['code'] == 'invalid_arguments'
    client.call('batch', {'ops': [{'tool': 'edit_earth_networks', 'arguments': {'links': {'delete': ['L1']}}}]})
    assert client.call('get_topology')['data']['earth_links'] == []


def test_earthing_design_tools(runtime, client):
    """A new earth network with a layout in one batch, then the resistance and the voltages"""
    types = client.call('get_earthing_design')['data']
    assert types['layouts'] == [] and types['electrode_types']['strip']['points']
    result = client.call('batch', {'ops': [
        {'tool': 'edit_earth_networks', 'arguments': {'set': [{'name': 'Site earth', 'r_earth': 10, 'ref': 'e'}]}},
        {'tool': 'edit_earthing_design', 'arguments': {'ops': [
            {'op': 'add_layout', 'name': 'Site', 'ref': 'l'},
            {'op': 'add_network', 'layout': '$l', 'network': '$e'},
            {'op': 'add', 'layout': '$l',
             'electrodes': [{'type': 'rod', 'network': '$e', 'values': {'x': 0, 'y': 0}, 'ref': 'rod'},
                            {'type': 'strip', 'network': '$e', 'points': [[0, 0], [6, 0]]}],
             'outlines': [{'kind': 'equipment', 'network': '$e', 'points': [[1, 1], [2, 1], [2, 2], [1, 2]]}]},
            {'op': 'set', 'layout': '$l', 'uids': ['$rod'], 'changes': {'values': {'length': 4}}}]}}]})
    layout = result['data']['result'][1][0]
    network = result['data']['result'][0]['created']['e']
    detail = client.call('get_earthing_design', {'layout': layout})['data']
    assert [e['type'] for e in detail['electrodes']] == ['rod', 'strip'] and detail['faults']['faults'] == []
    assert detail['electrodes'][0]['values']['length'] == 4 and 'shape' not in detail['electrodes'][0]

    # The resistance goes to the project; there are no voltages without a current
    data = client.call('run_earthing_design', {'layout': layout})['data']
    r = data['result']['r'][0][0]
    listed = client.call('get_topology')['data']['earth_networks'][0]
    assert data['finished'] and 'voltages' not in data and listed['r_earth'] == pytest.approx(r, abs=1e-6)
    client.call('edit_earthing_design', {'ops': [{'op': 'set_layout', 'layout': layout, 'currents': {network: 10}}]})
    voltages = client.call('run_earthing_design', {'layout': layout})['data']['voltages']
    assert 0 < voltages['touch']['max'] < 10*r and voltages['touch']['within_limit'] is True
    assert not voltages['touch']['everywhere'] and 'values' not in voltages['touch']

    # Soil in two layers. The drawing among the fields is not for this client
    client.call('edit_earthing_design', {'ops': [{'op': 'set_layout', 'layout': layout, 'values': {
        'soil': 'Two layers', 'rho_upper': 100, 'rho_lower': 50, 'layer_depth': 2}}]})
    detail = client.call('get_earthing_design', {'layout': layout})['data']
    assert detail['soil']['rho_lower'] == 50 and not any(f['type'] == 'drawing' for f in detail['fields'])
    layered = client.call('run_earthing_design', {'layout': layout})['data']
    assert layered['result']['r'][0][0] < r
    assert layered['result']['density']['ok'] and layered['result']['density']['limit'] > 0

    # Backfill through the same commands; the run tells what needs attention
    client.call('edit_earthing_design', {'ops': [
        {'op': 'set', 'layout': layout, 'uids': [detail['electrodes'][0]['uid']], 'changes': {'values': {'backfill': 'Concrete'}}},
        {'op': 'set_layout', 'layout': layout, 'currents': {network: 1000}}]})
    filled = client.call('run_earthing_design', {'layout': layout})['data']
    # Half of the rod is in the layer of 50 Ω·m, which conducts better than the concrete
    assert filled['result']['r'][0][0] > layered['result']['r'][0][0]
    texts = ' '.join(warning['text'] for warning in filled['warnings'])
    assert 'conducts worse than the soil around it (90 against 50' in texts
    density = filled['result']['density']
    assert not density['ok'] and 'at the metal' in density['where']

    # The soil from measurements, stored and taken in one call. The curve is only for the chart
    readings = [{'spacing': a, 'resistance': r} for a, r in ((1, 16.4), (2, 9.2), (4, 5.95), (8, 4.35))]
    client.call('edit_earthing_design', {'ops': [
        {'op': 'set_measurements', 'layout': layout, 'readings': readings}, {'op': 'use_measurements', 'layout': layout}]})
    detail = client.call('get_earthing_design', {'layout': layout})['data']
    measured = detail['measurements']
    assert detail['soil']['rho'] == measured['soil']['rho_upper'] and len(measured['readings']) == 4
    assert not {'curve', 'ranges', 'field_schema'} & set(measured)
    error = client.error('edit_earthing_design', {'ops': [
        {'op': 'set_measurements', 'layout': layout, 'readings': [{'spacing': 1, 'resistance': 0}]}]})
    assert error['field'] == 'ops[0].readings[0].resistance'

    error = client.error('edit_earthing_design', {'ops': [{'op': 'add_network', 'layout': layout, 'network': 'N9'}]})
    assert error['code'] == 'not_found' and error['field'] == 'ops[0].network'
    error = client.error('batch', {'ops': [{'tool': 'edit_earth_networks',
                                            'arguments': {'set': [{'uid': network, 'r_earth': 1}]}}]})
    assert 'Site' in error['message']


def test_apply_library_item(runtime, client):
    runtime.call('project.open', {'path': SAMPLE})
    uid = first_uid(runtime, 'element_line_cable')
    catalogue = client.call('search_library', {'uid': uid, 'limit': 1})['data']['categories'][0]
    item = client.call('search_library', {'uid': uid, 'category': catalogue['category'],
                                          'item': catalogue['items'][0]})['data']['values']
    result = client.call('apply_library_item', {'uid': uid, 'category': catalogue['category'],
                                                'item': catalogue['items'][0]})
    if result['data']['changes']:
        assert result['data']['undo_label'] == 'AI: Load from database'
    fields = runtime.call('drawing.element', {'uid': uid})['fields']
    assert str(fields['designation']) == str(item.get('designation', fields['designation']))


def test_project_tool_file_rules(runtime, client, tmp_path):
    path = str(tmp_path / 'built')
    client.call('edit_drawing', {'ops': [{'op': 'add_sheet'}]})
    assert client.error('project', {'action': 'new'})['code'] == 'conflict'   # unsaved changes
    assert client.error('project', {'action': 'save'})['field'] == 'path'
    saved = client.call('project', {'action': 'save_as', 'path': path})['data']
    assert saved['path'] == path + '.gepro' and not saved['dirty']
    assert client.error('project', {'action': 'save_as', 'path': path})['code'] == 'conflict'
    assert client.call('project', {'action': 'save_as', 'path': path, 'overwrite': True})
    epoch = client.call('get_state')['data']['project_epoch']
    assert client.call('project', {'action': 'new'})['data']['path'] is None
    assert client.call('get_state')['data']['project_epoch'] == epoch + 1
    opened = client.call('project', {'action': 'open', 'path': path + '.gepro'})['data']
    assert len(opened['sheets']) == 2
    assert client.error('project', {'action': 'open', 'path': 'x.gepro'})['field'] == 'path'
    settings = client.call('project', {'action': 'set_settings',
                                       'values': {'Simulation': {'lv_tol_percent': 10}}})
    assert settings['data']['undo_label'] == 'AI: Change project settings'


def test_desktop_and_mcp_share_one_document(runtime, client):
    """One writer: MCP acts on the session the desktop shows"""
    runtime.call('session.create', {'session': 'other'})
    runtime.call('session.activate', {'session': 'other'})
    client.call('edit_drawing', {'ops': [{'op': 'add_sheet'}]})
    assert len(runtime.call('project.state', session='other')['sheets']) == 2
    assert len(runtime.call('project.state', session='main')['sheets']) == 1
    # Desktop edit, then an MCP write based on the old revision is rejected
    revision = client.call('get_state')['revision']
    runtime.call('drawing.add_sheet', session='other')
    assert client.error('edit_drawing', {'ops': [{'op': 'add_sheet'}], 'if_revision': revision})['code'] \
        == 'stale_revision'


# -- acceptance: assistant script reproduces a baseline -------------------------------

def test_assistant_builds_voltage_test_and_reproduces_baseline(runtime, client):
    from test_analysis_baseline import analysed_copy_state, baseline, _messages, _dto_messages
    import canonical

    script = reference_script(runtime, VOLTAGE_TEST)
    state = client.call('get_state')['data']
    assert state['project']['sheets'][0]['elements'] == 0
    built = client.call('batch', {'if_revision': 0, 'ops': [
        {'tool': 'set_project_settings', 'arguments': {'values': script['settings']}},
        {'tool': 'edit_load_profiles', 'arguments': {'set': script['profiles']}},
        {'tool': 'edit_earth_networks', 'arguments': {'set': script['networks']}},
        {'tool': 'edit_drawing', 'arguments': {'ops': script['ops']}}]})
    assert built['revision'] == 1
    assert client.call('get_state')['data']['project']['sheets'][0]['elements'] == script['count']
    assert client.call('get_topology')['data']['unconnected_ports'] == []

    result = client.call('run_analysis', {'settings': PF_BAL, 'rules_check': True, 'wait': 100})['data']
    assert result['job']['status'] == 'finished' and result['summary']['completed']

    name = 'sample__voltage_test'
    results, nodes, _values = analysed_copy_state(runtime)
    failures = canonical.compare(results, baseline(name, 'results.json'), 'results.json')
    failures += canonical.compare(nodes, baseline(name, 'node_results.json'), 'node_results.json')
    assert not failures, '\n'.join(failures[:40])
    assert _dto_messages(runtime.call('analysis.results')['rules']) == _messages(baseline(name, 'rules.json'))
