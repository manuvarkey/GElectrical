"""Report content model, sections and rule results (ADR 0070): the text of
values, the sections in their states, a read-only project, and rule results
against the messages."""

import copy
import os
import re
from types import MappingProxyType, SimpleNamespace

import pytest

import gelectrical
from gelectrical import persistence, undo
from gelectrical.analysis import AnalysisSettings, run_analysis, run_rules_check
from gelectrical.model import ruleinfo, rulescheck
from gelectrical.model.project import ProjectModel
from gelectrical.reports.document import REGISTRY, ReportSpec, new_report, read_stored, render_report, stored_value
from gelectrical.reports.document.content import Cell
from gelectrical.reports.document.formatting import format_cell, has_no_result, natural_key
from gelectrical.reports.document.render import cell_markup
from gelectrical.reports.document.sections.rulescheck import RulesCheckSection
from gelectrical.reports.document.specification import MAX_ADDED, default_section

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, 'sample_files', 'sample.gepro')
ALL = {'powerflow': True, 'sc_sym': True, 'sc_gf': True, 'pf_method': 'Power flow'}
NAN = float('nan')


def _load():
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, SAMPLE)
    return project


@pytest.fixture(scope='module')
def analysed():
    project = _load()
    settings = AnalysisSettings.from_project(project, run_all=False)
    settings.powerflow = settings.sc_sym = settings.sc_gf = True
    run_analysis(project, settings)
    messages = run_rules_check(project)
    return project, messages


# -- text of values ---------------------------------------------------------------

@pytest.mark.parametrize('cell, text, unit', [
    (Cell(None, 'kA'), '\u2013', ''),
    (Cell(NAN, '%', decimals=2), '\u2013', ''),
    (Cell(True), 'Yes', ''),
    (Cell(False), 'No', ''),
    (Cell('None'), 'None', ''),                       # a choice of that name
    (Cell('', 'kA'), '', 'kA'),
    (Cell(0, 'kA', decimals=2), '0', 'kA'),
    (Cell(11.0, 'kV', decimals=3), '11.0', 'kV'),
    (Cell(6e-05, 'MW', decimals=5), '0.00006', 'MW'),
    (Cell(-1.5e-07), '-0.00000015', ''),
    (Cell(1e22), '10000000000000000000000', ''),
    (Cell(2.5, 'kA', decimals=3, fixed=True), '2.500', 'kA'),
    (Cell(-0.0001, decimals=2, fixed=True), '0.00', ''),
    (Cell(1234567, decimals=0, fixed=True, thousands=True), '1,234,567', ''),
    (Cell('1.0409 < -29.96', 'pu < deg'), '1.0409 pu \u2220 -29.96\u00b0', ''),
    (Cell('nan < nan', 'pu < deg'), '\u2013', ''),
    (Cell('[1e-05 | \u03bc: 0.2 | nan]', '%'), '[0.00001 | \u03bc: 0.2 | \u2013]', '%'),
    (Cell('Pa: [1e-05 | \u03bc: 0.2 | 1.5]\nPb: [nan | \u03bc: 0.1 | 1.5]', 'MW'),
     'Pa: [0.00001 | \u03bc: 0.2 | 1.5]\nPb: [\u2013 | \u03bc: 0.1 | 1.5]', 'MW'),
    (Cell('a < b'), 'a < b', ''),
])
def test_text_of_values(cell, text, unit):
    assert format_cell(cell) == (text, unit)


def test_only_a_missing_calculation_result_gets_the_note():
    assert has_no_result(Cell(NAN)) and has_no_result(Cell('nan < nan', 'pu < deg'))
    assert not any(map(has_no_result, (Cell(None), Cell('nan'), Cell(1.0), Cell('None'))))


def test_references_sort_by_number():
    assert sorted(['B10', 'B2', 'B1', 'A1-Q10', 'A1-Q9', '3', 'B'], key=natural_key) == [
        '3', 'A1-Q9', 'A1-Q10', 'B', 'B1', 'B2', 'B10']


def test_cells_are_escaped():
    assert cell_markup(Cell('<b>x</b>\ny', '<i>', status='failed')) == (
        '<span class="status-failed">&lt;b&gt;x&lt;/b&gt;<br>y&nbsp;<span class="unit">&lt;i&gt;</span></span>')
    assert '<script>' not in cell_markup(Cell(details=(('<script>', True), ('<script>', False))))


# -- definition -------------------------------------------------------------------

def test_new_report_has_every_section_and_old_files_do_not_change():
    assert all(section.enabled for section in new_report().sections)
    assert ReportSpec.parse(None).stored() is None
    # Another change does not store the sections that older versions cannot read
    kinds = [s['kind'] for s in ReportSpec.parse({'title': 'T'}).stored()['sections']]
    assert kinds == ['elements', 'boq', 'loadprofiles', 'analysis']


def test_options_are_checked_and_stored_only_when_changed():
    section = {'id': 'rulescheck', 'kind': 'rulescheck', 'enabled': True}
    spec = ReportSpec.parse({'sections': [dict(section, options={'passed': False})]})
    stored = next(s for s in spec.stored()['sections'] if s['kind'] == 'rulescheck')
    assert stored['options'] == {'passed': False}
    spec = ReportSpec.parse({'sections': [section]})
    assert 'options' not in next(s for s in spec.stored()['sections'] if s['kind'] == 'rulescheck')
    for options in ({'passed': 'yes'}, {'other': True}, []):
        with pytest.raises(ValueError):
            ReportSpec.parse({'sections': [dict(section, options=options)]})


def test_registry():
    for kind, info in REGISTRY.items():
        assert info.kind == kind and info.label and info.default_title
        assert len({option.key for option in info.options}) == len(info.options)
        assert all(option.accepts(option.default) for option in info.options)


FUTURE = {
    'schema_version': 1, 'title': 'T', 'paper': 'A0', 'watermark': 'Draft',
    'sections': [
        {'id': 'n1', 'kind': 'notes', 'body': 'a', 'colour': 'red'},
        {'id': 'cables', 'kind': 'cableschedule', 'title': 'Cables', 'sort': 'ref'},
        {'id': 'boq', 'kind': 'boq', 'tables': {'boq_lines': {'columns': ['ref', 'new'], 'sort': 'x'},
                                                'new_table': {'enabled': True}}},
        {'id': 'rulescheck', 'kind': 'rulescheck', 'enabled': True, 'options': {'passed': False, 'margin': True}},
        {'id': 's', 'kind': 'signoff', 'signatures': [{'caption': 'c', 'name': 'd', 'date': '1'}]}]}


def test_a_definition_of_a_newer_version_is_used_and_kept():
    spec, warning = read_stored(FUTURE)
    assert spec.title == 'T' and spec.paper == 'A4'
    assert [s.kind for s in spec.sections if s.enabled and REGISTRY[s.kind].repeatable] == ['notes', 'signoff']
    for name in ('watermark', 'Cables', 'new_table', 'margin', 'paper size'):
        assert name in warning
    out = stored_value(ReportSpec.parse(dict(spec.to_dict(), title='U')), FUTURE)
    by_id = {section['id']: section for section in out['sections']}
    assert out['title'] == 'U' and out['watermark'] == 'Draft'
    assert by_id['cables'] == FUTURE['sections'][1] and by_id['n1']['colour'] == 'red'
    ids = [section['id'] for section in out['sections']]
    assert ids.index('cables') == ids.index('n1') + 1
    assert by_id['boq']['tables']['new_table'] == {'enabled': True}
    assert by_id['boq']['tables']['boq_lines'] == {'enabled': True, 'columns': ['ref', 'new'], 'sort': 'x'}
    assert by_id['rulescheck']['options'] == {'passed': False, 'margin': True}
    assert by_id['s']['signatures'] == FUTURE['sections'][4]['signatures']
    # Read again it is the same, and a reset to the defaults keeps the unknown parts too
    assert stored_value(read_stored(out)[0], out) == out
    assert 'cables' in [section['id'] for section in stored_value(ReportSpec(), FUTURE)['sections']]


def test_columns_the_user_changed_replace_the_stored_ones():
    spec, _warning = read_stored(FUTURE)
    value = spec.to_dict()
    next(s for s in value['sections'] if s['kind'] == 'boq')['tables']['boq_lines']['columns'] = ['name']
    out = stored_value(ReportSpec.parse(value), FUTURE)
    assert next(s for s in out['sections'] if s['id'] == 'boq')['tables']['boq_lines']['columns'] == ['name']


@pytest.mark.parametrize('value', [
    [], 'x', {'sections': 'x'}, {'sections': [None, 1, {}, {'kind': 3}, {'kind': []}]},
    {'sections': [{'kind': 'notes', 'id': []}, {'kind': 'notes', 'id': 'boq'}, {'kind': 'boq'}, {'kind': 'boq'}]},
    {'sections': [{'kind': 'boq', 'tables': {'boq_lines': [], 'element_loads': {'columns': [[]]}}}]},
    {'title': 3, 'font': [], 'sections': [{'kind': 'notes', 'body': 4, 'orientation': 'x', 'options': 2}]},
    {'sections': [{'kind': 'notes', 'id': 'n%d' % n} for n in range(MAX_ADDED + 3)]},
])
def test_damaged_definitions_give_a_valid_one(value):
    spec, warning = read_stored(value)
    assert warning
    assert ReportSpec.parse(spec.to_dict()) == spec


# -- rule results and sections ----------------------------------------------------

def test_messages_are_made_from_the_rule_results(analysed):
    project, messages = analysed
    results = project.analysis.rule_results
    assert results and all(isinstance(result, ruleinfo.RuleResult) for result in results)
    for status, group in ((ruleinfo.FAILED, 'Failed'), (ruleinfo.WARNED, 'Warnings'), (ruleinfo.PASSED, 'Passed')):
        shown = set()
        for head, element_list in messages['Electrical Rules Check - ' + group]:
            text = head['message'] if isinstance(head, dict) else head
            shown |= {(text.split(' ')[0], tuple(ekey)) for ekey in element_list[0][1]}
        assert shown == {(r.rule.id, r.ekey) for r in results if r.status == status}, group


def test_rendering_changes_nothing_in_the_project(analysed):
    project, _messages = analysed
    network = project.networkmodel
    elements, before = network.base_elements, dict(network.base_elements)
    results = copy.deepcopy([element.res_fields for element in before.values()])
    render_report(project, ALL, new_report())
    assert network.base_elements is elements and dict(elements) == before
    assert str([element.res_fields for element in before.values()]) == str(results)


def test_node_results_are_in_the_report(analysed):
    """The nodes are drawn after the network model is made, so a list of
    elements from before the results would miss them"""
    html, _css = render_report(analysed[0], ALL)
    assert re.search(r'<h4 id="[^"]+_res">1 - Network Node</h4>', html)


def test_summary_and_rules_check_sections(analysed):
    project, _messages = analysed
    html, _css = render_report(project, ALL, new_report())
    summary = html[html.index('<article id="summary"'):html.index('<article id="elements"')]
    assert 'v' + gelectrical.__version__ in summary
    # Lines and transformers have a row each, with the element
    for row, first in (('transformer', 'T'), ('line', 'W')):
        cells = re.search(r'Highest loading of a %s</td>(.*?)</tr>' % row, summary, re.S).group(1)
        assert re.search(r'<td>%s\d+</td>' % first, cells)
    assert 'pandapower' in summary and 'Highest voltage drop' in summary
    # The load total is the one of the bill of quantities
    total = re.search(r'Total rated power of the loads</td>\s*<td class="num">([\d.]+)', summary).group(1)
    loads = html[html.index('<table class="boq element_loads">'):]
    assert '<td class="num">%s</td>' % total in loads[loads.index('<tr class="total">'):loads.index('</table>')]
    assert 'id="rules-failed"' in html and 'id="rules-passed"' in html
    spec = ReportSpec.parse({'sections': [{'id': 'rulescheck', 'kind': 'rulescheck', 'enabled': True,
                                           'options': {'passed': False}}]})
    html, _css = render_report(project, ALL, spec)
    assert 'id="rules-failed"' in html and 'id="rules-passed"' not in html


def test_graphs_are_printed_for_time_series_results():
    project = _load()
    settings = AnalysisSettings.from_project(project, run_all=False)
    settings.powerflow, settings.pf_method = True, 'Time series'
    run_analysis(project, settings)
    fields = copy.deepcopy(project.get_project_fields(page='Reports'))
    counts = {}
    for graphs in (False, True):
        fields['export_graphs']['value'] = graphs
        html, _css = render_report(project, ALL, report_fields=fields)
        results = html[html.index('id="analysis-results"'):]
        counts[graphs] = results.count('<img src="data:image/svg+xml')
    expected = sum(field['type'] == 'graph' and field['status_enable'] is True for drawing in project.drawing_models
                   for element in drawing.elements for field in element.res_fields.values())
    assert counts == {False: 0, True: expected} and expected > 50


def test_sections_say_what_is_missing():
    project = _load()
    html, _css = render_report(project, {}, new_report(), preview=True)
    assert 'The main results appear here after the analysis is run.' in html
    assert 'Results of the rules check appear here' in html


def _context(results, off=()):
    settings = {code: {'value': letter not in off} for letter, code, _title in ruleinfo.GROUPS}
    element = SimpleNamespace(fields={'ref': {'value': 'W1'}}, name='Line', code='element_line')
    return SimpleNamespace(rule_results=results, rules_settings=settings, analysed=True, preview=False,
                           elements=MappingProxyType({(0, 1): element}))


def _texts(blocks):
    return '\n'.join(text for block in blocks for text in getattr(block, 'paragraphs', ()))


def test_rules_check_section_keeps_errors_and_missing_data_apart():
    rule = next(iter(rulescheck.electrical_rules.values()))
    section = default_section('rulescheck')
    build = RulesCheckSection().build
    blocks = build(_context((ruleinfo.RuleResult(rule, (0, 1), ruleinfo.NOT_CHECKED, 'Un of Q1'),
                             ruleinfo.RuleResult(rule, (0, 1), ruleinfo.PROGRAM_ERROR)), off=('T', 'E')), section)
    assert [block.key for block in blocks if block.block == 'table'] == [
        'rules-counts', 'rules-not-checked', 'rules-program-error']
    missing = next(block for block in blocks if getattr(block, 'key', '') == 'rules-not-checked')
    assert 'Un of Q1' in [cell.value for cell in missing.rows[0]]
    assert 'switched off in the project settings: Transformers, Earthing.' in _texts(blocks)
    # Not run is not the same as nothing found
    assert 'was not run' in _texts(build(_context(None), section))
    assert 'was not run' not in _texts(build(_context(()), section))
