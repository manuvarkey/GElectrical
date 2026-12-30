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

import os, math, copy

# local files import
from ..core import constants, standards, style
from ..core import equipment
from ..core.equipment import EARTH, PHASE, LineData, Section, earth_coupling_per_km, section_from_loop, section_from_split
from ..core.fields import circuit_phases_field, set_field_selection_list
from ..core.paths import abs_path, open_library
from .element import ElementModel
from ..model.protection import ProtectionModel


# Values of a new generic line (ADR 0056, owner 2026-12-18): the library
# cable 3x185 A2XFY, 11 kV, in ground (line.csv). R at 90 degC (AC); R0g, R0n
# the steel armour return R + 3*1.1*R_armour, with R_armour at 20 degC scaled
# like R, so that sc_resistances gives the armour at 20 degC; X0 = 3*X as in
# the library; C0 = C (each core has its own screen); armour 173 sq.mm
# (pi*68.84 mm*0.8 mm), k 46.55 (steel, 80 to 200 degC); D the armour mean
# radius.
GENERIC_LINE_DEFAULTS = {
    'type': 'Under Ground',
    'conductor_material': 'Aluminium',
    'insulation_material': 'XLPE/EPR',
    'r_ohm_per_km': 0.211,
    'x_ohm_per_km': 0.1,
    'c_nf_per_km': 260,
    'g_us_per_km': 0,
    'r0n_ohm_per_km': 3.5861,
    'x0n_ohm_per_km': 0.3,
    'c0n_nf_per_km': 260,
    'r0g_ohm_per_km': 3.5861,
    'x0g_ohm_per_km': 0.3,
    'c0g_nf_per_km': 260,
    'r_temp_degree': 90,
    'working_temp_degree': 90,
    'endtemp_degree': 250,
    'max_i_ka': 0.275,
    'phase_sc_current_rating': 17.39,
    'cpe_sc_current_rating': 8.05,
    'return_distance_mm': 34.42,
}

# Values of a new bus trunking (owner 2026-12-21): the library item
# 630A-SCP-AL of line_busbar.csv (Legrand, aluminium, R at 40 degC), with an
# outside size of 50 x 100 mm so that the protective conductor choice shows.
# Ti, Tf and the PE rating 0 (= Icw) stay as before.
BUS_TRUNKING_DEFAULTS = {
    'conductor_material': 'Aluminium',
    'r_ohm_per_km': 0.084,
    'x_ohm_per_km': 0.023,
    'r_n_ohm_per_km': 0.077,
    'x_n_ohm_per_km': 0.023,
    'r_pe_ohm_per_km': 0.125,
    'x_p_pe_ohm_per_km': 0.1,
    'i_cw': 22,
    'i_pk': 48,
    'max_i_ka': 0.63,
    'r_temp_degree': 40,
    'width_mm': 50,
    'height_mm': 100,
}


class Line(ElementModel):
    
    code = 'element_line'
    name = 'Line'
    group = 'Components'
    icon = abs_path('icons', 'line.svg')
    tooltip = """<b>Line</b>

Creates a generic line element.

Use this element for MV/ HV cables and overhead lines if the parameters of the lines are known.

A new line starts with the data of a 3x185 sq.mm aluminium XLPE armoured 11 kV cable laid in ground.
"""

    def __init__(self, cordinates=(0,0), calculate=True, **kwargs):
        # Global
        ElementModel.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('line.csv')
        self.model_width = 0
        self.model_height = 0
        self.ports = [[2, 0], [2, 8]]
        
        self.conductor_materials = ['Copper','Aluminium','Steel']
        # Conductor and insulation data (database/standards/conductors.json,
        # sources recorded there)
        data = standards.conductors()
        materials = data['materials']
        self.conductor_B_dict = {m: v['beta_degC'] for m, v in materials.items()}
        self.conductor_Qc_dict = {m: v['Qc_J_per_degC_mm3'] for m, v in materials.items()}
        self.conductor_delta20_dict_k_calc = {m: v['rho20_ohm_mm'] for m, v in materials.items()}
        sc_rho = data['short_circuit_resistivity']
        self.conductor_delta20_dict = {m: 1/c/1000 for m, c in sc_rho['conductivity_m_per_ohm_mm2'].items()}
        self.conductor_delta20_dict['Steel'] = sc_rho['Steel_rho20_ohm_mm']
        self.conductor_ultimate_working_temp_dict = {m: v['final_temperature_bare_degC'] for m, v in materials.items()}
        
        self.insulation_materials = ['PVC', 'XLPE/EPR', 'Air']
        self.material_code = {'Copper':'Cu','Aluminium':'Al','Steel':'Fe'}
        self.insulation_code = {'PVC':'Y', 'XLPE/EPR':'2X'}
        insulations = data['insulations']
        self.insulation_max_working_temp_dict = {i: v['max_operating_degC'] for i, v in insulations.items()}
        self.insulation_ultimate_working_temp_dict = {i: v['max_short_circuit_degC'] for i, v in insulations.items()}
        # Metallic covering (armour) of a cable: (initial, final) temperature, degC
        self.armour_temp_dict = {i: tuple(v['metallic_covering_initial_final_degC']) for i, v in insulations.items()}

        self.fields = {'ref':           self.get_field_dict('str', 'Reference', '', 'W?'),
                       'name':          self.get_field_dict('str', 'Name', '', ''),
                       'designation':   self.get_field_dict('str', 'Designation', '', ''),
                       'type':          self.get_field_dict('str', 'Type of Line', '', 'Under Ground', 
                                                            selection_list=['Over Head','Under Ground']),
                       'parallel':      self.get_field_dict('int', '# Parallel Lines', '', 1,
                                                            alter_structure=True),
                       # Spacing of the parallel circuits, for their coupling
                       # through the earth (backlog C30). 0 = not given: the
                       # coupling is left out and rule E-25 warns.
                       'circuit_spacing_m': self.get_field_dict('float', 'Spacing between parallel circuits', 'm',
                                                                0, alter_structure=True),
                       'length_km':     self.get_field_dict('float', 'Length', 'km', 0.1),
                       'circuit_phases': circuit_phases_field(),
                       'conductor_material': self.get_field_dict('str', 'Conductor material', '', 
                                                                self.conductor_materials[0], 
                                                                selection_list=self.conductor_materials,
                                                                alter_structure=True),
                       'insulation_material': self.get_field_dict('str', 'Insulation', '', 
                                                                self.insulation_materials[0], 
                                                                selection_list=self.insulation_materials,
                                                                alter_structure=True),
                       'symbol':   self.get_field_dict('str', 'Line symbols', '', 'None',
                                                         selection_list=['None', 'PE', 'N', 'PE+N', 'PEN'] ),
                       'in_service':    self.get_field_dict('bool', 'In Service ?', '', True),
                       'head_par' : self.get_field_dict('heading', 'Parameters', '', ''),
                       'r_ohm_per_km':  self.get_field_dict('float', 'R', 'Ohm/km', 0.1),
                       'x_ohm_per_km':  self.get_field_dict('float', 'X', 'Ohm/km', 0.1),
                       'c_nf_per_km':   self.get_field_dict('float', 'C', 'nF/km', 0),
                       'g_us_per_km':   self.get_field_dict('float', 'G', 'uS/km', 0),
                       'r0n_ohm_per_km': self.get_field_dict('float', 'R0n', 'Ohm/km', 0.1),
                       'x0n_ohm_per_km': self.get_field_dict('float', 'X0n', 'Ohm/km', 0.1),
                       'c0n_nf_per_km':  self.get_field_dict('float', 'C0n', 'nF/km', 0),
                       'r0g_ohm_per_km': self.get_field_dict('float', 'R0g', 'Ohm/km', 0.1),
                       'x0g_ohm_per_km': self.get_field_dict('float', 'X0g', 'Ohm/km', 0.1),
                       'c0g_nf_per_km':  self.get_field_dict('float', 'C0g', 'nF/km', 0),
                       'working_temp_degree': self.get_field_dict('float', 
                                                        'Ti', 'degC', 70,
                                                        alter_structure=True),
                       'endtemp_degree':self.get_field_dict('float', 'Tf', 'degC', 160,
                                                                alter_structure=True),
                       'max_i_ka':      self.get_field_dict('float', 'Iz', 'kA', 0.1,
                                                                    alter_structure=True),
                       'phase_sc_current_rating': self.get_field_dict('float', 'Isc phase (1s)', 'kA', 10,
                                                                    alter_structure=True),
                       'cpe_sc_current_rating': self.get_field_dict('float', 'Isc cpe (1s)', 'kA', 10),
                       'df':            self.get_field_dict('float', 'DF', '', 1,
                                                                    alter_structure=True),
                       'dcurve': self.get_field_dict('data', 'Damage curve', '', None,
                                                                    alter_structure=True,
                                                                    status_inactivate=True)}
        self.fields['dcurve']['graph_options'] = (constants.GRAPH_PROT_CURRENT_LIMITS, 
                                                    constants.GRAPH_PROT_TIME_LIMITS, 
                                                    'CURRENT IN AMPERES', 
                                                    'TIME IN SECONDS', {})
        self.text_model = [[(3.5,1), "${ref}", True],
                           [(3.5,None), "${parallel}#${designation}", True],
                           [(3.5,None), "${length_km}km", True],
                           [(3.5,None), "${name}", True]]
        # Earth resistivity along this line. When set (not 0) it replaces the
        # project value (Earthing page). Every line shows and uses it except
        # bus trunking (ADR 0038, owner 2026-12-14).
        self.fields['soil_resistivity'] = self.get_field_dict('float', 'Earth resistivity', 'Ohm.m', 0,
                                                              alter_structure=True)
        self.update_soil_resistivity_field()
        self.update_circuit_spacing_field()
        if self.code == Line.code:
            self.add_return_conductor_fields()
            self.add_resistance_temperature_field()
            self.set_generic_line_defaults()
        if calculate:
            self.calculate_damage_curve()
        self.assign_tootltips()

    def add_return_conductor_fields(self):
        """Return conductor inputs of the generic line (ADR 0047 section 2e,
        backlog C28). Only this class has them: the other line types give
        their return conductor from their own data.

        R0g, X0g of the generic line are the zero sequence with the return
        conductor alone (armour, screens or PE in the cable). The distance D
        adds the earth path to it."""
        # Conductor that carries the earth fault current back (backlog C79).
        # With the neutral as PEN (TN-C) the loop is that of R0n and X0n.
        self.fields['cpe'] = self.get_field_dict('str', 'CPE Conductor', '', constants.LINE_CPE_SEPARATE,
                                                 selection_list=list(constants.LINE_CPE_VALUES),
                                                 alter_structure=True)
        # Distance D from the phases to the return conductor. 0 = not known:
        # the line then counts as a metallic return without earth coupling.
        self.fields['return_distance_mm'] = self.get_field_dict('float', 'Return conductor distance D', 'mm', 0,
                                                                alter_structure=True)
        # Offered once D is known and R0g gives a return conductor (R0g > R)
        self.fields['return_conductor'] = self.get_field_dict('str', 'Return conductor', '', constants.RETURN_CONNECTED,
                                                              selection_list=list(constants.RETURN_VALUES),
                                                              alter_structure=True, status_enable=False)
        # Earth return zero sequence worked out from D, shown (read only)
        # where it is used: return conductor not connected at both ends
        self.fields['r0e_ohm_per_km'] = self.get_field_dict('float', 'R0 earth return (calculated)', 'Ohm/km', 0,
                                                            status_inactivate=True, status_enable=False)
        self.fields['x0e_ohm_per_km'] = self.get_field_dict('float', 'X0 earth return (calculated)', 'Ohm/km', 0,
                                                            status_inactivate=True, status_enable=False)
        # R and R0g decide whether the choice is shown
        self.fields['r_ohm_per_km']['alter_structure'] = True
        self.fields['r0g_ohm_per_km']['alter_structure'] = True
        self.fields['r0n_ohm_per_km']['alter_structure'] = True

    def return_field(self, quantity):
        """Name of the zero sequence field of the earth fault loop:
        ``quantity`` is ``'r0'``, ``'x0'`` or ``'c0'``. The generic line with
        a PEN returns through its neutral (R0n, X0n, C0n); every other line
        through its protective conductor, armour or earth (R0g, X0g, C0g).

        Bus trunking and the cables work out R0g and X0g for the conductor
        chosen, so they always use the second set."""
        letter = 'n' if self.code == Line.code and self.has_pen() else 'g'
        return quantity + letter + ('_nf_per_km' if quantity == 'c0' else '_ohm_per_km')

    def add_resistance_temperature_field(self):
        """Conductor temperature at which R, R0n and R0g of the generic line
        are given (ADR 0056). Catalogues give R at the maximum operating
        temperature (90 degC for XLPE); the short circuit needs it at 20 degC
        (IEC 60909-0 eq. 14), so :meth:`sc_resistances` converts it.

        The field goes right after the zero sequence values it applies to."""
        field = self.get_field_dict('float', 'Temperature of R values', 'degC', 20)
        fields = {}
        for code, value in self.fields.items():
            fields[code] = value
            if code == 'c0g_nf_per_km':
                fields['r_temp_degree'] = field
        self.fields.clear()
        self.fields.update(fields)

    def set_generic_line_defaults(self):
        """Start a new generic line with the data of a real cable instead of
        placeholder values (ADR 0056, owner 2026-12-18): the library cable
        3x185 A2XFY, 11 kV, in ground (aluminium, XLPE, steel strip armour,
        IS 7098-2), as ``line.csv`` gives it. R is the 90 degC AC value; R0g
        is the armour return R + 3*1.1*R_armour. Stored lines keep their
        values: migrations.migrate_line_data gives a line stored without one
        of these fields its earlier value."""
        for code, value in GENERIC_LINE_DEFAULTS.items():
            self.fields[code]['value'] = value

    def resistance_temperature_factor(self):
        """R at the temperature of the R values / R at 20 degC, for the
        conductor material: (B + T)/(B + 20) (IEC 60949, B of
        conductors.json). 1 for lines without the field (computed lines)."""
        field = self.fields.get('r_temp_degree')
        if field is None:
            return 1
        b = self.conductor_B_dict[self.fields['conductor_material']['value']]
        return (b + field['value'])/(b + 20)

    def has_own_earth_resistivity(self):
        """True if the line may have its own earth resistivity. The earth
        return follows the soil along the route, overhead or underground
        alike (IEC 60909-3), so every line may, except bus trunking."""
        return True

    def report_fields(self):
        """Fields for the report, with the earth resistivity that is used
        (backlog C26): the input 0 means the project value, which is
        printed and marked as such"""
        field = self.fields.get('soil_resistivity')
        if not field or not field['status_enable'] or field['value'] > 0:
            return self.fields
        settings = self.kwargs.get('project_settings') or {}
        try:
            rho = settings['Earthing']['soil_resistivity']['value']
        except (KeyError, TypeError):
            return self.fields
        fields = dict(self.fields)
        fields['soil_resistivity'] = dict(field, type='str', value='%g' % rho, unit='Ohm.m (project value)')
        return fields

    def update_soil_resistivity_field(self):
        """Show the earth resistivity where the line may have its own.
        Also run after loading, as files store the shown state."""
        self.fields['soil_resistivity']['status_enable'] = self.has_own_earth_resistivity()

    def update_circuit_spacing_field(self):
        """Show the spacing between circuits on a line with more than one
        circuit (not on bus trunking, which has no parallel runs)"""
        self.fields['circuit_spacing_m']['status_enable'] = (self.fields['parallel']['status_enable']
                                                             and self.fields['parallel']['value'] > 1)

    def parallel_circuits(self):
        """Number of circuits in parallel (at least 1)"""
        return max(self.fields['parallel']['value'], 1)

    def earth_coupled(self):
        """True if the line's fault loop has an earth path (a return
        conductor coupled with the earth, or an earth return). A generic line
        without return conductor data has none."""
        if self.code == Line.code:
            return self.has_return_data()
        return True

    def circuit_spacing_missing(self):
        """Rule E-25: True for a line with circuits in parallel and an earth
        path whose spacing between circuits is not given"""
        return (self.fields['circuit_spacing_m']['status_enable'] and self.earth_coupled()
                and self.fields['circuit_spacing_m']['value'] <= 0)

    def parallel_mutual_per_km(self, f_hz, rho_ohm_m):
        """Earth coupling Z_m (Ohm/km) between the parallel circuits, 0 when
        there is one circuit or the spacing is not given (backlog C30).
        ``rho_ohm_m`` is the project value; the line's own replaces it."""
        spacing = self.fields['circuit_spacing_m']['value'] if self.fields['circuit_spacing_m']['status_enable'] else 0
        return equipment.parallel_mutual_per_km(f_hz, self.soil_resistivity(rho_ohm_m), self.parallel_circuits(), spacing)

    def with_parallel_mutual(self, section, f_hz, rho_ohm_m):
        """``section`` of all the circuits with their coupling through the
        earth added (backlog C30)"""
        z_mutual = self.parallel_mutual_per_km(f_hz, rho_ohm_m)*self.fields['length_km']['value']
        return equipment.with_parallel_mutual(section, z_mutual, self.parallel_circuits())

    def soil_resistivity(self, project_rho):
        """Earth resistivity (Ohm.m) for the earth return of this line: its
        own value if set (not 0), else the project value. Files from
        version 1.1 and earlier store a value on every *Line (Custom
        Geometry)*, which that version always used."""
        own = self.fields['soil_resistivity']['value']
        return own if self.has_own_earth_resistivity() and own > 0 else project_rho

    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        if self.fields['type']['value'] == 'Over Head':
            self.schem_model = [ 
                             ['LINE',(2,0),(2,8), []],
                             # Symbol
                             ['CIRCLE', (2,4), 0.5, False, [], 'thin']
                           ]
        else:
            self.schem_model = [ 
                             ['LINE',(2,0),(2,8), []],
                             # Symbol
                             ['LINE',(0.5,3.25),(0.5,4.75), [], 'thin'],
                             ['LINE',(1,3.5),(1,4.5), [], 'thin'],
                             ['LINE',(1.5,3.75),(1.5,4.25), [], 'thin'],
                           ]
        ## Add symbols
        SYMBOL_P = [['LINE',(1.25,5.25),(2.75,4.75), [], 'thin'],
                    ['LINE',(2.75,4.5),(2.75,5.25), [], 'thin']]
        SYMBOL_N = [['LINE',(1.25,6.25),(2.75,5.75), [], 'thin'],
                    ['CIRCLE', (2.75,5.75), 0.2, True, [], 'thin']]
        SYMBOL_PEN = [['LINE',(1.25,6.25),(2.75,5.75), [], 'thin'],
                      ['LINE',(2.75,5.5),(2.75,6.25), [], 'thin'],
                      ['CIRCLE', (2.375,5.875), 0.2, True, [], 'thin']]
        if self.fields['symbol']['value'] in ['PE', 'PE+N']:
            self.schem_model += SYMBOL_P
        if self.fields['symbol']['value'] == 'PEN':
            self.schem_model += SYMBOL_PEN
        if self.fields['symbol']['value'] in ['N', 'PE+N']:
            self.schem_model += SYMBOL_N

    def symbol_active(self):
        return bool(self.fields['in_service']['value'])
        
    def get_nodes(self, code):
        """Return nodes for analysis"""
        ports = tuple(tuple(x) for x in self.get_ports_global())
        p0 = code + ':0'
        p1 = code + ':1'
        nodes = ((p0, (ports[0],)),(p1, (ports[1],)))
        return nodes
        
    def equipment(self):
        """What the element is to a solver (:mod:`gelectrical.core.equipment`)"""
        r_20 = self.sc_resistances()
        # Zero sequence of the earth fault: Z0g, or the earth return a
        # generic line works out from D (ADR 0047 2e)
        r_0g, x_0g = self.earth_fault_z0()
        return (LineData(
            name=self.fields['ref']['value'], overhead=self.fields['type']['value'] == 'Over Head',
            r_20_ohm_per_km=r_20['r'], r0n_20_ohm_per_km=r_20['r0n'], r0g_20_ohm_per_km=r_0g, x0g_ohm_per_km=x_0g,
            c0g_nf_per_km=self.fields[self.return_field('c0')]['value'], **self.field_values(
                'length_km', 'parallel', 'r_ohm_per_km', 'x_ohm_per_km', 'c_nf_per_km', 'g_us_per_km',
                'r0n_ohm_per_km', 'x0n_ohm_per_km', 'c0n_nf_per_km', 'working_temp_degree', 'endtemp_degree',
                'max_i_ka', 'df', 'in_service')),)

    def sc_resistances(self):
        """Resistances (Ohm/km) at 20 degC for the short circuit models:
        {'r': R1, 'r0n': R0 neutral return, 'r0g': R0 ground return}.

        The generic line gives the temperature of its R values (ADR 0056):
        all three are brought to 20 degC with the factor of the phase
        conductor material. Other lines store 20 degC values here."""
        k = self.resistance_temperature_factor()
        return {'r': self.fields['r_ohm_per_km']['value']/k,
                'r0n': self.fields['r0n_ohm_per_km']['value']/k,
                'r0g': self.fields['r0g_ohm_per_km']['value']/k}

    def resistances_of_case(self, case):
        """``(resistances, factor)``: the resistances (Ohm/km) as in
        :meth:`sc_resistances`, and the factor that brings them to the temperature
        of ``case``:

        * 'max', the largest fault current: 20 degC.
        * 'min', the smallest: the conductor end temperature, as pandapower does.
        * 'load', the load flow: the working temperature. R and R0n are the values
          that pandapower gets for its load flow, with their decimals. The
          protective conductor is taken at the temperature of the phases."""
        r = self.sc_resistances()
        if case == 'load':
            r_1, r_0n = self.fields['r_ohm_per_km']['value'], self.fields['r0n_ohm_per_km']['value']
            factor = r_1/r['r'] if r['r'] else 1
            return {'r': r_1, 'r0n': r_0n, 'r0g': r_0n if self.has_pen() else r['r0g']*factor}, 1
        return r, 1 if case == 'max' else 1 + 0.004*(self.fields['endtemp_degree']['value'] - 20)

    def loop_impedance(self, case='max'):
        """Line to earth fault loop impedance (2*Z1 + Z0)/3 of the whole line
        (Ohm, parallel circuits included), with the resistances of ``case``
        (:meth:`resistances_of_case`)."""
        r, k_t = self.resistances_of_case(case)
        x_1 = self.fields['x_ohm_per_km']['value']
        r_0, x_0 = self.earth_fault_z0(r)
        z_m = complex((2*r['r'] + r_0)/3*k_t, (2*x_1 + x_0)/3)
        return z_m*self.fields['length_km']['value']/max(self.fields['parallel']['value'], 1)

    def _project_value(self, page, code, default):
        """Value of a project setting, or ``default`` without settings"""
        settings = self.kwargs.get('project_settings') or {}
        try:
            return settings[page][code]['value']
        except (KeyError, TypeError):
            return default

    def earth_fault_z0(self, resistances=None):
        """Zero sequence (R0, X0) in Ohm/km at 20 degC for the earth fault
        models: R0g, X0g as entered or worked out by the line type. A generic
        line whose return conductor is not connected at both ends returns
        through earth: its earth return Z0 = Z1 + 3*Z_cs at the distance D,
        as for bus trunking (ADR 0047 2d, 2e). With circuits in parallel, an
        earth return includes their coupling through the earth (C30).
        ``resistances``: other values than those at 20 degC."""
        r = resistances or self.sc_resistances()
        if self.has_return_data() and self.return_bonding() != 'both':
            z_0 = self.earth_return_z0_per_km()
        else:
            z_0 = complex(r[self.return_field('r0')[:3]], self.fields[self.return_field('x0')]['value'])
        # Earth return with circuits in parallel: pandapower divides Z0 by
        # the number of circuits n, but they share one earth path. The
        # coupling between them adds 3*(n-1)*Z_m to the Z0 of each circuit,
        # so that the n circuits give Z0/n + 3*(n-1)/n*Z_m (backlog C30).
        if self.earth_return() and self.earth_coupled():
            n = self.parallel_circuits()
            f_hz = self._project_value('Simulation', 'grid_frequency', 50)
            rho = self._project_value('Earthing', 'soil_resistivity', 100)
            z_0 += 3*(n - 1)*self.parallel_mutual_per_km(f_hz, rho)
        return z_0.real, z_0.imag

    def earth_return_z0_per_km(self):
        """Earth return zero sequence (Ohm/km, 20 degC) of the generic line
        from the distance D: Z0 = Z1 + 3*Z_cs, Z_cs the coupling of a current
        in the ground with a conductor at D (Carson, IEC 60909-2), with the
        project frequency and the line's earth resistivity"""
        f_hz = self._project_value('Simulation', 'grid_frequency', 50)
        rho = self.soil_resistivity(self._project_value('Earthing', 'soil_resistivity', 100))
        z_cs = earth_coupling_per_km(f_hz, rho, self.fields['return_distance_mm']['value'])
        return complex(self.sc_resistances()['r'], self.fields['x_ohm_per_km']['value']) + 3*z_cs

    def return_split_per_km(self, case='max'):
        """Phase and return conductor impedances per km of one circuit
        (ADR 0047 section 2e): phase z = Z1, return z = (Z0g - Z1)/3, so
        that their sum is the loop with the return conductor alone,
        (2*Z1 + Z0g)/3. With a PEN, Z0n takes the place of Z0g. Resistances at the temperature of the case, as
        loop_impedance."""
        r, k_t = self.resistances_of_case(case)
        x_1 = self.fields['x_ohm_per_km']['value']
        r_0 = r[self.return_field('r0')[:3]]
        x_0 = self.fields[self.return_field('x0')]['value']
        z_ph = complex(r['r']*k_t, x_1)
        z_ret = complex((r_0 - r['r'])/3*k_t, (x_0 - x_1)/3)
        return z_ph, z_ret

    def has_return_data(self):
        """True when the generic line gives its return conductor: D is known
        and R0g (R0n for a PEN) has a return conductor resistance above 0
        (R0g > R). Other line types have their own data."""
        if 'return_distance_mm' not in self.fields:
            return False
        r_1 = self.fields['r_ohm_per_km']['value']
        r_0 = self.fields[self.return_field('r0')]['value']
        return self.fields['return_distance_mm']['value'] > 0 and r_0 - r_1 > 0

    def return_path_section(self, f_hz, rho_ohm_m, case='max', connected=False):
        """All conductors of the line (:class:`Section`) for the largest fault
        current ('max', cold conductors), the smallest ('min', hot ones) or the load
        flow ('load', working temperature).

        The phase and the protective conductor are those of
        :meth:`phase_and_return_section`, which says what ``connected`` is. Z1 and
        Z0n add the coupling between the phases and the neutral (ADR 0086 D2),
        with the values and decimals that pandapower gets."""
        section = self.phase_and_return_section(f_hz, rho_ohm_m, case, connected)
        r, k_t = self.resistances_of_case(case)
        scale = self.fields['length_km']['value']/self.parallel_circuits()
        z_1 = complex(r['r']*k_t, self.fields['x_ohm_per_km']['value'])*scale
        z_0n = complex(r['r0n']*k_t, self.fields['x0n_ohm_per_km']['value'])*scale if self.has_neutral() else None
        # A PEN that is not connected at both ends is no protective conductor
        pen = self.has_pen() and section.kind != EARTH
        return equipment.with_phases_and_neutral(section, z_1, z_0n, pen, self.neutral_coupling(f_hz, rho_ohm_m))

    def is_single_phase(self):
        """True for a line that is made for a circuit of one phase, by its type or laying
        method (rule V-08). A line that does not say so may have any phases."""
        return False

    def has_neutral(self):
        """False for a line without a neutral: its data gives R0n as 10000
        Ohm/km or more"""
        return self.fields['r0n_ohm_per_km']['value'] < equipment.OPEN_ZERO_SEQUENCE

    def neutral_coupling(self, f_hz, rho_ohm_m):
        """Coupling (Ohm, whole line) of the neutral with a phase, or None: the
        neutral is as far from the phases as they are from each other"""
        return None

    def phase_and_return_section(self, f_hz, rho_ohm_m, case='max', connected=False):
        """Phase and return conductor of the generic line (ADR 0038, ADR 0047
        section 2e).

        * Without return conductor data (D = 0): a metallic return without
          earth coupling: the fault loop (from Z0g) sits between the phase
          nodes and the return ends are joined (PHASE).
        * Return conductor not connected at both ends: EARTH, with the
          earth return worked out from D (:meth:`earth_fault_z0`).
        * Otherwise COUPLED: the return conductor (from Z0g) and the earth
          path in parallel, coupled at D. The return path model solves the
          two together.

        With ``connected`` a return conductor connected at one end only
        gives its COUPLED section as if it were connected at both ends: the
        open-end fault place puts the open end on a node of its own
        (ADR 0066)."""
        if not self.has_return_data():
            return Section(PHASE, self.loop_impedance(case))
        if self.return_bonding() != 'both' and not (connected and self.return_bonding() in ('source', 'load')):
            return Section(EARTH, self.loop_impedance(case))
        # Parallel circuits divide every impedance of the section, and are
        # coupled to each other through the earth they share (C30)
        z_ph, z_ret = self.return_split_per_km(case)
        n = self.parallel_circuits()
        section = section_from_split(z_ph, z_ret, self.fields['return_distance_mm']['value'],
                                     self.fields['length_km']['value'], f_hz, self.soil_resistivity(rho_ohm_m))
        section = Section(section.kind, section.z_cc/n, section.z_ss/n, section.z_cs/n)
        return self.with_parallel_mutual(section, f_hz, rho_ohm_m)

    def return_bonding(self):
        """Where the metallic return conductor is connected (ADR 0046):
        ``'both'``, ``'source'`` or ``'load'`` (one end only), or None when
        there is no metallic return. Without return conductor data the
        generic line counts as connected at both ends, and so does a PEN: it
        carries the neutral current, so it is never left open."""
        if self.has_pen() or not self.has_return_data():
            return 'both'
        return constants.RETURN_BONDING.get(self.fields['return_conductor']['value'])

    def earth_return(self):
        """True if the earth fault current returns through earth only: the
        return conductor is not connected at both ends (ADR 0043, 0046)"""
        return self.return_bonding() != 'both'

    def metallic_loop_impedance(self, case='max'):
        """Fault loop (Ohm) from a phase to the line's own return conductor
        over the whole length, as if that conductor were connected at both
        ends. Used for a fault onto a conductor connected at one end only
        (ADR 0046).

        A line whose return conductor is connected at one end only uses an
        earth return zero sequence for faults at the nodes; it keeps the
        metallic one in ``metallic_values`` = (R1, X1, R0, X0) per km at
        20 degC. Otherwise the line's own loop is the metallic loop."""
        values = getattr(self, 'metallic_values', None)
        if values is None:
            return self.loop_impedance(case)
        r_1, x_1, r_0, x_0 = values
        _r, k_t = self.resistances_of_case(case)
        z_m = complex((2*r_1 + r_0)/3*k_t, (2*x_1 + x_0)/3)
        return z_m*self.fields['length_km']['value']/max(self.fields['parallel']['value'], 1)

    def has_pen(self):
        """True for a line whose neutral is a PEN conductor (rule E-21): CPE
        *Neutral (PEN)* on the generic line. The *PEN* line symbol is only a
        drawing mark."""
        return self.code == Line.code and self.fields['cpe']['value'] == constants.LINE_CPE_PEN

    def set_text_field_value(self, code, value):
        ElementModel.set_text_field_value(self, code, value)
        if code == 'type':
            self.update_soil_resistivity_field()
        if code == 'parallel':
            self.update_circuit_spacing_field()
        if code == 'cpe' and self.code == Line.code and not self.model_loading:
            # The line symbol follows the choice; a stored symbol is kept
            if value == constants.LINE_CPE_PEN:
                self.fields['symbol']['value'] = 'PEN'
            elif self.fields['symbol']['value'] == 'PEN':
                self.fields['symbol']['value'] = 'PE+N'
        if not self.model_loading:
            self.calculate_parameters()

    def set_model_cleanup(self):
        self.calculate_parameters()

    def calculate_parameters(self):
        self.update_circuit_spacing_field()
        if 'return_distance_mm' in self.fields:
            self.update_return_fields()
        self.calculate_damage_curve()

    def update_return_fields(self):
        """Generic line (ADR 0047 2e): show the return conductor choice and
        the earth return Z0 where they apply, and keep the metallic loop of
        a return conductor connected at one end only"""
        self.fields['return_conductor']['status_enable'] = self.has_return_data() and not self.has_pen()
        # R0g and X0g describe the separate return conductor: not used with a PEN
        for code in ('r0g_ohm_per_km', 'x0g_ohm_per_km', 'c0g_nf_per_km'):
            self.fields[code]['status_enable'] = not self.has_pen()
        earth = self.has_return_data() and self.return_bonding() != 'both'
        z_0 = self.earth_return_z0_per_km() if earth else 0j
        for code, value in (('r0e_ohm_per_km', z_0.real), ('x0e_ohm_per_km', z_0.imag)):
            self.fields[code]['value'] = round(value, 4)
            self.fields[code]['status_enable'] = earth
        # Connected at one end only: the loop with the return conductor
        # (Z0g) is kept for a fault onto it (ADR 0046)
        if self.return_bonding() in ('source', 'load'):
            # Resistances at 20 degC, as metallic_loop_impedance expects
            r = self.sc_resistances()
            self.metallic_values = (r['r'], self.fields['x_ohm_per_km']['value'],
                                    r['r0g'], self.fields['x0g_ohm_per_km']['value'])
        else:
            self.metallic_values = None

    def project_settings_changed(self, project_settings):
        """Project settings replaced: the earth return of a generic line
        follows the project frequency and earth resistivity"""
        ElementModel.project_settings_changed(self, project_settings)
        if 'return_distance_mm' in self.fields:
            self.update_return_fields()

    def insulation_final_temp(self, insulation, cross_section):
        """Final short-circuit temperature (degC) of an insulated conductor;
        PVC above 300 mm2: 140 degC (IEC 60364-4-43 Table 43A)"""
        if insulation == 'PVC' and cross_section > 300:
            return 140
        return self.insulation_ultimate_working_temp_dict[insulation]

    def conductor_k_value(self, conductor, t0, tf):
        B = self.conductor_B_dict[conductor]
        Qc = self.conductor_Qc_dict[conductor]
        delta20 = self.conductor_delta20_dict_k_calc[conductor]
        k = math.sqrt(Qc*(B+20)/delta20*math.log((B+tf)/(B+t0)))
        return k

    def neutral_size(self):
        """Cross-section of the neutral as a multiple of that of a phase conductor.
        None without a neutral, or where the data does not give it.

        The data of these lines has no size, only the resistance R0n = R + 3*Rn. The
        neutral is taken to be of the material of the phases, so its size follows
        from R/Rn."""
        r_1, r_0n = self.fields['r_ohm_per_km']['value'], self.fields['r0n_ohm_per_km']['value']
        if not self.has_neutral() or r_1 <= 0 or r_0n <= r_1:
            return None
        return 3*r_1/(r_0n - r_1)

    def rated_current(self):
        """Current (A) the phase conductors carry without a time limit, or 0 if it is
        not known"""
        return self.fields['max_i_ka']['value']*1000*self.fields['df']['value']*self.fields['parallel']['value']

    def withstand_time(self, i_a, size=1):
        """Time (s) in which the current ``i_a`` (A) heats a conductor to the highest
        temperature it withstands. ``size`` is its cross-section as a multiple of that
        of a phase conductor.

        * Up to 5 s: t = (k S / I)^2, as no heat leaves the conductor in that time.
        * Longer: the damage curve, which runs on to 1.45 times the rated current
          at 1 h. A neutral has the curve of a phase conductor at ``size`` times the
          current. The rating of the neutral is worked out in the same way (ADR 0040).
        * Below 1.45 times the rated current: 1 h, the end of the curve.
        * Without a rated current the curve ends at 10 s. The formula is used for
          longer times too. It gives a shorter time than the conductor withstands."""
        i_phase = i_a/size
        t_s = (self.fields['phase_sc_current_rating']['value']*1000*self.fields['parallel']['value']/i_phase)**2
        i_end = 1.45*self.rated_current()
        if t_s <= 5 or i_end <= 0:
            return t_s
        if i_phase <= i_end:
            return 3600
        return min(self.damage_model.get_time(i_phase, 'damage'), default=t_s)

    def calculate_damage_curve(self):
        # Damage curve
        title = (self.fields['ref']['value'])
        i_n = self.fields['max_i_ka']['value']*1000 * self.fields['df']['value'] * self.fields['parallel']['value']
        i_z = i_n*1.45
        i_sc = self.fields['phase_sc_current_rating']['value']*1000 * self.fields['parallel']['value']
        curve_u = [('point', i_z, 3600),
                    ('point', i_sc/math.sqrt(10), 10),
                    ('point', i_sc/math.sqrt(0.01), 0.01)]
        if i_z <= 0:
            # No current rating (size and method not in the tables): only the
            # adiabatic short circuit part is known
            curve_u = curve_u[1:]
        curve_l = []
        curves = {'curve_u': curve_u, 'curve_l': curve_l}
        param = {}
        self.damage_model = ProtectionModel(title, param, curves, element_type='damage')
        self.fields['dcurve']['value'] = self.damage_model.get_evaluated_model(self.fields)


class LTCableIEC(Line):
    """Cable element"""

    code = 'element_line_cable'
    name = 'LV Cable (IEC)'
    group = 'Components'
    icon = abs_path('icons', 'line.svg')
    tooltip = """<b>LV Cable (IEC)</b>

Creates a low voltage cable element. The parameters of the line are evaluated as per IEC standards.
"""
        
    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        Line.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('cable_iec.csv')
        self.text_model = [[(3.5,1), "${ref}", True],
                           [(3.5,None), "${parallel}#${designation}", True],
                           [(3.5,None), "${int(length_km*1000)}m", True],
                           [(3.5,None), "${name}", True]]
        
        # Data dropdowns
        self.laying_types = ['Reference method A1 - \nInsulated conductors in conduit \nin a thermally insulated wall', 
                        'Reference method A2 - \nMulti-core cable in conduit \nin a thermally insulated wall',
                        'Reference method B1 - \nInsulated conductors in conduit \non a wooden wall', 
                        'Reference method B2 - \nMulti-core cable in conduit \non a wooden wall',
                        'Reference method C - \nMulti-core cable \non a wooden wall',
                        'Reference method D1 - \nMulti-core cable in ducts \nin the ground',
                        'Reference method D2 - \nMulti-core cable\nin the ground',
                        'Reference method E - \nMulti-core cable \nin free air',
                        'Reference method F - \nSingle-core cables touching \nin free air',
                        'Reference method G - \nSingle-core cables spaced \nin free air',]
        self.laying_types_images = ['cable_iec_a1.svg',
                                    'cable_iec_a2.svg',
                                    'cable_iec_b1.svg',
                                    'cable_iec_b2.svg',
                                    'cable_iec_c.svg',
                                    'cable_iec_d1.svg',
                                    'cable_iec_d2.svg',
                                    'cable_iec_e.svg',
                                    'cable_iec_f.svg',
                                    'cable_iec_g.svg']
        self.conductor_materials = ['Copper','Aluminium']
        self.insulation_materials = ['PVC', 'XLPE/EPR']
        self.cpe_list = ['None', 'Neutral', 'As an additional core\nin cable/ conduit', 
                         'Cable armour', 'External CPE conductor', 
                         'Armour in parallel\nwith external CPC conductor']
        self.cpe_materials = ['Copper','Aluminium','Steel']
        self.cpe_insulation = ['PVC','XLPE/EPR']
        ground_arrangements_1 = ['Ducts touching', 'Spaced 0.25m', 'Spaced 0.5m', 'Spaced 1.0m']
        ground_arrangements_2 = ['Cables touching', 'Spaced one cable dia', 'Spaced 0.125m', 'Spaced 0.25m', 'Spaced 0.5m']
        surface_arrangements = ['Bunched', 'Single layer on wall, floor',  'Single layer fixed directly\nunder a wooden ceiling']
        air_arrangements = ['Perforated cable tray\n(Touching)', 
                            'Perforated cable tray\n(Spaced)',
                            'Vertical Perforated cable tray\n(Touching)',
                            'Vertical Perforated cable tray\n(Spaced)', 
                            'Unperforated cable tray\n(Touching)', 
                            'Cable ladder/ cleats\n(Touching)',
                            'Cable ladder/ cleats\n(Spaced)']
        # Method F (IS 732:2019 Table 40): touching in flat formation (Tables
        # 29 to 32 column 6) or in trefoil groups spaced 2 De (column 5)
        self.f_arrangements = ['Perforated cable tray\n(Flat, touching)',
                               'Vertical perforated cable tray\n(Flat, touching)',
                               'Cable ladder/ cleats\n(Flat, touching)',
                               'Perforated cable tray\n(Trefoil)',
                               'Vertical perforated cable tray\n(Trefoil)',
                               'Cable ladder/ cleats\n(Trefoil)']
        # Method G: flat, spaced one cable diameter (columns 7 and 8)
        self.g_arrangements = ['Horizontal\n(Spaced)', 'Vertical\n(Spaced)']
        self.laying_arrangements_dict = {self.laying_types[0]: ['Bunched'],
                                 self.laying_types[1]: ['Bunched'],
                                 self.laying_types[2]: ['Bunched'],
                                 self.laying_types[3]: ['Bunched'],
                                 self.laying_types[4]: surface_arrangements,
                                 self.laying_types[5]: ground_arrangements_1,
                                 self.laying_types[6]: ground_arrangements_2,
                                 self.laying_types[7]: air_arrangements,
                                 self.laying_types[8]: self.f_arrangements,
                                 self.laying_types[9]: self.g_arrangements}
        # Sizes of IS 732:2019 Tables 21 to 32; 400 to 630 sq.mm only have
        # ratings for methods F and G (single-core cables)
        cross_sections_cu = [1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400, 500, 630]
        cross_sections_al = [2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300, 400, 500, 630]
        self.cross_section_dict = {self.conductor_materials[0]: cross_sections_cu,
                                   self.conductor_materials[1]: cross_sections_al,}
        ambient_temps_pvc = [10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]
        ambient_temps_xlpe = [10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80]
        self.ambient_temp_dict = {self.insulation_materials[0]: ambient_temps_pvc,
                                  self.insulation_materials[1]: ambient_temps_xlpe}
        no_groups_abc_1 = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '12', '16', '20']
        no_groups_abc_2 = ['1', '2', '3', '4', '5', '6', '7', '8', '>8']
        no_groups_d = ['1', '2', '3', '4', '5', '6']
        no_groups_e_1 = ['1', '2', '3', '4', '6', '9']
        no_groups_e_2 = ['1', '2', '3', '4', '6']
        self.no_groups_dict = {(0,0) : no_groups_abc_1,
                               (1,0) : no_groups_abc_1,
                               (2,0) : no_groups_abc_1,
                               (3,0) : no_groups_abc_1,
                               (4,0) : no_groups_abc_1,
                               (4,1) : no_groups_abc_2,
                               (4,2) : no_groups_abc_2,
                               (5,0) : no_groups_d,
                               (5,1) : no_groups_d,
                               (5,2) : no_groups_d,
                               (5,3) : no_groups_d,
                               (6,0) : no_groups_d,
                               (6,1) : no_groups_d,
                               (6,2) : no_groups_d,
                               (6,3) : no_groups_d,
                               (6,4) : no_groups_d,
                               (7,0) : no_groups_e_1,
                               (7,1) : no_groups_e_2,
                               (7,2) : no_groups_e_1,
                               (7,3) : no_groups_e_2,
                               (7,4) : no_groups_e_1,
                               (7,5) : no_groups_e_1,
                               (7,6) : no_groups_e_2,
                               # Table 40: circuits per tray or ladder
                               (8,0) : ['1', '2', '3'],
                               (8,1) : ['1', '2'],
                               (8,2) : ['1', '2', '3'],
                               (8,3) : ['1', '2', '3'],
                               (8,4) : ['1', '2', '3'],
                               (8,5) : ['1', '2', '3'],
                               (9,0) : ['1'],
                               (9,1) : ['1']}
        self.no_layers_dict = {(0,0) : ['1'],
                               (1,0) : ['1'],
                               (2,0) : ['1'],
                               (3,0) : ['1'],
                               (4,0) : ['1'],
                               (4,1) : ['1'],
                               (4,2) : ['1'],
                               (5,0) : ['1'],
                               (5,1) : ['1'],
                               (5,2) : ['1'],
                               (5,3) : ['1'],
                               (6,0) : ['1'],
                               (6,1) : ['1'],
                               (6,2) : ['1'],
                               (6,3) : ['1'],
                               (6,4) : ['1'],
                               (7,0) : ['1', '2', '3', '6'],
                               (7,1) : ['1', '2', '3'],
                               (7,2) : ['1', '2'],
                               (7,3) : ['1', '2'],
                               (7,4) : ['1', '2', '3', '6'],
                               (7,5) : ['1', '2', '3', '6'],
                               (7,6) : ['1', '2', '3'],
                               # Table 40: trays or ladders
                               (8,0) : ['1', '2', '3'],
                               (8,1) : ['1', '2'],
                               (8,2) : ['1', '2', '3'],
                               (8,3) : ['1', '2', '3'],
                               (8,4) : ['1', '2'],
                               (8,5) : ['1', '2', '3'],
                               (9,0) : ['1'],
                               (9,1) : ['1']}
        # IEC 60364-5-52 Table B.52.16 (ADR 0034); 0.8 in files before ADR 0034 means 0.7
        self.soil_thermal_resistivities = [0.5, 0.7, 1, 1.5, 2, 2.5, 3]
        
        # Current-carrying capacity: the published cells of IS 732:2019
        # Tables 21 to 32 (standards.tabulated_capacity, ADR 0041)
        self.rating_covered = True

        # Reduction factors for grouping (database/standards/derating.json)
        self.df_dict = standards.grouping_factors()
        # Correction factors (database/standards/derating.json)
        derating = standards.derating()
        self.ambient_temp_pvc_df = derating['ambient_air_temperature']['PVC']
        self.ambient_temp_xlpe_df = derating['ambient_air_temperature']['XLPE/EPR']
        self.ground_temp_pvc_df = derating['ground_temperature']['PVC']
        self.ground_temp_xlpe_df = derating['ground_temperature']['XLPE/EPR']
        self.soil_resistivity_direct_df = derating['soil_thermal_resistivity']['direct_buried']
        self.soil_resistivity_duct_df = derating['soil_thermal_resistivity']['buried_ducts']
        
        # Schematic models
        self.schem_model_ug = [ ['LINE',(2,0),(2,8), []],
                                # Symbol
                                ['LINE',(0.5,3.25),(0.5,4.75), [], 'thin'],
                                ['LINE',(1,3.5),(1,4.5), [], 'thin'],
                                ['LINE',(1.5,3.75),(1.5,4.25), [], 'thin'] ]
        self.schem_model_conduit = [ ['LINE',(2,0),(2,8), []],
                                     # Symbol
                                     ['CIRCLE', (1,4), 0.5, False, [], 'thin'] ]
        self.schem_model_surface = [ ['LINE',(2,0),(2,8), []],
                                     # Symbol
                                     ['LINE',(1.5,0.5),(1.5,1.5), [], 'thin'],
                                     ['LINE',(1,1),(1.5,0.5), [], 'thin'],
                                     ['LINE',(1,1.5),(1.5,1), [], 'thin'],
                                     ['LINE',(1,2),(1.5,1.5), [], 'thin'],
                                     ['LINE',(1.5,6.5),(1.5,7.5), [], 'thin'],
                                     ['LINE',(1,7),(1.5,6.5), [], 'thin'],
                                     ['LINE',(1,7.5),(1.5,7), [], 'thin'],
                                     ['LINE',(1,8),(1.5,7.5), [], 'thin'], ]
        self.schem_models_dict = {self.laying_types[0]: self.schem_model_conduit,
                                 self.laying_types[1]: self.schem_model_conduit,
                                 self.laying_types[2]: self.schem_model_conduit,
                                 self.laying_types[3]: self.schem_model_conduit,
                                 self.laying_types[4]: self.schem_model_surface,
                                 self.laying_types[5]: self.schem_model_ug,
                                 self.laying_types[6]: self.schem_model_ug,
                                 self.laying_types[7]: self.schem_model_surface,
                                 self.laying_types[8]: self.schem_model_surface,
                                 self.laying_types[9]: self.schem_model_surface}
                                                                                       
        # Modify existing fields
        self.fields['conductor_material'] = self.get_field_dict('str', 'Conductor material', '', self.conductor_materials[0], 
                                                                selection_list=self.conductor_materials,
                                                                alter_structure=True)
        self.fields['insulation_material'] = self.get_field_dict('str', 'Insulation', '', self.insulation_materials[0], 
                                                                 selection_list=self.insulation_materials,
                                                                 alter_structure=True)
        self.fields['r_ohm_per_km']['status_inactivate'] = True
        self.fields['g_us_per_km']['status_enable'] = False
        self.fields['r0g_ohm_per_km']['status_inactivate'] = True
        self.fields['x0g_ohm_per_km']['status_inactivate'] = True
        self.fields['r0n_ohm_per_km']['status_inactivate'] = True
        self.fields['x0n_ohm_per_km']['status_inactivate'] = True
        self.fields['c0g_nf_per_km']['status_enable'] = False
        self.fields['c0n_nf_per_km']['status_enable'] = False
        self.fields['working_temp_degree']['status_inactivate'] = True
        self.fields['endtemp_degree']['status_inactivate'] = True
        self.fields['max_i_ka']['status_inactivate'] = True
        self.fields['type']['status_enable'] = False
        self.fields['type']['value'] = 'Under Ground'
        self.fields['symbol']['status_enable'] = False
        self.fields['phase_sc_current_rating']['status_inactivate'] = True
        self.fields['cpe_sc_current_rating']['status_inactivate'] = True
        self.fields['df']['status_inactivate'] = True
        self.fields['length_km']['alter_structure'] = True
        
        # Add new fields
        self.fields['head_line'] = self.get_field_dict('heading', 'Line sizing', '', '')
        self.fields['conductor_cross_section'] = self.get_field_dict('float', 'Phase nominal\ncross-sectional area', 'sq.mm.', 
                                                                     25, selection_list=cross_sections_cu,
                                                                     alter_structure=True)
        self.fields['perc_3rd_harm'] = self.get_field_dict('int', '3rd harmonic content\nof line current', '%', 0,
                                                          alter_structure=True)
        self.fields['neutral_xsec'] = self.get_field_dict('float', 'Neutral cross-sectional area', 'xSph', 1,
                                                          alter_structure=True)
        self.fields['type_of_cable'] = self.get_field_dict('str', 'Type', '', '3ph', selection_list=['1ph','3ph'],
                                                           alter_structure=True)
        self.fields['head_cpe'] = self.get_field_dict('heading', 'CPE sizing', '', '')
        # The default of a new cable is armour, set at the end of __init__
        self.fields['cpe'] = self.get_field_dict('str', 'CPE Conductor', '', self.cpe_list[1],
                                                 selection_list=self.cpe_list,
                                                 alter_structure=True,)
        # Return conductor (ADR 0043): a CPE connected at both ends carries
        # the earth fault current back; otherwise the return is through earth
        self.fields['return_conductor'] = self.get_field_dict('str', 'Return conductor', '', constants.RETURN_CONNECTED,
                                                              selection_list=list(constants.RETURN_VALUES),
                                                              alter_structure=True)
        # Armour of the default 4-core 25 sq.mm copper cable: steel wire,
        # 77 sq.mm, as the '4x25 2XWY' entry of the cable library
        self.fields['armour_material'] = self.get_field_dict('str', 'Armour material', '', self.cpe_materials[2],
                                                                selection_list=self.cpe_materials,
                                                                alter_structure=True,
                                                                status_enable=False)
        self.fields['armour_cross_section'] = self.get_field_dict('float', 'Armour nominal\ncross-sectional area', 'sq.mm.', 
                                                                  77, alter_structure=True,
                                                                  status_enable=False)
        self.fields['cpe_material'] = self.get_field_dict('str', 'CPE material', '', self.cpe_materials[0], 
                                                                selection_list=self.cpe_materials,
                                                                alter_structure=True,
                                                                status_enable=False)
        self.fields['cpe_insulation'] = self.get_field_dict('str', 'CPE insulation', '', self.cpe_insulation[0], 
                                                                selection_list=self.cpe_insulation,
                                                                alter_structure=True,
                                                                status_enable=False)
        self.fields['cpe_cross_section'] = self.get_field_dict('float', 'CPE nominal\ncross-sectional area', 'sq.mm.', 
                                                               0, alter_structure=True,
                                                               status_enable=False)
        self.fields['armour_sc_current_rating'] = self.get_field_dict('float', 'Isc armour (1s)', 'kA', 0, status_inactivate=True, status_enable=False)
        self.fields['ext_cpe_sc_current_rating'] = self.get_field_dict('float', 'Isc cpe ext (1s)', 'kA', 0, status_inactivate=True, status_enable=False)
        self.fields['head_inst'] = self.get_field_dict('heading', 'Installation', '', '')
        self.fields['laying_type'] = self.get_field_dict('str', 'Laying type', '', self.laying_types[0], 
                                                         selection_list=self.laying_types,
                                                         selection_image_list=self.laying_types_images,
                                                         alter_structure=True)
        self.fields['laying_type_sub'] = self.get_field_dict('str', 'Laying arrangement', '', 'Bunched', 
                                                             selection_list=['Bunched'],
                                                             alter_structure=True)
        self.fields['no_in_group'] = self.get_field_dict('str', '# of cables in group', '', '1', selection_list=no_groups_abc_1,
                                                         alter_structure=True)
        self.fields['no_of_layers'] = self.get_field_dict('str', '# of layers', '', '1', selection_list=['1'],
                                                          alter_structure=True)
        self.fields['ambient_temp'] = self.get_field_dict('int', 'Ambient temperature', 'degC', 30, selection_list=ambient_temps_pvc,
                                                          alter_structure=True)
        self.fields['ground_temp'] = self.get_field_dict('int', 'Ground temperature', 'degC', 20, selection_list=ambient_temps_pvc,
                                                         status_enable=False,
                                                         alter_structure=True)
        self.fields['soil_thermal_resistivity'] = self.get_field_dict('float', 'Soil thermal resistivity', 'K·m/W', 2.5, 
                                                                      selection_list=self.soil_thermal_resistivities, 
                                                                      status_enable=False,
                                                                      alter_structure=True)
        self.fields['dfs'] = self.get_field_dict('str', 'Calculated DFs', '', 'Ca=1, Cg=1, Ci=1, Ch=1', status_inactivate=True)                                              
        self.fields['user_df'] = self.get_field_dict('float', 'Additional DF', '', 1, alter_structure=True)
        # Move the earth resistivity field (from Line) after the laying
        # method, with the other installation inputs
        self.fields['soil_resistivity'] = self.fields.pop('soil_resistivity')
        # A new cable is an armoured XLPE multi-core cable laid in the ground
        # (method D2), with the armour as its protective conductor (R06).
        # These go through set_text_field_value so the dependent lists and
        # enabled fields follow, as when a user picks them; files keep their
        # stored values, as loading sets every field the same way.
        # (model_loading holds back the recalculation until all are set)
        self.model_loading = True
        self.set_text_field_value('insulation_material', self.insulation_materials[1])
        self.set_text_field_value('laying_type', self.laying_types[6])
        self.set_text_field_value('cpe', self.cpe_list[3])
        self.model_loading = False
        self.calculate_parameters()
        self.assign_tootltips()

    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        self.schem_model = copy.deepcopy(self.schem_models_dict[self.fields['laying_type']['value']])
        ## Add symbols
        SYMBOL_P = [['LINE',(1.25,5),(2.75,4.5), [], 'thin'],
                    ['LINE',(2.75,4.25),(2.75,5), [], 'thin']]
        SYMBOL_N = [['LINE',(1.25,6),(2.75,5.5), [], 'thin'],
                    ['CIRCLE', (2.75,5.5), 0.2, True, [], 'thin']]
        SYMBOL_PEN = [['LINE',(1.25,6),(2.75,5.5), [], 'thin'],
                      ['LINE',(2.75,5.25),(2.75,6), [], 'thin'],
                      ['CIRCLE', (2.375,5.625), 0.2, True, [], 'thin']]
        if self.fields['cpe']['value'] not in ['None', 'Neutral']:
            self.schem_model += SYMBOL_P
        if self.fields['cpe']['value'] == 'Neutral':
            self.schem_model += SYMBOL_PEN
        if self.fields['neutral_xsec']['value'] != 0 and self.fields['cpe']['value'] != 'Neutral':
            self.schem_model += SYMBOL_N

    def symbol_active(self):
        return bool(self.fields['in_service']['value'])
        
    def set_text_field_value(self, code, value):
        if self.fields and code in self.fields:
            if code == 'soil_thermal_resistivity' and value == 0.8:
                # Pre ADR 0034 label of the 0.7 K.m/W row (same factors)
                value = 0.7
            elif (code == 'no_in_group' and value == '>8'
                  and value not in self.fields[code]['selection_list']):
                # Method C bunched used the '>8' list before the H1 fix (row 1 of
                # Table B.52.17 has 9, 12, 16, 20)
                value = '9'
            self.fields[code]['value'] = value
            # Modify variables based on selection
            modified = {}
            if code == 'conductor_material':
                set_field_selection_list(self.fields, 'conductor_cross_section', 
                                              self.cross_section_dict[value], modified)
            elif code == 'insulation_material':
                set_field_selection_list(self.fields, 'ambient_temp', 
                                              self.ambient_temp_dict[value], modified)
                # Ground temperatures of Table B.52.15 span the same range as Table B.52.14
                set_field_selection_list(self.fields, 'ground_temp',
                                              self.ambient_temp_dict[value], modified)
            elif code == 'laying_type':
                set_field_selection_list(self.fields, 'laying_type_sub', 
                                              self.laying_arrangements_dict[value], modified)
                if value in self.laying_types[5:7]:
                    self.fields['ground_temp']['status_enable'] = True
                    self.fields['ambient_temp']['status_enable'] = False
                    self.fields['soil_thermal_resistivity']['status_enable'] = True
                else:
                    self.fields['ground_temp']['status_enable'] = False
                    self.fields['ambient_temp']['status_enable'] = True
                    self.fields['soil_thermal_resistivity']['status_enable'] = False
                code1 = self.fields['laying_type']['selection_list'].index(value)
                code2 = 0
                set_field_selection_list(self.fields, 'no_in_group', 
                                              self.no_groups_dict[code1, code2], modified)
                set_field_selection_list(self.fields, 'no_of_layers', 
                                              self.no_layers_dict[code1, code2], modified)
            elif code == 'laying_type_sub':
                code1 = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
                code2 = self.fields['laying_type_sub']['selection_list'].index(value)
                set_field_selection_list(self.fields, 'no_in_group', 
                                              self.no_groups_dict[code1, code2], modified)
                set_field_selection_list(self.fields, 'no_of_layers', 
                                              self.no_layers_dict[code1, code2], modified)
            elif code == 'cpe':
                code_cpe = self.fields['cpe']['selection_list'].index(value)
                self.fields['return_conductor']['status_enable'] = code_cpe != 0
                if code_cpe in (0,1):
                    self.fields['armour_material']['status_enable'] = False
                    self.fields['armour_cross_section']['status_enable'] = False
                    self.fields['cpe_material']['status_enable'] = False
                    self.fields['cpe_insulation']['status_enable'] = False
                    self.fields['cpe_cross_section']['status_enable'] = False
                    self.fields['armour_sc_current_rating']['status_enable'] = False
                    self.fields['ext_cpe_sc_current_rating']['status_enable'] = False
                elif code_cpe in (2, 4):
                    self.fields['armour_material']['status_enable'] = False
                    self.fields['armour_cross_section']['status_enable'] = False
                    self.fields['cpe_material']['status_enable'] = True
                    self.fields['cpe_insulation']['status_enable'] = True
                    self.fields['cpe_cross_section']['status_enable'] = True
                    self.fields['armour_sc_current_rating']['status_enable'] = False
                    self.fields['ext_cpe_sc_current_rating']['status_enable'] = False
                elif code_cpe == 3:
                    self.fields['armour_material']['status_enable'] = True
                    self.fields['armour_cross_section']['status_enable'] = True
                    self.fields['cpe_material']['status_enable'] = False
                    self.fields['cpe_insulation']['status_enable'] = False
                    self.fields['cpe_cross_section']['status_enable'] = False
                    self.fields['armour_sc_current_rating']['status_enable'] = True
                    self.fields['ext_cpe_sc_current_rating']['status_enable'] = False
                elif code_cpe == 5:
                    self.fields['armour_material']['status_enable'] = True
                    self.fields['armour_cross_section']['status_enable'] = True
                    self.fields['cpe_material']['status_enable'] = True
                    self.fields['cpe_insulation']['status_enable'] = True
                    self.fields['cpe_cross_section']['status_enable'] = True
                    self.fields['armour_sc_current_rating']['status_enable'] = True
                    self.fields['ext_cpe_sc_current_rating']['status_enable'] = True
            if not self.model_loading:
                self.calculate_parameters()
            return modified

    def values_after_change(self, codes, library_item=None):
        """The protective conductor of a cable that has just lost its armour,
        and the laying method of a cable from the library"""
        return {**self._cpe_without_armour(codes), **self._laying_of_library_item(library_item or {})}

    def _laying_of_library_item(self, item):
        """A library cable names the laying methods that suit it, the usual one
        first ('B1, A1'). A method of this list is kept, as the user may have
        chosen it. Any other method would give the rating of another kind of
        cable, or none, so the first of the list takes its place."""
        named = [method.strip() for method in (item.get('laying_methods') or '').split(',')]
        # A user library may name none, or one that is not in the tables
        methods = [method for method in named if method in standards.METHODS]
        laid = standards.METHODS[self.laying_types.index(self.fields['laying_type']['value'])]
        if not methods or laid in methods:
            return {}
        values = {'laying_type': self.laying_types[standards.METHODS.index(methods[0])]}
        if methods[0] == 'F':
            # Trefoil has a lower rating than flat, so it is the safe side
            values['laying_type_sub'] = self.f_arrangements[3]
        return values

    def _cpe_without_armour(self, codes):
        """A cable that has just lost its armour cannot use it as protective
        conductor: it gets an additional core instead, of the material and
        insulation of the phase conductors and the size of IEC 60364-5-54
        Table 54.2. Other choices of the protective conductor are kept."""
        fields = self.fields
        if ('armour_cross_section' not in codes or 'cpe' in codes
                or fields['armour_cross_section']['value'] or fields['cpe']['value'] != self.cpe_list[3]):
            return {}
        material = fields['conductor_material']['value']
        size = standards.protective_conductor_size(fields['conductor_cross_section']['value'],
                                                   self.cross_section_dict[material])
        return {'cpe': self.cpe_list[2],
                'cpe_material': material,
                'cpe_insulation': fields['insulation_material']['value'],
                'cpe_cross_section': size}

    def sc_resistances(self):
        """Resistances at 20 degC computed by calculate_parameters"""
        return {key: round(value, 3) for key, value in self.sc_resistance_values.items()}

    def phase_and_return_section(self, f_hz, rho_ohm_m, case='max', connected=False):
        """Phase and return conductor of the cable (ADR 0038 section 4).

        Without a CPE the cable has no metallic return (EARTH). Otherwise it is
        COUPLED: the metallic loop is the short circuit loop (2*Z1 + Z0)/3,
        and the earth coupling uses Carson terms with an estimated core
        spacing. The spacing need not be exact, because at LV the resistance
        dominates.

        With ``connected`` a CPE connected at one end only gives its COUPLED
        section as if it were connected at both ends, from its metallic loop
        (``metallic_values``), for the open-end fault place (ADR 0066)."""
        code_cpe = self.fields['cpe']['selection_list'].index(self.fields['cpe']['value'])
        one_end = (connected and self.return_bonding() in ('source', 'load')
                   and getattr(self, 'metallic_values', None) is not None)
        if self.earth_return() and not one_end:
            return Section(EARTH, self.loop_impedance(case))

        # Step 1: metallic fault loop per km (same as loop_impedance, or as
        # metallic_loop_impedance for a CPE connected at one end only)
        r, k_t = self.resistances_of_case(case)
        if one_end:
            r_1, x_1, r_0, x_0 = self.metallic_values
            r = {'r': r_1}
            z_m = complex((2*r_1 + r_0)/3*k_t, (2*x_1 + x_0)/3)
        else:
            x_1 = self.fields['x_ohm_per_km']['value']
            x_0 = self.fields['x0g_ohm_per_km']['value']
            z_m = complex((2*r['r'] + r['r0g'])/3*k_t, (2*x_1 + x_0)/3)

        # Step 2: estimated distance from the phase core to the return
        # conductor (mm), by where the return conductor is
        s_ph = self.fields['conductor_cross_section']['value']
        r_c = math.sqrt(max(s_ph, 0)/math.pi)
        r_bundle = 2.42*(r_c + 1)  # Core bundle radius of a 4 core cable, mm
        if code_cpe == 1:  # Neutral core used as PEN
            r_r = math.sqrt(s_ph*self.fields['neutral_xsec']['value']/math.pi)
            d_cs = r_c + r_r + 2
        elif code_cpe == 2:  # Additional core in the cable
            d_cs = r_c + math.sqrt(self.fields['cpe_cross_section']['value']/math.pi) + 2
        elif code_cpe == 4:  # Separate conductor laid alongside
            d_cs = r_bundle + 3 + math.sqrt(self.fields['cpe_cross_section']['value']/math.pi)
        else:  # Armour (3), armour with external CPE (5)
            d_cs = r_bundle + 2
        section = section_from_loop(z_m, r['r']*k_t, s_ph, d_cs, self.fields['length_km']['value'],
                                    self.fields['parallel']['value'], f_hz, self.soil_resistivity(rho_ohm_m))
        # Step 3: coupling between parallel circuits through the earth (C30)
        return self.with_parallel_mutual(section, f_hz, rho_ohm_m)

    def is_single_phase(self):
        return self.fields['type_of_cable']['value'] == '1ph'

    def has_pen(self):
        """True when the neutral core is the protective conductor (CPE
        *Neutral*): a PEN, which belongs to TN-C (rule E-21)"""
        return self.fields['cpe']['value'] == 'Neutral'

    def earth_return(self):
        """True if the earth fault current returns through earth only: no
        CPE, or a CPE that is not connected at both ends (ADR 0043). A CPE
        connected at one end only floats at the other, so for faults at
        the nodes it carries no current either (ADR 0046)."""
        return self.return_bonding() != 'both'

    def return_bonding(self):
        """``'both'``, ``'source'``, ``'load'`` or None (no CPE, or a CPE
        that is not connected), see :meth:`Line.return_bonding`"""
        if self.fields['cpe']['value'] == self.cpe_list[0]:
            return None
        return constants.RETURN_BONDING.get(self.fields['return_conductor']['value'])

    def set_model_cleanup(self):
        self.calculate_parameters()
            
    def calculate_parameters(self):
        self.update_soil_resistivity_field()
        self.update_circuit_spacing_field()
        Sph = self.fields['conductor_cross_section']['value']
        L = self.fields['length_km']['value']
        x_1 = self.fields['x_ohm_per_km']['value']
        open_imp_value = 10000
        
        phase_material = self.fields['conductor_material']['value']
        phase_insulation = self.fields['insulation_material']['value']
        armour_material = self.fields['armour_material']['value']
        armour_cross_section = self.fields['armour_cross_section']['value']
        cpe_material = self.fields['cpe_material']['value']
        cpe_insulation = self.fields['cpe_insulation']['value']
        cpe_cross_section = self.fields['cpe_cross_section']['value']
        phase_working_temp = self.insulation_max_working_temp_dict[phase_insulation]
        ambient_temp = self.fields['ambient_temp']['value']
        neutral_xsec_times = self.fields['neutral_xsec']['value']
        i_nuetral_frac = self.fields['perc_3rd_harm']['value']*3/100
        
        code_laying_type = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        code_laying_sub_type = self.fields['laying_type_sub']['selection_list'].index(self.fields['laying_type_sub']['value'])
        code_no_in_group = self.fields['no_in_group']['selection_list'].index(self.fields['no_in_group']['value'])
        code_no_of_layers = self.fields['no_of_layers']['selection_list'].index(self.fields['no_of_layers']['value'])
        code_insulation_material = self.fields['insulation_material']['selection_list'].index(self.fields['insulation_material']['value'])
        code_soil_thermal_resistivity = self.fields['soil_thermal_resistivity']['selection_list'].index(self.fields['soil_thermal_resistivity']['value'])
        code_ambient_temp = self.fields['ambient_temp']['selection_list'].index(self.fields['ambient_temp']['value'])
        code_ground_temp = self.fields['ground_temp']['selection_list'].index(self.fields['ground_temp']['value'])
        code_cpe = self.fields['cpe']['selection_list'].index(self.fields['cpe']['value'])
        
        B_ph = self.conductor_B_dict[phase_material]
        resistivity_20_ph = self.conductor_delta20_dict[phase_material]

        f_hz = self.kwargs['project_settings']['Simulation']['grid_frequency']['value']
        mu_0 = 4*math.pi*10**-7
        omega = 2*math.pi*f_hz
        
        # Impedence

        def x_0_core(a_return):
            """Zero sequence reactance (Ohm/km) with the whole return in one
            core of the cable (neutral or CPE core) of ``a_return`` sq.mm.

            For four equal cores laid up on a square the mean distance from
            the phases to the return core equals the mean distance between
            the phases, and the phase-return loop is 2*Z1, so X0 = 4*X1
            (averaged over the three phases). A smaller return core has a
            smaller geometric mean radius, which adds
            3*(omega*mu_0/(4*pi))*ln(Ap/An) (about 0.065 Ohm/km at 50 Hz for
            a half size core). Owner derivation, 2026-12-11 (backlog C02)."""
            x_0 = 4*x_1
            if Sph > 0 and a_return and a_return > 0:
                x_0 += 3*omega*mu_0/(4*math.pi)*1000*math.log(Sph/a_return)
            return x_0

        def impedances(t_w, t_a, earth_return=None):
            """Resistances and zero sequence reactances (Ohm/km) with the
            phase, core CPE and armour at t_w and an external CPE at t_a.
            ``earth_return`` False gives the metallic zero sequence even when
            the CPE is not connected at both ends (default: as entered)."""
            r_ph = open_imp_value if Sph == 0 else resistivity_20_ph*(B_ph+t_w)/(B_ph+20)*10**6/Sph
            r_n = open_imp_value if neutral_xsec_times == 0 else r_ph/neutral_xsec_times
            # Positive sequence
            r_1 = r_ph
            # Zero sequence for neutral return: R0 = R1 + 3*Rn, X0 from the
            # core geometry (neutral of neutral_xsec times the phase size)
            r_0n = r_ph + 3*r_n
            x_0n = x_0_core(Sph*neutral_xsec_times)
            # Zero sequence for ground return
            if code_cpe == 0:
                # As per IEC 60909-2 eq.(1 & 3) following equation for earth return path can be derived
                # omega*mu_0/(2*math.pi)*(math.log(delta/(d_e)))
                # Value of this equation evaluats to around 0.7 for normal values of delta (930-10,000)
                # and seperation distance (0.01-0.05) applicable to cables.
                # This approxiate value is assumed here for simplified analysis.
                r_0 = r_1 + 3*omega*mu_0/8*1000  # As per IEC 60909-2 eq.(3)
                x_0 = x_1 + 3*0.7
                self.text_model = [[(3.5,1), "${ref}", True],
                               [(3.5,None), "${parallel}#${designation}", True],
                               [(3.5,None), "${int(length_km*1000)}m", True],
                               [(3.5,None), "${name}", True]]
            elif code_cpe == 1:
                # PEN: the neutral core carries the return
                r_0 = r_ph + 3*r_n
                x_0 = x_0n
                self.text_model = [[(3.5,1), "${ref}", True],
                               [(3.5,None), "${parallel}#${designation}", True],
                               [(3.5,None), "PEN", True],
                               [(3.5,None), "${int(length_km*1000)}m", True],
                               [(3.5,None), "${name}", True]]
            elif code_cpe == 2:
                B_cpe = self.conductor_B_dict[cpe_material]
                resistivity_20_cpe = self.conductor_delta20_dict[cpe_material]
                resistivity_working_cpe = resistivity_20_cpe*(B_cpe+t_w)/(B_cpe+20)
                r_0 = open_imp_value if cpe_cross_section == 0 else r_ph + 3*resistivity_working_cpe*10**6/cpe_cross_section
                # Additional core in the cable: the CPE core carries the return
                x_0 = x_0_core(cpe_cross_section)
                mat_code = self.material_code[cpe_material]
                ins_code = self.insulation_code[cpe_insulation]
                self.text_model = [[(3.5,1), "${ref}", True],
                               [(3.5,None), "${parallel}#${designation}", True],
                               [(3.5,None), "PE:${int(cpe_cross_section)} " + mat_code + "/" + ins_code, True],
                               [(3.5,None), "${int(length_km*1000)}m", True],
                               [(3.5,None), "${name}", True]]
            elif code_cpe == 3:
                B_ar = self.conductor_B_dict[armour_material]
                resistivity_20_ar = self.conductor_delta20_dict[armour_material]
                resistivity_working_ar = resistivity_20_ar*(B_ar+t_w)/(B_ar+20)
                magnetic_effect = 1.1 if armour_material == 'Steel' else 1
                r_0 = open_imp_value if armour_cross_section == 0 else r_ph + 3*magnetic_effect*resistivity_working_ar*10**6/armour_cross_section  # IEE Guidance notes 6, 6.3.1, 6.3.3
                x_0 = x_1 + 3*(0.3 - x_1) if armour_material == 'Steel' else x_1  # IEE Guidance notes 6, 6.3.1, 6.3.3
                mat_code = self.material_code[armour_material]
                self.text_model = [[(3.5,1), "${ref}", True],
                               [(3.5,None), "${parallel}#${designation}", True],
                               [(3.5,None), "PE:Ar/" + mat_code, True],
                               [(3.5,None), "${int(length_km*1000)}m", True],
                               [(3.5,None), "${name}", True]]
            elif code_cpe == 4:
                B_cpe = self.conductor_B_dict[cpe_material]
                resistivity_20_cpe = self.conductor_delta20_dict[cpe_material]
                resistivity_working_cpe = resistivity_20_cpe*(B_cpe+t_a)/(B_cpe+20)
                r_0 = open_imp_value if cpe_cross_section == 0 else r_ph + 3*resistivity_working_cpe*10**6/cpe_cross_section
                x_0 = x_1 + 3*0.08  # IS 732 Annex Y
                mat_code = self.material_code[cpe_material]
                ins_code = self.insulation_code[cpe_insulation]
                self.text_model = [[(3.5,1), "${ref}", True],
                               [(3.5,None), "${parallel}#${designation}", True],
                               [(3.5,None), "PE:${int(cpe_cross_section)} " + mat_code + "/" + ins_code, True],
                               [(3.5,None), "${int(length_km*1000)}m", True],
                               [(3.5,None), "${name}", True]]
            elif code_cpe == 5:
                B_cpe = self.conductor_B_dict[cpe_material]
                resistivity_20_cpe = self.conductor_delta20_dict[cpe_material]
                resistivity_working_cpe = resistivity_20_cpe*(B_cpe+t_a)/(B_cpe+20)
                B_ar = self.conductor_B_dict[armour_material]
                resistivity_20_ar = self.conductor_delta20_dict[armour_material]
                resistivity_working_ar = resistivity_20_ar*(B_ar+t_w)/(B_ar+20)
                magnetic_effect = 1.1 if armour_material == 'Steel' else 1
                r_ar = open_imp_value if armour_cross_section == 0 else magnetic_effect*resistivity_working_ar*10**6/armour_cross_section
                r_cpe = open_imp_value if cpe_cross_section == 0 else resistivity_working_cpe*10**6/cpe_cross_section
                r_0 = r_ph + 3*(1/(1/r_ar + 1/r_cpe))  # Appendix 16 – Electrical Research Association Report (ERA) report on armoured cables with external CPCs
                x_0 = x_1 + 3*(0.4 - x_1) if armour_material == 'Steel' else x_1 # Appendix 16 – Electrical Research Association Report (ERA) report on armoured cables with external CPCs
                ar_mat_code = self.material_code[armour_material]
                mat_code = self.material_code[cpe_material]
                ins_code = self.insulation_code[cpe_insulation]
                self.text_model = [[(3.5,1), "${ref}", True],
                               [(3.5,None), "${parallel}#${designation}", True],
                               [(3.5,None), "PE:${int(cpe_cross_section)} " + mat_code + "/" + ins_code + ", Ar/" + ar_mat_code, True],
                               [(3.5,None), "${int(length_km*1000)}m", True],
                               [(3.5,None), "${name}", True]]
            if code_cpe != 0 and (self.earth_return() if earth_return is None else earth_return):
                # CPE not connected at both ends: zero sequence with earth
                # return, as for a cable without CPE (ADR 0043)
                r_0 = r_1 + 3*omega*mu_0/8*1000
                x_0 = x_1 + 3*0.7
            return r_1, r_0n, x_0n, r_0, x_0

        # Power flow: conductors at operating temperature
        r_1, r_0n, x_0n, r_0, x_0 = impedances(phase_working_temp, ambient_temp)
        # Short circuit: all conductors at 20 degC (IEC 60909-0 eq. 14, ADR 0034)
        r_1_sc, r_0n_sc, _, r_0_sc, _ = impedances(20, 20)
        self.sc_resistance_values = {'r': r_1_sc, 'r0n': r_0n_sc, 'r0g': r_0_sc}
        # Metallic loop of a CPE connected at one end only, at 20 degC:
        # (R1, X1, R0, X0) per km (ADR 0046)
        if self.return_bonding() in ('source', 'load'):
            _, _, _, r_0_m, x_0_m = impedances(20, 20, earth_return=False)
            self.metallic_values = (r_1_sc, x_1, r_0_m, x_0_m)
        else:
            self.metallic_values = None
        
        # Current carrying capacity
        
        # Current-carrying capacity of one circuit: the published cell of
        # IS 732:2019 (ADR 0041). Step 1: the column (method, loaded
        # conductors, and for single-core cables the formation)
        method = standards.METHODS[code_laying_type]
        loaded = 2 if self.fields['type_of_cable']['value'] == '1ph' else 3
        formation = None
        if method == 'F':
            formation = 'flat' if code_laying_sub_type < 3 else 'trefoil'
        elif method == 'G':
            formation = 'horizontal' if code_laying_sub_type == 0 else 'vertical'
        # Step 2: the cell; a combination the tables do not give (for example
        # a size above 300 sq.mm in a multi-core method) has no rating
        Imax = standards.tabulated_capacity(phase_material, phase_insulation, loaded, method, Sph, formation)
        self.rating_covered = Imax is not None
        Imax = Imax or 0
        Imax_phase = Imax  # Table rating of the phase conductor
        if (self.fields['type_of_cable']['value'] != '1ph'
                and i_nuetral_frac >= neutral_xsec_times):  # Case when current rating based on neutral conductor
            Imax = Imax if i_nuetral_frac == 0 else Imax*neutral_xsec_times/i_nuetral_frac
        Imax = round(Imax) if Imax >= 20 else round(Imax*2)/2
        
        # Reduction factors
        
        Cg = self.df_dict[code_laying_type, code_laying_sub_type][code_no_of_layers][code_no_in_group]
        
        if code_laying_type == 5:
            Ci = self.soil_resistivity_duct_df[code_soil_thermal_resistivity]
        elif code_laying_type == 6:
            Ci = self.soil_resistivity_direct_df[code_soil_thermal_resistivity]
        else:
            Ci = 1
        
        # In ground
        if code_laying_type in (5,6):
            # PVC
            if self.fields['insulation_material']['value'] == self.insulation_materials[0]:
                Ca = self.ground_temp_pvc_df[code_ground_temp]
            # XLPE
            elif self.fields['insulation_material']['value'] == self.insulation_materials[1]:
                Ca = self.ground_temp_xlpe_df[code_ground_temp]
            else:
                Ca = 1
        # Other laying methods
        else:
            # PVC
            if self.fields['insulation_material']['value'] == self.insulation_materials[0]:
                Ca = self.ambient_temp_pvc_df[code_ambient_temp]
            # XLPE
            elif self.fields['insulation_material']['value'] == self.insulation_materials[1]:
                Ca = self.ambient_temp_xlpe_df[code_ambient_temp]
            else:
                Ca = 1
        
        # Effect of harmonic current (IEC 60364-5-52 Annex E: 4 and 5 core
        # cables with balanced three-phase loads only)
        if self.fields['type_of_cable']['value'] == '1ph':
            Ch = 1
        # Case when current rating based on phase conductor
        elif i_nuetral_frac < neutral_xsec_times:
            if i_nuetral_frac < 0.45*neutral_xsec_times:
                Ch = 1
            else:
                Ch = 0.86
        # Case when current rating based on neutral conductor
        else:
            if i_nuetral_frac < 1.35*neutral_xsec_times:
                Ch = 0.86
            else:
                Ch = 1
                
        # Short circuit ratings
        
        # Phase
        phase_ultimate_temp = self.insulation_final_temp(phase_insulation, Sph)
        k_ph = self.conductor_k_value(phase_material, phase_working_temp, phase_ultimate_temp)
        phase_sc_current_rating = k_ph*Sph
        
        # CPE
        if code_cpe == 0:
            armour_sc_current_rating = 0
            ext_cpe_sc_current_rating = 0
            cpe_sc_current_rating = 0
        elif code_cpe == 1:
            armour_sc_current_rating = 0
            ext_cpe_sc_current_rating = 0
            cpe_sc_current_rating = phase_sc_current_rating*neutral_xsec_times
        elif code_cpe == 2:
            cpe_ultimate_temp = self.insulation_final_temp(cpe_insulation, cpe_cross_section)
            k_cpe = self.conductor_k_value(cpe_material, phase_working_temp, cpe_ultimate_temp)
            armour_sc_current_rating = 0
            ext_cpe_sc_current_rating = 0
            cpe_sc_current_rating = k_cpe*cpe_cross_section
        elif code_cpe == 3:
            k_ar = self.conductor_k_value(armour_material, *self.armour_temp_dict[phase_insulation])
            armour_sc_current_rating = k_ar*armour_cross_section
            ext_cpe_sc_current_rating = 0
            cpe_sc_current_rating = armour_sc_current_rating
        elif code_cpe == 4:
            cpe_ultimate_temp = self.insulation_final_temp(cpe_insulation, cpe_cross_section)
            k_cpe = self.conductor_k_value(cpe_material, ambient_temp, cpe_ultimate_temp)
            armour_sc_current_rating = 0
            ext_cpe_sc_current_rating = 0
            cpe_sc_current_rating = k_cpe*cpe_cross_section
        elif code_cpe == 5:
            k_ar = self.conductor_k_value(armour_material, *self.armour_temp_dict[phase_insulation])
            cpe_ultimate_temp = self.insulation_final_temp(cpe_insulation, cpe_cross_section)
            k_cpe = self.conductor_k_value(cpe_material, ambient_temp, cpe_ultimate_temp)
            armour_sc_current_rating = k_ar*armour_cross_section
            ext_cpe_sc_current_rating = k_cpe*cpe_cross_section
            cpe_sc_current_rating = min(armour_sc_current_rating, ext_cpe_sc_current_rating)
                
        # Update fields
        
        self.fields['r_ohm_per_km']['value'] = round(r_1, 3)
        self.fields['r0n_ohm_per_km']['value'] = round(r_0n, 3)
        self.fields['x0n_ohm_per_km']['value'] = round(x_0n, 3)
        self.fields['r0g_ohm_per_km']['value'] = round(r_0, 3)
        self.fields['x0g_ohm_per_km']['value'] = round(x_0, 3)

        self.fields['working_temp_degree']['value'] = phase_working_temp
        self.fields['endtemp_degree']['value'] = phase_ultimate_temp
        self.fields['max_i_ka']['value'] = Imax/1000
        self.fields['df']['value'] = round(self.fields['user_df']['value']*Ci*Cg*Ca*Ch, 3)
        self.fields['dfs']['value'] = 'Ca={}, Cg={}, Ci={}, Ch={}'.format(Ca, Cg, Ci, Ch)
        if not self.rating_covered:
            self.fields['dfs']['value'] += '; no rating in IS 732 for this size and method'
        # Neutral rating of one circuit (ADR 0040): the phase table rating
        # scaled by the neutral size and derated like the cable. This matches
        # the sizing above, which caps the phase rating at
        # Imax*neutral_xsec/(3*h) when the neutral is the limit.
        if neutral_xsec_times > 0:
            self.neutral_rating_ka = Imax_phase*neutral_xsec_times*self.fields['df']['value']/1000
        else:
            self.neutral_rating_ka = 0
        
        self.fields['phase_sc_current_rating']['value'] = round(phase_sc_current_rating/1000, 3)
        self.fields['armour_sc_current_rating']['value'] = round(armour_sc_current_rating/1000, 3)
        self.fields['ext_cpe_sc_current_rating']['value'] = round(ext_cpe_sc_current_rating/1000, 3)
        self.fields['cpe_sc_current_rating']['value'] = round(cpe_sc_current_rating/1000,3)

        self.calculate_damage_curve()

    def neutral_size(self):
        """Size of the neutral, an input of this cable"""
        return self.fields['neutral_xsec']['value'] or None


class LTCableCustom(Line):
    """Cable element"""

    code = 'element_line_custom'
    # Laying methods with one phase conductor. Decide this for each new method, a test asks for it
    SINGLE_PHASE_LAYING_TYPES = ('OH Line - \n1 phase with neutral',)
    # Ti and Tf (degC) of bare conductors, normal conditions (IEC 60364-5-54 Table A.54.5)
    BARE_TEMPERATURES = (70, 200)
    name = 'Line (Custom Geometry)'
    group = 'Components'
    icon = abs_path('icons', 'line.svg')
    tooltip = """<b>Line (Custom Geometry)</b>

Creates a line element of custom geometry. The parameters of the line are evaluated from the line geometry.

Use this element for overhead lines where parameters of the line are not known but geometry is known.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        Line.__init__(self, cordinates, **kwargs)
        self.database_path = open_library('line_custom.csv')
        
        # Data dropdowns
        self.laying_types = ['OH Line - \n3 phase with earth return\nGeneral geometry', 
                             'OH Line - \n3 phase with earth return\nTriangular arrangement',
                             'OH Line - \n3 phase with earth return\nFlat arrangement',
                             'OH Line - \n3 phase with neutral\nHorizontal arrangement',
                             'OH Line - \n3 phase with neutral\nVertical arrangement',
                             'OH Line - \n1 phase with neutral',
                             'UG cable - \n3 phase multicore with armour',
                             'UG cable - \n1 core with screen\nTrefoil',
                             'UG cable - \n1 core with screen\nFlat']
        self.laying_types_images = ['line_custom_oh1.svg',
                                    'line_custom_oh2.svg',
                                    'line_custom_oh3.svg',
                                    'line_custom_oh4.svg',
                                    'line_custom_oh5.svg',
                                    'line_custom_oh6.svg',
                                    'line_custom_ug1.svg',
                                    'line_custom_ug2.svg',
                                    'line_custom_ug3.svg']
        self.screen_materials = ['Copper', 'Aluminium']
        self.screen_permittivity = 2.5  # XLPE insulation between core and screen
        # Relative permittivity of the insulation of the multicore cable
        # (type 6), from conductors.json (IEC 60287-1-1 Table 3)
        self.insulation_permittivity = {i: v['relative_permittivity']
                                        for i, v in standards.conductors()['insulations'].items()}
        self.conductor_materials = ['Copper','Aluminium','Steel']
        # CPE of the overhead lines with a neutral (ADR 0043): a PEN carries
        # the earth fault current back together with the earth
        self.cpe_list = list(constants.OH_CPE_VALUES)
        self.cpe_materials = ['Copper','Aluminium','Steel']
                                                                                       
        # Modify existing fields
        self.fields['conductor_material'] = self.get_field_dict('str', 'Conductor material', '', 
                                                                self.conductor_materials[1],
                                                                selection_list=self.conductor_materials,
                                                                alter_structure=True)
        # Insulation of the multicore cable (type 6): its capacitance and the
        # temperatures of its armour in a short circuit. New lines are XLPE;
        # files store their own value (ADR 0056).
        self.fields['insulation_material']['status_enable'] = False
        self.fields['insulation_material']['selection_list'] = ['PVC', 'XLPE/EPR']
        self.fields['insulation_material']['value'] = 'XLPE/EPR'
        self.fields['r_ohm_per_km']['status_inactivate'] = True
        self.fields['x_ohm_per_km']['status_inactivate'] = True
        self.fields['c_nf_per_km']['status_inactivate'] = True
        self.fields['g_us_per_km']['status_enable'] = False
        self.fields['r0g_ohm_per_km']['status_inactivate'] = True
        self.fields['x0g_ohm_per_km']['status_inactivate'] = True
        self.fields['r0n_ohm_per_km']['status_inactivate'] = True
        self.fields['x0n_ohm_per_km']['status_inactivate'] = True
        self.fields['c0g_nf_per_km']['status_enable'] = False
        self.fields['c0n_nf_per_km']['status_enable'] = False
        self.fields['type']['status_enable'] = False
        self.fields['type']['value'] = 'Over Head'
        self.fields['symbol']['status_enable'] = False
        # A new line is an overhead line. For a cable see default_temperatures()
        self.fields['working_temp_degree']['value'], self.fields['endtemp_degree']['value'] = self.BARE_TEMPERATURES
        self.fields['phase_sc_current_rating']['status_inactivate'] = True
        self.fields['cpe_sc_current_rating']['status_inactivate'] = True
        self.fields['length_km']['alter_structure'] = True
        
        # Add new fields
        self.fields['head_geom'] = self.get_field_dict('heading', 'Geometry', '', '')
        self.fields['laying_type'] = self.get_field_dict('str', 'Line type', '', self.laying_types[1],
                                                         selection_list=self.laying_types,
                                                         selection_image_list=self.laying_types_images,
                                                         alter_structure=True)
        self.fields['conductor_cross_section'] = self.get_field_dict('float', 'Phase nominal\ncross-sectional area', 
                                                                    'sq.mm.', 50, alter_structure=True)
        self.fields['dims_d'] = self.get_field_dict('float', 'D', 'm', 0.8, status_enable=False, alter_structure=True)
        self.fields['dims_dia'] = self.get_field_dict('float', 'Conductor Diameter', 'mm', 10, alter_structure=True)
        self.fields['dims_d1'] = self.get_field_dict('float', 'D1', 'm', 0.9, alter_structure=True)
        self.fields['dims_d2'] = self.get_field_dict('float', 'D2', 'm', 0.6, alter_structure=True)
        self.fields['dims_d3'] = self.get_field_dict('float', 'D3', 'm', 0.6, alter_structure=True)
        self.fields['cpe'] = self.get_field_dict('str', 'CPE Conductor', '', self.cpe_list[0],
                                                 selection_list=self.cpe_list,
                                                 alter_structure=True)
        # Return conductor of the cables: armour (type 6) or screens (types
        # 7, 8). Only a conductor connected at both ends carries fault
        # current back; cross-bonded screens count as connected (ADR 0043).
        self.fields['return_conductor'] = self.get_field_dict('str', 'Return conductor', '', constants.RETURN_CONNECTED,
                                                              selection_list=list(constants.RETURN_VALUES),
                                                              alter_structure=True, status_enable=False)
        self.fields['armour_material'] = self.get_field_dict('str', 'Armour material', '', self.cpe_materials[2], 
                                                                selection_list=self.cpe_materials,
                                                                alter_structure=True,
                                                                status_enable=False)
        self.fields['armour_cross_section'] = self.get_field_dict('float', 'Armour nominal\ncross-sectional area', 'sq.mm.', 
                                                                  100, alter_structure=True,
                                                                  status_enable=False)
        self.fields['screen_material'] = self.get_field_dict('str', 'Screen material', '', self.screen_materials[0],
                                                             selection_list=self.screen_materials,
                                                             alter_structure=True, status_enable=False)
        self.fields['screen_cross_section'] = self.get_field_dict('float', 'Screen nominal\ncross-sectional area',
                                                                  'sq.mm.', 25, alter_structure=True,
                                                                  status_enable=False)
        self.fields['screen_dia'] = self.get_field_dict('float', 'Screen mean diameter', 'mm', 30,
                                                        alter_structure=True, status_enable=False)
        # Move the earth resistivity field (from Line) after the geometry fields
        self.fields['soil_resistivity'] = self.fields.pop('soil_resistivity')
        self.calculate_parameters()
        self.assign_tootltips()
        
    def default_temperatures(self):
        """Ti and Tf (degC) of the line type: those of the insulation of a cable (C40), or
        of bare conductors. The single core cables are XLPE, as in calculate_parameters."""
        laying_type = self.fields['laying_type']['value']
        if laying_type not in self.laying_types[6:9]:
            return self.BARE_TEMPERATURES
        insulation = self.fields['insulation_material']['value'] if laying_type == self.laying_types[6] else 'XLPE/EPR'
        return self.insulation_max_working_temp_dict[insulation], self.insulation_ultimate_working_temp_dict[insulation]

    def set_text_field_value(self, code, value):
        if self.fields and code in self.fields:
            default_before = self.default_temperatures()
            self.fields[code]['value'] = value
            # Modify variables based on selection
            modified = {}
            if code in ('laying_type', 'insulation_material') and not self.model_loading:
                # Ti and Tf follow the line type and the insulation, but not values that the user entered
                codes = ('working_temp_degree', 'endtemp_degree')
                if tuple(self.field_values(*codes).values()) == default_before:
                    for temp_code, temp in zip(codes, self.default_temperatures()):
                        modified[temp_code] = self.fields[temp_code]['value']
                        self.fields[temp_code]['value'] = temp
            if code == 'laying_type':
                self.fields['dims_d']['status_enable'] = False
                self.fields['dims_d1']['status_enable'] = False
                self.fields['dims_d2']['status_enable'] = False
                self.fields['dims_d3']['status_enable'] = False
                self.fields['cpe']['status_enable'] = False
                self.fields['armour_material']['status_enable'] = False
                self.fields['armour_cross_section']['status_enable'] = False
                self.fields['return_conductor']['status_enable'] = value in self.laying_types[6:9]
                for screen_code in ('screen_material', 'screen_cross_section', 'screen_dia'):
                    if screen_code in self.fields:
                        self.fields[screen_code]['status_enable'] = value in self.laying_types[7:9]
                # The multicore cable needs the screen diameter of its cores
                # and its insulation for the capacitance (ADR 0056)
                if value == self.laying_types[6]:
                    self.fields['screen_dia']['status_enable'] = True
                self.fields['insulation_material']['status_enable'] = value == self.laying_types[6]
                if value == self.laying_types[0]:
                    self.fields['dims_d1']['status_enable'] = True
                    self.fields['dims_d2']['status_enable'] = True
                    self.fields['dims_d3']['status_enable'] = True
                    self.fields['type']['value'] = 'Over Head'
                    self.fields['symbol']['value'] = 'None'
                elif value in self.laying_types[1]:
                    self.fields['dims_d1']['status_enable'] = True
                    self.fields['dims_d2']['status_enable'] = True
                    self.fields['type']['value'] = 'Over Head'
                    self.fields['symbol']['value'] = 'None'
                elif value == self.laying_types[2]:
                    self.fields['dims_d']['status_enable'] = True
                    self.fields['type']['value'] = 'Over Head'
                    self.fields['symbol']['value'] = 'None'
                elif value in self.laying_types[3]:
                    self.fields['dims_d1']['status_enable'] = True
                    self.fields['dims_d2']['status_enable'] = True
                    self.fields['cpe']['status_enable'] = True
                    set_field_selection_list(self.fields, 'cpe', self.cpe_list, modified)
                    self.fields['type']['value'] = 'Over Head'
                    self.fields['symbol']['value'] = 'PEN'
                elif value in self.laying_types[4:6]:
                    self.fields['dims_d']['status_enable'] = True
                    self.fields['cpe']['status_enable'] = True
                    set_field_selection_list(self.fields, 'cpe', self.cpe_list, modified)
                    self.fields['type']['value'] = 'Over Head'
                    self.fields['symbol']['value'] = 'N'
                elif value in self.laying_types[7:9]:
                    self.fields['dims_d']['status_enable'] = True
                    self.fields['type']['value'] = 'Under Ground'
                    self.fields['symbol']['value'] = 'None'
                elif value == self.laying_types[6]:
                    self.fields['dims_d1']['status_enable'] = True
                    self.fields['dims_d2']['status_enable'] = True
                    self.fields['armour_material']['status_enable'] = True
                    self.fields['armour_cross_section']['status_enable'] = True
                    self.fields['type']['value'] = 'Under Ground'
                    self.fields['symbol']['value'] = 'None'
            if code == 'cpe':
                if self.fields['laying_type']['value'] in self.laying_types[3:6]:
                    if value == self.cpe_list[0]:
                        self.fields['symbol']['value'] = 'PEN'
                    else:
                        self.fields['symbol']['value'] = 'N'
            if not self.model_loading:
                self.calculate_parameters()
            return modified

    def sc_resistances(self):
        """Resistances at 20 degC computed by calculate_parameters"""
        return {key: round(value, 3) for key, value in self.sc_resistance_values.items()}

    def phase_and_return_section(self, f_hz, rho_ohm_m, case='max', connected=False):
        """Phase and return conductor of the line (ADR 0038, 0043).

        * EARTH (earth return only): the earth return geometries, overhead
          lines with CPE *None (earth return)*, and cables whose armour or
          screens are not connected at both ends.
        * COUPLED: the PEN of an overhead line, the armour of the 3-core
          cable and the screens of single core cables. The phase to return
          distance is the phase to neutral distance, the armour radius, or
          the mean distance to the three screens.

        With ``connected`` armour or screens connected at one end only give
        their COUPLED section as if they were connected at both ends, from
        the metallic loop, for the open-end fault place (ADR 0066)."""
        code = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        one_end = connected and self.return_bonding() in ('source', 'load')
        z_m = self.metallic_loop_impedance(case) if one_end else self.loop_impedance(case)

        # Step 1: lines with only an earth return
        if self.earth_return() and not one_end:
            return Section(EARTH, z_m)

        # Step 2: phase to return distance (mm)
        if code in (3, 4, 5):
            d_cs = self.neutral_distance()*1000
        elif code == 6:
            d_cs = self.fields['dims_d2']['value']/2*1000
        else:
            d_cs = self.screen_distance()*1000

        # Step 3: coupled section from the loop per km of one circuit
        r, k_t = self.resistances_of_case(case)
        section = section_from_loop(z_m*max(self.fields['parallel']['value'], 1)/max(self.fields['length_km']['value'], 1e-9),
                                    r['r']*k_t, self.fields['conductor_cross_section']['value'],
                                    d_cs, self.fields['length_km']['value'], self.fields['parallel']['value'],
                                    f_hz, self.soil_resistivity(rho_ohm_m))
        # Step 4: coupling between parallel circuits through the earth (C30)
        return self.with_parallel_mutual(section, f_hz, rho_ohm_m)

    def earth_return(self):
        """True if the earth fault current returns through earth only
        (ADR 0043): earth return geometries, CPE *None (earth return)* on
        overhead lines with a neutral, and armour or screens not connected
        at both ends. Armour or screens connected at one end only float at
        the other, so they carry no current for faults at the nodes
        (ADR 0046)."""
        return self.return_bonding() != 'both'

    def return_bonding(self):
        """``'both'``, ``'source'``, ``'load'`` or None (no metallic
        return), see :meth:`Line.return_bonding`"""
        code = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        if code in (0, 1, 2):
            return None
        if code in (3, 4, 5):
            return 'both' if self.fields['cpe']['value'] == constants.OH_CPE_PEN else None
        return constants.RETURN_BONDING.get(self.fields['return_conductor']['value'])

    def is_single_phase(self):
        return self.fields['laying_type']['value'] in self.SINGLE_PHASE_LAYING_TYPES

    def has_pen(self):
        """True for an overhead line with a neutral whose CPE is *Neutral
        (PEN)* (rule E-21)"""
        code = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        return code in (3, 4, 5) and self.fields['cpe']['value'] == constants.OH_CPE_PEN

    def neutral_coupling(self, f_hz, rho_ohm_m):
        """Coupling (Ohm, whole line) of the neutral of an overhead line with a
        phase, from their distance"""
        code = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        if code not in (3, 4, 5):
            return None
        n = self.parallel_circuits()
        z_cn = earth_coupling_per_km(f_hz, self.soil_resistivity(rho_ohm_m), self.neutral_distance()*1000)
        z_mutual = self.parallel_mutual_per_km(f_hz, rho_ohm_m)
        return (z_cn + (n - 1)*z_mutual)/n*self.fields['length_km']['value']

    def neutral_distance(self):
        """Geometric mean distance (m) from the phases to the neutral of the
        overhead lines with a neutral (types 3 to 5)"""
        code = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        d1 = self.fields['dims_d1']['value']
        d2 = self.fields['dims_d2']['value']
        d = self.fields['dims_d']['value']
        if code == 3:
            return (d1*(d1 + d2)*(2*d1 + d2))**(1/3)
        if code == 4:
            return (6*d**3)**(1/3)
        return d

    def axial_gmd(self):
        """Geometric mean distance (m) of the single core cables"""
        code = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        d = self.fields['dims_d']['value']
        return d if code == 7 else d*2**(1/3)

    def screen_distance(self):
        """Geometric mean distance (m) from a core to the three screens"""
        r_s = self.fields['screen_dia']['value']/1000/2
        return (r_s*self.axial_gmd()**2)**(1/3)

    def set_model_cleanup(self):
        self.calculate_parameters()

    def project_settings_changed(self, project_settings):
        """Recalculate: the impedances use the project earth resistivity when
        the line has none of its own"""
        Line.project_settings_changed(self, project_settings)
        self.calculate_parameters()
            
    def calculate_parameters(self):
        self.update_soil_resistivity_field()
        self.update_circuit_spacing_field()
        # Get field values
        f_hz = self.kwargs['project_settings']['Simulation']['grid_frequency']['value']
        Sph = self.fields['conductor_cross_section']['value']
        L = self.fields['length_km']['value']
        phase_material = self.fields['conductor_material']['value']
        code_laying_type = self.fields['laying_type']['selection_list'].index(self.fields['laying_type']['value'])
        phase_working_temp = self.fields['working_temp_degree']['value']
        r = self.fields['dims_dia']['value']/1000/2
        d1 = self.fields['dims_d1']['value']
        d2 = self.fields['dims_d2']['value']
        d3 = self.fields['dims_d3']['value']
        d = self.fields['dims_d']['value']
        neutral_return = self.fields['cpe']['value'] == constants.OH_CPE_PEN
        return_connected = self.fields['return_conductor']['value'] == constants.RETURN_CONNECTED
        # Armour or screens connected at one end only carry the current of a
        # fault onto themselves (ADR 0046): their metallic loop is kept apart
        one_end = self.fields['return_conductor']['value'] in (constants.RETURN_SOURCE_END,
                                                                constants.RETURN_LOAD_END)
        armour_material = self.fields['armour_material']['value']
        armour_cross_section = self.fields['armour_cross_section']['value']
        screen_material = self.fields['screen_material']['value']
        screen_cross_section = self.fields['screen_cross_section']['value']
        # Variables
        open_imp_value = 10000
        B_ph = self.conductor_B_dict[phase_material]
        resistivity_20_ph = self.conductor_delta20_dict[phase_material]
        def impedances(t_w, return_connected=return_connected):
            """Line parameters (Ohm/km, nF/km) with conductors and armour at
            t_w. ``return_connected`` gives the zero sequence of the
            metallic return (armour, screens) instead of the earth return."""
            r_ph = open_imp_value if Sph == 0 else resistivity_20_ph*(B_ph+t_w)/(B_ph+20)*10**6/Sph
            mu_0 = 4*math.pi*10**-7
            eps_0 = 8.8541878128e-12
            omega = 2*math.pi*f_hz
            rho = self.soil_resistivity(self.kwargs['project_settings']['Earthing']['soil_resistivity']['value'])
            # Impedence Equations
            delta = 1.85/math.sqrt(omega*mu_0/rho)  # As per IEC 60909-3 eq.(35)
            def reactance_ll(r, d_e):
                # Reactance line to line
                return omega*mu_0/(2*math.pi)*(1/4+math.log(d_e/r))*1000  # As per IEC 60909-2 eq.(1)
            def reactance_lg(r, d_e):
                # Reactance line with ground return
                return omega*mu_0/(2*math.pi)*(1/4+3*math.log(delta/(r*d_e**2)**(1/3)))*1000  # As per IEC 60909-2 eq.(3)
            def reactance0_ln_3ph(r, d_e, d_en):
                # Zero sequence reactance of 3 phase line with neutral return
                # In same lines as 3 phase line in "Power System Stability and Control - Leonard L. Grigsby"
                return 4*omega*mu_0/(2*math.pi)*( 1/4 + math.log((1/r) * math.sqrt(d_en**3/d_e)))*1000
            def reactance0_ln_ar_3ph(r, d_e, d_en):
                # Zero sequence reactance of 3 phase line with neutral return through armour
                # In same lines as 3 phase line in "Power System Stability and Control - Leonard L. Grigsby"
                return omega*mu_0/(2*math.pi)*( 1/4 + 3*math.log((d_en/2)/(r*d_e**2)**(1/3)) )*1000
            def capacitance_ll(r, d_e):
                # Capacitance line to line
                # As per "Power System Stability and Control - Leonard L. Grigsby"
                return (2*math.pi*eps_0)/math.log(d_e/r)*1e12
            # 3ph Lines w/o neutral
            if code_laying_type in (0,1,2):
                if code_laying_type == 0:
                    d_e = (d1*d2*d3)**(1/3)
                elif code_laying_type == 1:
                    d_e = (d1*(d2**2+d1**2/4))**(1/3)
                elif code_laying_type == 2:
                    d_e = (2*d**3)**(1/3)
                # Positive sequence
                r_1 = r_ph
                x_1 = reactance_ll(r, d_e)
                c_1 = capacitance_ll(r, d_e)
                # Zero sequence
                r_0n = x_0n = open_imp_value
                r_0 = r_ph + 3*omega*mu_0/8*1000  # As per IEC 60909-2 eq.(3)
                x_0 = reactance_lg(r, d_e)
            # 3ph Lines with neutral
            elif code_laying_type in (3,4):
                if code_laying_type == 3:
                    d_e = (d1*d2*(d1+d2))**(1/3)
                    d_en = (d1*(d1+d2)*(2*d1+d2))**(1/3)
                elif code_laying_type == 4:
                    d_e = (2*d**3)**(1/3)
                    d_en = (6*d**3)**(1/3)
                # Positive sequence
                r_1 = r_ph
                x_1 = reactance_ll(r, d_e)
                c_1 = capacitance_ll(r, d_e)
                # Zero sequence
                if neutral_return:
                    r_0 = r_0n = 4*r_ph
                    x_0 = x_0n = reactance0_ln_3ph(r, d_e, d_en)
                else:  # Earth return
                    r_0n = 4*r_ph
                    x_0n = reactance0_ln_3ph(r, d_e, d_en)
                    r_0 = r_ph + 3*omega*mu_0/8*1000  # As per IEC 60909-2 eq.(3)
                    x_0 = reactance_lg(r, d_e)
            # 1ph line
            elif code_laying_type == 5:
                d_e = d
                d_en = d
                # Positive sequence
                r_1 = r_ph
                x_1 = reactance_ll(r, d_e)
                c_1 = 0
                # Zero sequence
                if neutral_return:
                    r_0 = r_0n = 4*r_ph
                    x_0 = x_0n = 4*reactance_ll(r, d_en)
                else:  # Earth return
                    r_0n = 4*r_ph
                    x_0n = 4*reactance_ll(r, d_en)
                    r_0 = r_ph + 3*omega*mu_0/8*1000  # As per IEC 60909-2 eq.(3)
                    x_0 = reactance_lg(r, d_e)
            # 3ph cable
            elif code_laying_type == 6:
                d_e = d1
                d_en = d2
                B_ar = self.conductor_B_dict[armour_material]
                resistivity_20_ar = self.conductor_delta20_dict[armour_material]
                resistivity_working_ar = resistivity_20_ar*(B_ar+t_w)/(B_ar+20)
                magnetic_effect = 1.1 if armour_material == 'Steel' else 1
                r_ar = open_imp_value if armour_cross_section == 0 else magnetic_effect*resistivity_working_ar*10**6/armour_cross_section  # IEE Guidance notes 6, 6.3.1, 6.3.3
                # Positive sequence. Each core has its own screen, so the
                # capacitance is that of a coaxial core between conductor
                # and screen, with the permittivity of the insulation
                # (ADR 0056); 0 when the screen is not outside the conductor.
                r_1 = r_ph
                x_1 = reactance_ll(r, d_e)
                r_s = self.fields['screen_dia']['value']/1000/2
                eps_r = self.insulation_permittivity[self.fields['insulation_material']['value']]
                c_1 = eps_r*capacitance_ll(r, r_s) if r_s > r else 0
                # Zero sequence
                r_0n = x_0n = open_imp_value
                if return_connected:  # Armour return
                    r_0 = r_ph + 3*r_ar
                    x_0 = reactance0_ln_ar_3ph(r, d_e, d_en)
                else:  # Earth return
                    r_0 = r_ph + 3*omega*mu_0/8*1000  # As per IEC 60909-2 eq.(3)
                    x_0 = reactance_lg(r, d_e)
            # Single core cables with screens, trefoil or flat (ADR 0038 §4)
            elif code_laying_type in (7, 8):
                d_e = self.axial_gmd()
                r_s = self.fields['screen_dia']['value']/1000/2
                B_s = self.conductor_B_dict[screen_material]
                resistivity_s = self.conductor_delta20_dict[screen_material]*(B_s+t_w)/(B_s+20)
                r_scr = open_imp_value if screen_cross_section == 0 else resistivity_s*10**6/screen_cross_section
                # Positive sequence (screen circulating currents neglected)
                r_1 = r_ph
                x_1 = reactance_ll(r, d_e)
                c_1 = self.screen_permittivity*capacitance_ll(r, r_s) if r_s > r else 0
                r_0n = x_0n = open_imp_value
                if return_connected:
                    # Metallic loop of the faulted core and the three screens
                    # in parallel: Z_m = (2*Z1 + Z0)/3
                    r_m = r_ph + r_scr/3
                    x_m = reactance_ll(r, self.screen_distance())
                    r_0 = 3*r_m - 2*r_1
                    x_0 = 3*x_m - 2*x_1
                else:  # No screen return: earth return
                    r_0 = r_ph + 3*omega*mu_0/8*1000  # As per IEC 60909-2 eq.(3)
                    x_0 = reactance_lg(r, d_e)
            return r_1, x_1, c_1, r_0n, x_0n, r_0, x_0

        # Power flow: conductors at operating temperature
        r_1, x_1, c_1, r_0n, x_0n, r_0, x_0 = impedances(phase_working_temp)
        # Short circuit: conductors at 20 degC (IEC 60909-0 eq. 14, ADR 0034)
        r_1_sc, _, _, r_0n_sc, _, r_0_sc, _ = impedances(20)
        self.sc_resistance_values = {'r': r_1_sc, 'r0n': r_0n_sc, 'r0g': r_0_sc}
        # Metallic loop of armour or screens connected at one end only, at
        # 20 degC: (R1, X1, R0, X0) per km (ADR 0046)
        if one_end and code_laying_type in (6, 7, 8):
            r_1_m, x_1_m, _, _, _, r_0_m, x_0_m = impedances(20, return_connected=True)
            self.metallic_values = (r_1_m, x_1_m, r_0_m, x_0_m)
        else:
            self.metallic_values = None

        # Short circuit ratings
        phase_ultimate_temp = self.fields['endtemp_degree']['value']
        k_ph = self.conductor_k_value(phase_material, phase_working_temp, phase_ultimate_temp)
        phase_sc_current_rating = k_ph*Sph
        
        if code_laying_type == 6:
            # Armour temperatures of the cable's insulation (IEC 60364-5-54
            # Table A.54.4), not always those of PVC (ADR 0056)
            insulation = self.fields['insulation_material']['value']
            k_ar = self.conductor_k_value(armour_material, *self.armour_temp_dict[insulation])
            cpe_sc_current_rating = k_ar*armour_cross_section
        elif code_laying_type in (7, 8) and (return_connected or one_end):
            k_s = self.conductor_k_value(screen_material, *self.armour_temp_dict['XLPE/EPR'])
            cpe_sc_current_rating = 3*k_s*screen_cross_section
        else:
            cpe_sc_current_rating = 0

        # Update fields
        self.fields['r_ohm_per_km']['value'] = round(r_1, 3)
        self.fields['x_ohm_per_km']['value'] = round(x_1, 3)
        self.fields['c_nf_per_km']['value'] = round(c_1, 3)
        self.fields['r0n_ohm_per_km']['value'] = round(r_0n, 3)
        self.fields['x0n_ohm_per_km']['value'] = round(x_0n, 3)
        self.fields['r0g_ohm_per_km']['value'] = round(r_0, 3)
        self.fields['x0g_ohm_per_km']['value'] = round(x_0, 3)
        self.fields['phase_sc_current_rating']['value'] = round(phase_sc_current_rating/1000, 3)
        self.fields['cpe_sc_current_rating']['value'] = round(cpe_sc_current_rating/1000, 3)

        self.calculate_damage_curve()


class BusTrunking(Line):
    """Cable element"""

    code = 'element_line_bus'
    name = 'Bus Trunking'
    group = 'Components'
    icon = abs_path('icons', 'line_bus.svg')
    tooltip = """<b>Bus Trunking</b>

Creates a bus trunking element with known parameters.
"""

    def __init__(self, cordinates=(0,0), **kwargs):
        # Global
        Line.__init__(self, cordinates, calculate=False, **kwargs)
        self.database_path = open_library('line_busbar.csv')
        # Modify existing fields
        # Conductor material: it sets the temperature factor of R
        # (Temperature of R values), so it stays visible
        self.fields['insulation_material']['status_enable'] = False
        self.fields['c_nf_per_km']['status_enable'] = False
        self.fields['g_us_per_km']['status_enable'] = False
        self.fields['c0g_nf_per_km']['status_enable'] = False
        self.fields['c0n_nf_per_km']['status_enable'] = False
        self.fields['phase_sc_current_rating']['status_enable'] = False
        self.fields['cpe_sc_current_rating']['status_enable'] = False
        self.fields['parallel']['status_enable'] = False
        self.fields['type']['status_enable'] = False
        self.fields['type']['value'] = 'Under Ground'
        self.fields['symbol']['status_enable'] = False

        self.fields['r0g_ohm_per_km']['status_inactivate'] = True
        self.fields['x0g_ohm_per_km']['status_inactivate'] = True
        self.fields['r0n_ohm_per_km']['status_inactivate'] = True
        self.fields['x0n_ohm_per_km']['status_inactivate'] = True

        self.fields['endtemp_degree']['value'] = 155
        self.fields['r_ohm_per_km']['alter_structure'] = True
        self.fields['x_ohm_per_km']['alter_structure'] = True
        # New fields
        self.fields['head_addnlpar'] = self.get_field_dict('heading', 'Additional parameters', '', '')
        self.fields['r_n_ohm_per_km'] = self.get_field_dict('float', 'Rn', 'Ohm/km', 0.1,
                                                          alter_structure=True)
        self.fields['x_n_ohm_per_km'] = self.get_field_dict('float', 'Xn', 'Ohm/km', 0.1,
                                                          alter_structure=True)
        # Conductor that carries the earth fault current back (backlog C79)
        self.fields['cpe'] = self.get_field_dict('str', 'CPE Conductor', '', constants.LINE_CPE_SEPARATE,
                                                 selection_list=list(constants.LINE_CPE_VALUES),
                                                 alter_structure=True)
        self.fields['r_pe_ohm_per_km'] = self.get_field_dict('float', 'Rpe', 'Ohm/km', 0.1,
                                                          alter_structure=True)
        self.fields['x_p_pe_ohm_per_km'] = self.get_field_dict('float', 'Xp-pe', 'Ohm/km', 0.5,
                                                          alter_structure=True)
        self.fields['i_cw'] = self.get_field_dict('float', 'Icw (1s)', 'kA', 1,
                                                          alter_structure=True)
        self.fields['i_pk'] = self.get_field_dict('float', 'Ipk', 'kA', 2,
                                                          alter_structure=True)
        self.fields['i_cw_pe'] = self.get_field_dict('float', 'Icw PE (1s)', 'kA', 0,
                                                          alter_structure=True)
        # Outside dimensions (ADR 0047 section 2d): they set how strongly a
        # current in the ground couples with the conductors. 0 = not known:
        # the PE then counts as connected at both ends, without earth coupling.
        self.fields['width_mm'] = self.get_field_dict('float', 'Width W', 'mm', 0,
                                                      alter_structure=True)
        self.fields['height_mm'] = self.get_field_dict('float', 'Height H', 'mm', 0,
                                                       alter_structure=True)
        # Return conductor (as on cables), offered once W and H are known
        self.fields['return_conductor'] = self.get_field_dict('str', 'Return conductor', '', constants.RETURN_CONNECTED,
                                                              selection_list=list(constants.RETURN_VALUES),
                                                              alter_structure=True, status_enable=False)
        self.text_model = [[(4,1), "${ref}", True],
                           [(4,None), "${designation}", True],
                           [(4,None), "${int(length_km*1000)}m", True],
                           [(4,None), "${name}", True]]
        # Temperature of the catalogue R values, as on the generic line
        # (owner 2026-12-21): the Legrand data of line_busbar.csv is at 40 degC
        self.add_resistance_temperature_field()
        self.set_bus_trunking_defaults()
        self.calculate_parameters()
        self.assign_tootltips()

    def set_bus_trunking_defaults(self):
        """Start a new bus trunking with the data of a library item instead of
        placeholder values (owner 2026-12-21): 630A-SCP-AL of line_busbar.csv
        (aluminium, R at 40 degC), with an outside size of 50 x 100 mm so that
        the protective conductor choice shows. Stored bus trunking keeps its
        values: migrations.migrate_element_defaults gives one stored without
        a field the value it meant before."""
        for code, value in BUS_TRUNKING_DEFAULTS.items():
            self.fields[code]['value'] = value
                
    def has_own_earth_resistivity(self):
        """Bus trunking runs inside a building: the project value applies"""
        return False

    def has_dimensions(self):
        """True when the outside width and height are known (ADR 0047 2d)"""
        return self.fields['width_mm']['value'] > 0 and self.fields['height_mm']['value'] > 0

    def return_distance_mm(self):
        """Distance from the conductors to the return conductor for the earth
        coupling: the radius of a circle with the trunking's perimeter,
        (W + H)/pi. It only needs to be approximate (ln term)."""
        return (self.fields['width_mm']['value'] + self.fields['height_mm']['value'])/math.pi

    def return_bonding(self):
        """``'both'``, ``'source'``, ``'load'`` or None (not connected), see
        :meth:`Line.return_bonding`. Without the outside dimensions the PE
        counts as connected at both ends (no earth coupling data). A PEN
        carries the neutral current, so it is always connected at both."""
        if self.has_pen() or not self.has_dimensions():
            return 'both'
        return constants.RETURN_BONDING.get(self.fields['return_conductor']['value'])

    def has_pen(self):
        """True when the neutral conductor is the protective conductor (CPE
        *Neutral (PEN)*), which belongs to TN-C (rule E-21)"""
        return self.fields['cpe']['value'] == constants.LINE_CPE_PEN

    def return_conductor_per_km(self):
        """Own (R, X) of the conductor that carries the earth fault current
        back, in Ohm/km, with R at the temperature of the R values.

        * PE: Rpe, and the loop reactance Xp-pe less the reactance of the phase.
        * PEN: Rn and Xn of the neutral (backlog C79). These are the values
          that R0n and X0n use, so the fault loop is Z1 + Zn."""
        if self.has_pen():
            return self.fields['r_n_ohm_per_km']['value'], self.fields['x_n_ohm_per_km']['value']
        return (self.fields['r_pe_ohm_per_km']['value'],
                self.fields['x_p_pe_ohm_per_km']['value'] - self.fields['x_ohm_per_km']['value'])

    def earth_return(self):
        """True if the earth fault current returns through earth only: the PE
        is not connected at both ends (ADR 0043, 0046)"""
        return self.return_bonding() != 'both'

    def phase_and_return_section(self, f_hz, rho_ohm_m, case='max', connected=False):
        """Phase and return conductor of the bus trunking (ADR 0047 section 2d).

        * Without the outside dimensions: PHASE, as before (the loop between
          the phase nodes, the return ends joined).
        * PE not connected at both ends: EARTH.
        * Otherwise COUPLED from the published impedances of the phase and
          of the PE (the neutral where it is a PEN), with the earth
          coupling from the outside dimensions."""
        if not self.has_dimensions():
            return Section(PHASE, self.loop_impedance(case))
        if self.earth_return():
            return Section(EARTH, self.loop_impedance(case))
        # Step 1: resistances at the temperature of the case, as loop_impedance
        # (catalogue R brought to 20 degC first, as sc_resistances does)
        k_r = self.resistance_temperature_factor()
        k_t = k_r if case == 'load' else self.resistances_of_case(case)[1]
        r_1 = self.fields['r_ohm_per_km']['value']/k_r
        x_1 = self.fields['x_ohm_per_km']['value']
        # Step 2: the impedance of the return conductor itself (PE or PEN)
        z_ph = complex(r_1*k_t, x_1)
        r_ret, x_ret = self.return_conductor_per_km()
        z_pe = complex(r_ret/k_r*k_t, x_ret)
        # Step 3: coupled section (bus trunking has no parallel runs)
        return section_from_split(z_ph, z_pe, self.return_distance_mm(), self.fields['length_km']['value'],
                                  f_hz, self.soil_resistivity(rho_ohm_m))

    def project_settings_changed(self, project_settings):
        """Recalculate: an earth return zero sequence uses the project earth
        resistivity and frequency"""
        Line.project_settings_changed(self, project_settings)
        self.calculate_parameters()

    def sc_resistances(self):
        """Resistances (Ohm/km) at 20 degC for the short circuit models,
        as :meth:`Line.sc_resistances`. The conductor resistances (R, Rn,
        Rpe) are catalogue values at the temperature of R values; an earth
        return part of R0g is not a conductor and is not converted."""
        k = self.resistance_temperature_factor()
        r_1 = self.fields['r_ohm_per_km']['value']
        r_0g = self.fields['r0g_ohm_per_km']['value']
        if self.return_bonding() == 'both':
            # R0g = R + 3*Rpe (R + 3*Rn with a PEN), all conductors
            r_0g = r_0g/k
        else:
            # Earth return: R0g = R + 3*Re(Z_cs), only R is a conductor
            r_0g = r_0g - r_1 + r_1/k
        return {'r': r_1/k, 'r0n': self.fields['r0n_ohm_per_km']['value']/k, 'r0g': r_0g}

    def _earth_coupling(self):
        """Earth coupling Z_cs (Ohm/km) of the bus trunking for the project
        frequency and earth resistivity (ADR 0047 2d)"""
        f_hz = self._project_value('Simulation', 'grid_frequency', 50)
        rho = self.soil_resistivity(self._project_value('Earthing', 'soil_resistivity', 100))
        return earth_coupling_per_km(f_hz, rho, self.return_distance_mm())

    def calculate_parameters(self):
        self.update_soil_resistivity_field()
        self.update_circuit_spacing_field()
        pen = self.has_pen()
        self.fields['return_conductor']['status_enable'] = self.has_dimensions() and not pen
        # The PE data is not used where the neutral is the protective conductor
        for code in ('r_pe_ohm_per_km', 'x_p_pe_ohm_per_km', 'i_cw_pe'):
            self.fields[code]['status_enable'] = not pen
        r_1 = self.fields['r_ohm_per_km']['value']
        x_1 = self.fields['x_ohm_per_km']['value']
        r_n_1 = self.fields['r_n_ohm_per_km']['value']
        x_n_1 = self.fields['x_n_ohm_per_km']['value']
        r_ret, x_ret = self.return_conductor_per_km()
        r_0n = r_1 + 3*r_n_1
        x_0n = x_1 + 3*x_n_1
        # Zero sequence with the PE or PEN as return: the published loop is (2*Z1 + Z0)/3
        r_0 = r_1 + 3*r_ret
        x_0 = x_1 + 3*x_ret
        # PE connected at one end only: its metallic values are kept for a
        # fault onto it (ADR 0046); faults at the nodes return through earth
        # (metallic_loop_impedance expects resistances at 20 degC)
        bonding = self.return_bonding()
        k_r = self.resistance_temperature_factor()
        self.metallic_values = (r_1/k_r, x_1, r_0/k_r, x_0) if bonding in ('source', 'load') else None
        if bonding != 'both':
            # Earth return zero sequence from the same split (ADR 0047 2d):
            # the phase to earth loop is Z_cc = Z1 + Z_cs, so Z0 = 3*Z_cc - 2*Z1 = Z1 + 3*Z_cs.
            # The R0g field shows it with R at the temperature of R values;
            # sc_resistances converts only the conductor part.
            z_cs = self._earth_coupling()
            r_0 = r_1 + 3*z_cs.real
            x_0 = x_1 + 3*z_cs.imag
        # Update fields
        self.fields['r0n_ohm_per_km']['value'] = round(r_0n, 3)
        self.fields['x0n_ohm_per_km']['value'] = round(x_0n, 3)
        self.fields['r0g_ohm_per_km']['value'] = round(r_0, 3)
        self.fields['x0g_ohm_per_km']['value'] = round(x_0, 3)
        # 1 s thermal ratings from the rated short-time withstand current Icw
        # (IEC 61439-6); Ipk is the electrodynamic peak rating, checked against ip
        i_cw = self.fields['i_cw']['value']
        i_cw_pe = self.fields['i_cw_pe']['value']
        self.fields['phase_sc_current_rating']['value'] = i_cw
        if pen:
            # The neutral is of the same material as the phases, so its 1 s
            # rating is in proportion to its cross-section, and so to R/Rn. A
            # neutral larger than the phases is not rated above Icw.
            self.fields['cpe_sc_current_rating']['value'] = i_cw*min(1, r_1/r_n_1) if r_n_1 > 0 else i_cw
        else:
            self.fields['cpe_sc_current_rating']['value'] = i_cw_pe if i_cw_pe > 0 else i_cw

        self.calculate_damage_curve()

    def calculate_damage_curve(self):
        # Damage curve
        title = (self.fields['ref']['value'])
        i_n = self.fields['max_i_ka']['value']*1000 * self.fields['df']['value'] * self.fields['parallel']['value']
        i_z = i_n*1.45
        i_cw = self.fields['i_cw']['value']*1000 * self.fields['parallel']['value']
        curve_u = [('point', i_z, 3600),
                    ('point', i_cw/math.sqrt(10), 10),
                    ('point', i_cw, 1),
                    ('point', i_cw, 0.01)]
        curve_l = []
        param = {}
        curves = {'curve_u': curve_u, 'curve_l': curve_l}
        self.damage_model = ProtectionModel(title, param, curves, element_type='damage')
        self.fields['dcurve']['value'] = self.damage_model.get_evaluated_model(self.fields)


    def update_symbol(self):
        """Update symbol data (schematic, text, ports) from fields"""
        self.schem_model = [ 
                            ['LINE',(2,0),(2,8), []],
                            # Symbol
                            ['LINE',(1.5,2),(1.5,6), [], 'thin'],
                            ['LINE',(1.5,2),(1,1.5), [], 'thin'],
                            ['LINE',(1,6.5),(1.5,6), [], 'thin'],
                            ['LINE',(2.5,2),(2.5,6), [], 'thin'],
                            ['LINE',(2.5,2),(3,1.5), [], 'thin'],
                            ['LINE',(3,6.5),(2.5,6), [], 'thin'],
                        ]
        if self.has_pen():
            # PEN mark (IEC 60617), below the trunking, as on the cables
            self.schem_model += [['LINE',(1.25,7.25),(2.75,6.75), [], 'thin'],
                                 ['LINE',(2.75,6.5),(2.75,7.25), [], 'thin'],
                                 ['CIRCLE', (2.375,6.875), 0.2, True, [], 'thin']]

    def symbol_active(self):
        return bool(self.fields['in_service']['value'])