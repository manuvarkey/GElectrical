#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Web pages of the network graphs (ADR 0067, 0069), through the Jinja2 template
``templates/graph/page.html``.

A page needs no other file and no internet connection: style, script, drawing
and data are all in it. The drawings come from :mod:`.powerdiagram` and
:mod:`.earthdiagram`."""

from markupsafe import Markup

from .document import report_environment

CHECK_LABELS = {'warning': 'Check:', 'info': 'Note:'}


def _asset(environment, name):
    """Text of our own style or script file, put into the page as it is"""
    return Markup(environment.loader.get_source(environment, 'graph/' + name)[0])


def page(graph, drawing, legend, checks, tables=(), tables_title='', styles=()):
    """The HTML document of a graph.

    ``graph`` gives ``title``, ``note`` and ``items``: each item has a
    ``title`` and the ``details`` of its tooltip. ``drawing`` is a
    :class:`.svgparts.Drawing`, ``legend`` its ``[(heading, [(SVG, caption)])]``,
    ``checks`` the ``[(level, text)]`` of :mod:`.networkchecks`, ``tables`` the
    data frames below the drawing as ``[(name, frame)]``. ``styles`` names more
    files of ``templates/graph``."""
    environment = report_environment()
    # Tooltips by the number of the item (``data-item`` in the drawing)
    details = [[item.title, [[heading, [[str(name), str(value)] for name, value in rows]]
                             for heading, rows in item.details if rows]] for item in graph.items.values()]
    return environment.get_template('graph/page.html').render(
        graph=graph, drawing=drawing, body=Markup(drawing.body), details=details,
        legend=[(heading, [(Markup(sign), text) for sign, text in entries]) for heading, entries in legend if entries],
        checks=[(level, CHECK_LABELS[level], text) for level, text in checks],
        tables=[(name, ['index', *frame.columns], frame.itertuples(name=None)) for name, frame in tables],
        tables_title=tables_title, styles=[_asset(environment, name) for name in ('graph.css', *styles)],
        script=_asset(environment, 'graph.js'))
