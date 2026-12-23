#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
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

"""What a report section may read (ADR 0070 D3).

:class:`ReportContext` is made once for a report. A section reads from it and
changes nothing: the analysed project is shared with the other exports."""

import datetime
from collections import namedtuple
from dataclasses import dataclass
from importlib import metadata
from types import MappingProxyType

from ... import __version__
from ...core import constants
from ...core.logo import logo_data
from ...model import resultoverlay

ProjectInfo = namedtuple('ProjectInfo', 'name approved department created address language logo program_version '
                                        'generated')


def project_info(project):
    """Document metadata and cover fields of the project *Information* page"""
    fields = project.get_project_fields()
    # The logo is checked again, as a file may be edited by hand
    logo_field = fields.get('drawing_field_logo')
    try:
        logo = logo_data(logo_field['value']) if logo_field else ''
    except ValueError:
        logo = ''
    return ProjectInfo(name=fields['project_name']['value'],
                       approved=fields['drawing_field_approved']['value'],
                       department=fields['drawing_field_dept']['value'],
                       created=fields['drawing_field_created']['value'],
                       address=fields['drawing_field_address']['value'],
                       language=fields['drawing_field_lang']['value'],
                       logo=logo,
                       program_version='v' + __version__,
                       generated=datetime.datetime.now().astimezone().replace(microsecond=0))


@dataclass(frozen=True)
class Run:
    """How the results were calculated. ``options``: analysis options"""
    options: MappingProxyType
    solver_version: str


def _solver_version():
    """Version of pandapower, from its package data where there is some"""
    try:
        return metadata.version('pandapower')
    except metadata.PackageNotFoundError:
        # The packaged program may have no package data
        import pandapower
        return pandapower.__version__


@dataclass(frozen=True)
class ReportContext:
    info: ProjectInfo
    elements: MappingProxyType     # element key -> element, in sheet order
    load_profiles: MappingProxyType
    simulation: MappingProxyType   # fields of the *Simulation* page
    rules_settings: MappingProxyType   # fields of the *Rules Check* page
    run: Run
    analysis: object = None        # AnalysisContext of the results, or None
    analysed: bool = False         # results of a finished analysis are there
    preview: bool = False
    graph_font: tuple = None       # (family, size) of graphs
    graphs_in_tables: bool = False

    @classmethod
    def of_project(cls, project, options, graph_font=None, graphs_in_tables=False, preview=False):
        """``options``: analysis options of the run (``powerflow``,
        ``sc_sym``, ``sc_gf``); none of them set: no results"""
        # A network model of its own lists the elements. The one of the project
        # is not touched, as an export may be reading it.
        from ...model.networkmodel import NetworkModel
        network = NetworkModel(project)
        network.setup_base_elements()
        analysed = bool(options.get('powerflow') or options.get('sc_sym') or options.get('sc_gf'))
        return cls(info=project_info(project),
                   elements=MappingProxyType(network.base_elements),
                   load_profiles=MappingProxyType(project.loadprofiles),
                   simulation=MappingProxyType(project.get_project_fields(page='Simulation')),
                   rules_settings=MappingProxyType(project.get_project_fields(page='Rules Check')),
                   run=Run(MappingProxyType(dict(options)), _solver_version()),
                   analysis=project.analysis if analysed else None,
                   analysed=analysed, preview=preview, graph_font=graph_font, graphs_in_tables=graphs_in_tables)

    @property
    def table_graph_font(self):
        """Font of the graphs in element and result tables, None without graphs"""
        return self.graph_font if self.graphs_in_tables else None

    @property
    def rule_results(self):
        """Results of the rules check sorted by rule (``ruleinfo.RuleResult``),
        None if it was not run on these results"""
        return self.analysis.rule_results if self.analysis is not None else None

    def overlay(self, quantity_id, codes=()):
        """``(quantity, [(place, entry), ...])`` of a quantity of the results
        overlay (:mod:`gelectrical.model.resultoverlay`), with the name of the
        node or element of each value. ``codes``: only these element codes"""
        quantity = next(item for item in resultoverlay.QUANTITIES if item.id == quantity_id)
        powermodel = self.analysis.powermodel if self.analysis is not None else None
        if powermodel is None:
            return quantity, []
        found = resultoverlay.overlay_values(quantity, self.analysis.network, powermodel.node_results,
                                             self.rules_settings)
        return quantity, [('Node %s' % key if quantity.over == resultoverlay.NODE else reference(self.elements[key]),
                           entry) for key, entry in found.items() if not codes or self.elements[key].code in codes]

    def elements_of(self, codes):
        """Elements of the given codes in sheet order"""
        return [element for element in self.elements.values() if element.code in codes]


def reference(element):
    return element.fields['ref']['value']


def caption(element):
    """Name of an element in headings"""
    return '%s - %s' % (reference(element), element.name)
