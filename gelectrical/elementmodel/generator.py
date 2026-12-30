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
from ..core.equipment import (CurrentSourceMotorData, GeneratorData, SinglePhaseStaticGeneratorData,
                              StaticGeneratorData)
from ..core.paths import abs_path, open_library
from ..core.fields import earthing_source_fields, neutral_impedance, phase_field, source_neutral_fields
from .element import PHASE_LABEL, ElementModel


class Generator(ElementModel):
    
    code = 'element_generator'
    name = 'Generator'
    group = 'Sources'
    icon = abs_path('icons', 'generator.svg')
    tooltip = """<b>Generator</b>

In parallel with a grid, it gives the set active power P and holds the set voltage. 
Without a grid, the largest generator holds the voltage, and all generators share the load by rated power.

If you want to model a generator as PQ load with fixed reactive power and variable voltage, please use a static generator instead.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('generator.csv')
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 6]]
        self.fields = {'ref':     self.get_field_dict('str', 'Reference', '', 'G?'),
                       'name':     self.get_field_dict('str', 'Name', '', 'GENERATOR'),
                       'vm_pu':    self.get_field_dict('float', 'Vm', 'pu', 1),
                       'vn_kv':    self.get_field_dict('float', 'Vn', 'kV', 0.415),
                       'p_mw':    self.get_field_dict('float', 'P', 'MW', 0.8),
                       'sn_mva':    self.get_field_dict('float', 'Sn', 'MVA', 1),
                       'cos_phi':    self.get_field_dict('float', 'PF', '', 0.8),
                       'xdss_pu':      self.get_field_dict('float', 'Xdss', 'pu', 0.12),
                       # IEC 60909-0 6.6.1: R_Gf = 0.15 X''d for Ur <= 1 kV (0.12 pu on 1 MVA, 415 V)
                       'rdss_ohm':      self.get_field_dict('float', 'Rdss', 'Ohm', 0.0031),
                       # Zero sequence data for earth faults (ADR 0084). 0.05 pu lies in the
                       # range of the library (about 0.01 to 0.12 pu)
                       'x0_pu':         self.get_field_dict('float', 'X0', 'pu', 0.05),
                       'r0_ohm':        self.get_field_dict('float', 'R0', 'Ohm', 0),
                       # Unbalanced faults, and the smallest fault currents (ADR 0094 stage 2).
                       # 0 means not known, as no value is typical
                       'x2_pu':         self.get_field_dict('float', 'X2', 'pu', 0),
                       'ik_sustained':  self.get_field_dict('float', 'Ik sustained', 'x In', 0),
                       'ik_lowest':     self.get_field_dict('float', 'Ik lowest', 'x In', 0),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True)}
        self.fields.update(earthing_source_fields())
        # Neutral earthing, RE and RB (ADR 0043), with RN and XN of an
        # *Impedance* neutral (ADR 0084)
        self.fields.update(source_neutral_fields())
        self.text_model = [[(5,0), "${name}, ${ref}", True],
                           [(5,None), "${sn_mva}MVA, ${cos_phi}pf", True],
                           [(5,None), "${'%g'%(vm_pu)}pu, ${'%g'%(vn_kv)}kV", True]]
        self.schem_model = [ 
                             ['CIRCLE', (2,2), 2, False, []],
                             # Sine
                             ['ARC', (2.5,2), 0.5, 0, -180, [], 'thin'],
                             ['ARC', (1.5,2), 0.5, -180, -360, [], 'thin'],
                             # Connecting line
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
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        return (GeneratorData(name=self.fields['ref']['value'], z_neutral_ohm=self.neutral_impedance(), **self.field_values(
            'vm_pu', 'vn_kv', 'p_mw', 'sn_mva', 'cos_phi', 'xdss_pu', 'rdss_ohm', 'x0_pu', 'r0_ohm',
            'x2_pu', 'ik_sustained', 'ik_lowest', 'in_service')),)

    def neutral_impedance(self):
        """Neutral earthing impedance RN + jXN (Ohm)"""
        return neutral_impedance(self.fields)


class StaticGenerator(ElementModel):

    code = 'element_staticgenerator'
    name = 'Static Generator 3ph'
    group = 'Sources'
    icon = abs_path('icons', 'generator.svg')
    tooltip = """<b>Static Generator</b>

Static generators are modelled as positive and constant PQ power. This element is used to model generators with a constant active and reactive power feed-in. 

If you want to model a voltage controlled generator, use the generator element instead.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 6]]
        self.fields = {'ref':     self.get_field_dict('str', 'Reference', '', 'G?'),
                       'name':     self.get_field_dict('str', 'Name', '', 'S.GENERATOR'),
                       'p_mw':    self.get_field_dict('float', 'P', 'MW', 0.5),
                       'q_mvar':    self.get_field_dict('float', 'Q', 'MVAr', 0),
                       'k':    self.get_field_dict('float', 'Isc/In', '', 1.2),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'load_profile':  self.get_field_dict('graph', 'Generation Profile', '', 'load_prof_1', status_inactivate=True ) }
        self.fields['load_profile']['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, 'Time (Hr)', 'DF', {})
        self.text_model = [[(5,0), "${name}, ${ref}", True],
                           [(5,None), "${p_mw}+j${q_mvar}MVA", True]]
        self.schem_model = [ 
                             ['CIRCLE', (2,2), 2, False, []],
                             # Sine
                             ['ARC', (2.5,2), 0.5, 0, -180, [], 'thin'],
                             ['ARC', (1.5,2), 0.5, -180, -360, [], 'thin'],
                             # Connecting line
                             ['LINE',(2,4),(2,6), []],
                           ]
        self.assign_tootltips()
    
    def symbol_active(self):
        return bool(self.fields['in_service']['value'])
        
    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        nodes = ((p0, (ports[0],)),)
        return nodes
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        p_mw = self.fields['p_mw']['value']
        q_mvar = self.fields['q_mvar']['value']
        return (StaticGeneratorData(name=self.fields['ref']['value'], sn_mva=(p_mw*p_mw+q_mvar*q_mvar)**0.5,
                                    p_mw=p_mw, q_mvar=q_mvar, **self.field_values('k', 'in_service')),)


class SinglePhaseStaticGenerator(ElementModel):

    code = 'element_single_phase_staticgenerator'
    name = 'Static Generator 1ph'
    group = 'Sources'
    icon = abs_path('icons', 'generator.svg')
    tooltip = """<b>Asymmetric Static Generator</b>

Static generators are modelled as positive and constant PQ power. This element is used to model generators with a constant active and reactive power feed-in. 
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 6]]
        self.fields = {'ref':     self.get_field_dict('str', 'Reference', '', 'G?'),
                       'name':     self.get_field_dict('str', 'Name', '', 'S.GENERATOR'),
                       'p_kw':    self.get_field_dict('float', 'P', 'kW', 5),
                       'q_kvar':    self.get_field_dict('float', 'Q', 'kVAr', 0),
                       'k':    self.get_field_dict('float', 'Isc/In', '', 1.2),
                       'phase':          phase_field(),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'load_profile':  self.get_field_dict('graph', 'Generation Profile', '', 'load_prof_1', status_inactivate=True ) }
        self.fields['load_profile']['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, 'Time (Hr)', 'DF', {})
        self.text_model = [[(5,0), "${name}, ${ref}", True],
                           [(5,None), "${p_kw}+j${q_kvar}kVA", True],
                           [(4,3), PHASE_LABEL, True]]
        self.schem_model = [ 
                             ['CIRCLE', (2,2), 2, False, []],
                             # Sine
                             ['ARC', (2.5,2), 0.5, 0, -180, [], 'thin'],
                             ['ARC', (1.5,2), 0.5, -180, -360, [], 'thin'],
                             # Connecting line
                             ['LINE',(2,4),(2,6), []],
                           ]
        self.assign_tootltips()
    
    def symbol_active(self):
        return bool(self.fields['in_service']['value'])
        
    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        nodes = ((p0, (ports[0],)),)
        return nodes
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        p_mw = self.fields['p_kw']['value']/1000
        q_mvar = self.fields['q_kvar']['value']/1000
        return (SinglePhaseStaticGeneratorData(name=self.fields['ref']['value'], sn_mva=(p_mw*p_mw+q_mvar*q_mvar)**0.5,
                                               p_mw=p_mw, q_mvar=q_mvar, phase=self.own_phase(),
                                               in_service=self.fields['in_service']['value']),)


class Motor(StaticGenerator):
    
    code = 'element_async_motor'
    name = 'Asynchronous Motor'
    group = 'Loads'
    icon = abs_path('icons', 'motor.svg')

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        StaticGenerator.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('motor.csv')
        self.ports = [[2, 0]]
        self.fields = {'ref':     self.get_field_dict('str', 'Reference', '', 'M?'),
                       'name':     self.get_field_dict('str', 'Name', '', 'MOTOR'),
                       'p_kw':    self.get_field_dict('float', 'P', 'kW', 25),
                       'cos_phi':    self.get_field_dict('float', 'PF', '', 0.8),
                       'k':    self.get_field_dict('float', 'Isc/In', '', 7),
                       'rx':      self.get_field_dict('float', 'R/X', '', 0.42),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'load_profile':  self.get_field_dict('graph', 'Load Profile', '', 'load_prof_1', status_inactivate=True ) }
        self.fields['load_profile']['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, 'Time (Hr)', 'DF', {})
        self.text_model = [[(5,2), "${name}, ${ref}", True],
                           [(5,None), "${p_kw}kW, ${cos_phi}pf", True],]
        self.schem_model = [ 
                             ['CIRCLE', (2,4), 2, False, []],
                             # M
                             ['LINE',(1.5,4),(1.75,3), [], 'thin'],
                             ['LINE',(1.75,3),(2,4), [], 'thin'],
                             ['LINE',(2,4),(2.25,3), [], 'thin'],
                             ['LINE',(2.25,3),(2.5,4), [], 'thin'],
                             # Sine
                             ['ARC', (2.25,5), 0.25, 0, -180, [], 'thin'],
                             ['ARC', (1.75,5), 0.25, -180, -360, [], 'thin'],
                             # Connecting line
                             ['LINE',(2,0),(2,2), []],
                           ]
        self.assign_tootltips()
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        p_mw = self.fields['p_kw']['value']/1000
        pf = self.fields['cos_phi']['value']
        return (CurrentSourceMotorData(name=self.fields['ref']['value'], sn_mva=p_mw/pf, p_mw=p_mw,
                                       q_mvar=p_mw/pf*(1-pf**2)**0.5, **self.field_values('k', 'rx', 'in_service')),)
