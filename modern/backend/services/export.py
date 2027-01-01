# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Exports (jobs; they never change project state): drawing PDF, project
report (PDF, HTML or both in a folder), pandapower JSON, power and earth
network graphs, all of these in one folder, graph view PDF.

Analysis-based exports use the stored analysis copy and require results of
the current revision. The drawing PDF uses the analysis copy when its results
are current (node markers and result labels drawn, as in the legacy app after
an analysis) and a copy of the committed snapshot otherwise.
"""

import os
import re
import tempfile

from gelectrical.reports import document as report_document
from gelectrical.reports import export as reports

from .. import document
from ..protocol import ServiceError, FILE_ERROR, INVALID_REQUEST
from ..registry import session_method
from .analysis import report_options
from .common import analysis_state, require_bool, require_str


def _output_path(path, extension, field='path'):
    require_str(path, field, allow_empty=False, max_length=4096)
    if '\x00' in path:
        raise ServiceError(FILE_ERROR, 'Invalid path', field=field)
    path = os.path.abspath(path)
    if extension and not path.endswith(extension):
        path += extension
    if not os.path.isdir(os.path.dirname(path)):
        raise ServiceError(FILE_ERROR, 'Folder does not exist', field=field)
    return path


def _folder(path, field='folder'):
    require_str(path, field, allow_empty=False, max_length=4096)
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        raise ServiceError(FILE_ERROR, 'Folder does not exist', field=field)
    return path


def _report_inputs(ctx, folder):
    """(analysis options, report definition) of a report export. The
    definition is that of the live document: it may have changed since the
    analysis without making its results stale (ADR 0031)"""
    state = analysis_state(ctx, require_fresh=True, require_completed=True)
    return (report_options(state.settings, state.three_phase, folder),
            report_document.project_report_spec(ctx.project))


def _analysis_job(ctx, kind, path, func):
    state = analysis_state(ctx, require_fresh=True, require_completed=True)

    def work(job):
        job.report(0, 'Exporting %s...' % kind, kind)
        func(state.project, path)
        return {'path': path}

    return ctx.runtime.start_job(ctx.session, kind, work).summary()


def _drawing_job(ctx, kind, path, with_results):
    session = ctx.session
    state = session.analysis
    use_analysis = (with_results and state is not None and state.project is not None
                    and state.revision == session.revision)
    snapshot = session.snapshot
    factory = session.project_factory()

    def work(job):
        job.report(0, 'Exporting drawing...', kind)
        project = state.project if use_analysis else document.new_project_from(snapshot, factory)
        reports.export_drawing(project, path)
        return {'path': path, 'with_results': use_analysis}

    return ctx.runtime.start_job(session, kind, work).summary()


@session_method('export.drawing_pdf')
def drawing_pdf(ctx, path, with_results=True):
    """Export all sheets to a vector PDF (job)"""
    path = _output_path(path, '.pdf')
    require_bool(with_results, 'with_results')
    return _drawing_job(ctx, 'drawing_pdf', path, with_results)


PRINT_FOLDER = 'gelectrical-print'


def print_folder():
    """Folder of the PDFs made for printing (the shell may open files here)"""
    folder = os.path.join(tempfile.gettempdir(), PRINT_FOLDER)
    os.makedirs(folder, exist_ok=True)
    return folder


@session_method('export.print_pdf')
def print_pdf(ctx, with_results=True):
    """Drawing PDF for printing (F02 Changed: print through the system PDF
    viewer). Writes ``<temp>/gelectrical-print/<project>.pdf`` (job); the
    result ``path`` is opened by the shell"""
    require_bool(with_results, 'with_results')
    name = os.path.splitext(os.path.basename(ctx.session.path or 'Untitled'))[0]
    name = re.sub(r'[^\w.-]+', '_', name).strip('._') or 'drawing'
    path = os.path.join(print_folder(), name + '.pdf')
    return _drawing_job(ctx, 'print_pdf', path, with_results)


@session_method('export.report')
def report(ctx, folder):
    """Export the project report (report.html, report.css, report.pdf) to a folder (job)"""
    folder = _folder(folder)
    options, spec = _report_inputs(ctx, folder)
    return _analysis_job(ctx, 'report', folder,
                         lambda project, path: reports.export_pdf_report(project, path, options, spec=spec))


@session_method('export.report_pdf')
def report_pdf(ctx, path):
    """Export the project report as one PDF file (job)"""
    path = _output_path(path, '.pdf')
    options, spec = _report_inputs(ctx, os.path.dirname(path))
    return _analysis_job(ctx, 'report_pdf', path,
                         lambda project, path: report_document.export_report_pdf(project, path, options, spec=spec))


@session_method('export.report_html')
def report_html(ctx, path):
    """Export the project report as one HTML file with its stylesheet inside (job)"""
    path = _output_path(path, '.html')
    options, spec = _report_inputs(ctx, os.path.dirname(path))
    return _analysis_job(ctx, 'report_html', path,
                         lambda project, path: report_document.export_report_html(project, path, options, spec=spec))


# Files of ``export.all``: those the analysis run of the legacy dialog wrote,
# in its order (F06), with the earth network graph (ADR 0067) after the power
# network and without the element graph (ADR 0068)
EXPORT_FILES = ('network.html', 'earth_network.html', 'network.json', *report_document.REPORT_FILES, 'drawing.pdf')


@session_method('export.all')
def export_all(ctx, folder):
    """Export everything to a folder (job): power and earth network graphs,
    pandapower JSON, report (HTML, CSS, PDF) and drawing PDF. The result has
    the ``path`` of the folder and the ``files`` written"""
    folder = _folder(folder)
    options, spec = _report_inputs(ctx, folder)
    project = analysis_state(ctx).project

    def target(name):
        return os.path.join(folder, name)

    steps = (('power network graph', lambda: reports.export_power_network(project, target('network.html'))),
             ('earth network graph', lambda: reports.export_earth_network(project, target('earth_network.html'))),
             ('network data', lambda: reports.export_json(project, target('network.json'))),
             ('report', lambda: reports.export_pdf_report(project, folder, options, spec=spec)),
             ('drawing', lambda: reports.export_drawing(project, target('drawing.pdf'))))

    def work(job):
        for index, (name, write) in enumerate(steps):
            job.report(index / len(steps), 'Exporting %s...' % name, 'export')
            write()
        return {'path': folder, 'files': [name for name in EXPORT_FILES if os.path.exists(target(name))]}

    return ctx.runtime.start_job(ctx.session, 'export_all', work).summary()


@session_method('export.network_json')
def network_json(ctx, path):
    """Export the pandapower network to JSON (job)"""
    return _analysis_job(ctx, 'network_json', _output_path(path, '.json'), reports.export_json)


@session_method('export.network_html')
def network_html(ctx, path):
    """Export the graph of the pandapower network with its tables as HTML (job)"""
    return _analysis_job(ctx, 'network_html', _output_path(path, '.html'), reports.export_power_network)


@session_method('export.earth_html')
def earth_html(ctx, path):
    """Export the graph of the earth network (protective conductors, neutral
    points, earth networks and their impedances) as HTML (job)"""
    return _analysis_job(ctx, 'earth_html', _output_path(path, '.html'), reports.export_earth_network)


MAX_CHART_SVG = 1_500_000  # characters (the request line limit is 2 MB)


@session_method('export.chart_pdf')
def chart_pdf(ctx, path, svg):
    """Write a graph view to a vector PDF (job). ``svg`` is the SVG document
    of the graph as drawn by the desktop app (light theme, full range); its
    size is the page size"""
    path = _output_path(path, '.pdf')
    require_str(svg, 'svg', allow_empty=False, max_length=MAX_CHART_SVG)
    try:
        reports.svg_document_size(svg)
    except ValueError as exc:
        raise ServiceError(INVALID_REQUEST, str(exc), field='svg') from None

    def work(job):
        job.report(0, 'Exporting graph...', 'chart_pdf')
        reports.export_svg_pdf(svg, path)
        return {'path': path}

    return ctx.runtime.start_job(ctx.session, 'chart_pdf', work).summary()
