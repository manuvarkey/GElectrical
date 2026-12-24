"""Report definition (ADR 0031): validation, storage in ``.gepro`` files,
escaping of user text, the logo check and the project logo on the cover. The text of the default report is
covered by the regression baseline (``report.txt``)."""

import base64
import os

import pytest

from gelectrical import persistence, undo
from gelectrical.model.project import ProjectModel
from gelectrical.core.logo import logo_data
from gelectrical.reports.document import ReportSpec, ReportSpecError, read_stored, render_report

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, 'sample_files', 'sample.gepro')
PNG = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\x00' * 16).decode()


def _load(filename=SAMPLE):
    project = ProjectModel(stack=undo.Stack())
    persistence.load_project(project, filename)
    return project


def test_defaults():
    spec = ReportSpec.parse(None)
    assert [s.kind for s in spec.sections] == [
        'summary', 'rulescheck', 'basis', 'drawings', 'overlays', 'elements', 'boq', 'loadprofiles', 'earthing',
        'earthing_design', 'schedules', 'coordination', 'graphs', 'analysis']
    assert all(s.enabled for s in spec.sections)
    assert spec.stored() is None
    assert ReportSpec.parse(spec.to_dict()) == spec
    boq = next(s for s in spec.sections if s.kind == 'boq')
    assert boq.contents_label == 'Bill of quantities' and boq.heading == 'Bill of Quantities'
    assert boq.page_orientation == 'landscape'


def test_missing_sections_are_added_after_their_predecessor():
    spec = ReportSpec.parse({'sections': [{'id': 'analysis', 'kind': 'analysis'},
                                          {'id': 'n1', 'kind': 'notes', 'body': 'Text'},
                                          {'id': 'boq', 'kind': 'boq'}]})
    assert [s.id for s in spec.sections] == [
        'summary', 'rulescheck', 'basis', 'drawings', 'overlays', 'elements', 'analysis', 'n1', 'boq', 'loadprofiles',
        'earthing', 'earthing_design', 'schedules', 'coordination', 'graphs']


@pytest.mark.parametrize('value', [
    {'unknown': 1},
    {'schema_version': 2},
    {'paper': 'A0'},
    {'title': 'two\nlines'},
    {'title': 'x' * 201},
    {'logo': PNG},
    {'sections': [{'id': 'x', 'kind': 'script'}]},
    {'sections': [{'id': '1bad', 'kind': 'notes'}]},
    {'sections': [{'id': 'other', 'kind': 'boq'}]},
    {'sections': [{'id': 'n', 'kind': 'notes'}, {'id': 'n', 'kind': 'signoff'}]},
    {'sections': [{'id': 'boq', 'kind': 'boq', 'body': 'text'}]},
    {'sections': [{'id': 'n', 'kind': 'notes', 'signatures': [{'caption': 'a'}]}]},
    {'sections': [{'id': 's', 'kind': 'signoff', 'signatures': [{'caption': 'a'}] * 5}]},
    {'sections': [{'id': 'n', 'kind': 'notes', 'orientation': 'sideways'}]},
    {'sections': [{'id': 'n', 'kind': 'notes', 'enabled': 'yes'}]},
    {'sections': [{'id': 'boq', 'kind': 'notes'}]},
    {'sections': 'x'},
    {'sections': [None]},
])
def test_invalid_definitions_are_rejected(value):
    with pytest.raises(ReportSpecError):
        ReportSpec.parse(value)


@pytest.mark.parametrize('value', [
    'data:image/png;base64,AAAA',
    'file:///etc/passwd',
    'data:image/svg+xml;base64,' + base64.b64encode(
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>').decode(),
])
def test_logo_check_rejects(value):
    with pytest.raises(ValueError):
        logo_data(value)


def test_project_logo_on_the_cover():
    assert logo_data(PNG) == PNG
    project = _load()
    fields = project.get_project_fields(full=True)
    fields['Information']['drawing_field_logo']['value'] = PNG
    project.update_project_fields(fields)
    html, _css = render_report(project, {}, preview=True)
    assert 'class="cover-logo" src="%s"' % PNG in html
    # A logo edited by hand into an unsafe value is left out
    fields = project.get_project_fields(full=True)
    fields['Information']['drawing_field_logo']['value'] = 'file:///etc/passwd'
    project.update_project_fields(fields)
    html, _css = render_report(project, {}, preview=True)
    assert '<img class="cover-logo"' not in html


def test_unreadable_stored_definition_gives_defaults_and_a_warning():
    spec, warning = read_stored({'schema_version': 99})
    assert spec == ReportSpec() and 'cannot be read' in warning


def test_definition_round_trips_through_gepro(tmp_path):
    project = _load()
    spec = ReportSpec.parse({'title': 'Design report', 'reference': 'R-1',
                             'sections': [{'id': 'notes-1', 'kind': 'notes', 'title': 'Basis', 'body': 'A\n\nB'}]})
    project.update_report_definition(spec.stored())
    path = str(tmp_path / 'report.gepro')
    persistence.save_project(project, path)
    loaded = _load(path)
    assert loaded.report == spec.stored()
    assert ReportSpec.parse(loaded.report) == spec
    # Undo restores the previous definition
    project.stack.undo()
    assert project.report is None


def test_files_without_a_definition_do_not_get_one(tmp_path):
    project = _load()
    proj_settings, _pages = project.get_model()
    assert 'proj_report' not in proj_settings


def test_user_text_is_escaped_in_new_sections():
    project = _load()
    spec = ReportSpec.parse({'title': '<b>T</b>', 'reference': 'R"</style>',
                             'sections': [{'id': 'n', 'kind': 'notes', 'title': '<i>N</i>', 'body': '<script>x</script>'},
                                          {'id': 's', 'kind': 'signoff', 'signatures': [{'caption': '<u>C</u>', 'name': 'a&b'}]}]})
    html, css = render_report(project, {}, spec, preview=True)
    for raw in ('<b>T</b>', '<script>x', '<i>N</i>', '<u>C</u>', 'R"</style>'):
        assert raw not in html
    assert '&lt;script&gt;x&lt;/script&gt;' in html and 'a&amp;b' in html
    assert 'Content-Security-Policy' in html
    # The reference reaches the stylesheet only as an escaped CSS string
    assert '</style>' not in css and 'R\\22 \\3c /style\\3e ' in css


def test_disabled_and_reordered_sections():
    project = _load()
    spec = ReportSpec.parse({'sections': [{'id': 'elements', 'kind': 'elements', 'enabled': False},
                                          {'id': 'loadprofiles', 'kind': 'loadprofiles', 'title': 'Profiles'},
                                          {'id': 'n', 'kind': 'notes', 'enabled': False, 'body': 'Hidden'},
                                          {'id': 'boq', 'kind': 'boq'}]})
    html, _css = render_report(project, {}, spec)
    assert '<article id="elements"' not in html and 'Hidden' not in html
    assert html.index('<article id="loadprofiles"') < html.index('<article id="boq"')
    assert '>Profiles<' in html


# ADR 0032: report fonts, bill of quantities tables and columns, numbers,
# units with the values

def _boq(tables):
    return {'sections': [{'id': 'boq', 'kind': 'boq', 'tables': tables}]}


@pytest.mark.parametrize('value', [
    {'font': 'Iosevka 200'},
    {'font': 'Iosevka 2'},
    {'font': 'Bad"Font 10'},
    {'graph_font': 'x;}body{color:red 10'},
    {'font': 'two\nlines'},
    _boq({'unknown': {}}),
    _boq([]),
    _boq({'boq_lines': {'columns': ['nope']}}),
    _boq({'boq_lines': {'columns': []}}),
    _boq({'boq_lines': {'columns': ['item', 'item']}}),
    _boq({'boq_lines': {'enabled': 'no'}}),
    _boq({'boq_lines': {'width': 3}}),
    {'sections': [{'id': 'n', 'kind': 'notes', 'tables': {'boq_lines': {}}}]},
])
def test_invalid_fonts_and_tables_are_rejected(value):
    with pytest.raises(ReportSpecError):
        ReportSpec.parse(value)


def test_default_tables_are_not_stored():
    spec = ReportSpec.parse(dict(_boq({'boq_lines': {'enabled': True, 'columns': None}}), font='', graph_font=''))
    assert spec.stored() is None
    boq = next(s for s in spec.sections if s.kind == 'boq')
    assert [t.key for t in boq.tables] == ['boq_lines', 'boq_equipment', 'boq_switchgear', 'boq_busbars', 'boq_assemblies']
    assert all(t.enabled and t.columns is None for t in boq.tables)


def test_fonts_of_the_report():
    from gelectrical.core import style
    from gelectrical.reports.document.render import report_graph_font
    project = _load()
    spec = ReportSpec.parse({'font': 'DejaVu Sans 12.5', 'graph_font': 'osifont 9'})
    assert spec.font_parts() == ('DejaVu Sans', 12.5)
    assert ReportSpec.parse(spec.stored()) == spec
    _html, css = render_report(project, {}, spec)
    assert 'font-size: 12.5pt;' in css and 'font-family: "DejaVu Sans", monospace;' in css
    assert report_graph_font(spec) == ('osifont', 9.0)
    # Graph text stays at least one point below the report text
    assert report_graph_font(ReportSpec.parse({'font': '8', 'graph_font': '12'}))[1] == 7.0
    # Empty parts come from the program settings
    _html, css = render_report(project, {}, ReportSpec.parse({'font': '9'}))
    assert 'font-size: 9pt;' in css and 'font-family: "%s", monospace;' % style.REPORT_FONT_FACE in css
    assert report_graph_font(ReportSpec())[0] == style.REPORT_GRAPH_FONT_FACE
    # Graphs use the graph font
    from gelectrical.reports.graph import GraphImage
    svg = GraphImage((0, 1), (0, 1), font=('osifont', 6.0)).render_svg()
    assert 'font-family="&#x27;osifont&#x27;, sans-serif" font-size="6"' in svg


def test_tables_and_columns_are_selected_in_order():
    project = _load()
    spec = ReportSpec.parse(_boq({'boq_switchgear': {'enabled': False},
                                  'boq_lines': {'columns': ['length', 'designation']}}))
    boq = next(s for s in spec.sections if s.kind == 'boq')
    assert boq.table('boq_lines').columns == ('length', 'designation')
    assert ReportSpec.parse(spec.stored()) == spec
    html, _css = render_report(project, {}, spec)
    assert 'columns boq_switchgear' not in html and 'columns boq_busbars' in html
    start = html.index('<table class="columns boq_lines">')
    table = html[start:html.index('</table>', start)]
    assert table.count('</th>') == 4  # two columns, caption and unit rows
    assert table.index('>Length<') < table.index('>Designation<') and 'References' not in table


def test_units_follow_the_values():
    project = _load()
    html, _css = render_report(project, {})
    assert '<th>Unit</th>' not in html
    assert '&nbsp;<span class="unit">' in html


def test_graph_parameters_start_with_their_heading():
    """The first parameter heading of a data field keeps its markup (the
    former ``lstrip('</br>')`` removed its ``<b>``)"""
    from gelectrical.reports.document.fieldrows import field_table
    from gelectrical.reports.document.render import cell_markup
    field = {'type': 'data', 'status_enable': True, 'caption': 'Line Protection', 'unit': '',
             'value': {'graph_model': ['T', []], 'parameters': {
                 'head': ['Thermal protection', '', '', None, '', 'heading'],
                 'ir': ['Ir', 'xIn', 1]}}}
    table = cell_markup(field_table({'f': field}).rows[0].cell)
    assert '<div class="graph-params"><b>Thermal protection</b><br>Ir : 1 xIn</div>' in table
