#  
#  Copyright 2019 Manu Varkey <manuvarkey@gmail.com>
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
# 

import os

# local files import
from ..core import constants
from ..core.equipment import BusbarData
from ..core.paths import abs_path
from ..core.fields import BUSBAR_NETWORK_CODE, busbar_earthing_field, busbar_network_fields
from .element import ElementModel


class BusBar(ElementModel):
    
    code = 'element_busbar'
    name = 'Bus Bar'
    group = 'Components'
    icon = abs_path('icons', 'busbar.svg')
    tooltip = """<b>Bus</b>

Busses are the nodes of the network that all other elements connect to. Number of connections to the bus can be modified as per requirement.

For powerflow with diversity analysis, the diversity factors are defined at bus elements.
"""


    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = []
        self.text_model = []
        self.schem_model = []
        self.fields = {'ref':     self.get_field_dict('str', 'Reference', '', 'B?'),
                       'In':      self.get_field_dict('int', 'In', 'A', 200),
                       'Isc':     self.get_field_dict('float', 'Isc', 'kA', 16),
                       'n_top':   self.get_field_dict('int', '#P(T)', '', 1, status_floating=True, status_enable=True, max_chars=2),
                       'n_btm':   self.get_field_dict('int', '#P(B)', '', 3, status_floating=True, status_enable=True, max_chars=2),
                       'width':   self.get_field_dict('int', 'Bay Width', 'pt', 12),
                       'DF':      self.get_field_dict('float', 'DF', '', 1),}
        # Earthing group: system override and earth electrode, a network of
        # the project's earth network list (ADR 0043, 0047). Older files are
        # migrated (persistence/migrations.py).
        self.fields['head_earthing'] = self.get_field_dict('heading', 'Earthing', '', '', status_inactivate=False)
        self.fields['earthing_system'] = busbar_earthing_field()
        self.fields.update(busbar_network_fields())
        self.fields['n_pe_joined'] = self.get_field_dict('bool', 'N and PE joined here', '', False, status_inactivate=False)
        self.widths = []
        # Set parameters
        self.set_model_from_param()
        self.assign_tootltips()
    
    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        self.set_model_from_param()
        
    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        nodes = ((p0, ports),)
        return nodes
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        return (BusbarData(name=self.fields['ref']['value'], n_pe_joined=self.fields['n_pe_joined']['value']),)
        
    # Private functions
    
    def set_model_from_param(self):
        width = self.fields['width']['value']
        self.ports = []
        self.widths = [width]*(max(self.fields['n_top']['value'], self.fields['n_btm']['value']) - 1)
        bus_width = sum(self.widths)
        max_num_ports = max(self.fields['n_top']['value'], self.fields['n_btm']['value'])
        # Draw bus 
        self.schem_model = [['LINE',(1,2),(1+bus_width,2), [],'thicker']]
        # Add top ports
        min_num_port = int((max_num_ports-self.fields['n_top']['value'])/2)
        max_num_port = min_num_port + self.fields['n_top']['value']
        for i in range(min_num_port, max_num_port):
            x = 1 + sum(self.widths[0:i])
            self.ports.append([x, 0])
            self.schem_model.append(['LINE',(x,0),(x,2), []])
        # Add bottom ports
        min_num_port = int((max_num_ports-self.fields['n_btm']['value'])/2)
        max_num_port = min_num_port + self.fields['n_btm']['value']
        for i in range(min_num_port, max_num_port):
            x = 1 + sum(self.widths[0:i])
            self.ports.append([x, 4])
            self.schem_model.append(['LINE',(x,2),(x,4), []])
        # Set text model
        special_fields_str_parts = []
        if self.fields['DF']['value'] != 1:
            special_fields_str_parts.append("DF=${DF}")
        if self.fields['earthing_system']['value'] != constants.EARTHING_INHERIT:
            special_fields_str_parts.append(str(self.fields['earthing_system']['value']).replace('$', ''))
        # Resistance of the electrode's network, from the selection list
        # that the project sets (name, R); an ideal earth shows no value
        network = self.fields[BUSBAR_NETWORK_CODE]
        choice = (network['selection_list'] or {}).get(network['value'])
        if network['value'] and choice and choice[1]:
            special_fields_str_parts.append('Rg=%gΩ' % choice[1])
        special_fields_str = ", ".join(special_fields_str_parts)
        self.text_model = [[(bus_width+2,0.5), "${ref}", True],
                           [(bus_width+2,None), "${'%g'%(In)}A, ${'%g'%(Isc)}kA", True],
                           [(bus_width+2,None), special_fields_str, True],]
                           
