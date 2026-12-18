#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# render
#
#  Copyright 2020 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
#  MA 02110-1301, USA.
#

"""Project report rendering (ADR 0031): section views from the report
definition and the project, HTML through the Jinja2 templates in
``gelectrical/templates`` (``report.html`` and ``report/``) and the report
stylesheet. Templates are autoescaped (D10); only generated tables and
graphs are marked as markup."""

import os, re
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from urllib.request import url2pathname
import logging

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ...core import constants, fonts, style
from ...core.paths import abs_path
from . import datasets
from .boq import boq_tables


log = logging.getLogger(__name__)

PREVIEW_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"


def report_environment():
    """Jinja2 environment of the report templates. HTML templates are
    autoescaped (D10): user text is escaped unless the code marks it as
    generated markup with :class:`markupsafe.Markup`."""
    return Environment(loader=FileSystemLoader(abs_path("templates")),
                       autoescape=select_autoescape(enabled_extensions=('html',),
                                                    default_for_string=False))


def report_url_fetcher(allowed_files):
    """WeasyPrint URL fetcher that only resolves ``data:`` URLs and the
    given local files (D10): report content cannot reference other local
    files or network resources."""
    from weasyprint.urls import URLFetcher
    allowed = {os.path.realpath(path) for path in allowed_files}

    class ReportURLFetcher(URLFetcher):
        def fetch(self, url, headers=None):
            parts = urlsplit(url)
            scheme = parts.scheme.lower()
            if scheme == 'data':
                return super().fetch(url, headers)
            if scheme == 'file' and parts.netloc in ('', 'localhost'):
                if os.path.realpath(url2pathname(parts.path)) in allowed:
                    return super().fetch(url, headers)
            log.warning('report_url_fetcher - resource not allowed in report - ' + url[:200])
            raise ValueError('Resource not allowed in report: ' + url[:200])

    return ReportURLFetcher(allowed_protocols=('data', 'file'), allow_redirects=False)


_CSS_ESCAPE = re.compile(r'[\\"<>\x00-\x1f\x7f]')


def css_string(text):
    """``text`` as a quoted CSS string (for generated ``content`` values)"""
    return '"' + _CSS_ESCAPE.sub(lambda m: '\\%x ' % ord(m.group(0)), text) + '"'


def paragraphs(text):
    """Paragraphs of plain text separated by blank lines"""
    return [part.strip('\n') for part in re.split(r'\n\s*\n', text) if part.strip()]


@dataclass
class SectionView:
    """One printed section: its definition, anchor, page orientation,
    contents entries (``{'anchor', 'label', 'children'}``) and data"""
    section: object
    entries: list = field(default_factory=list)
    data: dict = field(default_factory=dict)

    @property
    def anchor(self):
        return self.section.id

    @property
    def kind(self):
        return self.section.kind


def _entries(captions):
    return [{'anchor': key, 'label': label, 'children': []} for key, label in captions.items()]


def build_sections(project, options, spec, report_fields, preview=False):
    """Section views of the enabled sections in definition order.
    ``options``: analysis options of the run (``powerflow``, ``sc_sym``,
    ``sc_gf``); the analysis section needs one of them. Without results a
    preview shows the analysis options and a placeholder for the results;
    a report leaves the section out."""
    # Graph font of the report; ``None``: no graphs in the tables
    graphs = report_graph_font(spec) if report_fields['export_graphs']['value'] else None
    enabled = [s for s in spec.sections if s.enabled]
    kinds = {s.kind for s in enabled}
    elements = datasets.ElementData(project, 'elements' in kinds, graphs)
    analysis_run = bool(options.get('powerflow') or options.get('sc_sym') or options.get('sc_gf'))
    views = []
    for section in enabled:
        if section.kind == 'elements':
            views.append(SectionView(section, _entries(elements.captions),
                                     {'captions': elements.captions, 'tables': elements.tables}))
        elif section.kind == 'boq':
            tables = boq_tables(elements.lines, elements.loads, elements.switches, elements.nodes,
                                section.table_selection())
            views.append(SectionView(section, _entries({k: t.title for k, t in tables.items()}), {'tables': tables}))
        elif section.kind == 'loadprofiles':
            captions, images = datasets.loadprofile_graphs(project, elements.loadprofiles_used,
                                                           report_graph_font(spec))
            views.append(SectionView(section, _entries(captions), {'captions': captions, 'images': images}))
        elif section.kind == 'analysis':
            if not analysis_run:
                if preview:
                    entries = [{'anchor': 'analysis-options', 'label': 'Analysis options', 'children': []},
                               {'anchor': 'analysis-results', 'label': 'Analysis results', 'children': []}]
                    views.append(SectionView(section, entries, {'options_table': datasets.analysis_options_table(project),
                                                                'placeholder': True, 'captions': {}, 'tables': {}}))
                continue
            captions, tables = datasets.analysis_results(project, graphs)
            earthing = datasets.earthing_zones_table(project)
            selective = datasets.selectivity_table(project)
            entries = [{'anchor': 'analysis-options', 'label': 'Analysis options', 'children': []}]
            if earthing is not None:
                entries.append({'anchor': 'earthing-systems', 'label': 'Earthing systems', 'children': []})
            if selective is not None:
                entries.append({'anchor': 'selectivity', 'label': 'Selectivity', 'children': []})
            entries.append({'anchor': 'analysis-results', 'label': 'Analysis results', 'children': _entries(captions)})
            views.append(SectionView(section, entries, {'options_table': datasets.analysis_options_table(project),
                                                        'earthing_table': earthing,
                                                        'earthing_note': datasets.EARTHING_ASSUMPTIONS,
                                                        'selectivity_table': selective,
                                                        'selectivity_note': datasets.SELECTIVITY_NOTE,
                                                        'captions': captions, 'tables': tables}))
        elif section.kind == 'notes':
            views.append(SectionView(section, data={'paragraphs': paragraphs(section.body)}))
        elif section.kind == 'signoff':
            views.append(SectionView(section, data={'paragraphs': paragraphs(section.body),
                                                    'signatures': section.signatures}))
    return views


def footer_text(variables, spec):
    parts = [variables['project_name']]
    if spec.reference:
        parts.append('Ref. ' + spec.reference)
    if spec.revision:
        parts.append('Rev. ' + spec.revision)
    return ' · '.join(part for part in parts if part)


def report_font(spec):
    """``(family, size)`` of the report text: the definition's font, its
    empty parts from the program settings (``style``)"""
    family, size = spec.font_parts()
    return family or style.REPORT_FONT_FACE, size or style.REPORT_FONT_SIZE


def report_graph_font(spec):
    """``(family, size)`` of report graphs: the definition's graph font,
    its empty parts from the program settings, at most one point below the
    report text size"""
    family, size = spec.graph_font_parts()
    text_size = report_font(spec)[1]
    size = size or style.REPORT_GRAPH_FONT_SIZE
    return family or style.REPORT_GRAPH_FONT_FACE, max(min(float(size), float(text_size) - 1), 4.0)


def render_css(variables, spec, env=None, preview=False):
    env = env or report_environment()
    family, size = report_font(spec)
    css = env.get_template('report.css').render({
        'report_font': css_string(family),
        'report_font_size': size,
        'paper': spec.paper,
        'footer_left': css_string(footer_text(variables, spec)),
        'footer_right': css_string(constants.PROGRAM_NAME + ' ' + variables['program_version']),
        'preview': preview})
    # Bundled fonts by file URI: WeasyPrint uses its own fontconfig set-up
    # (a preview in the application window uses the fonts of the window)
    return css if preview else fonts.css_font_faces() + css


def render_report(project, options, spec=None, preview=False, report_fields=None):
    """Report ``(html, css)``. ``spec``: report definition (default: the
    project's). ``report_fields``: ``Reports`` page fields with the enabled
    state of the original sections and the graphs option (default: the
    project's). ``preview``: one self-contained HTML document with the
    stylesheet inline and a restrictive content security policy."""
    if spec is None:
        spec = project_report_spec(project)
    if report_fields is None:
        report_fields = project.get_project_fields(page='Reports')
    spec = spec.with_fields(report_fields)
    env = report_environment()
    variables = datasets.general_variables(project)
    sections = build_sections(project, options, spec, report_fields, preview)
    css = render_css(variables, spec, env, preview)
    html = env.get_template('report.html').render({
        'gen_variables': variables,
        'spec': spec,
        'sections': sections,
        'preview': preview,
        'preview_css': css if preview else '',
        'preview_csp': PREVIEW_CSP})
    return html, css


def project_report_spec(project):
    """Report definition of the project (defaults when it has none or it
    cannot be read)"""
    from .specification import read_stored
    spec, warning = read_stored(getattr(project, 'report', None))
    if warning:
        log.warning('project_report_spec - %s', warning)
    return spec
