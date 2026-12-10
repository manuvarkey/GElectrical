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

import math

# local files import
from ..core import constants, style
from ..core.paths import abs_path, open_library
from ..core.fields import earthing_source_fields, source_neutral_fields
from .element import ElementModel
from ..model.protection import ProtectionModel


class Transformer(ElementModel):

    code = 'element_transformer'
    name = 'Transformer'
    group = 'Transformers'
    icon = abs_path('icons', 'transformer.svg')
    tooltip = """<b>Two-winding Transformer</b>

Creates a two-winding transformer.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('transformer.csv')
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 0],
                      [2, 10]]
        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'T?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'sym_hv':        self.get_field_dict('str', 'HV Symbol', '', 'D'),
                       'sym_lv':        self.get_field_dict('str', 'LV Symbol', '', 'Yn'),
                       'head_param':    self.get_field_dict('heading', 'Parameters', '', ''),
                       'sn_mva':        self.get_field_dict('float', 'Sn', 'MVA', 1),
                       'vn_hv_kv':      self.get_field_dict('float', 'Un (HV)', 'kV', 11),
                       # Defaults: library 1000 kVA, 11 kV/433 V, IS 1180 energy efficiency level 1
                       'vn_lv_kv':      self.get_field_dict('float', 'Un (LV)', 'kV', 0.433),
                       # Nominal system voltage of the LV network (bus voltage); Un (LV) is the
                       # rated (no-load) voltage of the winding (audit H7)
                       'vn_lv_sys_kv':  self.get_field_dict('float', 'Un system (LV)', 'kV', 0.415),
                       'vkr_percent':   self.get_field_dict('float', 'Usc (Real)', '%', 0.8),
                       'vk_percent':    self.get_field_dict('float', 'Usc', '%', 5),
                       'vkr0_percent':  self.get_field_dict('float', 'U0sc (Real)', '%', 0.8),
                       'vk0_percent':   self.get_field_dict('float', 'U0sc', '%', 5),
                       'mag0_percent':  self.get_field_dict('float', 'Zm0/Z0', '',10),
                       'mag0_rx':       self.get_field_dict('float', 'R0m/X0m', '',0),
                       'si0_hv_partial':self.get_field_dict('float', 'Fraction of U0 on HV side', '',0.1),
                       'shift_degree':  self.get_field_dict('float', 'Shift Degree', 'deg', 30),
                       'vector_group':  self.get_field_dict('str', 'Vector Group', '', 'Dyn', selection_list=['Dyn','Yyn','Yzn','YNyn']),
                       'pfe_kw':        self.get_field_dict('float', 'Pfe', 'kW', 1),
                       'i0_percent':    self.get_field_dict('float', 'I0', '%', 2),
                       'dcurve': self.get_field_dict('data', 'Damage curve', '', None,
                                                                    alter_structure=True,
                                                                    status_inactivate=True),
                       'head_tap':     self.get_field_dict('heading', 'Tap changer', '', ''),
                       'tap_side':      self.get_field_dict('str', 'Tap side', '', 'hv',
                                                            selection_list=['hv','lv']),
                       'tap_min':       self.get_field_dict('int', 'Minimum tap position', '', -2),
                       'tap_max':       self.get_field_dict('int', 'Maximum tap position', '', 4),
                       'tap_pos':       self.get_field_dict('int', 'Current tap position', '', 0),
                       'tap_step_percent': self.get_field_dict('float', 'Tap step size', '%', 2.5),
                       'oltc':          self.get_field_dict('bool', 'OLTC provided ?', '', False)}
        self.fields.update(earthing_source_fields())
        # Neutral earthing of the LV winding (ADR 0043): RN and XN of an
        # *Impedance* neutral go to pandapower; xn_ohm keeps its version 0 code
        neutral = source_neutral_fields()
        self.fields['neutral_earthing'] = neutral.pop('neutral_earthing')
        self.fields['rn_ohm'] = self.get_field_dict('float', 'Neutral resistance RN', 'Ohm', 0, status_enable=False)
        self.fields['xn_ohm'] = self.get_field_dict('float', 'Neutral reactance XN', 'Ohm', 0, status_enable=False)
        self.fields.update(neutral)
        self.fields['dcurve']['graph_options'] = (constants.GRAPH_PROT_CURRENT_LIMITS, 
                                                    constants.GRAPH_PROT_TIME_LIMITS, 
                                                    'CURRENT IN AMPERES', 
                                                    'TIME IN SECONDS', {})
        
        self.text_model = [[(5,2.5), "${ref}", True],
                           [(5,None), "${sn_mva}MVA", True],
                           [(5,None), "${'%g'%(vn_hv_kv)}/${'%g'%(vn_lv_kv)}kV", True],
                           [(5,None), "${name}", True],
                           [(2,3.5-style.SCHEM_FONT_SIZE/2/constants.M), "${sym_hv}", True, style.SCHEM_FONT_SIZE, constants.SCHEM_FONT_WEIGHT, 'center'],
                           [(2,6.5-style.SCHEM_FONT_SIZE/2/constants.M), "${sym_lv}", True, style.SCHEM_FONT_SIZE, constants.SCHEM_FONT_WEIGHT, 'center']]
        self.schem_model = [ 
                             ['CIRCLE', (2,3.5), 2, False, []],
                             ['CIRCLE', (2,6.5), 2, False, []],
                             ['LINE',(2,0),(2,1.5), []],
                             ['LINE',(2,8.5),(2,10), []],
                           ]
        self.calculate_parameters()
        self.assign_tootltips()
    
        
    def update_symbol(self):
        """Update symbol data from fields: earthing system label (ADR 0037)"""
        self.update_earthing_label(4)

    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        p1 = code + ':1'
        nodes = ((p0, (ports[0],)),
                 (p1, (ports[1],)))
        return nodes
        
    def get_power_model(self, code, mode=constants.POWER_MODEL_POWERFLOW):
        """Return pandapower model for analysis"""
        p0 = code + ':0'
        p1 = code + ':1'
        power_model = (('trafo', (p0, p1), {'name': self.fields['ref']['value'],
                                            'sn_mva': self.fields['sn_mva']['value'],
                                            'vn_hv_kv': self.fields['vn_hv_kv']['value'],
                                            'vn_lv_kv': self.fields['vn_lv_kv']['value'],
                                            'vkr_percent': self.fields['vkr_percent']['value'],
                                            'vk_percent': self.fields['vk_percent']['value'],
                                            'pfe_kw': self.fields['pfe_kw']['value'],
                                            'i0_percent': self.fields['i0_percent']['value'],
                                            'vector_group': self.fields['vector_group']['value'],
                                            'vk0_percent': self.fields['vk0_percent']['value'],
                                            'vkr0_percent': self.fields['vkr0_percent']['value'],
                                            # Field is the ratio Zm0/Z0; pandapower >= 3.4
                                            # reads mag0_percent as a percentage.
                                            'mag0_percent': self.fields['mag0_percent']['value'] * 100,
                                            'mag0_rx': self.fields['mag0_rx']['value'],
                                            'si0_hv_partial': self.fields['si0_hv_partial']['value'],
                                            'tap_side': self.fields['tap_side']['value'],
                                            'tap_max': self.fields['tap_max']['value'],
                                            'tap_min': self.fields['tap_min']['value'],
                                            'tap_pos': self.fields['tap_pos']['value'],
                                            'tap_neutral': 0,
                                            'tap_step_percent': self.fields['tap_step_percent']['value'],
                                            'oltc': self.fields['oltc']['value'],
                                            'shift_degree': self.fields['shift_degree']['value'],
                                            'xn_ohm': self.neutral_impedance().imag}),)
        # RN only when given, so that pandapower's input stays as before
        # for transformers without a neutral resistance
        if self.neutral_impedance().real:
            power_model[0][2]['rn_ohm'] = self.neutral_impedance().real
        return power_model

    def neutral_impedance(self):
        """Neutral earthing impedance RN + jXN (Ohm) of the LV winding; 0
        unless the neutral earthing is *Impedance*"""
        if self.fields['neutral_earthing']['value'] != constants.NEUTRAL_IMPEDANCE:
            return 0j
        return complex(self.fields['rn_ohm']['value'] or 0, self.fields['xn_ohm']['value'] or 0)
    
    def set_text_field_value(self, code, value):
        ElementModel.set_text_field_value(self, code, value)
        if not self.model_loading:
            self.calculate_parameters()

    def set_model(self, model, gid=None):
        ElementModel.set_model(self, model, gid)
        # Files before the system voltage field: the LV network ran at the rated voltage
        if model.get('code') == self.code and 'vn_lv_sys_kv' not in model.get('fields', {}):
            self.fields['vn_lv_sys_kv']['value'] = self.fields['vn_lv_kv']['value']

    def set_model_cleanup(self):
        self.calculate_parameters()

    def calculate_parameters(self):
        # Damage curve
        title = (self.fields['ref']['value'])
        i_n = self.fields['sn_mva']['value']*1e3 / (1.732*self.fields['vn_lv_kv']['value'])
        i_sc = i_n / self.fields['vk_percent']['value'] * 100
        curve_u = [('point', 'd.i_e*'+str(i_n), 3600),
                    ('point', i_sc, 'd.t_sc')]
        curve_l = [('point', 'd.i_100ms*'+str(i_n), 0.1),
                    ('point', 'd.i_10ms*'+str(i_n), 0.01),]
        curves = {'curve_u': curve_u, 'curve_l': curve_l}
        param = {'i_e'  : ['Short time emergency load', 'xIn', 2, None],
                't_sc'  : ['Short circuit withstand time', 's', 2, None],
                'i_100ms'  : ['Inrush current @ 0.1 s', 'xIn', 12, None],
                'i_10ms'  : ['Inrush current @ 0.01 s', 'xIn', 25, None],}
        self.damage_model = ProtectionModel(title, param, curves, element_type='damage')
        # Use parameters from saved model if available
        if self.fields['dcurve']['value'] is not None:
            self.damage_model.update_parameters(self.fields['dcurve']['value']['parameters'])
        self.fields['dcurve']['value'] = self.damage_model.get_evaluated_model(self.fields)


class Transformer3w(ElementModel):
    
    code = 'element_transformer3w'
    name = '3W Transformer'
    group = 'Transformers'
    icon = abs_path('icons', 'transformer3w.svg')
    tooltip = """<b>Three-winding Transformer</b>

Creates a three-winding transformer.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('transformer3w.csv')
        self.model_width = 0
        self.model_height = 0
        self.ports = [[4, 0],
                      [2, 10],
                      [6, 10]]
        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'T?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'sym_hv':        self.get_field_dict('str', 'HV Symbol', '', 'D'),
                       'sym_mv':        self.get_field_dict('str', 'MV Symbol', '', 'Yn'),
                       'sym_lv':        self.get_field_dict('str', 'LV Symbol', '', 'Yn'),
                       'head_param':    self.get_field_dict('heading', 'Parameters', '', ''),
                       'sn_hv_mva':     self.get_field_dict('float', 'Sn (HV)', 'MVA', 40),
                       'sn_mv_mva':     self.get_field_dict('float', 'Sn (MV)', 'MVA', 20),
                       'sn_lv_mva':     self.get_field_dict('float', 'Sn (LV)', 'MVA', 20),
                       'vn_hv_kv':      self.get_field_dict('float', 'Un (HV)', 'kV', 110),
                       'vn_mv_kv':      self.get_field_dict('float', 'Un (MV)', 'kV', 20),
                       'vn_lv_kv':      self.get_field_dict('float', 'Un (LV)', 'kV', 10),
                       # Nominal system voltages of the MV and LV networks (bus voltages); Un (MV)
                       # and Un (LV) are the rated (no-load) voltages of the windings (audit H7)
                       'vn_mv_sys_kv':  self.get_field_dict('float', 'Un system (MV)', 'kV', 20),
                       'vn_lv_sys_kv':  self.get_field_dict('float', 'Un system (LV)', 'kV', 10),
                       'vk_hv_percent':    self.get_field_dict('float', 'Usc (HV)', '%',10),
                       'vk_mv_percent':    self.get_field_dict('float', 'Usc (MV)', '%',11),
                       'vk_lv_percent':    self.get_field_dict('float', 'Usc (LV)', '%',12),
                       'vkr_hv_percent':   self.get_field_dict('float', 'Usc (Real) (HV)', '%', 0.3),
                       'vkr_mv_percent':   self.get_field_dict('float', 'Usc (Real) (MV)', '%', 0.31),
                       'vkr_lv_percent':   self.get_field_dict('float', 'Usc (Real) (LV)', '%', 0.32),
                       'pfe_kw':        self.get_field_dict('float', 'Pfe', 'kW', 30),
                       'i0_percent':    self.get_field_dict('float', 'I0m', '%', 0.1),
                       'shift_mv_degree':   self.get_field_dict('float', 'Shift MV Degree', 'deg', 30),
                       'shift_lv_degree':   self.get_field_dict('float', 'Shift LV Degree', 'deg', 30)}
        # Earthing: one group per secondary winding (system, neutral
        # earthing, RE and RB; ADR 0043), then the IT data shared by both.
        # pandapower has no neutral impedance for three-winding
        # transformers, so there is no *Impedance* choice.
        common = earthing_source_fields(('_mv', '_lv'))
        del common['head_earthing']
        for suffix, caption in (('_mv', 'Earthing (MV)'), ('_lv', 'Earthing (LV)')):
            self.fields['head_earthing' + suffix] = self.get_field_dict('heading', caption, '', '',
                                                                       status_inactivate=False)
            self.fields['earthing_system' + suffix] = common.pop('earthing_system' + suffix)
            self.fields.update(source_neutral_fields(suffix, values=constants.NEUTRAL_SIMPLE_VALUES))
        self.fields['head_earthing'] = self.get_field_dict('heading', 'IT system', '', '', status_inactivate=False)
        self.fields.update(common)
        
        self.text_model = [[(8.5,2.5), "${ref}", True],
                           [(8.5,None), "${sn_hv_mva}/${sn_mv_mva}/${sn_lv_mva}MVA", True],
                           [(8.5,None), "${'%g'%(vn_hv_kv)}/${'%g'%(vn_mv_kv)}/${'%g'%(vn_lv_kv)}kV", True],
                           [(8.5,None), "${name}", True],
                           [(4,3.5-style.SCHEM_FONT_SIZE/2/constants.M), "${sym_hv}", True, style.SCHEM_FONT_SIZE, constants.SCHEM_FONT_WEIGHT, 'center'],
                           [(2,6.5-style.SCHEM_FONT_SIZE/2/constants.M), "${sym_mv}", True, style.SCHEM_FONT_SIZE, constants.SCHEM_FONT_WEIGHT, 'center'],
                           [(6,6.5-style.SCHEM_FONT_SIZE/2/constants.M), "${sym_lv}", True, style.SCHEM_FONT_SIZE, constants.SCHEM_FONT_WEIGHT, 'center']]
        self.schem_model = [ 
                             ['CIRCLE', (4,3.5), 2, False, []],
                             ['CIRCLE', (2,6.5), 2, False, []],
                             ['CIRCLE', (6,6.5), 2, False, []],
                             ['LINE',(4,0),(4,1.5), []],
                             ['LINE',(2,8.5),(2,10), []],
                             ['LINE',(6,8.5),(6,10), []],
                           ]
        self.assign_tootltips()
    
        
    def update_symbol(self):
        """Update symbol data from fields: earthing system label (ADR 0037)"""
        self.update_earthing_label(4)

    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        p1 = code + ':1'
        p2 = code + ':2'
        nodes = ((p0, (ports[0],)),
                 (p1, (ports[1],)),
                 (p2, (ports[2],)))
        return nodes
        
    def set_model(self, model, gid=None):
        ElementModel.set_model(self, model, gid)
        # Files before the system voltage fields: the networks ran at the rated voltages
        if model.get('code') == self.code:
            for side in ('mv', 'lv'):
                if 'vn_%s_sys_kv' % side not in model.get('fields', {}):
                    self.fields['vn_%s_sys_kv' % side]['value'] = self.fields['vn_%s_kv' % side]['value']

    def get_power_model(self, code, mode=constants.POWER_MODEL_POWERFLOW):
        """Return pandapower model for analysis"""
        p0 = code + ':0'
        p1 = code + ':1'
        p2 = code + ':2'
        power_model = (('trafo3w', (p0, p1, p2), {'name': self.fields['ref']['value'],
                                            'sn_hv_mva': self.fields['sn_hv_mva']['value'],
                                            'sn_mv_mva': self.fields['sn_mv_mva']['value'],
                                            'sn_lv_mva': self.fields['sn_lv_mva']['value'],
                                            'vn_hv_kv': self.fields['vn_hv_kv']['value'],
                                            'vn_mv_kv': self.fields['vn_mv_kv']['value'],
                                            'vn_lv_kv': self.fields['vn_lv_kv']['value'],
                                            'vk_hv_percent': self.fields['vk_hv_percent']['value'],
                                            'vk_mv_percent': self.fields['vk_mv_percent']['value'],
                                            'vk_lv_percent': self.fields['vk_lv_percent']['value'],
                                            'vkr_hv_percent': self.fields['vkr_hv_percent']['value'],
                                            'vkr_mv_percent': self.fields['vkr_mv_percent']['value'],
                                            'vkr_lv_percent': self.fields['vkr_lv_percent']['value'],
                                            'shift_mv_degree': self.fields['shift_mv_degree']['value'],
                                            'shift_lv_degree': self.fields['shift_lv_degree']['value'],
                                            'pfe_kw': self.fields['pfe_kw']['value'],
                                            'i0_percent': self.fields['i0_percent']['value']}),)
        return power_model
    
