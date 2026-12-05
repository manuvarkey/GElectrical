#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# boq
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

"""Bill of quantities tables of the project report (moved from
``export_pdf_report``, ADR 0031): lines, loads, switches and nodes. The
table contents are unchanged."""

import math

from ...core import constants
from ..tables import elements_to_table


def boq_tables(element_lines, element_loads, element_switches, element_nodes):
    """HTML tables and captions (``{key: html}``, ``{key: caption}``) of
    the bill of quantities, in report order"""
    boq_tables = dict()
    boq_captions = dict()
    E = constants.ELEMENT_FIELD
    R = constants.ELEMENT_RESULT
    P = constants.ELEMENT_PLACEHOLDER
    # Lines
    if element_lines:
        col_codes = ['ref', 'name', 'designation', 'type', 'parallel', 'length_km', 'max_i_ka', 'df', 'in_service', 'loading_percent_max', 'pl_mw_max', 'pl_perc_max']
        col_captions = ['Reference', 'Name', 'Designation', 'Type', '# Parallel Lines',  'Length', 'Imax', 'Derating Factor', 'In Service ?', '% Loading', 'P loss', '% P loss']
        code_sources = [E,E,E,E,E,E,E,E,E,R,R,R]
        table = elements_to_table(element_lines, col_codes, col_captions, code_sources, 'boq_lines',
                                    show_element_class=True, sum_cols=[10])
        boq_tables['boq_lines'] = table
        boq_captions['boq_lines'] = 'Lines'
    # Loads
    if element_loads:

        def modifyfunc_load(table):
            table['Rated power'][0] = 'kVA'
            table['Sa'][0] = 'kVA'
            table['Sb'][0] = 'kVA'
            table['Sc'][0] = 'kVA'
            for slno, element in enumerate(element_loads):
                scaling = element.fields['scaling']['value']
                if element.code in ('element_load','element_async_motor_3ph'):
                    s_kva = round(element.fields['sn_kva']['value']*scaling, 4)
                    pf = str(round(element.fields['cos_phi']['value'], 2)) + (' lag' if element.fields['mode']['value'] else ' lead')
                else:
                    fields = element.get_power_model('')[0][2]
                    p_a_kw = round(fields['p_a_mw']*1000*scaling, 4)
                    p_b_kw = round(fields['p_b_mw']*1000*scaling, 4)
                    p_c_kw = round(fields['p_c_mw']*1000*scaling, 4)
                    q_a_kvar = round(fields['q_a_mvar']*1000*scaling, 4)
                    q_b_kvar = round(fields['q_b_mvar']*1000*scaling, 4)
                    q_c_kvar = round(fields['q_c_mvar']*1000*scaling, 4)
                    p_kw = p_a_kw + p_b_kw + p_c_kw
                    q_kvar = q_a_kvar + q_b_kvar + q_c_kvar
                    table['Sa'][slno+1] = str(p_a_kw) + '+j' + str(q_a_kvar)
                    table['Sb'][slno+1] = str(p_b_kw) + '+j' + str(q_b_kvar)
                    table['Sc'][slno+1] = str(p_c_kw) + '+j' + str(q_c_kvar)
                    s_kva = round(math.sqrt(p_kw**2 + q_kvar**2), 4)
                    pf = str(round((p_kw/s_kva),2)) + (' lag' if q_kvar > 0 else ' lead')
                table['Rated power'][slno+1] = str(s_kva)
                table['PF'][slno+1] = pf
                
        col_codes = ['ref', 'name', 'sn_kva', 'cos_phi', 'sa', 'sb', 'sc', 'in_service', 'load_profile']
        col_captions = ['Reference', 'Name', 'Rated power', 'PF', 'Sa', 'Sb', 'Sc', 'In Service ?', 'Load Profile']
        code_sources = [E,E,P,P,P,P,P,E,E]
        table = elements_to_table(element_loads, col_codes, col_captions, code_sources, 'boq_loads',
                                    show_element_class=True, modifyfunc=modifyfunc_load, sum_cols=[2])
        boq_tables['element_loads'] = table
        boq_captions['element_loads'] = 'Loads'
    # Switches
    if element_switches:

        def modifyfunc_switch(table):
            for slno, element in enumerate(element_switches):
                if table['Line protection curve'][slno+1] == 'None':
                    table['Line protection curve'][slno+1] = ''
                if table['Ground protection curve'][slno+1] == 'None':
                    table['Ground protection curve'][slno+1] = ''

        col_codes = ['ref', 'name', 'type', 'subtype', 'poles', 'Un', 'In', 
                    'prot_curve_type', 'prot_0_curve_type', 'closed']
        col_captions = ['Reference', 'Name', 'Type', 'Sub type', 'Poles', 'Un', 'In',
                        'Line protection curve', 'Ground protection curve', 'Closed']
        code_sources = [E,E,E,E,E,E,E,E,E,E]
        table = elements_to_table(element_switches, col_codes, col_captions, code_sources, 'boq_switches',
                                    show_element_class=False, modifyfunc=modifyfunc_switch)
        boq_tables['element_switches'] = table
        boq_captions['element_switches'] = 'Switches'
    # Nodes
    if element_nodes:
        nodes_sorted_by_name = [element_nodes[x] for x in sorted(element_nodes.keys())]
        col_codes = ['ref', 'vn_kv', 'delv_perc_max', 'ikss_ka_3ph_max', 'ikss_ka_3ph_min', 'ipss_ka_3ph_max', 'ikss_ka_1ph_max', 'ikss_ka_1ph_min']
        col_captions = ['Node ID', 'Vn', 'ΔV', 'Isc (sym, max)', 'Isc (sym, min)', 'Isc (pk, max)', 'Isc (L-G, max)', 'Isc (L-G, min)']
        code_sources = [E,R,R,R,R,R,R,R]
        table = elements_to_table(nodes_sorted_by_name, col_codes, col_captions, code_sources, 'boq_nodes',
                                    show_slno=False, show_element_class=False)
        boq_tables['element_nodes'] = table
        boq_captions['element_nodes'] = 'Nodes'
    return boq_tables, boq_captions
