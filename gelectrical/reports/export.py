#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# export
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

"""Report and drawing exports of a project (moved from ``ProjectModel``, M2
step 9): power and earth network graphs, pandapower JSON, element graph, report HTML/PDF (the
:mod:`gelectrical.reports.document` package, ADR 0031) and drawing PDF
(Cairo). No GTK imports."""

import logging, datetime, os, re, shutil, tempfile
import cairo

# local files import
from ..core import constants, fonts, style
from . import networkgraphs
from .pdf import render_report_pdf
# Report rendering lives in the report package (ADR 0031); the helpers stay
# importable from here
from .document import export_report, report_environment, report_url_fetcher

# Get logger object
log = logging.getLogger(__name__)


def _write_page(text, filename):
    with open(filename, 'w', encoding='utf-8') as file:
        file.write(text)

def export_html_report(project, filename, call_at_exit=None):
    """Graph of the pandapower network with its tables (ADR 0067)"""
    _write_page(networkgraphs.power_page(project), filename)
    if call_at_exit:
        call_at_exit()

def export_earth_network(project, filename, call_at_exit=None):
    """Graph of the earth network with its impedances (ADR 0067)"""
    _write_page(networkgraphs.earth_page(project), filename)
    if call_at_exit:
        call_at_exit()

def export_element_graph(project, filename, call_at_exit=None):
    project.networkmodel.export_element_graph_html(filename)
    if call_at_exit:
        call_at_exit()
    
def export_json(project, filename, call_at_exit=None):
    project.powermodel.export_json(filename)
    if call_at_exit:
        call_at_exit()
    
def export_pdf_report(project, foldername, settings, call_at_exit=None, spec=None, report_fields=None):
    """Project report (report.html, report.css, report.pdf) in
    ``foldername`` (ADR 0031). ``spec`` and ``report_fields``: report
    definition and ``Reports`` page fields (default: the project's)"""
    export_report(project, foldername, settings, spec=spec, report_fields=report_fields)
    if call_at_exit:
        call_at_exit()

SVG_SIZE = re.compile(r'<svg\b[^>]*?\swidth="([0-9.]+)(?:px)?"[^>]*?\sheight="([0-9.]+)(?:px)?"')

def svg_document_size(svg):
    """Width and height (CSS pixels) of the root element of an SVG document
    whose root has numeric width and height attributes"""
    match = SVG_SIZE.match(svg.lstrip())
    if not match:
        raise ValueError('SVG document without a numeric width and height')
    width, height = float(match.group(1)), float(match.group(2))
    if not (0 < width <= 20000 and 0 < height <= 20000):
        raise ValueError('SVG document size out of range')
    return width, height

def export_svg_pdf(svg, filename_pdf):
    """Vector PDF of an SVG document (graph views of the desktop app): one
    page of the size of the SVG, rendered by WeasyPrint like the report
    graphs, with the restricted URL fetcher of the report (D10)."""
    width, height = svg_document_size(svg)
    folder = tempfile.mkdtemp(prefix='gelectrical-graph-')
    try:
        html_out = ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Graph</title></head>'
                    '<body>' + svg + '</body></html>')
        # Bundled fonts (the graph font may be one of them)
        css_out = fonts.css_font_faces() + (
            '@page { size: %.2fpx %.2fpx; margin: 0 } html, body { margin: 0; padding: 0 } '
            'svg { display: block }' % (width, height))
        filename_html = os.path.join(folder, 'graph.html')
        filename_css = os.path.join(folder, 'graph.css')
        with open(filename_html, 'w', encoding='utf-8') as file:
            file.write(html_out)
        with open(filename_css, 'w', encoding='utf-8') as file:
            file.write(css_out)
        render_report_pdf(html_out, css_out, folder, filename_html, filename_css, filename_pdf,
                          url_fetcher_factory=report_url_fetcher)
        log.info('export_svg_pdf - graph exported - ' + filename_pdf)
    finally:
        shutil.rmtree(folder, ignore_errors=True)

def export_drawing(project, filename, call_at_exit=None):
    surface = cairo.PDFSurface(filename, 0, 0)
    proj_fields = project.get_project_fields()
    surface.set_metadata(cairo.PDFMetadata.TITLE, proj_fields['project_name']['value'])
    surface.set_metadata(cairo.PDFMetadata.AUTHOR, proj_fields['drawing_field_approved']['value'])
    surface.set_metadata(cairo.PDFMetadata.SUBJECT, 'Electrical Schematic Drawing')
    surface.set_metadata(cairo.PDFMetadata.CREATOR, constants.PROGRAM_NAME + ' v' + constants.PROGRAM_VER)
    surface.set_metadata(cairo.PDFMetadata.CREATE_DATE, datetime.datetime.now().astimezone().replace(microsecond=0).isoformat())
    surface.set_metadata(cairo.PDFMetadata.MOD_DATE, datetime.datetime.now().astimezone().replace(microsecond=0).isoformat())
    context = cairo.Context(surface)
    # If dark mode, load correct values while drawing
    dark_mode = style.check_dark_mode()
    if dark_mode:
        style.reset_dark_mode_drawing_values()
    for drawing_model in project.drawing_models:
        surface.set_size(drawing_model.fields['page_width']['value'], drawing_model.fields['page_height']['value'])
        drawing_model.export_drawing(context)
        surface.show_page()
    # If dark mode, restore original values
    if dark_mode:
        style.set_dark_mode_drawing_values()  
    surface.finish()
    if call_at_exit:
        call_at_exit()
    
def print_drawing(project, context, page_nr):
    if page_nr < len(project.drawing_models):
        drawing_model = project.drawing_models[page_nr]
        drawing_model.export_drawing(context)
