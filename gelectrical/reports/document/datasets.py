#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# datasets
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

"""Data of the project report sections (moved from ``export_pdf_report``,
ADR 0031): document variables, element tables, load profile graphs and
analysis results. Reads the project; never changes engineering state."""

import copy, datetime

from markupsafe import Markup, escape

from ...core import constants
from ...core.logo import logo_data
from ...core.fields import get_field_dict
from ..tables import fields_to_table
from ...model.shortcircuitdata import prospective_i2t, prospective_peak_ka


def now_iso():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def general_variables(project):
    """Document metadata and cover fields (and logo) of the project ``Information`` page"""
    project_settings = project.get_project_fields()
    created = now_iso()
    # Logo of the Information page, checked again (a file may be edited by hand)
    logo_field = project_settings.get('drawing_field_logo')
    try:
        logo = logo_data(logo_field['value']) if logo_field else ''
    except ValueError:
        logo = ''
    return {'program_version': 'v' + constants.PROGRAM_VER,
            'project_name': project_settings['project_name']['value'],
            'drawing_field_approved': project_settings['drawing_field_approved']['value'],
            'drawing_field_dept': project_settings['drawing_field_dept']['value'],
            'drawing_field_created': project_settings['drawing_field_created']['value'],
            'drawing_field_address': escape(project_settings['drawing_field_address']['value']).replace('\n', Markup('</br>')),
            'logo': logo,
            'doc_title': project_settings['project_name']['value'],
            'doc_author': project_settings['drawing_field_approved']['value'],
            'doc_subject': "Project Report",
            'doc_lang': project_settings['drawing_field_lang']['value'],
            'doc_creator': constants.PROGRAM_NAME + ' v' + constants.PROGRAM_VER,
            'doc_create_date': created,
            'doc_mod_date': created}


class ElementData:
    """Elements of the project grouped for the report sections"""

    def __init__(self, project, export_elements, graphs):
        """``graphs``: ``(family, size)`` of graphs in the element tables
        (``None``: no graphs)"""
        self.captions = dict()
        self.tables = dict()
        self.lines = []
        self.loads = []
        self.switches = []
        self.nodes = dict()
        self.loadprofiles_used = set()
        refs = dict()
        # Without an analysis model (preview of the document) a local one
        # lists the elements; the project is not changed
        network = project.networkmodel
        if network is None:
            from ...model.networkmodel import NetworkModel
            network = NetworkModel(project)
        network.setup_base_elements()
        base_elements = network.base_elements
        # First pass add all required elements
        for key, model in base_elements.items():
            if 'ref' in model.fields and model.code not in constants.NON_ELEMENT_CODES:
                self.captions[key] = model.fields['ref']['value'] + ' - ' + model.name
                refs[key] = model.fields['ref']['value']
                if export_elements:
                    self.tables[key] = fields_to_table(model.report_fields(), insert_graph=bool(graphs),
                                                       graph_font=graphs)
            if model.code in constants.LINE_ELEMENT_CODES:
                self.lines.append(model)
            if model.code in constants.LOAD_ELEMENT_CODES:
                self.loads.append(model)
            if model.code in constants.SWITCH_ELEMENT_CODES:
                self.switches.append(model)
            if model.code in constants.DISPLAY_ELEMENT_CODES:
                self.nodes[int(model.fields['ref']['value'])] = model
            if model.code in constants.LOADPROFILE_CODES and model.fields['load_profile']['value'] in project.loadprofiles:
                self.loadprofiles_used.add(model.fields['load_profile']['value'])
        # Second pass for adding assembly details
        for key, model in base_elements.items():
            if model.code == 'element_assembly':
                assembly_fields = copy.deepcopy(model.fields)
                # Children codes are lists in documents loaded from files
                children = [tuple(code) for code in model.children_codes]
                children_list = [refs[code] for code in children if code in refs]
                assembly_fields['children'] = get_field_dict('str', 'Sub-elements', '', ', '.join(children_list),
                                                             status_inactivate=False)
                self.captions[key] = model.fields['ref']['value'] + ' - ' + model.name
                refs[key] = model.fields['ref']['value']
                if export_elements:
                    self.tables[key] = fields_to_table(assembly_fields, insert_graph=bool(graphs), graph_font=graphs)
        # Sort by reference
        self.captions = dict(sorted(self.captions.items(), key=lambda item: item[1]))
        if export_elements:
            self.tables = {key: Markup(self.tables[key]) for key in self.captions}


def loadprofile_graphs(project, used, font=None):
    """Captions and embedded graphs (``{key: caption}``, ``{key: html}``)
    of the load profiles used by elements, sorted by caption"""
    captions = {key: project.loadprofiles[key][0] for key in used}
    captions = dict(sorted(captions.items(), key=lambda item: item[1]))
    images = dict()
    xlim = constants.GRAPH_LOAD_TIME_LIMITS
    ylim = constants.GRAPH_LOAD_CURRENT_LIMITS
    from ..graph import GraphImage
    for caption in captions:
        _title, graph_model = project.loadprofiles[caption]
        graph_image = GraphImage(xlim, ylim, '', 'Time (Hr)', 'Diversity Factor', graph_params={}, font=font)
        graph_image.add_plots(graph_model)
        images[caption] = Markup(graph_image.get_embedded_html_image(figsize=(500, 175)))
    return captions, images


def analysis_options_table(project):
    return Markup(fields_to_table(project.get_project_fields(page='Simulation')))


EARTHING_ASSUMPTIONS = (
    'Disconnection time limits per IEC 60364-4-41 Table 41.1 (230 V row applied up to U0 = 253 V); '
    'circuits above 1 kV use the maximum disconnection time. IT first-fault current: capacitance to earth '
    'of the lines (C0g, or the operating capacitance C where C0g is not given, which overestimates the '
    'fault current) plus the additional leakage capacitance of the sources; equipment leakage is included '
    'only through that value.')


def earthing_zones_table(project):
    """Earthing zones of the last analysis (ADR 0037): HTML table, or None"""
    import html
    networkmodel = project.networkmodel
    earthing = networkmodel.earthing if networkmodel is not None else None
    if earthing is None or not earthing.zones:
        return None
    rows = []
    for zone in earthing.zones:
        if not zone['anchors']:
            continue
        sources = [networkmodel.base_elements[ekey] for ekey in sorted(set(anchor.ekey for anchor in zone['anchors']))]
        refs = ', '.join(source.fields['ref']['value'] for source in sources)
        system = zone['system'] + (' (sources differ)' if zone['conflict'] else '')
        if zone['system'] == 'IT':
            imd = 'Yes' if any(source.fields['imd_provided']['value'] for source in sources) else 'No'
            c_leak = '%g' % sum(source.fields['it_c_leak_uf']['value'] or 0 for source in sources)
        else:
            imd, c_leak = '-', '-'
        rows.append((len(rows) + 1, system, refs, imd, c_leak))
    if not rows:
        return None
    head = ''.join('<th>%s</th>' % html.escape(h) for h in
                   ('Sl.No.', 'Earthing system', 'Sources', 'IMD', 'Additional leakage capacitance (uF)'))
    body = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % html.escape(str(v)) for v in row) for row in rows)
    return Markup('<table class="dataframe"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (head, body))


def selectivity_table(project):
    """Selectivity of each protection device with its upstream device (ADR
    0059): HTML table, or None"""
    import html
    networkmodel = project.networkmodel
    data = getattr(networkmodel, 'protection_data', None) if networkmodel is not None else None
    if data is None:
        return None
    rows = []
    for ekey, element in networkmodel.base_elements.items():
        if element.code not in constants.PROTECTION_ELEMENT_CODES:
            continue
        result = data.selectivity(ekey)
        if result is None:
            continue
        upstream = networkmodel.base_elements.get(result.upstream)
        method = result.method if not result.note else '%s, %s' % (result.method, result.note)
        # Prospective (non-limiting) values at Ik max, for reference (ADR 0059
        # addendum A1): peak n x sqrt 2 x Ik, I2t = Ik2 x 0.01 s
        ik_ka = result.ik_max_a/1000
        ik_min = data.ik_min(ekey)
        rows.append((element.fields['ref']['value'], upstream.fields['ref']['value'] if upstream else '-',
                     '%.2f' % ik_ka, '-' if ik_min is None else '%.2f' % ik_min,
                     '%.2f' % prospective_peak_ka(ik_ka), '{:,.0f}'.format(prospective_i2t(ik_ka)),
                     '%.2f' % (result.is_a/1000), method, result.result))
    if not rows:
        return None
    rows.sort(key=lambda row: row[0])
    head = ''.join('<th>%s</th>' % html.escape(h) for h in
                   ('Sl.No.', 'Device', 'Upstream device', 'Ik max (kA)', 'Ik min (kA)',
                    'Prospective peak (kA)', 'Prospective I²t (A²s)', 'Is (kA)', 'Is from', 'Selectivity'))
    body = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % html.escape(str(v)) for v in (number, *row))
                   for number, row in enumerate(rows, 1))
    return Markup('<table class="dataframe"><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (head, body))


SELECTIVITY_NOTE = ('Is is the largest fault current at which a device opens and the protection device above it '
                    'stays closed. Selectivity is total when Is is at least Ik max, the largest fault at the '
                    'device (capped at its breaking capacity), partial otherwise. Ik min is the lowest fault in '
                    'the circuit the device protects, line to line or line to earth as the earthing allows. Is '
                    'comes from the trip curves, or above the instantaneous trip of the upstream device from the '
                    'let-through energy (upstream fuse), the cut-off peak (upstream breaker) or the short-time '
                    'withstand Icw, where the devices have that data. The prospective peak (n × √2 × Ik max, IEC '
                    '60947-2) and I²t (Ik max² × 0.01 s) are what the fault would let through with no limiting '
                    'device; no let-through value used in the checks exceeds them.')


def analysis_results(project, graphs):
    """Captions and result tables of the elements with results, sorted by
    caption"""
    captions = dict()
    tables = dict()
    for key, model in project.networkmodel.base_elements.items():
        if 'ref' in model.fields and (model.code not in constants.REFERENCE_CODES) and (model.code != 'element_assembly'):
            if model.res_fields:
                tables[str(key) + '_res'] = fields_to_table(model.res_fields, insert_graph=bool(graphs), graph_font=graphs)
                captions[str(key) + '_res'] = model.fields['ref']['value'] + ' - ' + model.name
    captions = dict(sorted(captions.items(), key=lambda item: item[1]))
    return captions, {key: Markup(tables[key]) for key in captions}
