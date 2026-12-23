# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Report settings and preview (ADR 0031): the report definition of the
project (cover fields, paper, ordered sections), one undoable command that
changes it and an HTML preview of the report.

The definition alone says what the report has (ADR 0071). It is not
engineering state: analysis results stay current across a change
(``Session._carry_results``)."""

from gelectrical.core import fonts, style
from gelectrical.reports import document as report_document
from gelectrical.reports.document.specification import FONT_SIZES

from .. import document
from ..protocol import invalid, validation
from ..registry import query, command, session_method
from .analysis import report_options


def _kinds():
    """Kinds of report section with the options and tables the form draws (ADR
    0070 D2, ADR 0071 D3)"""
    return [{'kind': kind,
             'label': info.label,
             'repeatable': info.repeatable,
             'fixed_pages': info.fixed_pages,
             'default_title': info.default_title,
             'default_orientation': info.default_orientation,
             'options': [{'key': option.key, 'caption': option.caption, 'tooltip': option.tooltip,
                          'default': option.default,
                          'choices': [{'value': value, 'label': label} for value, label in option.choices]}
                         for option in info.options],
             'tables': [{'key': table.key, 'label': table.title,
                         'columns': [{'key': column.key, 'label': column.title} for column in table.columns]}
                        for table in info.tables]}
            for kind, info in report_document.REGISTRY.items()]


def _templates(project):
    """New notes and sign-off sections, with the names of the project
    Information page"""
    info = project.get_project_fields()
    return {'notes': {'kind': 'notes', 'title': '', 'enabled': True, 'orientation': '', 'body': ''},
            'signoff': {'kind': 'signoff', 'title': '', 'enabled': True, 'orientation': '', 'body': '',
                        'signatures': [{'caption': 'Prepared by', 'name': info['drawing_field_created']['value']},
                                       {'caption': 'Checked by', 'name': ''},
                                       {'caption': 'Approved by', 'name': info['drawing_field_approved']['value']}]}}


@query('report.definition')
def get_definition(ctx):
    """Report definition (cover fields, paper, ordered sections), section kinds and limits"""
    project = ctx.project
    spec, warning = report_document.read_stored(project.report)
    return {'definition': spec.to_dict(),
            'defaults': report_document.ReportSpec().to_dict(),
            'warning': warning,
            'kinds': _kinds(),
            'templates': _templates(project),
            'default_font': '%s %s' % (style.REPORT_FONT_FACE, style.REPORT_FONT_SIZE),
            'default_graph_font': '%s %s' % (style.REPORT_GRAPH_FONT_FACE, style.REPORT_GRAPH_FONT_SIZE),
            'font_families': fonts.system_font_families(),
            'font_sizes': list(FONT_SIZES),
            'papers': list(report_document.PAPERS),
            'orientations': list(report_document.ORIENTATIONS),
            'limits': {'sections': report_document.MAX_SECTIONS,
                       'signatures': report_document.MAX_SIGNATURES}}


@command('report.set_definition', label='Update report settings')
def set_definition(ctx, definition):
    """Change the report definition, one undo entry"""
    ctx.project.update_report_definition(parse_definition(definition).stored())
    return get_definition(ctx)


def parse_definition(definition, field='definition'):
    if not isinstance(definition, dict):
        raise invalid('Expected a report definition object', field=field)
    try:
        return report_document.ReportSpec.parse(definition)
    except report_document.ReportSpecError as exc:
        raise validation(str(exc), field=field) from None


PREVIEW_JOB = 'report_preview'


@session_method('report.preview')
def preview(ctx, definition=None):
    """Render the report as one self-contained HTML document (job; the result
    is ``{html, results}``). A definition not yet applied may be given; a new
    preview cancels the one that waits."""
    session = ctx.session
    project = ctx.project
    spec = parse_definition(definition) if definition is not None else report_document.project_report_spec(project)

    # Step 1: only the newest preview counts. The page of an earlier one can
    # be several MB, so it is not kept.
    for job in ctx.runtime.jobs.values():
        if job.kind == PREVIEW_JOB and job.session_id == session.id:
            job.cancel_event.set()
            job.result = None

    # Step 2: the analysis copy when its results are current, otherwise a copy
    # of the document (the analysis section shows a placeholder). The job
    # thread runs one job at a time, so nothing else uses the analysis copy
    # meanwhile (ADR 0070 D4).
    state = session.analysis
    fresh = (state is not None and state.project is not None and state.revision == session.revision
             and state.result is not None and state.result.completed)
    options = report_options(state.settings, state.three_phase, '') if fresh else {}
    snapshot = session.snapshot
    factory = session.project_factory()

    def work(job):
        source = state.project if fresh else document.new_project_from(snapshot, factory)
        job.report(0.1, 'Rendering the report...', PREVIEW_JOB)
        html, _css = report_document.render_report(source, options, spec, preview=True)
        return {'html': html, 'results': fresh}

    return ctx.runtime.start_job(session, PREVIEW_JOB, work).summary()
