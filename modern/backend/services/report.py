# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Report settings and preview (ADR 0031): the report definition of the
project (cover fields, paper, ordered sections), one undoable command that
changes it and an HTML preview of the report.

The enabled state of the original sections stays in the ``Reports`` page
fields (read by older versions); the command writes both in one
transaction. Report settings are not engineering state: analysis results
stay current across them (``Session._carry_results``). ADR 0032 adds the
report font and the tables and columns of the bill of quantities."""

import copy

from gelectrical.core import fonts, style
from gelectrical.model.project import default_project_fields
from gelectrical.reports import document as report_document
from gelectrical.reports.document.columns import TABLES
from gelectrical.reports.document.specification import FONT_SIZES

from ..protocol import invalid, validation
from ..registry import query, command
from .analysis import report_options


def _report_fields(project):
    return project.get_project_fields(page='Reports')


def _kinds():
    return [{'kind': kind,
             'label': report_document.KIND_LABELS[kind],
             'repeatable': kind in report_document.REPEATABLE_KINDS,
             'default_title': report_document.DEFAULT_TITLES[kind][0],
             'default_orientation': report_document.DEFAULT_ORIENTATION.get(kind, 'portrait')}
            for kind in report_document.KINDS]


def _boq_tables():
    """Tables of the bill of quantities and their columns, in default
    order (ADR 0032)"""
    return [{'key': table.key, 'label': table.title,
             'columns': [{'key': column.key, 'label': column.title} for column in table.columns]}
            for table in TABLES]


def live_report(project):
    """Report definition and ``Reports`` page fields of the live document
    (copies, for a job on the analysis copy)"""
    return report_document.project_report_spec(project), copy.deepcopy(_report_fields(project))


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
    spec = spec.with_fields(_report_fields(project))
    default_fields = default_project_fields(ctx.session.program_settings.get('Defaults'))['Reports']
    return {'definition': spec.to_dict(),
            'defaults': report_document.ReportSpec().with_fields(default_fields).to_dict(),
            'default_include_graphs': bool(default_fields['export_graphs']['value']),
            'warning': warning,
            'include_graphs': bool(_report_fields(project)['export_graphs']['value']),
            'kinds': _kinds(),
            'templates': _templates(project),
            'boq_tables': _boq_tables(),
            'default_font': '%s %s' % (style.REPORT_FONT_FACE, style.REPORT_FONT_SIZE),
            'default_graph_font': '%s %s' % (style.REPORT_GRAPH_FONT_FACE, style.REPORT_GRAPH_FONT_SIZE),
            'font_families': fonts.system_font_families(),
            'font_sizes': list(FONT_SIZES),
            'papers': list(report_document.PAPERS),
            'orientations': list(report_document.ORIENTATIONS),
            'limits': {'sections': report_document.MAX_SECTIONS,
                       'signatures': report_document.MAX_SIGNATURES}}


@command('report.set_definition', label='Update report settings')
def set_definition(ctx, definition, include_graphs=None):
    """Change the report definition (and the graphs option), one undo entry"""
    spec, include_graphs = parse_report_request({'definition': definition, 'include_graphs': include_graphs})
    project = ctx.project
    new_fields = copy.deepcopy(project.get_project_fields(full=True))
    new_fields['Reports'] = draft_fields(new_fields['Reports'], spec, include_graphs)
    project.update_report_definition(report_document.stored_value(spec, project.report), new_fields)
    return get_definition(ctx)


def _parse_definition(definition, field='definition'):
    if not isinstance(definition, dict):
        raise invalid('Expected a report definition object', field=field)
    try:
        return report_document.ReportSpec.parse(definition)
    except report_document.ReportSpecError as exc:
        raise validation(str(exc), field=field) from None


def _check_graphs(include_graphs, field='include_graphs'):
    if include_graphs is not None and not isinstance(include_graphs, bool):
        raise invalid('Expected true or false', field=field)
    return include_graphs


def parse_report_request(report, field='report'):
    """``(spec, include_graphs)`` of ``{definition, include_graphs?}``
    (``report.set_definition`` and the ``report`` of ``project.set_settings``)"""
    if not isinstance(report, dict) or set(report) - {'definition', 'include_graphs'}:
        raise invalid('Expected {definition, include_graphs}', field=field)
    return (_parse_definition(report.get('definition'), field='definition'),
            _check_graphs(report.get('include_graphs'), field='include_graphs'))


def draft_fields(report_fields, spec, include_graphs=None):
    """Copy of the ``Reports`` page fields with the enabled state of the
    definition's original sections and the graphs option"""
    fields = copy.deepcopy(report_fields)
    for code, value in spec.field_values().items():
        fields[code]['value'] = value
    if include_graphs is not None:
        fields['export_graphs']['value'] = include_graphs
    return fields


@query('report.preview')
def preview(ctx, definition=None, include_graphs=None):
    """Report as one self-contained HTML document (a definition and graphs option not yet applied may be given)"""
    session = ctx.session
    project = ctx.project
    _check_graphs(include_graphs)
    spec = _parse_definition(definition) if definition is not None else None
    if spec is None:
        spec = report_document.project_report_spec(project)
        spec = spec.with_fields(_report_fields(project))
    report_fields = draft_fields(_report_fields(project), spec, include_graphs)
    # Results of the analysis copy when current; the live document otherwise
    # (the analysis section shows a placeholder)
    state = session.analysis
    fresh = (state is not None and state.project is not None and state.revision == session.revision
             and state.result is not None and state.result.completed)
    source = state.project if fresh else project
    options = report_options(state.settings, state.three_phase, '') if fresh else {}
    html, _css = report_document.render_report(source, options, spec, preview=True,
                                               report_fields=report_fields)
    return {'html': html, 'results': fresh}
