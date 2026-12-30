#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# constants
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

"""Engine constants: program identity, element-code groups, units, paper sizes,
analysis modes, graph types and file version.

Immutable values only. Process-wide drawing style (colours, fonts) that the
GTK application changes at start-up lives in :mod:`gelectrical.core.style`.
"""

# Program name
PROGRAM_NAME = 'GElectrical'
PROGRAM_AUTHOR = 'kavilgroup'
PROGRAM_VER = '1'
APPID = "com.kavilgroup.gelectrical"
# Error codes used for displaying info in main window
ERROR = -1
WARNING = -2
OK = 0
INFO = 0
# Default stroke widths
STROKE_WIDTH_NORMAL = 0.5/0.3527
STROKE_WIDTH_THIN = 0.25/0.3527
STROKE_WIDTH_THICK = 0.7/0.3527
STROKE_WIDTH_EXTRATHICK = 1.4/0.3527
STROKE_WIDTH_GRID = 1
STROKE_WIDTH_SELECTED = 3
STROKE_WIDTH_SELECTION_BAND = 2
RECTANGLE_RADIUS = 5
# Timeout for killing Latex subprocess
PROCESS_TIMEOUT = 300 # 5 minutes
# Timeout of auto hiding message
MESSAGE_TIMEOUT = 10
# String used for checking file version. Version 1 changed the earthing
# inputs (ADR 0043), version 2 made the earth networks a project list that
# elements connect to (ADR 0047). Older files are migrated on load
# (persistence/migrations.py). Version 0 is the last release (v1.1).
PROJECT_FILE_VER_0 = 'GELECTRICAL_FILE_REFERENCE_VER_0'
PROJECT_FILE_VER_1 = 'GELECTRICAL_FILE_REFERENCE_VER_1'
PROJECT_FILE_VER = 'GELECTRICAL_FILE_REFERENCE_VER_2'
PROJECT_FILE_VERSIONS = (PROJECT_FILE_VER_0, PROJECT_FILE_VER_1, PROJECT_FILE_VER)
# Default settings
PAGE_WIDTH = 420  # for A3
PAGE_HEIGHT = 297  # for A3
GRID_WIDTH = 16
SELECT_PORT_RECT = 16
# Font weights (numeric values of Pango.Weight.MEDIUM and Pango.Weight.HEAVY)
SCHEM_FONT_WEIGHT = 500
SCHEM_FONT_WEIGHT_BOLD = 900
SELECT_DRAW_PATTERN = (30,10)
WIRE_ADD_DRAW_PATTERN = (5,5)
GROUP_DRAW_PATTERN = (20,5,5,5)
FIELD_CAPTION_WIDTH = 100
FIELD_DIALOG_CAPTION_WIDTH = 300
FIELD_UNIT_WIDTH = 25
WINDOW_WIDTH = 1600
WINDOW_HEIGHT = 900
# Status codes for drawing view
MODE_DEFAULT = 0
MODE_SELECTION = 1
MODE_INSERT = 2
MODE_ADD_WIRE = 3
# Graph codes
## graph types
GRAPH_DATATYPE_FREE = 0
GRAPH_DATATYPE_PROFILE = 1
GRAPH_DATATYPE_POLYGON= 2
GRAPH_DATATYPE_MARKER = 3
## graph settings
GRAPH_LOAD_TIME_LIMITS = (0,23,1)
GRAPH_LOAD_CURRENT_LIMITS = (0,1.5,0.05)
GRAPH_PROT_TIME_LIMITS = (0.01,3600,60,'log')
GRAPH_PROT_CURRENT_LIMITS = (1,100e3,100,'log')
GRAPH_PROT_CURRENT_LIMITS_G = (0.01,10e3,100,'log')
GRAPH_COLORS = ('#ef2929', '#F7BD03', '#729fcf', '#a40000', '#CF9033', '#204a87', '#4e9a06', '#ce5c00')
# Power model types
POWER_MODEL_POWERFLOW = 0
POWER_MODEL_LINEFAULT = 1
POWER_MODEL_GROUNDFAULT = 2
# Low voltage limit (kV): IEC 60364 covers up to 1000 V AC
NEVER_CLEARED_S = 1e6  # fault duration (s) where the protective devices do not trip
LV_LIMIT_KV = 1.0
# Classification of elements
ADVANCED_ELEMENTS = ('element_asymmetric_load', 'element_ward', 'element_xward',
                     'element_transformer3w', 'element_impedance', 'element_shunt')
REFERENCE_CODES = ('element_reference', 'element_reference_box')
LOADPROFILE_CODES = ('element_load', 'element_asymmetric_load', 'element_single_phase_load', 
                     'element_staticgenerator', 'element_single_phase_staticgenerator', 'element_async_motor',
                     'element_async_motor_3ph', 'element_async_motor_1ph')
LINE_ELEMENT_CODES = ('element_line', 'element_line_cable', 'element_line_custom', 'element_line_bus')
TRAFO_1PH_CODE = 'element_transformer_1ph'
TRAFO_ELEMENT_CODES = ('element_transformer', 'element_transformer3w', TRAFO_1PH_CODE)
MOTOR_ELEMENT_CODES = ('element_async_motor_3ph', 'element_async_motor_1ph')
LOAD_ELEMENT_CODES = ('element_load', 'element_asymmetric_load', 'element_single_phase_load', 'element_async_motor_3ph', 'element_async_motor_1ph')
SWITCH_ELEMENT_CODES = ('element_switch', 'element_circuitbreaker', 'element_fuse', 'element_contactor')
PROTECTION_ELEMENT_CODES = ('element_circuitbreaker', 'element_fuse', 'element_contactor')
DAMAGE_ELEMENT_CODES = ('element_async_motor_3ph', 'element_async_motor_1ph','element_line','element_line_cable','element_line_custom', 'element_line_bus','element_transformer')
# Elements with a trip curve or a damage curve
CURVE_ELEMENT_CODES = PROTECTION_ELEMENT_CODES + DAMAGE_ELEMENT_CODES
# Grids and generator sets hold the voltage and feed a fault. A solar inverter does neither
SOURCE_ELEMENT_CODES = ('element_grid', 'element_generator')
INVERTER_ELEMENT_CODES = ('element_staticgenerator', 'element_single_phase_staticgenerator')
SUPPLY_ELEMENT_CODES = SOURCE_ELEMENT_CODES + INVERTER_ELEMENT_CODES
DISPLAY_ELEMENT_CODES = ('element_display_node', )
# Phases of a circuit (ADR 0086 D5). One letter is a circuit of phase and
# neutral, two letters are a circuit between two phases
PHASES_ABC = 'ABC'
PHASES_REDUCED = ('A', 'B', 'C', 'A-B', 'B-C', 'C-A')
# Circuit behind a single-phase transformer: two wires that belong to no phase of the
# network above. It follows from the transformer and cannot be selected
PHASES_TWO_WIRE = 'Two wires'
CIRCUIT_PHASES_INHERIT = 'Inherit'  # Line and device: the phases of the circuit above
CIRCUIT_PHASES_VALUES = (CIRCUIT_PHASES_INHERIT, PHASES_ABC, *PHASES_REDUCED)
PHASE_AS_CIRCUIT = 'As circuit'  # Single phase load, motor and generator: the phases of its circuit
PHASE_VALUES = (PHASE_AS_CIRCUIT, *PHASES_REDUCED)
SINGLE_PHASE_CODES = ('element_single_phase_load', 'element_async_motor_1ph', 'element_single_phase_staticgenerator',
                      TRAFO_1PH_CODE)
# What takes power from a circuit or feeds it, and so has to fit its phases
CIRCUIT_LOAD_CODES = (*LOAD_ELEMENT_CODES, 'element_staticgenerator', 'element_single_phase_staticgenerator',
                      'element_async_motor', 'element_shunt', 'element_shunt_cap', 'element_ward', 'element_xward',
                      TRAFO_1PH_CODE)
# Earthing systems (ADR 0037)
EARTHING_SYSTEMS = ('TN-S', 'TN-C', 'TN-C-S', 'TT', 'IT')
EARTHING_DEFAULT = 'Default'  # Source value: use the project setting
EARTHING_INHERIT = 'Inherit'  # Busbar value: take the system from upstream
# Grids may be TN-C-S: a utility PEN supply that is split at the origin
EARTHING_SOURCE_VALUES = (EARTHING_DEFAULT, *EARTHING_SYSTEMS)
# Transformers and generators have no TN-C-S: set TN-C at the source and
# TN-C-S on the busbar where the PEN is split
EARTHING_OWN_SOURCE_VALUES = tuple(value for value in EARTHING_SOURCE_VALUES if value != 'TN-C-S')
EARTHING_BUSBAR_VALUES = (EARTHING_INHERIT, 'TN-C-S', 'TT')
EARTHING_TN_SYSTEMS = ('TN-S', 'TN-C', 'TN-C-S')

# How a transformer passes line currents from the LV to the HV side, without the
# voltage ratio. Each row gives one HV line current from the three LV line
# currents. For an LV line to earth fault this gives:
# Dyn, Yzn: 1/sqrt(3) of the fault current in two HV lines. The delta or zigzag
#           winding lets no zero sequence current through.
# Yyn:      2/3 in one HV line and 1/3 in the other two. The HV star is not
#           earthed, so no zero sequence current can flow there.
# YNyn:     the full current in one HV line.
_DELTA = ((3**-0.5, -3**-0.5, 0), (0, 3**-0.5, -3**-0.5), (-3**-0.5, 0, 3**-0.5))
VECTOR_GROUP_CURRENTS = {'Dyn': _DELTA, 'Yzn': _DELTA,
                         'Yyn': ((2/3, -1/3, -1/3), (-1/3, 2/3, -1/3), (-1/3, -1/3, 2/3)),
                         'YNyn': ((1, 0, 0), (0, 1, 0), (0, 0, 1))}
EARTHING_IT_FIELDS = ('imd_provided', 'z_imd_ohm', 'it_c_leak_uf', 'neutral_distributed')  # Shown only for IT sources
# Sources that define the earthing system of their zone
EARTHING_SOURCE_CODES = ('element_grid', 'element_generator', *TRAFO_ELEMENT_CODES)
# Earthing inputs (ADR 0043). RE: substation earth (HV side and source
# body); RB: LV neutral earth where separate from RE; RA: earth of the
# exposed parts of an LV installation.
NEUTRAL_ISOLATED = 'Isolated'
NEUTRAL_SOLID = 'Solid'
NEUTRAL_IMPEDANCE = 'Impedance'
NEUTRAL_ELECTRODE = 'Electrode'  # Grid, file versions 0 to 2 only (migration): neutral earthed through RB
NEUTRAL_GRID_VALUES = (NEUTRAL_ISOLATED, NEUTRAL_SOLID)
NEUTRAL_SOURCE_VALUES = (NEUTRAL_ISOLATED, NEUTRAL_SOLID, NEUTRAL_IMPEDANCE)
# Generators and three-winding transformers: pandapower has no neutral
# impedance for them, so they offer no *Impedance* choice
NEUTRAL_SIMPLE_VALUES = (NEUTRAL_ISOLATED, NEUTRAL_SOLID)
# Version 1 inputs, read by the migration to version 2 only (ADR 0047)
NEUTRAL_BODY_LINKED = 'Linked'      # neutral earthed through RE
NEUTRAL_BODY_SEPARATE = 'Separate'  # neutral has its own electrode RB
NEUTRAL_BODY_VALUES = (NEUTRAL_BODY_LINKED, NEUTRAL_BODY_SEPARATE)
EARTH_IDEAL = 'Ideal'
EARTH_ELECTRODE = 'Electrode'
EARTH_VALUES = (EARTH_IDEAL, EARTH_ELECTRODE)
ELECTRODE_NONE = 'No local electrode'
ELECTRODE_LOCAL = 'Local electrode'
ELECTRODE_VALUES = (ELECTRODE_NONE, ELECTRODE_LOCAL)
# Earth network connection of an element (ADR 0047): the uid of a network
# of the project list, or this value for no connection
EARTH_NETWORK_NONE = ''
# Resistance of an earth electrode the program adds (a preset's RA, a pasted
# network unknown to the project); owner decision 2026-12-14, the user edits it
EARTH_ELECTRODE_DEFAULT_OHM = 10.0
# Metallic return conductor of a line (PE, armour, screens)
RETURN_CONNECTED = 'Connected at both ends'
RETURN_NOT_CONNECTED = 'Not connected'
# Connected at one end only (ADR 0046). The source end is the end nearer to
# the supply. A conductor open at one end carries no current for faults at
# the nodes, only for a fault from a phase onto the conductor itself.
RETURN_SOURCE_END = 'Connected at source end only'
RETURN_LOAD_END = 'Connected at load end only'
# List order: the default first, the uncommon *Not connected* last (owner, 2026-12-14)
RETURN_VALUES = (RETURN_CONNECTED, RETURN_SOURCE_END, RETURN_LOAD_END, RETURN_NOT_CONNECTED)
RETURN_BONDING = {RETURN_CONNECTED: 'both', RETURN_SOURCE_END: 'source', RETURN_LOAD_END: 'load'}
# CPE of an overhead line with a neutral
OH_CPE_PEN = 'Neutral (PEN)'
OH_CPE_NONE = 'None (earth return)'
OH_CPE_VALUES = (OH_CPE_PEN, OH_CPE_NONE)
# CPE of the generic line and of bus trunking (backlog C79). The separate
# conductor comes first: it is what files without the field mean.
LINE_CPE_SEPARATE = 'Separate (PE, armour or screens)'
LINE_CPE_PEN = 'Neutral (PEN)'
LINE_CPE_VALUES = (LINE_CPE_SEPARATE, LINE_CPE_PEN)
CIRCUIT_TYPE_AUTO = 'Auto'
CIRCUIT_TYPE_FINAL_SOCKETS = 'Final (socket outlets)'
CIRCUIT_TYPE_FINAL_FIXED = 'Final (fixed equipment)'
CIRCUIT_TYPE_DISTRIBUTION = 'Distribution'
CIRCUIT_TYPES = (CIRCUIT_TYPE_AUTO, CIRCUIT_TYPE_FINAL_SOCKETS, CIRCUIT_TYPE_FINAL_FIXED, CIRCUIT_TYPE_DISTRIBUTION)
SUPPLY_TYPE_SOCKETS = 'Socket outlets'
SUPPLY_TYPE_FIXED = 'Fixed equipment'
SUPPLY_TYPES = (SUPPLY_TYPE_SOCKETS, SUPPLY_TYPE_FIXED)
NON_ELEMENT_CODES  = (*REFERENCE_CODES, *DISPLAY_ELEMENT_CODES, 'element_display_text', 'element_wire', 'element_assembly')
# Defaults (template; use default_load_profile() for a project's own copy)
DEFAULT_LOAD_PROFILE = {'load_prof_1': ['Flat', [{'mode':GRAPH_DATATYPE_PROFILE, 'title':'Default', 'xval':[0,23], 'yval':[1,1]}]],}
# Constants
PI = 3.141593
M = 8  # Multiplier to be used in drawings
POINT_TO_MM = 0.3527
# Paper sizes in mm, (width, height, (width fold marks), (height fold marks))
paper_sizes = {'A4 Landscape': (297, 210),
               'A4 Portrait': (210, 297),
               'A3': (420, 297),
               'A2': (594, 420),
               'A1': (841, 594),
               'A0': (1189, 841), }
# Field sources used by report tables
ELEMENT_FIELD = 0
ELEMENT_RESULT = 1
ELEMENT_PLACEHOLDER = 2


def default_load_profile():
    """Return a new copy of the default load profiles (no shared state, D4)."""
    import copy
    return copy.deepcopy(DEFAULT_LOAD_PROFILE)


def profile_key(key, loadprofiles):
    """Key of the profile that an element uses, if it names ``key``: that profile, or the first
    one of the project where the project does not have it. This is the case after a profile was
    deleted, and for the value 0 of generators and motors in older files."""
    return key if key in loadprofiles else next(iter(loadprofiles))
