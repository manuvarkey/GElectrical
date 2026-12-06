"""Report settings services (ADR 0031): ``report.definition``,
``report.set_definition`` (one undo entry, ``Reports`` fields kept in step,
results stay current) and ``report.preview``."""

import base64

import pytest

from modern.backend.protocol import ServiceError

from conftest import SAMPLE, wait_job


def test_definition_and_set_definition(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('report.definition')
    assert [s['kind'] for s in data['definition']['sections']] == ['elements', 'boq', 'loadprofiles', 'analysis']
    assert data['warning'] == '' and data['papers'] == ['A4', 'A3', 'Letter']
    assert {k['kind'] for k in data['kinds'] if k['repeatable']} == {'notes', 'signoff'}
    definition = dict(data['definition'], title='Design report', paper='A3')
    definition['sections'] = [dict(s, enabled=s['kind'] != 'boq') for s in definition['sections']]
    definition['sections'].insert(0, dict(data['templates']['signoff'], id='signoff-1'))
    result = runtime.call('report.set_definition', {'definition': definition, 'include_graphs': True})
    assert result['label'] == 'Update report settings'
    result = result['value']
    assert result['definition']['title'] == 'Design report'
    assert result['definition']['sections'][0]['id'] == 'signoff-1'
    assert result['include_graphs'] is True
    reports = runtime.call('project.settings')['pages']['Reports']['values']
    assert reports['export_boq'] is False and reports['export_graphs'] is True
    history = runtime.call('history.state')
    assert history['undo_text'] == 'Undo Update report settings'
    runtime.call('history.undo')
    assert runtime.call('report.definition')['definition'] == data['definition']
    assert runtime.call('project.settings')['pages']['Reports']['values']['export_boq'] is True


def test_invalid_definition_changes_nothing(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    revision = runtime.call('project.state')['revision']
    with pytest.raises(ServiceError):
        runtime.call('report.set_definition', {'definition': {'paper': 'A0'}})
    assert runtime.call('project.state')['revision'] == revision


def test_results_stay_current_and_preview(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    job = runtime.call('analysis.start', {})['job']
    assert wait_job(runtime, job)['status'] == 'finished'
    definition = runtime.call('report.definition')['definition']
    runtime.call('report.set_definition', {'definition': dict(definition, title='After analysis')})
    assert runtime.call('analysis.status')['results']['stale'] is False
    preview = runtime.call('report.preview')
    assert preview['results'] is True
    assert 'After analysis' in preview['html'] and 'id="analysis"' in preview['html']
    # An unapplied definition is previewed without changing the project
    draft = runtime.call('report.preview', {'definition': dict(definition, title='Draft title')})
    assert 'Draft title' in draft['html']
    assert runtime.call('report.definition')['definition']['title'] == 'After analysis'
    # Undo of a report-only change keeps the results current; an engineering change does not
    runtime.call('history.undo')
    assert runtime.call('analysis.status')['results']['stale'] is False
    runtime.call('project.set_settings', {'values': {'Simulation': {'r_fault_ohm': 1}}})
    assert runtime.call('analysis.status')['results']['stale'] is True
    assert runtime.call('report.preview')['results'] is False


def test_preview_uses_the_draft_toggles_and_graphs(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    definition = runtime.call('report.definition')['definition']
    # Without results the analysis section is a placeholder in the preview
    html = runtime.call('report.preview', {'definition': definition})['html']
    assert 'id="analysis"' in html and 'class="report-placeholder"' in html
    assert '<base href="about:srcdoc">' in html
    # A section switched off in the draft is left out of the preview
    off = dict(definition, sections=[dict(s, enabled=s['kind'] != 'elements') for s in definition['sections']])
    html = runtime.call('report.preview', {'definition': off})['html']
    assert 'id="elements"' not in html
    # The draft graphs option is previewed before the analysis
    without = runtime.call('report.preview', {'definition': definition, 'include_graphs': False})['html']
    with_graphs = runtime.call('report.preview', {'definition': definition, 'include_graphs': True})['html']
    assert with_graphs.count('data:image/svg+xml') > without.count('data:image/svg+xml')
    # Nothing was applied
    assert runtime.call('project.settings')['pages']['Reports']['values']['export_elements'] is True


def test_defaults_are_a_new_projects_report(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('report.definition')
    definition = dict(data['definition'], title='Changed', paper='A3')
    definition['sections'] = [dict(s, enabled=False) for s in definition['sections']]
    data = runtime.call('report.set_definition', {'definition': definition, 'include_graphs': True})['value']
    assert all(s['enabled'] for s in data['defaults']['sections'])
    assert data['defaults']['title'] == '' and data['defaults']['paper'] == 'A4'
    assert data['default_include_graphs'] is False


PNG = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\x00' * 16).decode()


def test_project_settings_apply_the_report_in_one_entry(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('report.definition')
    definition = dict(data['definition'], title='From settings')
    definition['sections'] = [dict(s, enabled=s['kind'] != 'boq') for s in definition['sections']]
    count = runtime.call('history.state')['undo_count']
    runtime.call('project.set_settings', {'values': {'Information': {'drawing_field_logo': PNG}},
                                          'report': {'definition': definition, 'include_graphs': True}})
    history = runtime.call('history.state')
    assert history['undo_count'] == count + 1 and history['undo_text'] == 'Undo Update project settings'
    data = runtime.call('report.definition')
    assert data['definition']['title'] == 'From settings' and data['include_graphs']
    assert runtime.call('project.settings')['pages']['Information']['values']['drawing_field_logo'] == PNG
    assert runtime.call('project.settings')['pages']['Reports']['values']['export_boq'] is False
    runtime.call('history.undo')
    assert runtime.call('report.definition')['definition']['title'] == ''
    assert runtime.call('project.settings')['pages']['Information']['values']['drawing_field_logo'] == ''
    # The report alone is accepted too
    runtime.call('project.set_settings', {'report': {'definition': definition}})
    assert runtime.call('report.definition')['definition']['title'] == 'From settings'


def test_logo_field_is_checked(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    for value in ('file:///etc/passwd', 'data:image/png;base64,AAAA', 3):
        with pytest.raises(ServiceError):
            runtime.call('project.set_settings', {'values': {'Information': {'drawing_field_logo': value}}})
    with pytest.raises(ServiceError):
        runtime.call('project.set_settings', {'report': {'definition': {'paper': 'A0'}}})
