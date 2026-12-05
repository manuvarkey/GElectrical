"""Report definition (ADR 0031): validation, storage in ``.gepro`` files,
the enabled state of the original sections owned by the ``Reports`` fields,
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


def test_defaults_are_the_original_report():
    spec = ReportSpec.parse(None)
    assert [s.kind for s in spec.sections] == ['elements', 'boq', 'loadprofiles', 'analysis']
    assert spec.stored() is None
    assert ReportSpec.parse(spec.to_dict()) == spec
    assert [s.contents_label for s in spec.sections][1] == 'Bill of quantities'
    assert spec.sections[1].heading == 'Bill of Quantities'
    assert spec.sections[1].page_orientation == 'landscape'


def test_missing_original_sections_are_appended():
    spec = ReportSpec.parse({'sections': [{'id': 'analysis', 'kind': 'analysis'},
                                          {'id': 'n1', 'kind': 'notes', 'body': 'Text'}]})
    assert [s.id for s in spec.sections] == ['analysis', 'n1', 'elements', 'boq', 'loadprofiles']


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


def test_enabled_state_belongs_to_the_reports_fields():
    project = _load()
    fields = project.get_project_fields(page='Reports')
    fields['export_boq']['value'] = False
    spec = ReportSpec.parse({'sections': [{'id': 'boq', 'kind': 'boq', 'enabled': True}]}).with_fields(fields)
    assert not next(s for s in spec.sections if s.kind == 'boq').enabled
    stored = ReportSpec.parse({'title': 'T', 'sections': [{'id': 'boq', 'kind': 'boq', 'enabled': False}]}).stored()
    assert 'enabled' not in stored['sections'][0]


def test_definition_round_trips_through_gepro(tmp_path):
    project = _load()
    spec = ReportSpec.parse({'title': 'Design report', 'reference': 'R-1',
                             'sections': [{'id': 'notes-1', 'kind': 'notes', 'title': 'Basis', 'body': 'A\n\nB'}]})
    project.update_report_definition(spec.stored(), project.get_project_fields(full=True))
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
    fields = project.get_project_fields(page='Reports')
    fields['export_elements']['value'] = False
    spec = ReportSpec.parse({'sections': [{'id': 'loadprofiles', 'kind': 'loadprofiles', 'title': 'Profiles'},
                                          {'id': 'n', 'kind': 'notes', 'enabled': False, 'body': 'Hidden'}]})
    html, _css = render_report(project, {}, spec)
    assert 'id="elements"' not in html and 'Hidden' not in html
    assert html.index('id="loadprofiles"') < html.index('id="boq"')
    assert '>Profiles<' in html
