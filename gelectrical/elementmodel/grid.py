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
from ..core import constants, style
from ..core.paths import abs_path
from ..core.fields import earthing_source_fields, grid_neutral_fields
from .element import ElementModel


class Grid(ElementModel):
    
    code = 'element_grid'
    name = 'External Grid'
    group = 'Sources'
    icon = abs_path('icons', 'grid.svg')
    tooltip = """<b>External Grid</b>

Creates an external grid connection.

External grids represent the higher level power grid connection and are modelled as the slack bus in the power flow calculation.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 6]]
        self.fields = {'ref':     self.get_field_dict('str', 'Reference', '', 'G?'),
                       'name':     self.get_field_dict('str', 'Name', '', 'EXTERNAL GRID'),
                       'vm_pu':    self.get_field_dict('float', 'Vm', 'pu', 1),
                       'va_degree':    self.get_field_dict('float', 'Vm<', 'degree', 0),
                       'vn_kv':    self.get_field_dict('float', 'Vn', 'kV', 11),
                       's_sc_max_mva':      self.get_field_dict('float', 'Ssc_max', 'MVA', 500),
                       's_sc_min_mva':      self.get_field_dict('float', 'Ssc_min', 'MVA', 100),
                       'rx_max':  self.get_field_dict('float', 'R/X max', '', 0.1),
                       'rx_min':      self.get_field_dict('float', 'R/X min', '',0.1),
                       'r0x0_max':  self.get_field_dict('float', 'R0/X0 max', '', 0.1),
                       'r0x0_min':  self.get_field_dict('float', 'R0/X0 min', '', 0.1),
                       'x0x_max':  self.get_field_dict('float', 'X0/X max', '', 1),
                       'x0x_min':  self.get_field_dict('float', 'X0/X min', '', 1),
                       # How long the utility takes to clear an earth fault on
                       # its HV network, used where no protective device is
                       # drawn upstream of an HV fault (ADR 0064). 0: not given.
                       'fault_clear_time':  self.get_field_dict('float', 'Earth fault clearing time', 's', 3),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True)}
        self.fields.update(earthing_source_fields(values=constants.EARTHING_SOURCE_VALUES))
        # Neutral earthing of the supply (ADR 0043); version 0 files had
        # r_b, where 0 meant solidly earthed
        self.fields.update(grid_neutral_fields())
        self.text_model = [[(5,0.5), "${name}, ${ref}", True],
                           [(5,None), "${'%g'%(vm_pu)}∠${'%g'%(va_degree)}, ${'%g'%(vn_kv)}kV", True]]
        self.schem_model = [ 
                             ['RECT', (0,0), 4, 4, False, []],
                             # Hatch
                             ['LINE',(0,0),(4,4), [], 'thin'],
                             ['LINE',(0,4),(4,0), [], 'thin'],
                             ['LINE',(0,2),(2,0), [], 'thin'],
                             ['LINE',(2,0),(4,2), [], 'thin'],
                             ['LINE',(4,2),(2,4), [], 'thin'],
                             ['LINE',(2,4),(0,2), [], 'thin'],
                             # Connect line
                             ['LINE',(2,4),(2,6), []],
                           ]
        self.assign_tootltips()
    
    def symbol_active(self):
        return bool(self.fields['in_service']['value'])
        
    def update_symbol(self):
        """Update symbol data from fields: earthing system label (ADR 0037)"""
        self.update_earthing_label()

    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        nodes = ((p0, (ports[0],)),)
        return nodes
        
    def get_power_model(self, code, mode=constants.POWER_MODEL_POWERFLOW):
        """Return pandapower model for analysis"""
        p0 = code + ':0'
        power_model = (('ext_grid', (p0,), {'name': self.fields['ref']['value'],
                                       'vm_pu': self.fields['vm_pu']['value'],
                                       'va_degree': self.fields['va_degree']['value'],
                                       's_sc_max_mva': self.fields['s_sc_max_mva']['value'],
                                       's_sc_min_mva': self.fields['s_sc_min_mva']['value'],
                                       'rx_max': self.fields['rx_max']['value'],
                                       'rx_min': self.fields['rx_min']['value'],
                                       'r0x0_max': self.fields['r0x0_max']['value'],
                                       'x0x_max': self.fields['x0x_max']['value'],
                                       'r0x0_min': self.fields['r0x0_min']['value'],
                                       'x0x_min': self.fields['x0x_min']['value'],
                                       'in_service': self.fields['in_service']['value'],}),)
        return power_model

