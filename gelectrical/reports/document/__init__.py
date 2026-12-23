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
* :mod:`.sections`: the kinds of section, each with its content;
* :mod:`.context`: what a section may read;
* :mod:`.content` and :mod:`.formatting`: the content blocks of a section and
  the text of their values;
* :mod:`.render`: HTML/CSS of the blocks through the Jinja2 templates;
* :mod:`.publish`: writing HTML, CSS and PDF into the export folder.

Headless: no GTK, Tauri or application imports."""

from .sections import REGISTRY
from .specification import (ReportSpec, ReportSpecError, new_report, Section, Signature, BoqTable, FIXED_KINDS, REPEATABLE_KINDS,
                            PAPERS, ORIENTATIONS, MAX_SECTIONS, MAX_SIGNATURES)
from .reading import read_stored, stored_value
from .render import render_report, report_environment, report_url_fetcher, project_report_spec
from .publish import export_report
