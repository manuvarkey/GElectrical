"""Earth networks through the services (ADR 0047 phase 2): the network
list commands and the presets of the declared earthing system"""

import os

from conftest import ROOT, SAMPLE, first_sheet, wait_job

COV_EARTHING = os.path.join(ROOT, 'tests', 'projects', 'cov_earthing.gepro')


def _element(runtime, code):
    sheet = first_sheet(runtime)
    elements = runtime.call('drawing.sheet', {'sheet': sheet})['elements']
    return next(e for e in elements if e['code'] == code)


def _fields(runtime, uid):
    return runtime.call('drawing.element', {'uid': uid})['fields']


def _networks(runtime):
    return {item['uid']: item for item in runtime.call('earthnetworks.get')}


def test_network_list_edit_and_undo(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    trafo = _element(runtime, 'element_transformer')
    before = _networks(runtime)
    body = _fields(runtime, trafo['uid'])['body_network']
    assert trafo['uid'] in before[body]['members']
    items = [{k: v for k, v in item.items() if k != 'members'} for item in before.values()]
    for item in items:
        if item['uid'] == body:
            item['r_earth'] = 2.5
    items.append({'name': 'RA new', 'r_earth': 7.5, 'basis': 'Entered', 'notes': ''})
    runtime.call('earthnetworks.set', {'networks': items})
    after = _networks(runtime)
    assert after[body]['r_earth'] == 2.5
    assert any(item['name'] == 'RA new' and item['r_earth'] == 7.5 for item in after.values())
    runtime.call('history.undo')
    assert _networks(runtime) == before


def test_removed_network_clears_its_connections(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    trafo = _element(runtime, 'element_transformer')
    body = _fields(runtime, trafo['uid'])['body_network']
    items = [{k: v for k, v in item.items() if k != 'members'} for item in _networks(runtime).values()
             if item['uid'] != body]
    runtime.call('earthnetworks.set', {'networks': items})
    fields = _fields(runtime, trafo['uid'])
    assert fields['body_network'] == fields['neutral_network'] == ''
    runtime.call('history.undo')
    assert _fields(runtime, trafo['uid'])['body_network'] == body


def _plain(runtime):
    return [{k: v for k, v in item.items() if k != 'members'} for item in runtime.call('earthnetworks.get')]


def test_earth_links_edit_undo_save_and_load(runtime, tmp_path):
    """Earth links (ADR 0047 phase 3c): set with the networks in one
    command, undone with them, kept in the file, and dropped with a removed
    network"""
    runtime.call('project.open', {'path': COV_EARTHING})
    networks = _plain(runtime)
    a, b = networks[0]['uid'], networks[1]['uid']
    assert runtime.call('earthnetworks.links') == []
    runtime.call('earthnetworks.set', {'networks': networks,
                                       'links': [{'a': a, 'b': b, 'r_ohm': 0.5, 'x_ohm': 0.2, 'name': 'Rung'}]})
    links = runtime.call('earthnetworks.links')
    assert links == [{'uid': 'L1', 'name': 'Rung', 'a': a, 'b': b, 'r_ohm': 0.5, 'x_ohm': 0.2, 'notes': ''}]
    # Networks sent without links keep the links
    runtime.call('earthnetworks.set', {'networks': networks})
    assert runtime.call('earthnetworks.links') == links
    path = str(tmp_path / 'links.gepro')
    runtime.call('project.save_as', {'path': path})
    runtime.call('project.open', {'path': path})
    assert runtime.call('earthnetworks.links') == links
    # Removing a network removes its links; undo brings both back
    runtime.call('earthnetworks.set', {'networks': [n for n in _plain(runtime) if n['uid'] != b]})
    assert runtime.call('earthnetworks.links') == []
    runtime.call('history.undo')
    assert runtime.call('earthnetworks.links') == links
    runtime.call('history.undo')
    runtime.call('history.undo')


def test_earth_link_validation(runtime):
    import pytest
    runtime.call('project.open', {'path': COV_EARTHING})
    networks = _plain(runtime)
    a, b = networks[0]['uid'], networks[1]['uid']
    for link, field in [({'a': a, 'b': a, 'r_ohm': 1}, 'links[0].b'),
                        ({'a': a, 'b': 'N999', 'r_ohm': 1}, 'links[0].b'),
                        ({'a': a, 'b': b, 'r_ohm': 0, 'x_ohm': 0}, 'links[0].r_ohm'),
                        ({'a': a, 'b': b, 'r_ohm': -1}, 'links[0].r_ohm')]:
        with pytest.raises(Exception) as error:
            runtime.call('earthnetworks.set', {'networks': networks, 'links': [link]})
        assert error.value.field == field
    assert runtime.call('earthnetworks.links') == []


def test_earthing_system_presets_on_a_source(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    trafo = _element(runtime, 'element_transformer')
    uid = trafo['uid']
    start = _fields(runtime, uid)
    assert start['neutral_earthing'] == 'Solid'
    # IT: the neutral is no longer earthed; the networks stay
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'earthing_system': 'IT'}})
    fields = _fields(runtime, uid)
    assert fields['neutral_earthing'] == 'Isolated'
    assert fields['neutral_network'] == start['neutral_network']
    # TN-S: earthed again, PE on the neutral's network
    result = runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'earthing_system': 'TN-S'}})
    assert _fields(runtime, uid)['neutral_earthing'] == 'Solid'
    assert result['label'].startswith("Modify 'earthing_system' field")
    # The preset and the selection are one undo entry
    runtime.call('history.undo')
    fields = _fields(runtime, uid)
    assert fields['earthing_system'] == 'IT' and fields['neutral_earthing'] == 'Isolated'


def test_value_set_with_the_system_wins_over_the_preset(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    uid = _element(runtime, 'element_transformer')['uid']
    runtime.call('drawing.set_fields', {'uids': [uid], 'values': {'earthing_system': 'IT',
                                                                  'neutral_earthing': 'Solid'}})
    assert _fields(runtime, uid)['neutral_earthing'] == 'Solid'


def test_tt_busbar_gets_an_electrode_of_10_ohm(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    busbar = _element(runtime, 'element_busbar')
    count = len(_networks(runtime))
    runtime.call('drawing.set_fields', {'uids': [busbar['uid']], 'values': {'earthing_system': 'TT'}})
    networks = _networks(runtime)
    uid = _fields(runtime, busbar['uid'])['earth_network']
    assert len(networks) == count + 1 and networks[uid]['r_earth'] == 10
    assert networks[uid]['name'].startswith('RA ')
    assert networks[uid]['members'] == [busbar['uid']]
    runtime.call('history.undo')
    assert len(_networks(runtime)) == count and _fields(runtime, busbar['uid'])['earth_network'] == ''


def test_new_default_system_changes_no_element(runtime):
    """Selecting a system changes only the element it is selected on: a new
    project default leaves the sources on Default as they are"""
    runtime.call('project.open', {'path': SAMPLE})
    uid = _element(runtime, 'element_transformer')['uid']
    before = _fields(runtime, uid)
    runtime.call('project.set_settings', {'values': {'Earthing': {'default_earthing_system': 'IT'}}})
    assert _fields(runtime, uid) == before


def test_paste_into_another_project_copies_the_network_records(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    trafo = _element(runtime, 'element_transformer')
    body = _fields(runtime, trafo['uid'])['body_network']
    items = [{k: v for k, v in item.items() if k != 'members'} for item in _networks(runtime).values()]
    for item in items:
        if item['uid'] == body:
            item['r_earth'] = 4.0
    runtime.call('earthnetworks.set', {'networks': items})
    text = runtime.call('drawing.copy', {'uids': [trafo['uid']]})['text']
    # Another project with its own N1, N2, ...: same uids, other networks
    runtime.call('project.open', {'path': COV_EARTHING})
    target = _networks(runtime)
    assert body in target and target[body]['r_earth'] != 4.0
    result = runtime.call('drawing.paste', {'sheet': first_sheet(runtime), 'text': text, 'x': 4000, 'y': 4000})
    uid = result['value']['uids'][0]
    fields = _fields(runtime, uid)
    networks = _networks(runtime)
    assert fields['body_network'] not in target
    assert networks[fields['body_network']]['r_earth'] == 4.0
    assert networks[fields['body_network']]['members'] == [uid]
    assert all(networks[uid_]['r_earth'] == target[uid_]['r_earth'] for uid_ in target)
    runtime.call('history.undo')
    assert _networks(runtime) == target


def test_overlay_marks_connections_and_open_return_ends(runtime):
    """earthnetworks.overlay (ADR 0047 §7): a mark per connection point in
    use, and the return conductor ends that are not connected"""
    runtime.call('project.open', {'path': SAMPLE})
    trafo = _element(runtime, 'element_transformer')
    data = runtime.call('earthnetworks.overlay')
    fields = _fields(runtime, trafo['uid'])
    points = {mark['point']: (mark['designation'], mark['network']) for mark in data['marks'][trafo['uid']]}
    assert points == {'neutral': ('RB', fields['neutral_network']), 'body': ('RE', fields['body_network'])}
    assert data['font_size'] > 0
    # An LV busbar's own electrode is RA (IEC 60364-4-44 442)
    sheet_elements = runtime.call('drawing.sheet', {'sheet': first_sheet(runtime)})['elements']
    busbar = next(e for e in sheet_elements if e['code'] == 'element_busbar'
                  and runtime.call('earthnetworks.overlay')['marks'].get(e['uid']) is None)
    runtime.call('drawing.set_fields', {'uids': [busbar['uid']], 'values': {'earthing_system': 'TT'}})
    mark = runtime.call('earthnetworks.overlay')['marks'][busbar['uid']][0]
    assert (mark['point'], mark['designation']) == ('busbar', 'RA')
    runtime.call('history.undo')
    data = runtime.call('earthnetworks.overlay')
    assert data['open_ends'] == {}
    # A cable connected at its source end only: its load end is open
    sheet = first_sheet(runtime)
    elements = runtime.call('drawing.sheet', {'sheet': sheet})['elements']
    cable = next(e for e in elements if e['code'] == 'element_line_cable'
                 and _fields(runtime, e['uid']).get('return_conductor') is not None)
    runtime.call('drawing.set_fields', {'uids': [cable['uid']],
                                        'values': {'return_conductor': 'Connected at source end only'}})
    ends = runtime.call('earthnetworks.overlay')['open_ends'][cable['uid']]
    assert len(ends) == 1
    assert ends[0] in [list(port) for port in cable['ports']]
    runtime.call('drawing.set_fields', {'uids': [cable['uid']], 'values': {'return_conductor': 'Not connected'}})
    ends = runtime.call('earthnetworks.overlay')['open_ends'][cable['uid']]
    assert sorted(ends) == sorted(list(port) for port in cable['ports'])
    # An isolated neutral has no neutral mark
    runtime.call('drawing.set_fields', {'uids': [trafo['uid']], 'values': {'earthing_system': 'IT'}})
    points = {mark['point'] for mark in runtime.call('earthnetworks.overlay')['marks'][trafo['uid']]}
    assert 'neutral' not in points


def test_overlay_worst_earth_potential_rise_per_network(runtime):
    """earthnetworks.overlay (ADR 0047 §7, C29): the worst earth potential
    rise of each network comes from the last analysis, is the highest UE of
    the nodes the network is on, and is marked stale after an edit"""
    runtime.call('project.open', {'path': SAMPLE})
    assert runtime.call('earthnetworks.overlay')['epr'] is None
    job = wait_job(runtime, runtime.call('analysis.start', {})['job'])
    assert job['status'] == 'finished'
    epr = runtime.call('earthnetworks.overlay')['epr']
    assert epr['stale'] is False
    # The substation earth RE of the transformer: the highest UE of the nodes on it
    trafo = _element(runtime, 'element_transformer')
    body = _fields(runtime, trafo['uid'])['body_network']
    nodes = runtime.call('analysis.results')['nodes']
    on_network = [node for node in nodes if any(uid == trafo['uid'] for uid, _port in node['members'])]
    values = [field['value'] for node in on_network for field in node['results']
              if field['code'] in ('epr_v', 'epr_received_v')]
    assert values and epr['values'][body] == max(values) > 0
    # A grid's neutral earth counts for the network named in its field,
    # although the analysis keeps it on a copy of its own (C20)
    grid = _element(runtime, 'element_grid')
    assert epr['values'][_fields(runtime, grid['uid'])['neutral_network']] > 0
    # Only listed networks have values, and an edit makes them stale
    assert set(epr['values']) <= set(_networks(runtime))
    runtime.call('drawing.set_fields', {'uids': [trafo['uid']], 'values': {'ref': 'TX-renamed'}})
    epr = runtime.call('earthnetworks.overlay')['epr']
    assert epr['stale'] is True and epr['values'][body] > 0
