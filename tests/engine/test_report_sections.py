"""Sections of ADR 0071: bill of quantities, schedules, earthing, drawings,
overlays and graphs. The values are compared with the results they show."""

import math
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
from gelectrical.reports.document import render
from gelectrical.reports.document.render import SectionView, render_css, sheet_frames
from gelectrical.reports.document.sheetsize import box_holds, box_place, frame_of, paper_scale
from gelectrical.reports.document.sections.drawings import sheet_block
from gelectrical.reports.document.sections.earthing import networks_table
from gelectrical.reports.document.sections.graphs import GRAPHS, _highest
from gelectrical.reports.document.sections.schedules import ROWS, TABLES
from gelectrical.reports.document.specification import ReportSpec, default_section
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


@pytest.fixture(scope='module')
def earth_faults():
    return _project('tests/projects/cov_earth_faults.gepro')[1]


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
    # Numbered by the place of the sheet, as in its title block
    assert [block.text for block in blocks][:3] == ['Supply (1/3)', 'Board (2/3)', 'Annex (3/3)']
    assert [block.text for block in blocks][3:] == ['Earthing - Supply (1/3)', 'Earthing - Board (2/3)', 'Earthing - Annex (3/3)']
    plain = kind.build(multisheet, dataclasses.replace(section, options=(('nodes', False), ('earthing', False), ('paper', 'sheet'))))
    assert len(plain) == 3
    assert all(len(a.figure.source) > len(b.figure.source) for a, b in zip(blocks, plain))


def test_frame_of_a_sheet(sample):
    a3, a4 = (frame_of(model) for model in sample.sheets)
    assert (a3.width, a3.height, a3.top, a3.right, a3.bottom, a3.left) == pytest.approx((420, 297, 10, 10, 10, 20))
    assert (a4.width, a4.height) == pytest.approx((210, 297))
    assert a3.area == pytest.approx((390, 277)) and a4.area == pytest.approx((180, 277))
    # The title block in the bottom right corner of the drawing area
    assert a3.box == pytest.approx((210, 241, 180, 36)) and a4.box == pytest.approx((0, 241, 180, 36))
    assert a3.page != a4.page


def test_drawings_are_at_full_size_on_the_paper_of_their_sheet(sample):
    for number, model in enumerate(sample.sheets):
        block = sheet_block(sample, number, 'Title', 'anchor')
        frame = frame_of(model)
        assert block.scale == 1 and not block.notice
        assert (block.width, block.height) == pytest.approx(frame.area, abs=0.01)
        assert block.box == pytest.approx(frame.box)            # where the title block was
        assert block.ident == 'Drawing %s, Rev. %s' % (model.fields['drawing_no']['value'], model.fields['rev']['value'])
    # One page style for each size of sheet, with the frame as margins
    views = [SectionView(default_section('drawings'), REGISTRY['drawings'].build(sample, default_section('drawings')))]
    frames = sheet_frames(views)
    css = render_css(sample.info, ReportSpec(), frames=frames, preview=True)
    assert len(frames) == 2
    for frame in frames:
        assert '@page %s {' % frame.page in css and 'size: %.2fmm %.2fmm;' % (frame.width, frame.height) in css


def _on_report_paper(section):
    return dataclasses.replace(section, options=tuple((key, 'report' if key == 'paper' else value)
                                                      for key, value in section.options))


def test_on_the_report_paper_only_drawings_too_large_for_it_are_reduced(sample):
    a3, a4 = (frame_of(model) for model in sample.sheets)
    # The A3 sheet on A4 landscape is reduced; the A4 sheet stays at full size
    assert paper_scale(a3, 'A4') == pytest.approx(min((297 - 30)/390, (210 - 20)/277))
    assert paper_scale(a4, 'A4') == 1 and paper_scale(a3, 'A3') == 1
    for kind in ('drawings', 'overlays'):
        blocks = REGISTRY[kind].build(sample, _on_report_paper(default_section(kind)))
        for block in blocks:
            frame = frame_of(sample.sheets[int(block.anchor.rsplit('-', 1)[1]) - 1])
            scale = paper_scale(frame, 'A4')
            assert block.scale == pytest.approx(scale) and not block.notice
            assert block.area == pytest.approx((frame.area[0]*scale, frame.area[1]*scale), abs=0.01)
            # The page is the report paper in the orientation of the sheet, with the margins of its frame
            landscape = frame.width > frame.height
            assert (block.frame.width, block.frame.height) == ((297, 210) if landscape else (210, 297))
            assert (block.frame.top, block.frame.left) == (frame.top, frame.left)
            # The box keeps its size and stays within the drawing area
            assert block.box[2:] == frame.box[2:]
            assert block.box[0] + block.box[2] <= block.area[0] + 0.01
            assert block.box[1] + block.box[3] <= block.area[1] + 0.01
    # The default is full size on the paper of each sheet
    assert default_section('drawings').option('paper') == default_section('overlays').option('paper') == 'sheet'


def test_a_drawing_outside_its_frame_is_reduced_and_the_legend_never_hides_it(earth_faults):
    frame = frame_of(earth_faults.sheets[0])
    kind = REGISTRY['drawings']
    blocks = kind.build(earth_faults, default_section('drawings'))
    for block in blocks:
        # Parts of the sheet are outside its drawing area: reduced until all fits
        assert block.scale < 1 and block.notice.startswith('Reduced to %d %%' % int(block.scale*100))
        assert block.width <= frame.area[0] + 0.01 and block.height <= frame.area[1] + 0.01
    # A load sits in the title block area, so the box goes elsewhere or, with
    # no free place, the legend goes to the next page
    plain, earthing = blocks
    assert plain.box is None or plain.box[:2] != pytest.approx(frame.box[:2])
    assert earthing.box is None and earthing.legend
    html = render.report_environment().get_template('report/block_sheet.html').render(block=earthing, preview=False)
    assert 'Legend on the next page' in html and 'sheet-legend-page' in html


def test_place_of_the_legend_box():
    size, drawn = (180, 36), (390, 277)
    assert box_place(size, (210, 241), drawn, []) == (210, 241)
    # Something in the title block area: the free place nearest to it
    x, y = box_place(size, (210, 241), drawn, [(250, 250, 20, 20)])
    assert (x, y) != (210, 241) and not (x < 271 and 249 < x + 180 and y < 271 and 249 < y + 36)
    # No free place, or a box larger than the drawing area
    assert box_place(size, (210, 241), drawn, [(0, 0, 390, 277)]) is None
    assert box_place(size, (0, 0), (150, 277), []) is None


def test_text_that_would_not_fit_goes_to_its_own_page():
    size = (180, 36)
    assert box_holds(size, ['TN-S', 'TN-C', 'TT'], 'A short note.', 'Drawing E/1, Rev. A')
    assert not box_holds(size, ['TN-S'], 'A long note. '*60, 'Drawing E/1, Rev. A')
    assert not box_holds(size, ['A band of values %d' % i for i in range(60)], '', '')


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
    assert all(ruleinfo.shown_caption(rule, settings) == rule.caption for rule in rules.values() if not rule.limits)


def test_prospective_peak_uses_the_peak_factor_of_the_fault(sample):
    from gelectrical.model.shortcircuitdata import n_factor
    rows = ROWS['schedule_selectivity'](sample)
    found = [sample.analysis.selectivity.result(key) for key, element in sample.elements.items()
             if element.code in constants.PROTECTION_ELEMENT_CODES]
    found = [result for result in found if result]
    assert len(rows) == len(found) > 0
    assert sorted(row['peak'] for row in rows) == pytest.approx(
        sorted(result.ik_max_a/1000*(result.kappa*math.sqrt(2) if result.kappa else n_factor(result.ik_max_a/1000))
               for result in found))
    assert all(result.kappa for result in found)
