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

import os, math

# local files import
from ..core import constants, style
from ..core.equipment import LoadData, MotorData, PhaseLoadData
from ..core.paths import abs_path, open_library
from ..core.fields import supply_type_field
from .element import ElementModel
from ..model.protection import ProtectionModel


def motor_input_kw(fields):
    """Electrical input power (kW) of a motor from its mechanical rated
    power and efficiency: P_in = P_mech / eta (ADR 0034)"""
    eta = fields['efficiency']['value']
    # A non-positive efficiency is not physical; treat it as unknown (100 %)
    return fields['p_kw']['value']/(eta/100) if eta > 0 else fields['p_kw']['value']


def motor_rated_current(fields, phases=3):
    """Rated current (A) of a motor at its rated voltage ``vn_kv``
    (line-line for 3 phases, line-neutral for 1 phase) (ADR 0034)"""
    s_va = motor_input_kw(fields)*1000/fields['cos_phi']['value']
    v = fields['vn_kv']['value']*1000
    if v <= 0:
        return 0
    return s_va/(math.sqrt(3)*v) if phases == 3 else s_va/v


class Load(ElementModel):

    code = 'element_load'
    name = 'Load 3ph'
    group = 'Loads'
    icon = abs_path('icons', 'load.svg')
    tooltip = """<b>Load 3ph</b>

Creates a generic three phase load element.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = [[1, 0]]
                      
        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'X?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'sn_kva':        self.get_field_dict('float', 'Rated power', 'kVA', 1),
                       'cos_phi':       self.get_field_dict('float', 'PF', '', 0.8),
                       'scaling':          self.get_field_dict('float', 'DF', '', 1),
                       'mode':          self.get_field_dict('bool', 'Inductive ?', '', True),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'load_profile':  self.get_field_dict('graph', 'Load Profile', '', 'load_prof_1', status_inactivate=True ) }
        self.fields['supply_type'] = supply_type_field()
        self.fields['load_profile']['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, 'Time (Hr)', 'DF', {})
        self.text_model = []
        self.schem_model = [ 
                             ['LINE',(1,0),(1,5), []],
                             ['LINE',(0.5,5),(1.5,5), []],
                             ['LINE',(0.5,5),(1,8), []],
                             ['LINE',(1.5,5),(1,8), []]
                           ]
        self.assign_tootltips()
    
    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        pftag = 'lag' if self.fields['mode']['value'] else 'lead'
        self.text_model = [[(3,1), "${ref}", True],
                           [(3,None), "${sn_kva}kVA", True],
                           [(3,None), "${cos_phi} pf " + pftag, True],
                           [(3,None), "${name}", True]]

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
        return (LoadData(name=self.fields['ref']['value'], sn_mva=self.fields['sn_kva']['value']/1000,
                         inductive=bool(self.fields['mode']['value']),
                         **self.field_values('cos_phi', 'scaling', 'in_service')),)

    
class AsymmetricLoad(ElementModel):
    
    code = 'element_asymmetric_load'
    name = 'Load 3ph Asymmetric'
    group = 'Loads'
    icon = abs_path('icons', 'load.svg')
    tooltip = """<b>Load 3ph Asymmetric</b>

Creates a generic three phase assymetric load element.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = [[1, 0]]
                      
        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'X?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'sn_kva':        self.get_field_dict('float', 'Rated power', 'kVA', 1),
                       'p_a_kw':       self.get_field_dict('float', 'Pa', 'kW', 1),
                       'p_b_kw':       self.get_field_dict('float', 'Pb', 'kW', 0),
                       'p_c_kw':       self.get_field_dict('float', 'Pc', 'kW', 0),
                       'q_a_kvar':       self.get_field_dict('float', 'Qa', 'kVAr', 0),
                       'q_b_kvar':       self.get_field_dict('float', 'Qb', 'kVAr', 0),
                       'q_c_kvar':       self.get_field_dict('float', 'Qc', 'kVAr', 0),
                       'scaling':          self.get_field_dict('float', 'DF', '', 1),
                       'type':          self.get_field_dict('str', 'Connection Type', '', 'wye', selection_list=['wye','delta']),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'load_profile':  self.get_field_dict('graph', 'Load Profile', '', 'load_prof_1', status_inactivate=True )}
        self.fields['supply_type'] = supply_type_field()
        self.fields['load_profile']['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, 'Time (Hr)', 'DF', {})
        self.text_model = []
        self.schem_model = [ 
                             ['LINE',(1,0),(1,5), []],
                             ['LINE',(0.5,5),(1.5,5), []],
                             ['LINE',(0.5,5),(1,8), []],
                             ['LINE',(1.5,5),(1,8), []]
                           ]
        self.assign_tootltips()
    
    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        self.text_model = [[(3,1), "${ref}", True],
                           [(3,None), "${sn_kva}kVA", True],
                           [(3,None), "(${p_a_kw}, ${p_b_kw}, ${p_c_kw})kW", True],
                           [(3,None), "(${q_a_kvar}, ${q_b_kvar}, ${q_c_kvar})kVAr", True],
                           [(3,None), "${name}", True]]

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
        return (PhaseLoadData(name=self.fields['ref']['value'], sn_mva=self.fields['sn_kva']['value']/1000,
                              p_mw=tuple(self.fields['p_%s_kw' % phase]['value']/1000 for phase in 'abc'),
                              q_mvar=tuple(self.fields['q_%s_kvar' % phase]['value']/1000 for phase in 'abc'),
                              connection=self.fields['type']['value'], **self.field_values('scaling', 'in_service')),)
    

class SinglePhaseLoad(Load):
    
    code = 'element_single_phase_load'
    name = 'Load 1ph'
    group = 'Loads'
    icon = abs_path('icons', 'load.svg')
    tooltip = """<b>Load 1ph</b>

Creates a generic single phase load element.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        Load.__init__(self, cordinates, **kwargs)
        self.model_width = 0
        self.model_height = 0
        self.ports = [[1, 0]]
                      
        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'X?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'sn_kva':        self.get_field_dict('float', 'Rated power', 'kVA', 1),
                       'cos_phi':       self.get_field_dict('float', 'PF', '', 0.8),
                       'scaling':          self.get_field_dict('float', 'DF', '', 1),
                       'phase':          self.get_field_dict('str', 'Phase', '', 'A', selection_list=['A','B','C']),
                       'mode':          self.get_field_dict('bool', 'Inductive ?', '', True),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'load_profile':  self.get_field_dict('graph', 'Load Profile', '', 'load_prof_1', status_inactivate=True )}
        self.fields['supply_type'] = supply_type_field()
        self.fields['load_profile']['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, constants.GRAPH_LOAD_CURRENT_LIMITS, 'Time (Hr)', 'DF', {})
        self.text_model = []
        self.schem_model = [ 
                             ['LINE',(1,0),(1,5), []],
                             ['LINE',(0.5,5),(1.5,5), []],
                             ['LINE',(0.5,5),(1,8), []],
                             ['LINE',(1.5,5),(1,8), []]
                           ]
        self.assign_tootltips()
    
    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        pftag = 'lag' if self.fields['mode']['value'] else 'lead'
        self.text_model = [[(3,1), "${ref}", True],
                           [(3,None), "${sn_kva}kVA", True],
                           [(3,None), "${cos_phi} pf " + pftag, True],
                           [(3,None), "${name}", True],
                           [(2,7.5), "${phase}", True]]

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
        pf = self.fields['cos_phi']['value']
        p_mw = self.fields['sn_kva']['value']*pf/1000
        # Inductive load, else capacitive
        s_kva = self.fields['sn_kva']['value'] if self.fields['mode']['value'] is True else -self.fields['sn_kva']['value']
        q_mvar = s_kva*math.sqrt(1-pf**2)/1000
        return (PhaseLoadData(name=self.fields['ref']['value'], sn_mva=self.fields['sn_kva']['value']/1000,
                              p_mw=self.on_phase(p_mw), q_mvar=self.on_phase(q_mvar),
                              **self.field_values('scaling', 'in_service')),)


# Motor models suitable for assymetric calculations


class Motor3ph(Load):
    
    code = 'element_async_motor_3ph'
    name = 'Motor 3ph'
    group = 'Loads'
    icon = abs_path('icons', 'motor.svg')
    tooltip = """<b>Motor 3ph</b>

Creates a generic three phase motor element.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        Load.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('motor.csv')
        self.ports = [[2, 0]]
        self.fields['ref']['value'] = 'M?'
        self.fields['sn_kva']['status_enable'] = False
        self.fields['mode']['status_enable'] = False
        self.fields['ref'] = self.get_field_dict('str', 'Reference', '', 'M?')
        self.fields['supply_type']['value'] = constants.SUPPLY_TYPE_FIXED
        self.fields.update({'p_kw'  : self.get_field_dict('float', 'Mechanical rated power', 'kW', 5, alter_structure=True),
                            'efficiency'  : self.get_field_dict('float', 'Efficiency at operating point', '%', 85, alter_structure=True),
                            'vn_kv' : self.get_field_dict('float', 'Rated voltage (line-line)', 'kV', 0.415, alter_structure=True),
                            'k'     : self.get_field_dict('float', 'Isc/In', '', 7, alter_structure=True),
                            'rx'    : self.get_field_dict('float', 'R/X', '', 0.42),
                            'dcurve': self.get_field_dict('data', 'Damage curve', '', None,
                                                          status_inactivate=True),})
        self.fields['dcurve']['graph_options'] = (constants.GRAPH_PROT_CURRENT_LIMITS, 
                                                    constants.GRAPH_PROT_TIME_LIMITS, 
                                                    'CURRENT IN AMPERES', 
                                                    'TIME IN SECONDS', {})
        self.text_model = [[(5,2), "${ref}", True],
                           [(5,None), "${p_kw}kW, ${cos_phi}pf", True],
                           [(5,None), "${name}", True]]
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
        self.damage_model = None
        self.calculate_parameters()
        self.assign_tootltips()

    def set_text_field_value(self, code, value):
        Load.set_text_field_value(self, code, value)
        if not self.model_loading:
            self.calculate_parameters()

    def set_model_cleanup(self):
        self.calculate_parameters()

    def calculate_parameters(self):
        self.fields['sn_kva']['value'] = motor_input_kw(self.fields)/self.fields['cos_phi']['value']
        self.fields['mode']['value'] = True
        # Damage curve
        title = (self.fields['ref']['value'])
        i_n = motor_rated_current(self.fields, phases=3)
        k = self.fields['k']['value']
        curve_u = [('point', k*i_n, 3600),
                    ('point', k*i_n, 'd.stall_time')]
        curve_l = [('point', i_n, 3600),
                    ('point', i_n, 'd.accel_time'),
                    ('point', k*i_n, 'd.accel_time'),
                    ('point', k*i_n, 0.01)]
        param = {'accel_time'  : ['Acceleration time', 's', 5, None],
                 'stall_time'  : ['Safe stall time', 's', 20, None],}
        curves = {'curve_u': curve_u, 'curve_l': curve_l}
        self.damage_model = ProtectionModel(title, param, curves, element_type='damage')
        # Use parameters from saved model if available
        if self.fields['dcurve']['value'] is not None:
            self.damage_model.update_parameters(self.fields['dcurve']['value']['parameters'])
        self.fields['dcurve']['value'] = self.damage_model.get_evaluated_model(self.fields)

    def update_symbol(self):
        """Fixed motor symbol (do not use the load label update)"""
        pass

    def symbol_active(self):
        return bool(self.fields['in_service']['value'])

    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        (load,) = Load.equipment(self)
        efficiency = self.fields['efficiency']['value']
        return (MotorData(name=load.name, load=load, p_mech_mw=self.fields['p_kw']['value']/1000,
                          efficiency_percent=efficiency if efficiency > 0 else 100,  # unknown: as motor_input_kw
                          **self.field_values('cos_phi', 'k', 'rx', 'vn_kv', 'in_service')),)


class Motor1ph(SinglePhaseLoad):
    
    code = 'element_async_motor_1ph'
    name = 'Motor 1ph'
    group = 'Loads'
    icon = abs_path('icons', 'motor.svg')
    tooltip = """<b>Motor 1ph</b>

Creates a generic single phase motor element.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        SinglePhaseLoad.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('motor1ph.csv')
        self.ports = [[2, 0]]
        self.fields['ref']['value'] = 'M?'
        self.fields['sn_kva']['status_enable'] = False
        self.fields['mode']['status_enable'] = False
        self.fields['ref'] = self.get_field_dict('str', 'Reference', '', 'M?')
        self.fields['supply_type']['value'] = constants.SUPPLY_TYPE_FIXED
        self.fields.update({'p_kw'  : self.get_field_dict('float', 'Mechanical rated power', 'kW', 1, alter_structure=True),
                            'efficiency'  : self.get_field_dict('float', 'Efficiency at operating point', '%', 85, alter_structure=True),
                            'vn_kv' : self.get_field_dict('float', 'Rated voltage (line-neutral)', 'kV', 0.24, alter_structure=True),
                            'k'     : self.get_field_dict('float', 'Isc/In', '', 5, alter_structure=True),
                            'dcurve': self.get_field_dict('data', 'Damage curve', '', None,
                                                          status_inactivate=True)})
        self.fields['dcurve']['graph_options'] = (constants.GRAPH_PROT_CURRENT_LIMITS, 
                                                    constants.GRAPH_PROT_TIME_LIMITS, 
                                                    'CURRENT IN AMPERES', 
                                                    'TIME IN SECONDS', {})
        self.text_model = [[(5,2), "${ref}", True],
                           [(5,None), "${p_kw}kW, ${cos_phi}pf", True],
                           [(5,None), "${name}", True],
                           [(4,5), "${phase}", True]]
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
        self.calculate_parameters()
        self.assign_tootltips()

    def set_text_field_value(self, code, value):
        Load.set_text_field_value(self, code, value)
        if not self.model_loading:
            self.calculate_parameters()

    def set_model_cleanup(self):
        self.calculate_parameters()
        
    def calculate_parameters(self):
        self.fields['sn_kva']['value'] = motor_input_kw(self.fields)/self.fields['cos_phi']['value']
        self.fields['mode']['value'] = True
        # Damage curve
        title = (self.fields['ref']['value'])
        i_n = motor_rated_current(self.fields, phases=1)
        k = self.fields['k']['value']
        curve_u = [('point', k*i_n, 3600),
                    ('point', k*i_n, 'd.stall_time')]
        curve_l = [('point', i_n, 3600),
                    ('point', i_n, 'd.accel_time'),
                    ('point', k*i_n, 'd.accel_time'),
                    ('point', k*i_n, 0.01)]
        param = {'accel_time'  : ['Acceleration time', 's', 3, None],
                 'stall_time'  : ['Safe stall time', 's', 20, None],}
        curves = {'curve_u': curve_u, 'curve_l': curve_l}
        self.damage_model = ProtectionModel(title, param, curves, element_type='damage')
        if self.fields['dcurve']['value']:
            self.damage_model.update_parameters(self.fields['dcurve']['value']['parameters'])
        self.fields['dcurve']['value'] = self.damage_model.get_evaluated_model(self.fields)

    def update_symbol(self):
        """Fixed motor symbol (do not use the load label update)"""
        pass

    def symbol_active(self):
        return bool(self.fields['in_service']['value'])