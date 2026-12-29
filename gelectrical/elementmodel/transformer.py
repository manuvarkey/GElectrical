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
from ..core.equipment import SinglePhaseTransformerData, Transformer3wData, TransformerData
from ..core.paths import abs_path, open_library
from ..core.fields import (earthing_source_fields, neutral_impedance, phase_field, return_network_field,
                           source_neutral_fields)
from .element import PHASE_LABEL, ElementModel
from ..model.protection import ProtectionModel

# Through-fault capability of transformers (IEEE C57.109, backlog C10)
DAMAGE_CATEGORIES = ('Auto', 'I', 'II', 'III', 'IV')
# Thermal withstand points common to all categories: (current, per unit of
# rated current; time, s). Category I follows I^2*t = 1250 beyond them.
C57109_THERMAL = ((2, 1800), (3, 300), (4.75, 60), (6.3, 30), (11.3, 10), (25, 2))
# Start of the mechanical (frequent fault) part, as a fraction of the
# largest through-fault current 1/Z, per category
C57109_MECHANICAL_FROM = {'II': 0.7, 'III': 0.5, 'IV': 0.5}


def damage_category(sn_kva):
    """IEEE C57.109 category of a three-phase transformer by its rating"""
    if sn_kva <= 500:
        return 'I'
    if sn_kva <= 5000:
        return 'II'
    if sn_kva <= 30000:
        return 'III'
    return 'IV'


def through_fault_curve(z_pu, category, frequent):
    """Through-fault damage curve of IEEE C57.109 as ``[(I, t)]``, I in
    per unit of rated current, rising current.

    Step 1: the thermal curve (the points of C57.109_THERMAL; category I
    continues with I^2*t = 1250), up to the largest through-fault current
    1/Z, with Z the transformer impedance in per unit.
    Step 2: categories II to IV with frequent faults add the mechanical part:
    from a fraction of 1/Z (0.7 for II, 0.5 for III and IV) the curve drops
    to I^2*t = 2*(1/Z)^2, that is 2 s at 1/Z.

    The system impedance, which C57.109 adds to Z for categories III and
    IV, is not included (the curve then allows a slightly higher current)."""
    i_max = 1/z_pu

    def thermal(i):
        # Log-log interpolation between the thermal points; I^2*t = 1250
        # beyond the last one (category I) or as a guard
        points = C57109_THERMAL
        if i >= points[-1][0]:
            return 1250/i**2
        for (i1, t1), (i2, t2) in zip(points, points[1:]):
            if i1 <= i <= i2:
                k = math.log(i/i1)/math.log(i2/i1)
                return math.exp(math.log(t1) + k*math.log(t2/t1))
        return points[0][1]

    # Step 1: thermal part up to 1/Z
    curve = [(i, t) for i, t in C57109_THERMAL if i < i_max]
    if category == 'I' and i_max > C57109_THERMAL[-1][0]:
        curve.append((i_max, 1250/i_max**2))
    elif category != 'I' and i_max > C57109_THERMAL[-1][0]:
        i_max = C57109_THERMAL[-1][0]  # thermal curve ends at 25 per unit
    if not curve or curve[-1][0] < i_max:
        curve.append((i_max, thermal(i_max)))

    # Step 2: mechanical part of frequent faults
    fraction = C57109_MECHANICAL_FROM.get(category)
    if frequent and fraction:
        i_k = fraction/z_pu
        k = 2*(1/z_pu)**2
        if i_k < i_max:
            curve = [(i, t) for i, t in curve if i < i_k]
            curve += [(i_k, thermal(i_k)), (i_k, k/i_k**2), (i_max, k/i_max**2)]
    return curve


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
                       # pandapower counts the shift clockwise: the LV side lags by it. 330 is Dyn11
                       'shift_degree':  self.get_field_dict('float', 'Shift Degree', 'deg', 330),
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
        self.fields.update(source_neutral_fields())
        # Where the LV protective conductors are earthed (ADR 0066 decision 5)
        self.fields['return_network'] = return_network_field()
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
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        return (TransformerData(
            name=self.fields['ref']['value'], mag0_ratio=self.fields['mag0_percent']['value'],
            z_neutral_ohm=self.neutral_impedance(), **self.field_values(
                'sn_mva', 'vn_hv_kv', 'vn_lv_kv', 'vn_lv_sys_kv', 'vk_percent', 'vkr_percent', 'vk0_percent',
                'vkr0_percent', 'mag0_rx', 'si0_hv_partial', 'vector_group', 'shift_degree', 'pfe_kw', 'i0_percent',
                'tap_side', 'tap_min', 'tap_max', 'tap_pos', 'tap_step_percent', 'oltc')),)

    def hv_phase_currents(self, phases):
        """The HV line currents for the three LV line currents ``phases``, as the
        vector group passes them. The voltage ratio is not applied here."""
        rows = constants.VECTOR_GROUP_CURRENTS[self.fields['vector_group']['value']]
        return tuple(sum(k*i for k, i in zip(row, phases)) for row in rows)

    @property
    def earth_fault_factor(self):
        """Largest HV line current of an LV line to earth fault as a
        fraction of the LV fault current referred by the voltage ratio
        (1/sqrt(3) for Dyn)"""
        return max(abs(i) for i in self.hv_phase_currents((1, 0, 0)))

    def neutral_impedance(self):
        """Neutral earthing impedance RN + jXN (Ohm) of the LV winding"""
        return neutral_impedance(self.fields)
    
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
        """Damage curve (LV current): the IEEE C57.109 through-fault curve
        and the inrush points.

        Like the curves of protection devices, the choices are parameters of
        the curve: *Through-fault category* (*Auto*: from the rating) and
        *Frequent through faults*. One curve is prepared per category and
        fault frequency; the selection expressions pick the one in use."""
        title = (self.fields['ref']['value'])
        sn_mva = self.fields['sn_mva']['value']
        i_n = sn_mva*1e3/(math.sqrt(3)*self.fields['vn_lv_kv']['value'])
        z_pu = self.fields['vk_percent']['value']/100
        auto = damage_category(sn_mva*1000)
        curve_l = [('point', 'd.i_100ms*'+str(i_n), 0.1),
                    ('point', 'd.i_10ms*'+str(i_n), 0.01),]
        # Step 1: one upper curve per category and fault frequency
        curves = {'select_expr_list': []}
        for category in DAMAGE_CATEGORIES[1:]:
            chosen = "(d.category == '{0}' or (d.category == 'Auto' and '{1}' == '{0}'))".format(category, auto)
            for frequent in (True, False):
                points = through_fault_curve(z_pu, category, frequent) if z_pu > 0 else []
                curves['select_expr_list'].append(
                    chosen + (' and d.frequent' if frequent else ' and not d.frequent'))
                index = len(curves['select_expr_list'])
                curves['curve_u%d' % index] = [('point', i*i_n, t) for i, t in points]
                curves['curve_l%d' % index] = curve_l
        # Step 2: the curve parameters
        param = {'category': ['Through-fault category', '', 'Auto', list(DAMAGE_CATEGORIES),
                              'IEEE C57.109 category.\n<i>Auto</i>: from the rating', 'str', True],
                 'frequent': ['Frequent through faults', '', True, [True, False],
                              'Adds the mechanical damage part (categories II to IV)', 'bool', True],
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

    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        return (Transformer3wData(name=self.fields['ref']['value'], **self.field_values(
            'sn_hv_mva', 'sn_mv_mva', 'sn_lv_mva', 'vn_hv_kv', 'vn_mv_kv', 'vn_lv_kv', 'vn_mv_sys_kv', 'vn_lv_sys_kv',
            'vk_hv_percent', 'vk_mv_percent', 'vk_lv_percent', 'vkr_hv_percent', 'vkr_mv_percent', 'vkr_lv_percent',
            'shift_mv_degree', 'shift_lv_degree', 'pfe_kw', 'i0_percent')),)


class SinglePhaseTransformer(ElementModel):
    """Transformer with two windings of one phase. Its primary is connected like a single
    phase load. The secondary feeds a circuit of two wires, which is not in the network of
    pandapower: ``model/twowire.py`` finds these circuits and ``model/studies/twowireflow.py``
    solves them."""

    code = 'element_transformer_1ph'
    name = '1ph Transformer'
    group = 'Transformers'
    icon = abs_path('icons', 'transformer_1ph.svg')
    tooltip = """<b>Single-phase Transformer</b>

Creates a single-phase transformer with two windings, for example a medical isolating transformer.
Its primary is between phase and neutral or between two phases.
Its secondary feeds a circuit of two wires, with one pole earthed or without an earthed pole (IT).
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('transformer_1ph.csv')
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 0],
                      [2, 10]]
        # Defaults: library 5 kVA, 230/230 V, Bender ES710
        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'T?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'phase':         phase_field(),
                       'head_param':    self.get_field_dict('heading', 'Parameters', '', ''),
                       'sn_kva':        self.get_field_dict('float', 'Sn', 'kVA', 5),
                       'vn_hv_kv':      self.get_field_dict('float', 'Un (primary)', 'kV', 0.23),
                       'vn_lv_kv':      self.get_field_dict('float', 'Un (secondary)', 'kV', 0.23),
                       'vk_percent':    self.get_field_dict('float', 'Usc', '%', 3),
                       'p_load_w':      self.get_field_dict('float', 'Load loss', 'W', 100),
                       'p_iron_w':      self.get_field_dict('float', 'Iron loss', 'W', 80),
                       'i0_percent':    self.get_field_dict('float', 'I0', '%', 3)}
        # Earthing of the secondary, as for the other transformers. A circuit of two
        # wires always has both poles, so there is no question of a distributed neutral
        self.fields.update(earthing_source_fields())
        del self.fields['neutral_distributed']
        self.fields.update(source_neutral_fields(values=constants.NEUTRAL_SIMPLE_VALUES))
        self.fields['return_network'] = return_network_field()
        for code, caption in (('neutral_earthing', 'Earthing of one pole'), ('neutral_network', 'Earth of the pole'),
                              ('body_network', 'Earth of the enclosure'), ('return_network', 'Return earth (secondary)')):
            self.fields[code]['caption'] = caption
        self.text_model = [[(5,2.5), "${ref}", True],
                           [(5,None), "${'%g'%(sn_kva)}kVA", True],
                           [(5,None), "${'%g'%(vn_hv_kv*1000)}/${'%g'%(vn_lv_kv*1000)}V", True],
                           [(5,None), "${name}", True],
                           [(3,0.5), PHASE_LABEL, True],
                           [(2,3.5-style.SCHEM_FONT_SIZE/2/constants.M), "1~", True, style.SCHEM_FONT_SIZE, constants.SCHEM_FONT_WEIGHT, 'center']]
        self.schem_model = [
                             ['CIRCLE', (2,3.5), 2, False, []],
                             ['CIRCLE', (2,6.5), 2, False, []],
                             ['LINE',(2,0),(2,1.5), []],
                             ['LINE',(2,8.5),(2,10), []],
                           ]
        self.assign_tootltips()

    def update_symbol(self):
        """Update symbol data from fields: earthing system label (ADR 0037)"""
        self.update_earthing_label(4)

    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        return ((code + ':0', (ports[0],)),
                (code + ':1', (ports[1],)))

    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        return (SinglePhaseTransformerData(
            name=self.fields['ref']['value'], phase=self.own_phase(), **self.field_values(
                'sn_kva', 'vn_hv_kv', 'vn_lv_kv', 'vk_percent', 'p_load_w', 'p_iron_w', 'i0_percent')),)
