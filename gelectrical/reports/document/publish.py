#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# publish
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

"""Writing the project report into a folder (ADR 0031). The report is
rendered in a scratch folder next to the destination; ``report.html``,
``report.css`` and ``report.pdf`` replace the files in the folder only
after the PDF has been rendered, so a failed export leaves an earlier
report intact."""

import logging, os, shutil, tempfile

from ..pdf import render_report_pdf
from .render import render_report, report_url_fetcher

log = logging.getLogger(__name__)

REPORT_FILES = ('report.html', 'report.css', 'report.pdf')


def export_report(project, folder, options, spec=None, report_fields=None):
    """Render the report of ``project`` into ``folder`` (HTML, CSS, PDF);
    arguments as :func:`.render.render_report`"""
    html_out, css_out = render_report(project, options, spec, report_fields=report_fields)
    scratch = tempfile.mkdtemp(prefix='.report-', dir=folder)
    try:
        html_file, css_file, pdf_file = (os.path.join(scratch, name) for name in REPORT_FILES)
        with open(html_file, 'w', encoding='utf-8') as fp:
            fp.write(html_out)
        with open(css_file, 'w', encoding='utf-8') as fp:
            fp.write(css_out)
        # WeasyPrint Python package or, on Windows packaged builds, the
        # WeasyPrint executable (ADR 0016)
        render_report_pdf(html_out, css_out, scratch, html_file, css_file, pdf_file,
                          url_fetcher_factory=report_url_fetcher)
        for name in REPORT_FILES:
            os.replace(os.path.join(scratch, name), os.path.join(folder, name))
        log.info('export_report - report exported - ' + folder)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
