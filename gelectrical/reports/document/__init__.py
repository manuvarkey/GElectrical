#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# document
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

"""Project report (ADR 0031), modelled on the GEstimator report module:

* :mod:`.specification`: the versioned report definition (cover fields,
  paper, ordered sections) and its validation;
* :mod:`.reading`: a definition stored in a file, also by a newer version;
* :mod:`.datasets` and :mod:`.boq`: data of the sections read from the
  project;
* :mod:`.render`: section views and HTML/CSS through the Jinja2 templates;
* :mod:`.publish`: writing HTML, CSS and PDF into the export folder.

Headless: no GTK, Tauri or application imports."""

from .specification import (ReportSpec, ReportSpecError, Section, Signature, BoqTable,
                            KINDS, KIND_LABELS, LEGACY_FIELDS, REPEATABLE_KINDS, PAPERS, ORIENTATIONS,
                            DEFAULT_TITLES, DEFAULT_ORIENTATION, MAX_SECTIONS, MAX_SIGNATURES)
from .reading import read_stored, stored_value
from .render import render_report, report_environment, report_url_fetcher, project_report_spec
from .publish import export_report
