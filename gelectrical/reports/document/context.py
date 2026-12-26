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
from dataclasses import dataclass, replace
from importlib import metadata
from types import MappingProxyType

from ... import __version__
from ...core import constants
from ...core.logo import logo_data
from ...model import resultoverlay
from .content import Cell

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


# State of a value of the results overlay -> status of its cell
STATUS = {resultoverlay.OVER: 'failed', resultoverlay.NEAR: 'warning', resultoverlay.OK: 'passed',
          resultoverlay.UNKNOWN: 'not_checked'}


@dataclass(frozen=True)
class ReportContext:
    info: ProjectInfo
    elements: MappingProxyType     # element key -> element, in sheet order
    sheets: tuple                  # drawing models
    network: object                # NetworkModel with the nodes and the graph
    earthing: object               # EarthingModel on the network
    load_profiles: MappingProxyType
    earth_networks: MappingProxyType   # uid -> stored earth network
    earth_links: MappingProxyType      # uid -> stored earth link
    designs: MappingProxyType      # data of the design modules (ADR 0080)
    settings: MappingProxyType     # project fields: {page: fields}
    run: Run
    analysis: object = None        # AnalysisContext of the results, or None
    preview: bool = False
    paper: str = 'A4'
    graph_font: tuple = None       # (family, size) of graphs

    @classmethod
    def of_project(cls, project, options, graph_font=None, preview=False, paper='A4'):
        """``options``: analysis options of the run (``powerflow``,
        ``sc_sym``, ``sc_gf``); none of them set: no results"""
        from ...model.earthing import EarthingModel
        from ...model.networkmodel import NetworkModel
        settings = project.get_project_fields(full=True)
        # Step 1: a network model of its own lists the elements, with the node
        # elements that the analysis added. The one of the project is not
        # touched, as an export may be reading it.
        network = NetworkModel(project)
        network.setup_base_elements()
        elements = network.base_elements
        # Step 2: connections from the analysis, or from the drawing without one
        analysed = bool(options.get('powerflow') or options.get('sc_sym') or options.get('sc_gf'))
        analysis = project.analysis if analysed else None
        if analysis is not None:
            network, earthing = analysis.network, analysis.earthing
        else:
            network.setup_global_nodes()
            network.build_graph_model()
            earthing = EarthingModel(network, settings)
        return cls(info=project_info(project),
                   elements=MappingProxyType(elements),
                   sheets=tuple(project.drawing_models), network=network, earthing=earthing,
                   load_profiles=MappingProxyType(project.loadprofiles),
                   earth_networks=MappingProxyType(project.earth_networks),
                   earth_links=MappingProxyType(project.earth_links),
                   designs=MappingProxyType(project.designs),
                   settings=MappingProxyType(settings),
                   run=Run(MappingProxyType(dict(options)), _solver_version()),
                   analysis=analysis, preview=preview, paper=paper, graph_font=graph_font)

    @property
    def rules_settings(self):
        """Fields of the *Rules Check* page"""
        return self.settings['Rules Check']

    @property
    def node_results(self):
        """``{node: result fields}`` of the analysis"""
        powermodel = self.analysis.powermodel if self.analysis is not None else None
        return powermodel.results.node_results if powermodel is not None else {}

    def node_value(self, gnode, code):
        """A result of a node, None without it"""
        return (self.node_results.get(gnode, {}).get(code) or {}).get('value')

    @property
    def rule_results(self):
        """Results of the rules check sorted by rule (``ruleinfo.RuleResult``),
        None if it was not run on these results"""
        return self.analysis.rule_results if self.analysis is not None else None

    def overlay(self, overlay_id):
        """A result of the results overlay (:class:`gelectrical.model.resultoverlay.Overlay`)"""
        return resultoverlay.overlays(self.analysis.network, self.node_results, self.rules_settings,
                                      self.rule_results, only=(overlay_id,))[0]

    def limit(self, overlay_id):
        """Limit of a result that has one limit for all, as in the overlay"""
        return resultoverlay.fixed_limit(overlay_id, self.rules_settings)

    def place(self, overlay, key):
        """Name of the node or element of a value of an overlay"""
        return 'Node %s' % key if overlay.over == resultoverlay.NODE else reference(self.elements[key])

    def elements_of(self, codes):
        """Elements of the given codes in sheet order"""
        return [element for element in self.elements.values() if element.code in codes]


def reference(element):
    return element.fields['ref']['value']


def caption(element):
    """Name of an element in headings"""
    return '%s - %s' % (reference(element), element.name)


def result(element, code):
    """A result of an element, None without it"""
    return (element.res_fields.get(code) or {}).get('value')


def judged(value, limit, **options):
    """:class:`.content.Cell` of a value with its state against a limit, None
    without a value"""
    if value is None:
        return None
    cell = Cell(value, **options)
    if limit is None:
        return cell
    return replace(cell, status=STATUS[resultoverlay.limit_state(float(value), float(limit))])
