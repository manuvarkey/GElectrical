#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# fields
#
#  Copyright 2014 Manu Varkey <manuvarkey@gmail.com>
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

"""Field dictionaries: construction, truncation for storage, update from
stored values, parameter tables and default settings. No GUI imports."""

import copy
from collections.abc import MutableMapping
from uuid import uuid4 as uuid

from . import constants, style
from .expressions import ExpressionError, Policy, evaluate_numeric


class ReferenceCounter:
    """Class for implementing reference counting"""
    
    def __init__(self, start):
        self.refs = dict()
        self.start=start
        
    def __setitem__(self, code, value):
        self.refs[code] = value
            
    def __getitem__(self, code):
        if code in self.refs:
            return self.refs[code]
        else:
            return self.start

class FieldDict(MutableMapping):
    """Convinence class to read field dictionary attributes"""

    def __init__(self, dict_var):
        self.store = dict_var

    def __getitem__(self, key):
        return self.store[key]['value']

    def __setitem__(self, key, value):
        self.store[key]['value'] = value

    def __delitem__(self, key):
        del self.store[key]

    def __iter__(self):
        return iter(self.store)
    
    def __len__(self):
        return len(self.store)
    
    __getattr__ = __getitem__

class Element:
    def __init__(self, element):
        # Copy all variables
        self.__dict__.update(vars(element))
        # Add convinence variables
        self.r = FieldDict(element.res_fields)
        self.f = FieldDict(element.fields)

# Safe expression access (ADR 0011): ``f.code`` reads a field value

def field_dict_attribute(obj, name):
    """Attribute resolver of :class:`FieldDict` for safe expressions"""
    if name in obj.store:
        return obj[name]
    raise ExpressionError('Unknown field %r' % name)

def element_attribute(obj, name):
    """Attribute resolver of :class:`Element`: public instance variables"""
    if name in vars(obj):
        return vars(obj)[name]
    raise ExpressionError('Unknown element attribute %r' % name)

FIELD_POLICY = Policy(attributes={FieldDict: field_dict_attribute})
"""Expressions over field dictionaries (``f.In * d.i_r``)"""

def get_uid():
    """Get unique id as identifier"""
    return str(uuid())

# Field handling functions

def get_field_dict(field_type, caption, unit, value, 
                        max_chars=None, 
                        validation_func=None, 
                        selection_list=None, 
                        selection_image_list=None, 
                        decimal=6,
                        status_enable=True,
                        status_inactivate=True,
                        status_floating=False,
                        click_to_edit_message=None,
                        alter_structure=False,
                        alter_values_dict=None,
                        tooltip=''):
    """
    ARGUMENTS:
    field_type:             Any of ('int','float','str','multiline_str','bool', 'font', 'graph', 'image')
                            ('image': embedded image data URL, core.logo)
    validation_func:        Function to validate input, should return validated result
    selection_list:         List of values to select from
    selection_image_list:   Corresponding images to load
    status_enable:          Whether to display field ?
    status_inactivate:      Whether to deactivate editing ?
    status_floating:        Whether to display field while floating (only used for element addition)
    click_to_edit_message:  Show a message before editing field
    alter_structure:        Whether field alters field structure of base element ?
    alter_values_dict:      value -> default values (a new empty dict when not given, D15)
    """
    field_dict = dict()
    field_dict['type'] = field_type
    field_dict['caption'] = caption
    field_dict['unit'] = unit
    field_dict['value'] = value
    field_dict['max_chars'] = max_chars
    field_dict['validation_func'] = validation_func
    field_dict['selection_list'] = selection_list
    field_dict['selection_image_list'] = selection_image_list
    field_dict['decimal'] = decimal
    field_dict['status_enable'] = status_enable
    field_dict['status_inactivate'] = status_inactivate
    field_dict['status_floating'] = status_floating
    field_dict['click_to_edit_message'] = click_to_edit_message
    field_dict['alter_structure'] = alter_structure
    field_dict['alter_values_dict'] = alter_values_dict if alter_values_dict is not None else {}
    field_dict['tooltip'] = tooltip
    return field_dict

def shown_value(results, code):
    """Value of the result ``code``, None if there is none or if it is not shown.
    A result that cannot occur in a circuit is not shown (``status_enable``), but
    is kept where the checks use it as the largest calculated fault (ADR 0086)."""
    field = (results or {}).get(code)
    return field.get('value') if field and field.get('status_enable') is not False else None

def earthing_source_fields(suffixes=('',), values=constants.EARTHING_OWN_SOURCE_VALUES):
    """Earthing fields of a source (ADR 0037 and 0039).

    One ``earthing_system`` field per supplied side (code + suffix), plus the
    IT data: insulation monitor, leakage capacitance and distributed
    neutral. ``values`` is the system list; only grids offer TN-C-S."""
    fields = {'head_earthing': get_field_dict('heading', 'Earthing', '', '', status_inactivate=False)}
    for suffix in suffixes:
        caption = 'Earthing system' + {'': '', '_mv': ' (MV)', '_lv': ' (LV)'}[suffix]
        fields['earthing_system' + suffix] = get_field_dict('str', caption, '', constants.EARTHING_DEFAULT,
                                                            selection_list=list(values),
                                                            status_inactivate=False)
    fields['imd_provided'] = get_field_dict('bool', 'IMD provided (IT)', '', False, status_inactivate=False, status_enable=False)
    fields['z_imd_ohm'] = get_field_dict('float', 'IMD internal impedance (IT)', 'Ohm', 0, status_inactivate=False, status_enable=False)
    fields['it_c_leak_uf'] = get_field_dict('float', 'Additional leakage capacitance (IT)', 'uF', 0,
                                            status_inactivate=False, status_enable=False)
    fields['neutral_distributed'] = get_field_dict('bool', 'Neutral distributed (IT)', '', False,
                                                   status_inactivate=False, status_enable=False)
    return fields

def positive_number(value):
    """Validation of a value that must be above 0 (electrode resistances).
    Text is evaluated like any numeric field entry."""
    number = float(evaluate_numeric(value)) if isinstance(value, str) else float(value)
    if not number > 0:
        raise ValueError('must be greater than 0')
    return number

# Earthing inputs (ADR 0043, 0047). The field codes are permanent (project
# format section 4); which ones are shown follows from the selections, see
# update_earthing_visibility().
#
# Since file version 2 (ADR 0047) the earth electrodes are a project list of
# earth networks (``ProjectModel.earth_networks``). An element field such as
# ``neutral_network`` holds the uid of a network of that list, or
# EARTH_NETWORK_NONE. Its selection list is set by the project
# (``earthnetworks.refresh_network_fields``), as for load profiles.

SIDE_CAPTIONS = {'': '', '_mv': ' (MV)', '_lv': ' (LV)'}

# Network fields of a source winding (+ suffix) and of a busbar
# A winding's two earth terminals (owner, 2026-12-14): the neutral and the body.
# Where its protective conductors are earthed follows from the earthing system
# (``earthnetworks.pe_network_of``); the version 2 field ``pe_network`` is
# no longer used.
WINDING_NETWORK_CODES = ('neutral_network', 'body_network')
BUSBAR_NETWORK_CODE = 'earth_network'
# The earth network the LV protective conductors join at a two-winding
# transformer (ADR 0066 decision 5). Empty (EARTH_NETWORK_NONE) is
# *Automatic*: the rule of ``earthnetworks.pe_network_of``. A new code: the
# version 2 field ``pe_network`` is not reused, so a stale value cannot come back.
RETURN_NETWORK_CODE = 'return_network'

def network_field(caption):
    """A connection to an earth network of the project list (none by default).
    ``project_list`` tells the user interface which project list the
    choices come from, so it can offer to edit that list."""
    field = get_field_dict('str', caption, '', constants.EARTH_NETWORK_NONE,
                           selection_list={constants.EARTH_NETWORK_NONE: ['None', None]},
                           status_inactivate=False)
    field['project_list'] = 'earth_networks'
    return field

def return_network_field():
    """*LV return earth* of a two-winding transformer: *Automatic* (the
    default, also for files that do not have the field) or a network of the
    project list. Its selection list is set by the project."""
    field = network_field('LV return earth')
    field['selection_list'] = {constants.EARTH_NETWORK_NONE: ['Automatic', None]}
    return field

def source_neutral_fields(suffix='', values=constants.NEUTRAL_SOURCE_VALUES):
    """Neutral earthing of one source winding (transformer, generator).

    * ``neutral_earthing``: *Isolated*, *Solid* or *Impedance*.
    * ``rn_ohm``, ``xn_ohm``: the neutral impedance, only where ``values``
      has *Impedance* (see :func:`neutral_impedance`).
    * ``neutral_network``: the earth network the neutral is on.
    * ``body_network``: the substation earth RE: a transformer's tank and
      HV exposed parts (its HV earth), a generator's frame.

    A neutral on the same network as the body is *linked* (arrangement "a"
    of IEC 60364-4-44 442), else separate ("b")."""
    side = SIDE_CAPTIONS[suffix]
    fields = dict()
    fields['neutral_earthing' + suffix] = get_field_dict('str', 'Neutral earthing' + side, '', constants.NEUTRAL_SOLID,
                                                         selection_list=list(values), status_inactivate=False)
    if constants.NEUTRAL_IMPEDANCE in values:
        for code, caption in (('rn_ohm', 'Neutral resistance RN'), ('xn_ohm', 'Neutral reactance XN')):
            fields[code + suffix] = get_field_dict('float', caption + side, 'Ohm', 0,
                                                  status_enable=False, status_inactivate=False)
    fields['neutral_network' + suffix] = network_field('Neutral earth' + side)
    fields['body_network' + suffix] = network_field('Substation earth RE' + side)
    return fields

def neutral_impedance(fields):
    """Neutral earthing impedance RN + jXN (Ohm) of a source; 0 unless its
    neutral earthing is *Impedance*"""
    if fields['neutral_earthing']['value'] != constants.NEUTRAL_IMPEDANCE:
        return 0j
    return complex(fields['rn_ohm']['value'] or 0, fields['xn_ohm']['value'] or 0)

def grid_neutral_fields():
    """Neutral earthing of an external grid: *Isolated* or *Solid*, and the
    earth network the neutral is on (``neutral_network``: an ideal network
    for a utility neutral earthed at many points, or its RB)"""
    return {'neutral_earthing': get_field_dict('str', 'Neutral earthing', '', constants.NEUTRAL_SOLID,
                                               selection_list=list(constants.NEUTRAL_GRID_VALUES),
                                               status_inactivate=False),
            'neutral_network': network_field('Neutral earth')}

def busbar_network_fields():
    """Earth electrode of a busbar: the earth network its exposed parts are
    on, or none (earthed only through the protective conductors)"""
    return {BUSBAR_NETWORK_CODE: network_field('Earth electrode')}

EARTHING_INPUT_CODES = frozenset('neutral_earthing' + suffix for suffix in SIDE_CAPTIONS)

def update_earthing_visibility(fields):
    """Show the earthing inputs that apply to the current selections; hidden
    fields keep their values. Works on any element's fields dictionary."""
    for suffix in SIDE_CAPTIONS:
        code = 'neutral_earthing' + suffix
        if code not in fields:
            continue
        neutral = fields[code]['value']
        # Neutral impedance (where the source has one) and the neutral's network
        for impedance_code in ('rn_ohm' + suffix, 'xn_ohm' + suffix):
            if impedance_code in fields:
                fields[impedance_code]['status_enable'] = neutral == constants.NEUTRAL_IMPEDANCE
        fields['neutral_network' + suffix]['status_enable'] = neutral != constants.NEUTRAL_ISOLATED

def busbar_earthing_field():
    """Earthing system override of a busbar (ADR 0037)"""
    return get_field_dict('str', 'Earthing system', '', constants.EARTHING_INHERIT,
                          selection_list=list(constants.EARTHING_BUSBAR_VALUES), status_inactivate=False)

def circuit_type_field():
    """Circuit type of a protective device, used for the disconnection time
    of the circuit it protects (ADR 0037). *Auto* classifies the circuit
    from what it feeds. Before 2026-12-08 this field was on lines; values
    stored there are ignored."""
    return get_field_dict('str', 'Circuit type', '', constants.CIRCUIT_TYPE_AUTO,
                          selection_list=list(constants.CIRCUIT_TYPES), status_inactivate=False)

def circuit_phases_field():
    """*Circuit phases* of a line or switching device: set once at the start of a
    circuit, and inherited by everything behind it (ADR 0086 D5)"""
    return get_field_dict('str', 'Circuit phases', '', constants.CIRCUIT_PHASES_INHERIT,
                          selection_list=list(constants.CIRCUIT_PHASES_VALUES), status_inactivate=False)

def phase_field():
    """*Phase* of a single phase load, motor or generator (ADR 0086 D5)"""
    return get_field_dict('str', 'Phase', '', constants.PHASE_AS_CIRCUIT,
                          selection_list=list(constants.PHASE_VALUES), status_inactivate=False)

def supply_type_field(default=constants.SUPPLY_TYPE_SOCKETS):
    """Supply type of a load (socket outlets or fixed equipment); sets the
    disconnection time of its final circuit (ADR 0037)"""
    return get_field_dict('str', 'Supply type', '', default,
                          selection_list=list(constants.SUPPLY_TYPES), status_inactivate=False)

def get_fields_trunc(fields):
    updated_fields = dict()
    for key, field in fields.items():
        updated_field = {'value': field['value'],
                         'type' : field['type']}
        updated_fields[key] = updated_field
    return updated_fields

def update_fields(reffields, newfields):
    updated = copy.deepcopy(reffields)
    for key in newfields:
        if key in reffields and updated[key]['type'] == newfields[key]['type']:
            updated[key]['value'] = newfields[key]['value']
    return updated
    
def get_fields_dict_trunc(fields_dict):
    updated_fields_dict = dict()
    for key, fields in fields_dict.items():
        updated_fields_dict[key] = get_fields_trunc(fields)
    return updated_fields_dict

def update_fields_dict(reffields_dict, newfields_dict):
    updated = copy.deepcopy(reffields_dict)
    for key in newfields_dict:
        if key in reffields_dict:
            updated[key] = update_fields(reffields_dict[key], newfields_dict[key])
    return updated

def set_field_selection_list(field, code, selection_list, modified=None):
    """Set the selection list of field ``code``. When the current value is not
    in the list it is replaced by the first entry and the old value is stored
    in ``modified`` (if given; D15: no shared default dictionary)."""
    field[code]['selection_list'] = selection_list
    if (selection_list is not None) and (field[code]['value'] not in selection_list):
        if modified is not None:
            modified[code] = field[code]['value'] 
        field[code]['value'] = selection_list[0]

def apply_alter_values(fields, code):
    """Apply ``alter_values_dict`` of field ``code`` (``alter_structure``
    fields): for the current value, hide the listed fields (default ``None``)
    or show them with the given default value. Moved from the GTK field view
    (M4) so that services apply the same side effects."""
    alter_values_dict = fields[code]['alter_values_dict']
    value = fields[code]['value']
    if alter_values_dict and value in alter_values_dict:
        alter_values_dict_cur = alter_values_dict[value]
        for set_key in alter_values_dict_cur:
            if set_key in fields:
                set_value = alter_values_dict_cur[set_key]
                if set_value is None:
                    fields[set_key]['status_enable'] = False
                else:
                    fields[set_key]['status_enable'] = True
                    fields[set_key]['value'] = set_value

def get_fields_from_params(parameters, modify_code=''):
    """Return feilds from paramater dict
        Order of parameters: caption, unit, value, [selection_list, tooltip, data_type, status_enable, default_values_dict]
            where
            default_values_dict: value -> default_values
                where
                default_values: parameter_key -> default value of parameter [if None, parameter is disabled]
    """
    fields = dict()
    default_parameter_dict = dict()  # default_values_dict combined for all active parameters
    
    def get_validation_func(decimal, min, max):
        def validation_func(text):
            try:
                validated = round(float(evaluate_numeric(text)), decimal)
                if min is not None:
                    if validated < min:
                        validated = min
                if max is not None:
                    if validated > max:
                        validated = max
            except:
                if min is not None:
                    validated = min
                else:
                    validated = 0
            return validated
        return validation_func

    for key, values in parameters.items():
        selection_list = None
        tooltip = ''
        data_type = 'float'
        validation_func = None
        status_enable = True
        alter_structure = False
        alter_values_dict = dict()
        caption, unit, value = values[0:3]
        if len(values) >= 4:
            selection_list = values[3]
        if len(values) >= 5:
            tooltip = values[4]
        if len(values) >= 6:
            # If type specified, use that
            if isinstance(values[5], str):
                data_type = values[5]
            # Else get additional parameters for float
            else:
                decimal, min, max = values[5]
                validation_func = get_validation_func(decimal, min, max)
        if len(values) >= 7:
            status_enable = values[6]
        if len(values) >= 8:
            alter_values_dict = values[7]
            alter_structure = True
        fields[modify_code+key] = get_field_dict(data_type, caption, unit, value, 
                                                selection_list=selection_list,
                                                tooltip=tooltip,
                                                status_inactivate=False,
                                                status_enable=status_enable,
                                                alter_structure=alter_structure,
                                                alter_values_dict=alter_values_dict,
                                                validation_func=validation_func)
    return fields

def update_params_from_params(parameters, new_parameters):
    for key, values in new_parameters.items():
        if key in parameters:
            parameters[key][2] = values[2]
            if len(parameters[key]) >= 7:
                parameters[key][6] = values[6]

def update_params_from_fields(parameters, fields):
    for key, field in fields.items():
        if key in parameters:
            parameters[key][2] = field['value']
            if len(parameters[key]) >= 7:
                parameters[key][6] = field['status_enable']

def validate_protection_data_struct(data_struct, code):
    check_keys_1 = {'type', 'parameters', 'data', 'graph_model'}
    if code in ['pcurve_l', 'pcurve_g']:
        prot_type = 'protection'
    elif code in ['dcurve']:
        prot_type = 'damage'
    else:
        return False
    if isinstance(data_struct, dict):
        keys = set(data_struct.keys())
        if check_keys_1 & keys == check_keys_1:
            if (isinstance(data_struct['type'], str) and data_struct['type'] == prot_type) and \
               (isinstance(data_struct['parameters'], dict)) and \
               (isinstance(data_struct['graph_model'], list)):
                # Short-circuit data (ADR 0059): only in a line protection
                # curve, and only when it is well formed
                if 'let_through' in data_struct:
                    from ..model.shortcircuitdata import validate_let_through
                    if code != 'pcurve_l' or validate_let_through(data_struct['let_through']):
                        return False
                # Name of the library curve file (ADR 0079)
                if not isinstance(data_struct.get('library', ''), str):
                    return False
                return True
    return False

def get_blank_data_struct(data_type='protection'):
    data_struct = { 'type'          : data_type,
                    'parameters'    : {},
                    'data'          : {'curve_u': [], 'curve_l': []},
                    'graph_model'   : []}
    return data_struct

# Default settings (templates: use new_program_settings()/new_project_settings()
# for an independent copy, D4)

default_program_settings = {'Defaults':{'drawing_field_dept':    get_field_dict('str', 'Responsible department', '', '', status_inactivate=False),
                                        'drawing_field_techref': get_field_dict('str', 'Technical reference', '', '', status_inactivate=False),
                                        'drawing_field_created': get_field_dict('str', 'Created by', '', '', status_inactivate=False),
                                        'drawing_field_approved':get_field_dict('str', 'Approved by', '', '', status_inactivate=False),
                                        'drawing_field_lang':    get_field_dict('str', 'Language code', '', 'en', status_inactivate=False),
                                        'drawing_field_address': get_field_dict('multiline_str', 'Address', '', 'WING\nORGANISATION\nLOCATION', status_inactivate=False),
                                        'drawing_field_logo':    get_field_dict('image', 'Logo', '', '', status_inactivate=False,
                                                                    tooltip='Shown on the report cover; PNG, JPEG, GIF, WebP or SVG up to 384 KiB, embedded in the file')},
                            'Interface':{'dark_mode' : get_field_dict('bool', 'Enable dark theme', '(Requires program restart to take effect)', False, status_inactivate=False),
                                         # Window style: 'desktop' follows the desktop (Fluent on Windows,
                                         # Breeze on KDE, Adwaita on other Linux desktops); the settings
                                         # dialog shows it as picture cards beside the theme
                                         'theme_style' : get_field_dict('str', 'Window style', '', 'desktop', status_inactivate=False,
                                                                        selection_list=['desktop', 'default', 'adwaita', 'breeze', 'fluent'],
                                                                        tooltip='Look of the window: match the desktop, or a fixed style'),
                                         'advanced_mode' : get_field_dict('bool', 'Enable advanced mode', '(Requires program restart to take effect)', False, status_inactivate=False),
                                         'show_graphs' : get_field_dict('bool', 'Show graphs in field view', '(Requires program restart to take effect)', True, status_inactivate=False),
                                         'interface_font':    get_field_dict('font', 'Interface Font', '', '', status_inactivate=False,
                                                                             tooltip='Font of the application window; empty uses the system font'),
                                         'drawing_font':    get_field_dict('font', 'Drawing Font', '', style.SCHEM_FONT_FACE + ' ' + str(style.SCHEM_FONT_SIZE), status_inactivate=False),
                                         'graph_font':    get_field_dict('font', 'Graph Font', '', style.GRAPH_FONT_FACE + ' ' + str(style.GRAPH_FONT_SIZE), status_inactivate=False),
                                         'report_font':    get_field_dict('font', 'Report Font', '', style.REPORT_FONT_FACE + ' ' + str(style.REPORT_FONT_SIZE), status_inactivate=False),
                                         'report_graph_font':    get_field_dict('font', 'Report Graph Font', '', style.REPORT_GRAPH_FONT_FACE + ' ' + str(style.REPORT_GRAPH_FONT_SIZE), status_inactivate=False)},
                            'Paths': {'library_path':    get_field_dict('path', 'User Library', '', '')}}
                                         
# Limits of the power flow methods, shown on the Simulation page and as
# notes in the analysis dialog (modern/backend/services/analysis.py).
# Checked against pandapower 3.5.6 on 2026-12-18 (backlog C36 to C38).
NOTE_UNBALANCED = ('Unbalanced power flow: check these by hand.\n'
                   '- A part of the network with a generator in service is not calculated.\n'
                   '- Impedances, inductances, Ward and XWard equivalents and 3-winding transformers stop the calculation.\n'
                   '- Shunts and shunt capacitors are included, but their results are not shown.\n'
                   '- Transformer taps stay at the set position: an OLTC is not simulated.')
# The choice of the load flow by the program (ADR 0086)
NOTE_UNBALANCED_ALWAYS = ('Without this option, the power flow is still calculated unbalanced when a circuit has one '
                          'or two phases, where that is possible. The diagnostics say which one was used.')
NOTE_DIVERSITY = ('Power flow with diversity: the diversity factors are applied along the path from each busbar '
                  'to its loads, which assumes a radial network. With a ring, or sources feeding the same busbars '
                  'in parallel, check the results by hand.')
NOTE_TIME_SERIES = ('Time series power flow: transformer taps stay at the set position, an OLTC is not simulated. '
                    'Check the voltages by hand where the OLTC matters.')
TOOLTIP_PF_METHOD = ('How the loads are taken.\n'
                     '<i>Power flow</i>: one run at the set loads\n'
                     '<i>Power flow with diversity</i>: loads reduced by the busbar diversity factors; '
                     'assumes a radial network\n'
                     '<i>Time series</i>: one run per hour of the load profiles; an OLTC is not simulated')

default_project_settings = {'Information': {'project_name': get_field_dict('str', 'Project Name', '', 'PROJECT', status_inactivate=False),
                                            'drawing_field_dept':    get_field_dict('str', 'Responsible department', '', '', status_inactivate=False),
                                            'drawing_field_techref': get_field_dict('str', 'Technical reference', '', '', status_inactivate=False),
                                            'drawing_field_created': get_field_dict('str', 'Created by', '', '', status_inactivate=False),
                                            'drawing_field_approved':get_field_dict('str', 'Approved by', '', '', status_inactivate=False),
                                            'drawing_field_lang':    get_field_dict('str', 'Language code', '', 'en', status_inactivate=False),
                                            'drawing_field_address': get_field_dict('multiline_str', 'Address', '', 'WING\nORGANISATION\nLOCATION', status_inactivate=False),
                                            'drawing_field_logo':    get_field_dict('image', 'Logo', '', '', status_inactivate=False,
                                                                                    tooltip='Shown on the report cover; PNG, JPEG, GIF, WebP or SVG up to 384 KiB, embedded in the file')},
                                             
                                             'Simulation':{'run_diagnostics' : get_field_dict('bool', 'Run diagnostics', '', True, status_inactivate=False),
                                             # Power flow
                                             'sub_head_power_flow' : get_field_dict('heading', 'Power Flow', '', '', status_inactivate=False),
                                             'run_powerflow' : get_field_dict('bool', 'Run power flow', '', False, status_inactivate=False),
                                             'pf_method' : get_field_dict('str', 'Power flow method', '', 'Power flow', 
                                                                          status_inactivate=False,
                                                                          selection_list=['Power flow', 'Power flow with diversity', 'Time series'],
                                                                          tooltip=TOOLTIP_PF_METHOD),
                                             'power_flow_3ph' : get_field_dict('bool', 'Unbalanced (three-phase) power flow', '', False, status_inactivate=False,
                                                                               tooltip=NOTE_UNBALANCED_ALWAYS + '\n\n' + NOTE_UNBALANCED),
                                             # Short circuit
                                             'sub_head_sc' : get_field_dict('heading', 'Short Circuit Calculations', '', '', status_inactivate=False),
                                             'run_sc_sym' : get_field_dict('bool', 'Run symmetric short circuit calculation', '', False, status_inactivate=False),
                                             'run_sc_gf' : get_field_dict('bool', 'Run line to ground short circuit calculation', '', False, status_inactivate=False),
                                             'show_impedances' : get_field_dict('bool', 'Display short circuit impedance values', '', False, status_inactivate=False),
                                             # Simulation parameters
                                             # Not used since ADR 0083 (a run writes no files); kept so that old files load
                                             'export_results' : get_field_dict('bool', 'Export results of simulation', '', False, status_enable=False),
                                             'sub_head_sim_param' : get_field_dict('heading', 'Simulation Parameters', '', '', status_inactivate=False),
                                             'lv_tol_percent': get_field_dict('float', 'Grid voltage tolerance', '%', 6, selection_list=[6,10], status_inactivate=False),
                                             'grid_frequency': get_field_dict('float', 'Grid Frequency', 'Hz', 50, selection_list=[50,60], status_inactivate=False),
                                             'r_fault_ohm': get_field_dict('float', 'Fault resistance', 'Ohm', 0, status_inactivate=False),
                                             'x_fault_ohm': get_field_dict('float', 'Fault reactance', 'Ohm', 0, status_inactivate=False)},

                             # Earthing systems and disconnection times (ADR 0037). Before
                             # 2026-12-08 these were on the Rules Check page; values stored
                             # there are dropped.
                             'Earthing':{'default_earthing_system' : get_field_dict('str', 'Default earthing system', '', 'TN-S', selection_list=[s for s in constants.EARTHING_SYSTEMS if s != 'TN-C-S'], status_inactivate=False, tooltip='Earthing system of sources set to Default (IEC 60364-1 312.2).'),
                                        'touch_voltage_limit' : get_field_dict('float', 'Conventional touch voltage limit UL', 'V', 50, selection_list=[50, 25], status_inactivate=False, tooltip='UL for the TT and IT touch voltage checks.\n50 V: normal conditions\n25 V: special locations'),
                                        'tt_use_tn_times' : get_field_dict('bool', 'TT: use TN disconnection times (Table 41.1 note)', '', False, status_inactivate=False, tooltip='TT circuits protected by overcurrent devices with all parts bonded (Table 41.1 note).'),
                                        # Project earth resistivity. A line uses it unless it has its
                                        # own 'soil_resistivity' (set and underground).
                                        'soil_resistivity' : get_field_dict('float', 'Earth resistivity', 'Ohm.m', 100, status_inactivate=False, tooltip='Earth resistivity for all lines. An underground line with its own value overrides it.'),
                                        'sub_head_disc_times' : get_field_dict('heading', 'Disconnection Times (IEC 60364-4-41 Table 41.1)', '', '', status_inactivate=False),
                                        'disc_time_tn_120' : get_field_dict('float', 'TN final circuits, 50 V < U0 ≤ 120 V', 's', 0.8, status_inactivate=False),
                                        'disc_time_tn_230' : get_field_dict('float', 'TN final circuits, 120 V < U0 ≤ 230 V (to 253 V)', 's', 0.4, status_inactivate=False),
                                        'disc_time_tn_400' : get_field_dict('float', 'TN final circuits, 253 V < U0 ≤ 400 V', 's', 0.2, status_inactivate=False),
                                        'disc_time_tn_above' : get_field_dict('float', 'TN final circuits, U0 > 400 V', 's', 0.1, status_inactivate=False),
                                        'disc_time_tn_dist' : get_field_dict('float', 'TN distribution circuits', 's', 5, status_inactivate=False),
                                        'disc_time_tt_120' : get_field_dict('float', 'TT final circuits, 50 V < U0 ≤ 120 V', 's', 0.3, status_inactivate=False),
                                        'disc_time_tt_230' : get_field_dict('float', 'TT final circuits, 120 V < U0 ≤ 230 V (to 253 V)', 's', 0.2, status_inactivate=False),
                                        'disc_time_tt_400' : get_field_dict('float', 'TT final circuits, 253 V < U0 ≤ 400 V', 's', 0.07, status_inactivate=False),
                                        'disc_time_tt_above' : get_field_dict('float', 'TT final circuits, U0 > 400 V', 's', 0.04, status_inactivate=False),
                                        'disc_time_tt_dist' : get_field_dict('float', 'TT distribution circuits', 's', 1, status_inactivate=False)},

                             'Rules Check':{'line_max_loss' : get_field_dict('float', 'Maximum line loss', '%', 3, status_inactivate=False),
                                            'max_disc_time' : get_field_dict('float', 'Maximum disconnection time, circuits above 1 kV', 's', 5, status_inactivate=False, tooltip='Disconnection time limit above 1 kV AC (not covered by IEC 60364-4-41).'),
                                            'max_voltage_drop' : get_field_dict('float', 'Maximum voltage drop at loads', '%', 5, status_inactivate=False),
                                            'min_load_voltage' : get_field_dict('float', 'Lowest voltage at loads', '%', 90, status_inactivate=False, tooltip='Lowest voltage at the terminals of a load, in % of the nominal voltage.\nCheck the supply rules of your country, which can be stricter.'),
                                            'max_load_voltage' : get_field_dict('float', 'Highest voltage at loads', '%', 110, status_inactivate=False, tooltip='Highest voltage at the terminals of a load, in % of the nominal voltage.\nCheck the supply rules of your country, which can be stricter.'),
                                            # Rule groups run by the rules check (ADR 0061); the
                                            # letter is the first letter of the rule ID
                                            'sub_head_rule_groups' : get_field_dict('heading', 'Rule Groups', '', '', status_inactivate=False),
                                            'check_lines' : get_field_dict('bool', 'Lines (L)', '', True, status_inactivate=False, tooltip='Line ratings, losses, line protection, protective and neutral conductors.'),
                                            'check_transformers' : get_field_dict('bool', 'Transformers (T)', '', True, status_inactivate=False, tooltip='Transformer loading, protection and inrush.'),
                                            'check_protection' : get_field_dict('bool', 'Protection and selectivity (P)', '', True, status_inactivate=False, tooltip='Disconnection times, breaking capacity and selectivity of the protective devices.'),
                                            'check_voltage_loads' : get_field_dict('bool', 'Voltage and loads (V)', '', True, status_inactivate=False, tooltip='Voltage and voltage drop at loads, motor protection and load connections.'),
                                            'check_earthing' : get_field_dict('bool', 'Earthing (E)', '', True, status_inactivate=False, tooltip='Earthing systems, touch and stress voltages, RCDs and earth fault paths.')}}

loadprofile_blank_fields = {'name': get_field_dict('str', 'Title', '', ''),
                            'name1': get_field_dict('str', 'Sub Title', '', '')}
for slno in range(0,24):
    loadprofile_blank_fields[str(slno)] = get_field_dict('float', str(slno), '', 0)


def new_program_settings():
    """Return an independent copy of the default program settings"""
    return copy.deepcopy(default_program_settings)

def new_project_settings():
    """Return an independent copy of the default project settings (D4)"""
    return copy.deepcopy(default_project_settings)
