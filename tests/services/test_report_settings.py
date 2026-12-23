"""Report settings services (ADR 0031): ``report.definition``,
``report.set_definition`` (one undo entry, results stay current) and ``report.preview``."""

import base64

import pytest

from modern.backend.protocol import ServiceError

from conftest import SAMPLE, wait_job


def _preview(runtime, **params):
    """Result of the preview job"""
    job = wait_job(runtime, runtime.call('report.preview', params)['job'])
    assert job['status'] == 'finished', job
    return job['result']


def test_definition_and_set_definition(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('report.definition')
    assert data['definition'] == data['defaults'] and all(s['enabled'] for s in data['definition']['sections'])
    assert [s['kind'] for s in data['definition']['sections']][:3] == ['summary', 'rulescheck', 'basis']
    assert data['warning'] == '' and data['papers'] == ['A4', 'A3', 'Letter']
    assert {k['kind'] for k in data['kinds'] if k['repeatable']} == {'notes', 'signoff'}
    assert {k['kind'] for k in data['kinds'] if k['tables']} == {'boq', 'schedules'}
    definition = dict(data['definition'], title='Design report', paper='A3')
    definition['sections'] = [dict(s, enabled=s['kind'] != 'boq') for s in definition['sections']]
    definition['sections'].insert(0, dict(data['templates']['signoff'], id='signoff-1'))
    result = runtime.call('report.set_definition', {'definition': definition})
    assert result['label'] == 'Update report settings'
    result = result['value']
    assert result['definition']['title'] == 'Design report'
    assert result['definition']['sections'][0]['id'] == 'signoff-1'
    assert not next(s for s in result['definition']['sections'] if s['kind'] == 'boq')['enabled']
    assert 'Reports' not in runtime.call('project.settings')['pages']
    history = runtime.call('history.state')
    assert history['undo_text'] == 'Undo Update report settings'
    runtime.call('history.undo')
    assert runtime.call('report.definition')['definition'] == data['definition']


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
    preview = _preview(runtime)
    assert preview['results'] is True
    assert 'After analysis' in preview['html'] and 'id="analysis"' in preview['html']
    # An unapplied definition is previewed without changing the project
    draft = _preview(runtime, definition=dict(definition, title='Draft title'))
    assert 'Draft title' in draft['html']
    assert runtime.call('report.definition')['definition']['title'] == 'After analysis'
    # Undo of a report-only change keeps the results current; an engineering change does not
    runtime.call('history.undo')
    assert runtime.call('analysis.status')['results']['stale'] is False
    runtime.call('project.set_settings', {'values': {'Simulation': {'r_fault_ohm': 1}}})
    assert runtime.call('analysis.status')['results']['stale'] is True
    assert _preview(runtime)['results'] is False


def test_preview_uses_the_draft_toggles_and_graphs(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    definition = runtime.call('report.definition')['definition']
    # Without results the analysis section is a placeholder in the preview
    html = _preview(runtime, definition=definition)['html']
    assert 'id="analysis"' in html and 'class="report-placeholder"' in html
    assert '<base href="about:srcdoc">' in html
    # A section switched off in the draft is left out of the preview
    off = dict(definition, sections=[dict(s, enabled=s['kind'] != 'elements') for s in definition['sections']])
    html = _preview(runtime, definition=off)['html']
    assert 'id="elements"' not in html
    # The draft graphs option is previewed before the analysis
    graphs = dict(definition, sections=[dict(s, options={'graphs': True}) if s['kind'] == 'elements' else s
                                        for s in definition['sections']])
    without = _preview(runtime, definition=definition)['html']
    with_graphs = _preview(runtime, definition=graphs)['html']
    assert with_graphs.count('data:image/svg+xml') > without.count('data:image/svg+xml')
    # Nothing was applied
    assert runtime.call('report.definition')['definition'] == definition


def test_defaults_are_a_new_projects_report(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('report.definition')
    definition = dict(data['definition'], title='Changed', paper='A3')
    definition['sections'] = [dict(s, enabled=False) for s in definition['sections']]
    data = runtime.call('report.set_definition', {'definition': definition})['value']
    assert all(s['enabled'] for s in data['defaults']['sections'])
    assert data['defaults']['title'] == '' and data['defaults']['paper'] == 'A4'


PNG = 'data:image/png;base64,' + base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\x00' * 16).decode()


def test_project_settings_apply_the_report_in_one_entry(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('report.definition')
    definition = dict(data['definition'], title='From settings')
    definition['sections'] = [dict(s, enabled=s['kind'] != 'boq') for s in definition['sections']]
    count = runtime.call('history.state')['undo_count']
    runtime.call('project.set_settings', {'values': {'Information': {'drawing_field_logo': PNG}},
                                          'report': definition})
    history = runtime.call('history.state')
    assert history['undo_count'] == count + 1 and history['undo_text'] == 'Undo Update project settings'
    data = runtime.call('report.definition')
    assert data['definition']['title'] == 'From settings'
    assert not next(s for s in data['definition']['sections'] if s['kind'] == 'boq')['enabled']
    assert runtime.call('project.settings')['pages']['Information']['values']['drawing_field_logo'] == PNG
    runtime.call('history.undo')
    assert runtime.call('report.definition')['definition']['title'] == ''
    assert runtime.call('project.settings')['pages']['Information']['values']['drawing_field_logo'] == ''
    # The report alone is accepted too
    runtime.call('project.set_settings', {'report': definition})
    assert runtime.call('report.definition')['definition']['title'] == 'From settings'


def test_logo_field_is_checked(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    for value in ('file:///etc/passwd', 'data:image/png;base64,AAAA', 3):
        with pytest.raises(ServiceError):
            runtime.call('project.set_settings', {'values': {'Information': {'drawing_field_logo': value}}})
    with pytest.raises(ServiceError):
        runtime.call('project.set_settings', {'report': {'paper': 'A0'}})


def test_every_section_is_on_in_every_project(runtime):
    """ADR 0071 D1: new projects and files of the GTK version alike"""
    default = runtime.call('report.definition')['definition']
    assert runtime.call('project.state')['dirty'] is False
    runtime.call('project.open', {'path': SAMPLE})
    assert runtime.call('report.definition')['definition'] == default


def test_an_unreadable_definition_stays_until_the_user_changes_it(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    project = runtime.sessions['main'].project
    stored = project.report = {'schema_version': 1, 'watermark': 'Draft'}
    data = runtime.call('report.definition')
    assert 'watermark' in data['warning'] and data['definition'] == data['defaults']
    runtime.call('project.set_settings', {'values': {'Simulation': {'r_fault_ohm': 1}}})
    assert project.report == stored
    runtime.call('report.set_definition', {'definition': dict(data['definition'], title='T')})
    assert project.report['title'] == 'T' and 'watermark' not in project.report


def test_a_new_preview_cancels_the_waiting_one(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    analysis = runtime.call('analysis.start', {})['job']
    first = runtime.call('report.preview')['job']
    second = runtime.call('report.preview')['job']
    # The document answers while the previews wait for the analysis
    assert runtime.call('project.state')['revision'] >= 0
    # A preview is not listed as a running calculation of the user
    assert [job['kind'] for job in runtime.call('analysis.status')['jobs']] in (['analysis'], [])
    assert wait_job(runtime, second)['status'] == 'finished'
    assert wait_job(runtime, first)['status'] == 'cancelled'
    assert wait_job(runtime, analysis)['status'] == 'finished'
    # The page of an earlier preview is not kept
    wait_job(runtime, runtime.call('report.preview')['job'])
    assert runtime.get_job(second).result is None


def test_rules_check_in_the_report_equals_the_messages(runtime, tmp_path):
    import re
    runtime.call('project.open', {'path': SAMPLE})
    definition = runtime.call('report.definition')['definition']
    definition['sections'] = [dict(s, enabled=s['kind'] in ('summary', 'rulescheck')) for s in definition['sections']]
    runtime.call('report.set_definition', {'definition': definition})
    settings = {'powerflow': True, 'sc_sym': True, 'sc_gf': True}
    wait_job(runtime, runtime.call('analysis.start', {'settings': settings})['job'])
    assert 'The rules check was not run for these results.' in _preview(runtime)['html']
    wait_job(runtime, runtime.call('analysis.rules_check')['job'])
    html = _preview(runtime)['html']
    messages = runtime.call('analysis.results')['rules']
    for key, severity in (('failed', 'error'), ('warning', 'warning'), ('not-checked', 'info'), ('passed', 'success')):
        expected = {m['text'].split(' ')[0] for m in messages if m['severity'] == severity}
        match = re.search(r'<table class="fixed rules-%s">(.*?)</table>' % key, html, re.S)
        found = set(re.findall(r'>([A-Z]-\d+)</span>', match.group(1))) if match else set()
        assert found == expected, key
    job = wait_job(runtime, runtime.call('export.report', {'folder': str(tmp_path)})['job'])
    assert job['status'] == 'finished' and (tmp_path / 'report.pdf').stat().st_size > 1000
