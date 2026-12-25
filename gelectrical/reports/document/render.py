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

"""Project report as HTML (ADR 0031, ADR 0070): the content blocks of each
section through the Jinja2 templates in ``gelectrical/templates``
(``report.html`` and ``report/``, one template per block) and the report
stylesheet. Templates are autoescaped (D10), and the values of a table are
escaped here."""

import os, re
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.request import url2pathname
import logging

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

from ...core import constants, fonts, style
from ...core.paths import abs_path
from .context import ReportContext
from .content import KeyValues, Sheet, Table, Text
from .formatting import NO_RESULT_NOTE, format_cell, has_no_result
from .sections import REGISTRY
from .sheetsize import BOX_FONT_SIZE, BOX_LINE_HEIGHT, BOX_PADDING
from .specification import read_stored


log = logging.getLogger(__name__)

PREVIEW_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:"


def report_environment():
    """Jinja2 environment of the report templates. HTML templates are
    autoescaped (D10): user text is escaped unless the code marks it as
    generated markup with :class:`markupsafe.Markup`."""
    env = Environment(loader=FileSystemLoader(abs_path("templates")),
                      autoescape=select_autoescape(enabled_extensions=('html',),
                                                   default_for_string=False))
    env.filters.update(lines=lines, cell=cell_markup)
    return env


def lines(text):
    """Escaped text with its line breaks"""
    return escape(text).replace('\n', Markup('<br>'))


def cell_markup(cell):
    """Markup of a :class:`.content.Cell`: its picture, text and unit, or a
    graph with its parameters"""
    if cell.figure or cell.details:
        image = Markup('<img src="%s">') % cell.figure.source if cell.figure else Markup('')
        details = Markup('<br>').join(Markup('<b>%s</b>') % lines(text) if heading else lines(text)
                                      for text, heading in cell.details)
        # Parameters as a block under the graph, one per line
        return image + (Markup('<div class="graph-params">%s</div>') % details if details else '')
    text, unit = format_cell(cell)
    text = lines(text)
    if unit and text:
        text += Markup('&nbsp;<span class="unit">%s</span>') % unit
    if cell.status:
        text = Markup('<span class="status-%s">%s</span>') % (cell.status, text)
    if cell.icon:
        return Markup('<div class="parent flex-parent"><div class="child flex-left"><img class="img_table" src="%s">'
                      '</div><div class="child flex-right">%s</div></div>') % (cell.icon, text)
    return text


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


@dataclass
class SectionView:
    """One printed section: its settings and content blocks"""
    section: object
    blocks: list

    @property
    def anchor(self):
        return self.section.id

    @property
    def drawing_pages(self):
        """True for a section of drawings: its title is not printed, as each
        page has the size of its sheet (ADR 0073 D2)"""
        return bool(self.blocks) and isinstance(self.blocks[0], Sheet)

    @property
    def page(self):
        """Page style of the first page: that of its drawing, as another one
        would leave the heading alone on a page"""
        if self.drawing_pages:
            return self.blocks[0].page
        return self.section.page_orientation

    @property
    def entries(self):
        """Contents entries from the headings: ``[{'anchor', 'label',
        'children'}]``"""
        entries = []
        for block in self.blocks:
            if block.block not in ('heading', 'sheet'):
                continue
            entry = {'anchor': block.anchor, 'label': block.text, 'children': []}
            if block.level == 3 or not entries:
                entries.append(entry)
            else:
                entries[-1]['children'].append(entry)
        return entries


def build_sections(context, spec):
    """Views of the enabled sections in the order of the definition"""
    views = []
    for section in spec.sections:
        if section.enabled:
            blocks = REGISTRY[section.kind].blocks(context, section)
            if blocks is not None:
                views.append(SectionView(section, _with_notes(blocks)))
    return views


def sheet_frames(views):
    """Frames of the sheets drawn in the sections, one for each page style"""
    frames = {block.frame.page: block.frame for view in views for block in view.blocks if isinstance(block, Sheet)}
    return [frames[page] for page in sorted(frames)]


def _with_notes(blocks):
    """The blocks with a note below each table in which a calculation gave no
    result"""
    out = []
    for block in blocks:
        out.append(block)
        cells = ()
        if isinstance(block, KeyValues):
            cells = (row.cell for row in block.rows)
        elif isinstance(block, Table):
            cells = (cell for row in block.rows for cell in row)
        if any(has_no_result(cell) for cell in cells):
            out.append(Text((NO_RESULT_NOTE,), 'note'))
    return out


def footer_text(info, spec):
    parts = [info.name]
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


def render_css(info, spec, env=None, preview=False, frames=()):
    """Stylesheet of the report. ``frames``: :class:`.sheetsize.Frame` of the
    drawn sheets; each has a page style of its size (ADR 0073)"""
    env = env or report_environment()
    family, size = report_font(spec)
    css = env.get_template('report.css').render({
        'report_font': css_string(family),
        'report_font_size': size,
        'paper': spec.paper,
        'frames': frames,
        'box': {'font_size': BOX_FONT_SIZE, 'line_height': BOX_LINE_HEIGHT, 'padding': BOX_PADDING},
        'footer_left': css_string(footer_text(info, spec)),
        'footer_right': css_string(constants.PROGRAM_NAME + ' ' + info.program_version),
        'preview': preview})
    # Bundled fonts by file URI: WeasyPrint uses its own fontconfig set-up
    # (a preview in the application window uses the fonts of the window)
    return css if preview else fonts.css_font_faces() + css


def render_report(project, options, spec=None, preview=False, standalone=False):
    """Report ``(html, css)``. ``options``: analysis options of the results.
    ``spec``: report definition (default: the project's). ``preview``: one
    self-contained HTML document with the stylesheet inline and a restrictive
    content security policy. ``standalone``: the exported report with the
    stylesheet inline, so that one file is enough."""
    if spec is None:
        spec = project_report_spec(project)
    env = report_environment()
    context = ReportContext.of_project(project, options, graph_font=report_graph_font(spec), preview=preview,
                                       paper=spec.paper)
    # The sections first: the stylesheet has a page style for each sheet drawn
    sections = build_sections(context, spec)
    css = render_css(context.info, spec, env, preview, sheet_frames(sections))
    html = env.get_template('report.html').render({
        'info': context.info,
        'creator': constants.PROGRAM_NAME + ' ' + context.info.program_version,
        'spec': spec,
        'sections': sections,
        'preview': preview,
        'inline_css': css if preview or standalone else '',
        'preview_csp': PREVIEW_CSP})
    return html, css


def project_report_spec(project):
    """Report definition of the project (defaults when it has none or it
    cannot be read)"""
    spec, warning = read_stored(getattr(project, 'report', None))
    if warning:
        log.warning('project_report_spec - %s', warning)
    return spec
