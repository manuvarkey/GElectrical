"""Sections of ADR 0071: bill of quantities, schedules, earthing, drawings,
overlays and graphs. The values are compared with the results they show."""

import os
import dataclasses
import re

import pytest

from gelectrical import persistence, undo
from gelectrical.analysis import AnalysisSettings, run_analysis, run_rules_check
from gelectrical.core import constants
from gelectrical.model import earthnetworkview, resultoverlay, ruleinfo, rulescheck
from gelectrical.model.project import ProjectModel
from gelectrical.reports.document.columns import Column, column_widths
from gelectrical.reports.document.context import ReportContext, reference
from gelectrical.reports.document.sections import REGISTRY
from gelectrical.reports.document.sections.boq import ROWS as BOQ_ROWS
from gelectrical.reports.document.content import Figure, Sheet
from gelectrical.reports.document.sheetsize import common_scale, fit_sheets
from gelectrical.reports.document.sections.earthing import networks_table
from gelectrical.reports.document.sections.graphs import GRAPHS, _highest
from gelectrical.reports.document.sections.schedules import ROWS, TABLES
from gelectrical.reports.document.specification import default_section
from gelectrical.symbols import overlay as symbol_overlay
from gelectrical.symbols.earthing import earthing_drawing

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALL = {'powerflow': True, 'sc_sym': True, 'sc_gf': True}


def _project(name, method='Power flow', unbalanced=False):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, os.path.join(ROOT, name))
    project.fields['Simulation']['power_flow_3ph']['value'] = unbalanced
    settings = AnalysisSettings.from_project(project, run_all=False)
    settings.powerflow = settings.sc_sym = settings.sc_gf = True
    settings.pf_method = method
    run_analysis(project, settings)
    run_rules_check(project)
    return project, ReportContext.of_project(project, dict(ALL, pf_method=method))


@pytest.fixture(scope='module')
def sample():
    return _project('sample_files/sample.gepro')[1]


@pytest.fixture(scope='module')
def unbalanced():
    return _project('sample_files/sample.gepro', 'Time series', True)[1]


@pytest.fixture(scope='module')
def multisheet():
    return _project('tests/projects/cov_multisheet.gepro')[1]


def _value(item):
    return getattr(item, 'value', item)


# -- bill of quantities ------------------------------------------------------------

def test_equal_lines_are_added_up(sample):
    rows = {row['designation']: row for row in BOQ_ROWS['boq_lines'](sample)}
    cable = rows['3.5x120 A2XFY']
    # 300 m, 300 m and 50 m, two parallel cables each
    assert cable['length'] == pytest.approx(2*(300 + 300 + 50)) and cable['references'] == 'W2, W3, W4'
    lines = sample.elements_of([code for code in {e.code for e in sample.elements.values()} if 'line' in code])
    assert sum(row['number'] for row in rows.values()) == len(lines)


def test_every_device_is_counted_once(sample, multisheet):
    for context in (sample, multisheet):
        codes = constants.SWITCH_ELEMENT_CODES + ('element_co_switch',)
        rows = BOQ_ROWS['boq_switchgear'](context)
        found = [name for row in rows for name in row['references'].split(', ')]
        assert len(found) == len(set(found)) == sum(row['number'] for row in rows)
        assert set(found) == {reference(e) for e in context.elements_of(codes)}


def test_items_without_a_type_are_not_joined():
    from gelectrical.reports.document.sections.boq import _grouped
    from types import SimpleNamespace as Element
    elements = [Element(name='Fuse', fields={'ref': {'value': 'Q%d' % n}}) for n in (10, 9)]
    assert [row['number'] for row in _grouped(elements, lambda e: {'type': 'gG'}, 'type')] == [2]
    assert _grouped(elements, lambda e: {'type': 'gG'}, 'type')[0]['references'] == 'Q9, Q10'
    assert [row['references'] for row in _grouped(elements, lambda e: {'type': None}, 'type')] == ['Q9', 'Q10']


def test_common_columns_have_one_width_in_every_table(sample):
    widths = {}
    for block in REGISTRY['boq'].build(sample, default_section('boq')):
        if block.block == 'table':
            assert sum(column.width for column in block.columns) == pytest.approx(100, abs=0.1)
            for column in block.columns:
                if column.title in ('Sl.No.', 'Number', 'References'):
                    widths.setdefault(column.title, set()).add(column.width)
    assert len(widths) == 3 and all(len(found) == 1 for found in widths.values())


def test_a_fill_column_is_never_squeezed():
    columns = (Column('a', 'A', weight=90), Column('b', 'B', weight=30, fill=True))
    assert column_widths(columns) == (75, 25)
    assert column_widths(columns[:1]) == (100,)


# -- schedules ---------------------------------------------------------------------

def test_schedules_have_the_values_of_the_results(sample):
    by_ref = {reference(e): e for e in sample.elements.values() if 'ref' in e.fields}
    for row in ROWS['schedule_lines'](sample):
        fields = by_ref[row['ref']].res_fields
        assert _value(row['loading']) == fields['loading_percent_max']['value']
        assert _value(row['disc_time']) == fields.get('disc_time', {}).get('value')
    row = next(row for row in ROWS['schedule_lines'](sample) if row['ref'] == 'W4')
    assert row['nodes'] == '4 \u2192 5'
    assert _value(row['drop']) == sample.node_results[5]['delv_perc_max']['value']
    assert row['ik3_max'] == sample.node_results[4]['ikss_ka_3ph_max']['value']
    assert row['ik1_min'] == sample.node_results[5]['ikss_ka_1ph_min']['value']


def test_each_node_is_listed_once_and_voltages_only_where_they_apply(sample):
    nodes = [row['node'] for row in ROWS['schedule_nodes'](sample)]
    assert nodes == sorted(sample.node_results)
    rows = {row['node']: row for row in ROWS['schedule_voltages'](sample)}
    for gnode, fields in sample.node_results.items():
        applies = any(code in fields for code in ('epr_v', 'epr_received_v', 'uf_v', 'u1_v', 'u2_v'))
        assert (gnode in rows) == applies
        if applies:
            for key, code in (('ue', 'epr_v'), ('uf', 'uf_v'), ('u1', 'u1_v'), ('u2', 'u2_v')):
                assert _value(rows[gnode][key]) == fields.get(code, {}).get('value')


def test_states_are_those_of_the_results_overlay(sample):
    shown = {row['ref']: row['loading'] for name in ('schedule_lines', 'schedule_transformers') for row in ROWS[name](sample)}
    status = {resultoverlay.OVER: 'failed', resultoverlay.NEAR: 'warning', resultoverlay.OK: 'passed'}
    entries = sample.overlay('loading').entries
    assert entries
    for key, entry in entries.items():
        assert shown[reference(sample.elements[key])].status == status[entry['state']]


def test_one_source_of_the_limits(sample):
    assert sample.limit('loading') == 100
    for name, code in (('voltage_drop', 'max_voltage_drop'), ('line_loss', 'line_max_loss')):
        assert sample.limit(name) == sample.rules_settings[code]['value']
    with pytest.raises(ValueError):
        sample.limit('breaking')   # each device has its own


def test_unbalance_is_shown_for_an_unbalanced_power_flow_only(sample):
    unbalanced = _project('sample_files/sample.gepro', unbalanced=True)[1]
    for context, there in ((sample, False), (unbalanced, True)):
        assert any(row['unbalance'] is not None for row in ROWS['schedule_nodes'](context)) == there
        table = next(block for block in REGISTRY['schedules'].build(context, default_section('schedules'))
                     if getattr(block, 'key', '') == 'schedule_nodes')
        assert ('Voltage unbalance' in [column.title for column in table.columns]) == there


def test_rows_have_no_unknown_columns(sample, multisheet):
    for context in (sample, multisheet):
        for table in TABLES:
            for row in ROWS[table.key](context):
                assert not set(row) - set(table.keys), table.key


# -- earthing ----------------------------------------------------------------------

def test_every_earth_network_is_listed_with_its_highest_voltage(multisheet):
    rows = networks_table(multisheet).rows
    assert len(rows) == len(multisheet.earth_networks)
    potentials = multisheet.analysis.earthing.network_potentials()
    by_name = {row[1].value: row for row in rows}
    for uid, network in multisheet.earth_networks.items():
        row = by_name[network['name']]
        assert row[4].value == potentials.get(uid, '')
        assert row[2].value == (network['r_earth'] or '0 (ideal earth)')


# -- drawings ----------------------------------------------------------------------

def test_each_sheet_has_a_drawing_and_node_numbers_are_an_option(multisheet):
    kind, section = REGISTRY['drawings'], default_section('drawings')
    blocks = kind.build(multisheet, section)
    assert [block.text for block in blocks][:3] == ['Supply', 'Board', 'Annex']
    plain = kind.build(multisheet, dataclasses.replace(section, options=(('nodes', False), ('earthing', False))))
    assert len(plain) == 3
    assert all(len(a.figure.source) > len(b.figure.source) for a, b in zip(blocks, plain))


def _fitted(paper, *sizes):
    sheets = [Sheet('', '', Figure(''), width, height) for width, height in sizes]
    scale = common_scale(sheets, paper)
    return scale, fit_sheets(sheets, paper, scale)


def test_paper_of_a_drawing():
    scale, (small, wide, large) = _fitted('A4', (100, 100), (250, 100), (360, 200))
    assert scale == 1 and small.width == 100                   # never enlarged
    assert [sheet.page for sheet in (small, wide, large)] == ['portrait', 'landscape', 'a3-landscape']
    assert _fitted('A4', (300, 100))[1][0].page == 'landscape'       # a little smaller, not on A3
    assert _fitted('A3', (1000, 100))[1][0].page == 'landscape'      # the paper of the report


def test_all_drawings_have_one_scale():
    sizes = ((100, 100), (1000, 100), (300, 200))
    for paper in ('A4', 'A3', 'Letter'):
        scale, sheets = _fitted(paper, *sizes)
        assert scale < 0.5
        for (width, height), sheet in zip(sizes, sheets):
            assert (sheet.width, sheet.height) == pytest.approx((width*scale, height*scale), abs=0.01)


def test_the_earthing_is_drawn_as_it_is_listed(multisheet):
    network, earthing = multisheet.network, multisheet.earthing
    drawings = [earthing_drawing(network, earthing, multisheet.earth_networks, number)
                for number in range(len(multisheet.sheets))]
    texts = re.findall(r'<text [^>]*>([^<]*)</text>', ''.join(drawing.above for drawing in drawings))
    # Every connection to an earth network, and the system of every region
    for item in earthnetworkview.connections(network, earthing, multisheet.earth_networks):
        assert multisheet.earth_networks[item.network]['name'] in texts and (item.designation or 'E') in texts
    regions, region_of = earthnetworkview.element_regions(network, earthing)
    assert regions
    for ekey, region in region_of.items():
        if region is not None:
            assert earthing.element_system(ekey) == earthing.element_system(regions[region][1])
            assert earthing.element_system(ekey) in texts


def test_overlays_print_every_value(multisheet):
    for key in ('voltage_drop', 'loading', 'rules'):
        overlay = multisheet.overlay(key)
        svg = ''.join(symbol_overlay.overlay_svg(overlay, multisheet.network, number)[0]
                      for number in range(len(multisheet.sheets)))
        texts = re.findall(r'<text [^>]*>([^<]*)</text>', svg)
        assert overlay.entries and {entry['text'] for entry in overlay.entries.values()} <= set(texts)


# -- graphs ------------------------------------------------------------------------

def test_graphs_show_the_element_with_the_highest_value(unbalanced):
    text, graphs = REGISTRY['graphs'].build(unbalanced, default_section('graphs'))
    titles = {title.split(': ')[0]: (title.split(': ')[1], words) for title, words, _figure in graphs.entries}
    drops = {gnode: _highest(fields.get('delv_perc')) for gnode, fields in unbalanced.node_results.items()}
    gnode = max((n for n in drops if drops[n] is not None), key=drops.get)
    assert titles['Highest voltage drop'][0] == 'Node %d' % gnode
    assert titles['Highest voltage drop'][1].endswith('(limit 5 %)')
    assert 'Highest supply from a grid' in titles
    # With an unbalanced power flow the three phases are there to be drawn
    assert GRAPHS[0].shown[0] in unbalanced.node_results[gnode]


def test_no_graphs_without_a_time_series(sample):
    assert REGISTRY['graphs'].build(sample, default_section('graphs')) is None


# -- rule limits -------------------------------------------------------------------

def test_limits_in_the_captions_are_those_of_the_project(sample):
    rules = {rule.id: rule for rule in rulescheck.electrical_rules.values()}
    settings = {code: dict(field) for code, field in sample.rules_settings.items()}
    settings['max_voltage_drop']['value'] = 2.5
    settings['line_max_loss']['value'] = 3
    assert ruleinfo.shown_caption(rules['V-01'], settings) == 'Voltage drop % < 2.5 %'
    assert ruleinfo.shown_caption(rules['L-03'], settings) == 'Line loss % < 3 %'
    # Every other caption is printed as it is
    assert all(ruleinfo.shown_caption(rule, settings) == rule.caption for rule in rules.values() if not rule.limit)
