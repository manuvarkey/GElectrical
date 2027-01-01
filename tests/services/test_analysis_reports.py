"""Analysis settings, results, messages and outputs through the services (M12).

Feature rows E01, E08, E10, C05, C06/B26, F01–F07 of the feature inventory:

* the analysis settings dialog values and their storage (legacy label);
* ``export.all`` writes the file set of the legacy analysis export folder (F06, ADR 0083);
* the report exported through the services equals ``report.txt`` of the
  regression baseline (text extraction, F03–F05);
* the sheets the drawing PDF is made from equal the baseline drawings within
  the headless raster tolerance, and the PDF has one page per sheet (F01);
* time-series result graphs carry their graph options (C05);
* messages name the elements at their nodes (legacy select callback, B26);
* the print PDF is written to the print folder (F02 Changed);
* short-circuit impedances follow the Simulation setting (E08).
"""

import os
import re
import sys
import tempfile
import types
import zlib

import pytest

from conftest import ROOT, RADIAL, SAMPLE, wait_job
from gelectrical.reports.document.content import Cell
from gelectrical.model.studyresults import statistics_text
from gelectrical.reports.document.formatting import format_cell
from modern.backend.protocol import ServiceError

sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))
import canonical  # noqa: E402
import capture  # noqa: E402
import compare  # noqa: E402

BASELINE = os.path.join(ROOT, 'tests', 'baseline')
PROJECTS = {capture.project_name(f): f for f in capture.default_projects()}
# tests/test_baseline.py compares the report and the drawings of every project.
# Here only the way through the services is checked, on a few different ones:
# the main sample, several sheets, unusual values and (drawing) a failing step.
REPORTS = ('sample__sample', 'cov_multisheet', 'edge__unusual_values')
DRAWINGS = ('sample__sample', 'edge__many_sheets', 'cov_impedance')
# The baseline file-settings mode: the project's power flow method, every calculation on
FILE_MODE = {'diagnostics': True, 'powerflow': True, 'sc_sym': True, 'sc_gf': True}
# The files of the legacy dialog, with the earth network graph (ADR 0067) and
# without the element graph (ADR 0068)
LEGACY_EXPORT_FILES = {'network.html', 'earth_network.html', 'network.json', 'report.html', 'report.css', 'report.pdf',
                       'drawing.pdf'}


def _analyse(runtime, path, settings=None, **params):
    runtime.call('project.open', {'path': path})
    job = wait_job(runtime, runtime.call('analysis.start', dict(params, settings=settings))['job'])
    return job


def _file_mode_status(name):
    for mode in os.listdir(os.path.join(BASELINE, name)):
        status = os.path.join(BASELINE, name, mode, 'status.json')
        if os.path.exists(status):
            data = canonical.read_json(status)
            if data.get('file_settings_mode'):
                return data
    return None


# -- E01 analysis settings ------------------------------------------------------

def test_analysis_settings_dialog_values_and_storage(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    data = runtime.call('analysis.settings')
    sim = runtime.call('project.settings')['pages']['Simulation']['values']
    assert data['values'] == {'diagnostics': sim['run_diagnostics'], 'powerflow': sim['run_powerflow'],
                              'pf_method': sim['pf_method'], 'three_phase': sim['power_flow_3ph'],
                              'sc_sym': sim['run_sc_sym'], 'sc_gf': sim['run_sc_gf']}
    assert data['pf_methods'] == ['Power flow', 'Power flow with diversity', 'Time series']
    assert 'notes' not in data  # the messages of a run name the elements in place of general notes

    # Run stores every dialog value in one entry with the legacy label
    wanted = dict(data['values'], sc_gf=not data['values']['sc_gf'])
    job = wait_job(runtime, runtime.call('analysis.start', {'settings': wanted})['job'])
    assert job['status'] == 'finished'
    assert runtime.call('analysis.settings')['values'] == wanted
    state = runtime.call('project.state')
    assert state['history']['undo_text'] == 'Undo Update analysis settings'


def test_an_analysis_run_has_no_export_option(runtime, tmp_path):
    runtime.call('project.open', {'path': SAMPLE})
    for params in ({'settings': {'export': True}}, {'export_folder': str(tmp_path)}):
        with pytest.raises(ServiceError):
            runtime.call('analysis.start', params)


# -- F06 export of all outputs ----------------------------------------------------

def test_export_all_writes_the_legacy_files(runtime, tmp_path):
    job = _analyse(runtime, SAMPLE, FILE_MODE)
    assert job['status'] == 'finished', job
    job = wait_job(runtime, runtime.call('export.all', {'folder': str(tmp_path)})['job'])
    assert job['status'] == 'finished', job
    assert job['result']['path'] == str(tmp_path)
    assert set(job['result']['files']) == LEGACY_EXPORT_FILES
    assert set(os.listdir(tmp_path)) == LEGACY_EXPORT_FILES
    for name in LEGACY_EXPORT_FILES:
        assert os.path.getsize(tmp_path / name) > 100, name
    with open(tmp_path / 'drawing.pdf', 'rb') as fp:
        assert fp.read(5) == b'%PDF-'


def test_export_all_after_critical_diagnostics(runtime, tmp_path):
    name = 'edge__empty'
    status = canonical.read_json(os.path.join(BASELINE, name, 'pf_bal', 'status.json'))
    if not status.get('stopped'):
        pytest.skip('baseline run of %s does not stop' % name)
    job = _analyse(runtime, PROJECTS[name], FILE_MODE)
    assert job['status'] == 'finished'
    with pytest.raises(ServiceError):
        runtime.call('export.all', {'folder': str(tmp_path)})
    assert os.listdir(tmp_path) == []


# -- report as one file (ADR 0083) ------------------------------------------------

def test_report_pdf_and_html_are_separate_exports(runtime, tmp_path):
    _analyse(runtime, SAMPLE, FILE_MODE)
    definition = runtime.call('report.definition')['definition']
    runtime.call('report.set_definition', {'definition': dict(definition, title='After the analysis')})

    job = wait_job(runtime, runtime.call('export.report_pdf', {'path': str(tmp_path / 'design')})['job'])
    assert job['status'] == 'finished', job
    assert os.listdir(tmp_path) == ['design.pdf']
    assert (tmp_path / 'design.pdf').read_bytes()[:5] == b'%PDF-'

    job = wait_job(runtime, runtime.call('export.report_html', {'path': str(tmp_path / 'design.html')})['job'])
    assert job['status'] == 'finished', job
    assert set(os.listdir(tmp_path)) == {'design.pdf', 'design.html'}
    html = (tmp_path / 'design.html').read_text(encoding='utf-8')
    # One file is enough: the stylesheet is inside. The content is that of the folder export
    assert '<style>' in html and 'rel="stylesheet"' not in html
    assert 'After the analysis' in html
    folder = tmp_path / 'folder'
    folder.mkdir()
    wait_job(runtime, runtime.call('export.report', {'folder': str(folder)})['job'])
    both = [text[text.index('<body>'):] for text in (html, (folder / 'report.html').read_text(encoding='utf-8'))]
    assert capture.report_text(both[0]) == capture.report_text(both[1])


def test_report_exports_need_current_results(runtime, tmp_path):
    _analyse(runtime, SAMPLE, FILE_MODE)
    runtime.call('project.set_settings', {'values': {'Simulation': {'r_fault_ohm': 1}}})
    for method, params in (('export.report_pdf', {'path': str(tmp_path / 'a.pdf')}),
                           ('export.report_html', {'path': str(tmp_path / 'a.html')}),
                           ('export.all', {'folder': str(tmp_path)})):
        with pytest.raises(ServiceError) as excinfo:
            runtime.call(method, params)
        assert 'out of date' in str(excinfo.value)
    assert os.listdir(tmp_path) == []


# -- F03–F05 report -----------------------------------------------------------

def _stored_setting_lines(text, before, after, fields):
    """The report lists the Simulation settings. The run stores the dialog
    values in the project first (as the legacy dialog did); the baseline
    capture ran the steps without the dialog. Only the values of the
    settings the run changed are replaced in the expected text."""
    def printed(value):
        return format_cell(Cell(value))[0]

    captions = {f['caption']: f['code'] for f in fields}
    lines = text.splitlines()
    for i, line in enumerate(lines[:-1]):
        code = captions.get(line.strip('| ').strip())
        if code and before[code] != after[code] and lines[i + 1].strip('| ').strip() == printed(before[code]):
            lines[i + 1] = lines[i + 1].replace(printed(before[code]), printed(after[code]))
    return lines


@pytest.mark.parametrize('name', REPORTS)
def test_report_text_equals_baseline(runtime, name, tmp_path):
    runtime.call('project.open', {'path': PROJECTS[name]})
    before = runtime.call('project.settings')['pages']['Simulation']['values']
    job = wait_job(runtime, runtime.call('analysis.start', {'settings': FILE_MODE})['job'])
    assert job['status'] == 'finished', job
    # The capture runs the rules check before the report, too
    assert wait_job(runtime, runtime.call('analysis.rules_check')['job'])['status'] == 'finished'
    simulation = runtime.call('project.settings')['pages']['Simulation']
    job = wait_job(runtime, runtime.call('export.report', {'folder': str(tmp_path)})['job'])
    assert job['status'] == 'finished', job
    assert (tmp_path / 'report.pdf').exists()
    with open(tmp_path / 'report.html', encoding='utf-8') as fp:
        text = capture.report_text(fp.read())
    with open(os.path.join(BASELINE, name, 'report.txt'), encoding='utf-8') as fp:
        expected = fp.read()
    got = canonical.normalize_signed_zero(text).splitlines()
    want = _stored_setting_lines(canonical.normalize_signed_zero(expected), before, simulation['values'],
                                 simulation['fields'])
    if got != want:
        import difflib
        diff = '\n'.join(list(difflib.unified_diff(want, got, 'baseline', 'services', lineterm='', n=1))[:40])
        pytest.fail('report text differs\n' + diff)


# -- F01 drawing --------------------------------------------------------------

def _pdf_pages(path):
    """Page objects of a PDF, also inside compressed object streams"""
    with open(path, 'rb') as fp:
        data = fp.read()
    chunks = [data]
    for match in re.finditer(rb'stream\r?\n', data):
        try:
            # A zlib stream ends by itself; binary data may contain end markers
            chunks.append(zlib.decompressobj().decompress(data[match.end():]))
        except zlib.error:
            pass
    return sum(len(re.findall(rb'/Type\s*/Page(?![a-zA-Z])', chunk)) for chunk in chunks)


def _render_analysis_copy(path, folder):
    """Sheets of the analysed copy, rendered in an isolated process (render_analysis_drawings.py)"""
    import json
    import subprocess
    helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'render_analysis_drawings.py')
    done = subprocess.run([sys.executable, helper, path, folder], capture_output=True, text=True, timeout=600,
                          cwd=ROOT)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize('name', DRAWINGS)
def test_drawing_pdf_sheets_equal_baseline(runtime, name, tmp_path):
    status = _file_mode_status(name) or {}
    job = _analyse(runtime, PROJECTS[name], FILE_MODE)
    # A run that stops with a message is finished as well; the drawing is then exported without results
    assert job['status'] == 'finished', job
    completed = runtime.call('analysis.status')['results']['completed']
    assert completed == bool(status.get('completed'))
    pdf = tmp_path / 'drawing.pdf'
    job = wait_job(runtime, runtime.call('export.drawing_pdf', {'path': str(pdf)})['job'])
    assert job['status'] == 'finished', job
    if completed:
        assert job['result']['with_results']
    sheets = len(runtime.call('project.state')['sheets'])
    assert _pdf_pages(pdf) == sheets
    if not completed:
        return   # the baseline draws the analysed project only after a completed run
    rendered = _render_analysis_copy(PROJECTS[name], str(tmp_path))
    assert rendered['completed']
    files = rendered['files']
    assert files == sorted(f for f in os.listdir(os.path.join(BASELINE, name)) if f.startswith('drawing_'))
    expected_fonts = canonical.read_json(os.path.join(BASELINE, 'environment.json')).get('fonts')
    if rendered['fonts'] != expected_fonts:
        pytest.skip('fonts differ from the baseline environment; raster not compared')
    for file in files:
        fraction = compare.png_difference(str(tmp_path / file), os.path.join(BASELINE, name, file))
        assert fraction <= canonical.HEADLESS_CAIRO_TEXT_PIXEL_FRACTION, (file, fraction)


# -- F02 print ----------------------------------------------------------------

def test_print_pdf_goes_to_the_print_folder(runtime):
    runtime.call('project.open', {'path': SAMPLE})
    job = wait_job(runtime, runtime.call('export.print_pdf', {'with_results': False})['job'])
    assert job['status'] == 'finished', job
    path = job['result']['path']
    assert path == os.path.join(tempfile.gettempdir(), 'gelectrical-print', 'sample.pdf')
    with open(path, 'rb') as fp:
        assert fp.read(5) == b'%PDF-'
    os.remove(path)


# -- graph view PDF -----------------------------------------------------------

CHART_SVG = ('<svg width="400" height="300" xmlns="http://www.w3.org/2000/svg" version="1.1">'
             '<rect width="400" height="300" fill="#ffffff"/>'
             '<path d="M40 260L380 40" fill="none" stroke="#2563eb" stroke-width="2"/>'
             '<text x="200" y="20" text-anchor="middle" font-size="12">Load profile</text>'
             '<image href="file:///etc/passwd" width="10" height="10"/></svg>')


def test_chart_pdf_writes_a_vector_pdf_of_the_graph(runtime, tmp_path):
    path = str(tmp_path / 'graph')
    job = wait_job(runtime, runtime.call('export.chart_pdf', {'path': path, 'svg': CHART_SVG})['job'])
    assert job['status'] == 'finished', job
    assert job['result']['path'] == path + '.pdf'
    with open(path + '.pdf', 'rb') as fp:
        assert fp.read(5) == b'%PDF-'


def test_chart_pdf_rejects_documents_without_a_size(runtime, tmp_path):
    with pytest.raises(ServiceError) as error:
        runtime.call('export.chart_pdf', {'path': str(tmp_path / 'graph.pdf'), 'svg': '<html></html>'})
    assert error.value.code == 'INVALID_REQUEST' and error.value.field == 'svg'


# -- C05 result graphs --------------------------------------------------------

def test_time_series_result_graphs_carry_graph_options(runtime):
    job = _analyse(runtime, SAMPLE, dict(FILE_MODE, pf_method='Time series', three_phase=False))
    assert job['status'] == 'finished', job
    fields = [field for records in runtime.call('analysis.results')['elements'].values() for field in records]
    captions = {field['caption'] for field in fields}
    assert '% Loading (max)' in captions and '% Loading (max) (max)' not in captions
    graphs = [field for field in fields if field['type'] == 'graph']
    assert graphs
    for field in graphs:
        title, models = field['value']
        assert isinstance(title, str) and models
        options = field['graph_options']
        assert options['x_label'] == 'Time (h)' and options['y_label'].startswith(field['caption'])
        assert '()' not in options['y_label']  # no empty brackets without a unit, as PF
        assert len(options['x_limits']) >= 2 and len(options['y_limits']) >= 2
        assert models[0]['xval'] == list(range(24)) and len(models[0]['yval']) == 24
        # The numbers of the text above the graph, for the report and the app
        assert statistics_text(field['statistics']) == title
        assert [(curve['min'], curve['max']) for curve in field['statistics']] == \
            [(min(model['yval']), max(model['yval'])) for model in models]


# -- B26 message targets ------------------------------------------------------

def test_messages_name_the_elements_at_their_nodes(runtime):
    job = _analyse(runtime, PROJECTS['cov_multisheet'], FILE_MODE, rules_check=True)
    assert job['status'] == 'finished', job
    data = runtime.call('analysis.results')
    members = {node['key']: sorted({uid for uid, _port in node['members']}) for node in data['nodes']}
    messages = data['diagnostics'] + (data['rules'] or [])
    with_nodes = [m for m in messages if m['nodes']]
    assert with_nodes
    for message in with_nodes:
        expected = []
        for key in message['nodes']:
            expected += [uid for uid in members.get(key, []) if uid not in expected]
        assert message['node_uids'] == expected
    for message in messages:
        if not message['nodes']:
            assert message['node_uids'] == []


# -- E10 clear results --------------------------------------------------------

def test_clear_results_removes_results_and_overlay(runtime):
    job = _analyse(runtime, RADIAL, FILE_MODE)
    assert job['status'] == 'finished'
    sheet = runtime.call('project.state')['sheets'][0]['uid']
    assert runtime.call('drawing.scene', {'sheet': sheet, 'results': True})['overlay']
    before = runtime.call('project.state')
    runtime.call('analysis.clear')
    assert runtime.call('analysis.status')['results'] is None
    assert runtime.call('drawing.scene', {'sheet': sheet, 'results': True})['overlay'] is None
    # Results are not document state (E09/E10 Changed): no revision, no undo entry
    state = runtime.call('project.state')
    assert (state['revision'], state['dirty'], state['history']) == (before['revision'], before['dirty'],
                                                                     before['history'])


# -- E08 short-circuit impedances --------------------------------------------

@pytest.mark.parametrize('show', [False, True])
def test_short_circuit_impedances_follow_the_setting(runtime, show):
    runtime.call('project.open', {'path': RADIAL})
    runtime.call('project.set_settings', {'values': {'Simulation': {'show_impedances': show}}})
    job = wait_job(runtime, runtime.call('analysis.start', {'settings': FILE_MODE})['job'])
    assert job['status'] == 'finished', job
    codes = {field['code'] for node in runtime.call('analysis.results')['nodes'] for field in node['results']}
    for code in ('zk_ohm_max', 'zk_ohm_min', 'zk_ohm_1ph_max', 'zk_ohm_1ph_min'):
        assert (code in codes) == show, code
