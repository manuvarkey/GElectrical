"""drawing.earthing (ADR 0037): earthing systems from the topology only"""

import os

from conftest import ROOT, SAMPLE, first_sheet

COV_EARTHING = os.path.join(ROOT, 'tests', 'projects', 'cov_earthing.gepro')


def test_earthing_query_without_analysis(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('drawing.earthing')
    assert data['default'] == 'TN-S'
    assert data['overrides'] == []
    systems = {entry['system'] for entry in data['elements'].values()}
    assert systems == {'TN-S'}
    # Two zones: 11 kV (grid) and LV (transformer); every element in one zone
    assert len(data['zones']) == 2
    assert all(zone['system'] == 'TN-S' and not zone['conflict'] for zone in data['zones'])
    in_zones = [uid for zone in data['zones'] for uid in zone['elements']]
    assert len(in_zones) == len(set(in_zones))
    labels = {entry['label'] for entry in data['elements'].values()}
    assert any(label.startswith('TN-S (from ') for label in labels)


def test_earthing_query_follows_field_edits(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    sheet = first_sheet(runtime)
    elements = runtime.call('drawing.sheet', {'sheet': sheet})['elements']
    trafo = next(e for e in elements if e['code'] == 'element_transformer')
    runtime.call('drawing.set_fields', {'uids': [trafo['uid']], 'values': {'earthing_system': 'TT'}})
    data = runtime.call('drawing.earthing')
    assert data['elements'][trafo['uid']]['system'] == 'TT'
    assert sorted(zone['system'] for zone in data['zones']) == ['TN-S', 'TT']
    tt_zone = next(zone for zone in data['zones'] if zone['system'] == 'TT')
    assert tt_zone['sources'] == [trafo['uid']]
    assert all(data['elements'][uid]['origin'] == trafo['uid'] for uid in tt_zone['elements'])


def test_earthing_regions_split_at_overrides(runtime):
    """A zone with a busbar override gives two regions (one legend row each)"""
    runtime.call('project.open', {'path': COV_EARTHING})
    data = runtime.call('drawing.earthing')
    zones = {(zone['system'], zone['origin_ref']): zone for zone in data['zones']}
    tn_c, tn_c_s = zones[('TN-C', 'T1')], zones[('TN-C-S', 'B2')]
    assert tn_c['zone'] == tn_c_s['zone'] and tn_c['index'] != tn_c_s['index']
    assert not tn_c['override'] and tn_c['parent'] is None
    assert tn_c_s['override'] and tn_c_s['parent'] == 'TN-C'
    assert tn_c_s['origin'] in tn_c_s['elements']
    assert not set(tn_c['elements']) & set(tn_c_s['elements'])
    # Every element points at its region, and the region has the element's system
    for uid, entry in data['elements'].items():
        if entry['region'] is not None:
            assert data['zones'][entry['region']]['system'] == entry['system']
    assert all(data['elements'][uid]['region'] == tn_c_s['index'] for uid in tn_c_s['elements'])


def test_imd_fields_shown_only_for_it(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    sheet = first_sheet(runtime)
    elements = runtime.call('drawing.sheet', {'sheet': sheet})['elements']
    trafo = next(e for e in elements if e['code'] == 'element_transformer')['uid']
    imd = ('imd_provided', 'z_imd_ohm', 'it_c_leak_uf')

    def enabled():
        state = runtime.call('drawing.element', {'uid': trafo})['field_state']
        return {code: state[code]['enabled'] for code in imd}

    assert not any(enabled().values())
    runtime.call('drawing.set_fields', {'uids': [trafo], 'values': {'earthing_system': 'IT', 'imd_provided': True}})
    assert all(enabled().values())
    runtime.call('drawing.set_fields', {'uids': [trafo], 'values': {'earthing_system': 'TT'}})
    assert not any(enabled().values())
    runtime.call('history.undo')
    assert all(enabled().values())
