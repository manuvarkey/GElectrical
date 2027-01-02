#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# gElectrical
# An electrical network analysis program
# Copyright (C) 2014-2026 Manu Varkey <manuvarkey@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Migration of older ``.gepro`` files (project format section 4.1).

Version 0 is the last release (v1.1), the reference for migrations (owner,
2026-12-14). Version 1 changed the earthing inputs (ADR 0043); version 2
made the earth electrodes a project list of earth networks that elements
connect to (ADR 0047). :func:`current_form` runs the chain. All its steps
read and write stored data, so the project model knows the current form only:

1. :func:`migrate_v0_to_v1` (version 0 only) rewrites the stored element
   fields. It needs no connectivity.
2. :func:`migrate_v1_to_v2` (versions 0 and 1) turns the version 1 earthing
   inputs into networks and connections.
3. Steps for every version. They look at the stored data, not at the
   version, as development builds saved version 2 files before and after them.
   :func:`migrate_line_data` gives stored generic lines the fields of ADR 0056
   and corrects the armour return of the IS 7098-2 library cables. Custom
   geometry cables with the temperatures of a bare conductor get those of
   their insulation (C40), and IEC cables the present texts of two choices.
   :func:`migrate_element_defaults` gives other stored elements without a
   field whose default changed (ADR 0063) its earlier value, and transformers
   their system voltages. :func:`migrate_earthing_design` gives stored
   layouts of the earthing design the standard of the current density.
   :func:`migrate_load_profiles` gives an element that names no load profile
   of its project the first one.
4. :func:`finish_v0_to_v1` (version 0 only) moves a busbar electrode that
   sits at a source node to the source. It loads the data into a project of
   its own to find the network nodes.

File versions step from release to release: version 2 is the format of
the next release, and versions 1 and 2 of development builds are only
steps of the chain.

ADR 0043 section 7, ADR 0047 section 8 and ADR 0056 list every mapping.
Together they keep the results of old files, except where a result was
wrong and is corrected on purpose (ADR 0043, ADR 0056). No element handles
old values by itself.
"""

import copy
import logging

from ..core import constants, standards
from ..core.database import load_database
from ..core.fields import BUSBAR_NETWORK_CODE
from ..core.paths import abs_path
from ..design.earthing import layout as earthing_layout
from ..model import earthnetworks
from ..model.networkmodel import NetworkModel
from ..model.project import ProjectModel

log = logging.getLogger(__name__)

# File versions that are read
PROJECT_FILE_VER_0 = 'GELECTRICAL_FILE_REFERENCE_VER_0'
PROJECT_FILE_VER_1 = 'GELECTRICAL_FILE_REFERENCE_VER_1'
PROJECT_FILE_VERSIONS = (PROJECT_FILE_VER_0, PROJECT_FILE_VER_1, constants.PROJECT_FILE_VER)

# Version 0 values that changed meaning
V0_CUSTOM_NEUTRAL = 'Neutral'
V0_CUSTOM_ARMOUR = 'Armour'
V0_BONDING_SINGLE_POINT = 'Single point'
# Version 1 earthing inputs (ADR 0043), networks since version 2 (ADR 0047)
NEUTRAL_ELECTRODE = 'Electrode'  # grid: neutral earthed through RB
NEUTRAL_BODY_LINKED = 'Linked'      # neutral earthed through RE
NEUTRAL_BODY_SEPARATE = 'Separate'  # neutral has its own electrode RB
EARTH_IDEAL = 'Ideal'
EARTH_ELECTRODE = 'Electrode'
ELECTRODE_NONE = 'No local electrode'
ELECTRODE_LOCAL = 'Local electrode'


def current_form(document, pages):
    """Stored data of any file version in the form of the current version:
    new ``(document, pages)``, the arguments are not changed. The one place
    that knows the versions and the order of the steps."""
    version = document.get('_file_version')
    if version == PROJECT_FILE_VER_0:
        pages = migrate_v0_to_v1(document, pages)
    if version in (PROJECT_FILE_VER_0, PROJECT_FILE_VER_1):
        networks, pages = migrate_v1_to_v2(document, pages)
    else:
        networks = earthnetworks.networks_from_storage(document.get('proj_earth_networks'))
        pages = migrate_v2_grids(document, pages, networks)
    pages = migrate_line_data(pages)
    pages = migrate_element_defaults(pages)
    pages = migrate_earthing_design(pages)
    pages = migrate_load_profiles(pages)
    document = {**document, '_file_version': constants.PROJECT_FILE_VER,
                'proj_earth_networks': earthnetworks.stored_networks(networks)}
    if version == PROJECT_FILE_VER_0:
        document, pages = finish_v0_to_v1(document, pages)
    return document, pages


def migrate_v0_to_v1(document, pages):
    """Step 1: version 0 ``pages`` (``{member: data}``) with the element
    fields of version 1. ``document`` gives the project default earthing
    system. Returns new pages; the arguments are not changed."""
    default_system = (document.get('proj_fields', {}).get('Earthing', {})
                      .get('default_earthing_system', {}).get('value', 'TN-S'))
    pages = copy.deepcopy(pages)
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            if isinstance(fields, dict):
                _migrate_element(element.get('code'), fields, default_system)
    return pages


def _value(fields, code, default=None):
    return fields.get(code, {}).get('value', default)


def _set(fields, code, value, field_type='str'):
    fields[code] = {'value': value, 'type': field_type}


def _system(fields, code, default_system):
    """Earthing system of a source field, *Default* resolved"""
    value = _value(fields, code, constants.EARTHING_DEFAULT)
    return default_system if value == constants.EARTHING_DEFAULT else value


def _migrate_element(code, fields, default_system):
    """Version 1 fields of one stored element (changed in place)"""
    if code == 'element_busbar':
        # r_grid 0 meant no electrode (or not known)
        r_grid = _value(fields, 'r_grid', 0) or 0
        fields.pop('r_grid', None)
        if r_grid > 0:
            _set(fields, 'earth_electrode', ELECTRODE_LOCAL)
            _set(fields, 'r_electrode', float(r_grid), 'float')
        else:
            _set(fields, 'earth_electrode', ELECTRODE_NONE)

    elif code == 'element_grid':
        # r_b 0 meant solidly earthed
        r_b = _value(fields, 'r_b', 0) or 0
        fields.pop('r_b', None)
        if r_b > 0:
            _set(fields, 'neutral_earthing', NEUTRAL_ELECTRODE)
            _set(fields, 'rb_ohm', float(r_b), 'float')
        elif _system(fields, 'earthing_system', default_system) == 'IT':
            _set(fields, 'neutral_earthing', constants.NEUTRAL_ISOLATED)
        else:
            _set(fields, 'neutral_earthing', constants.NEUTRAL_SOLID)

    elif code == 'element_transformer':
        # The grounding reactor becomes XN of an *Impedance* neutral
        xn = _value(fields, 'xn_ohm', 0) or 0
        if xn > 0:
            neutral = constants.NEUTRAL_IMPEDANCE
        elif _system(fields, 'earthing_system', default_system) == 'IT':
            neutral = constants.NEUTRAL_ISOLATED
        else:
            neutral = constants.NEUTRAL_SOLID
        _set(fields, 'neutral_earthing', neutral)

    elif code == 'element_generator':
        system = _system(fields, 'earthing_system', default_system)
        _set(fields, 'neutral_earthing', constants.NEUTRAL_ISOLATED if system == 'IT' else constants.NEUTRAL_SOLID)

    elif code == 'element_transformer3w':
        for suffix in ('_mv', '_lv'):
            system = _system(fields, 'earthing_system' + suffix, default_system)
            _set(fields, 'neutral_earthing' + suffix,
                 constants.NEUTRAL_ISOLATED if system == 'IT' else constants.NEUTRAL_SOLID)

    elif code == 'element_line_cable':
        # The CPE was always taken as connected at both ends
        _set(fields, 'return_conductor', constants.RETURN_CONNECTED)

    elif code == 'element_line_custom':
        _migrate_custom_line(fields)


def _migrate_custom_line(fields):
    """*Line (Custom Geometry)*: ``cpe`` and ``bonding`` become the CPE of
    overhead lines with a neutral and the return conductor of cables"""
    laying_type = _value(fields, 'laying_type', '') or ''
    cpe = _value(fields, 'cpe')
    bonding = _value(fields, 'bonding')
    fields.pop('bonding', None)
    connected = constants.RETURN_CONNECTED
    if 'with neutral' in laying_type:  # types 3 to 5
        _set(fields, 'cpe', constants.OH_CPE_PEN if cpe == V0_CUSTOM_NEUTRAL else constants.OH_CPE_NONE)
    elif 'multicore with armour' in laying_type:  # type 6
        _set(fields, 'cpe', constants.OH_CPE_PEN)
        if cpe != V0_CUSTOM_ARMOUR:
            connected = constants.RETURN_NOT_CONNECTED
    elif 'with screen' in laying_type:  # types 7, 8; cross-bonded counts as connected
        _set(fields, 'cpe', constants.OH_CPE_PEN)
        if bonding == V0_BONDING_SINGLE_POINT:
            connected = constants.RETURN_NOT_CONNECTED
    else:  # earth return types 0 to 2: the field is not used
        _set(fields, 'cpe', constants.OH_CPE_PEN)
    _set(fields, 'return_conductor', connected)


# Version 1 earthing inputs replaced by network fields in version 2
V1_WINDING_CODES = ('neutral_body', 're_earth', 're_ohm', 'rb_earth', 'rb_ohm')
V1_BUSBAR_CODES = ('earth_electrode', 'r_electrode')
V1_GRID_CODES = ('rb_ohm',)


def _v1_value(values, code, default):
    value = values.get(code)
    return default if value is None else value


def _resistance(values, earth_code, ohm_code):
    """R (Ohm) of a version 1 RE or RB input: 0 for *Ideal*"""
    if _v1_value(values, earth_code, EARTH_IDEAL) == EARTH_ELECTRODE:
        return max(_v1_value(values, ohm_code, 1) or 0, 0)
    return 0


def v1_networks(code, values, ref, default_system, new_network):
    """Network field values of an element from its version 1 inputs.

    ``values`` maps the version 1 field codes to values (missing codes take
    the version 1 defaults: *Solid*, *Linked*, RE and RB *Ideal*).
    ``new_network(name, r)`` adds a network and returns its uid. Returns
    ``{field code: uid}``. The mapping is that of phase 1 (ADR 0047
    section 8, owner correction of 2026-12-11):

    ====================  =========  ==========  =========
    Inputs                Neutral    PE          Body (RE)
    ====================  =========  ==========  =========
    *Isolated*            (RE)       RE          RE
    *Linked*              RE         RE          RE
    *Separate*, TT or IT  RB         RE          RE
    *Separate*, TN        RB         RB          RE
    Busbar electrode R>0  (busbar network ``RA <ref>``)
    Grid                  ``RB <ref>``: ideal, or RB for *Electrode*
                          (which becomes *Solid*); also for *Isolated*
    ====================  =========  ==========  =========

    A grid also gets ``neutral_earthing`` where it changes. The PE column
    is not stored: :func:`earthnetworks.pe_network_of` gives it from the system.
    """
    result = dict()
    if code == 'element_grid':
        neutral = _v1_value(values, 'neutral_earthing', constants.NEUTRAL_SOLID)
        r_b = max(_v1_value(values, 'rb_ohm', 1) or 0, 0) if neutral == NEUTRAL_ELECTRODE else 0
        result['neutral_network'] = new_network('RB %s' % ref, r_b)
        if neutral == NEUTRAL_ELECTRODE:
            result['neutral_earthing'] = constants.NEUTRAL_SOLID
        return result
    if code == 'element_busbar':
        r = _v1_value(values, 'r_electrode', 0) or 0
        if _v1_value(values, 'earth_electrode', ELECTRODE_NONE) == ELECTRODE_LOCAL and r > 0:
            result[BUSBAR_NETWORK_CODE] = new_network('RA %s' % ref, r)
        return result
    for suffix in earthnetworks.winding_suffixes(code):
        label = suffix.lstrip('_').upper()
        tail = ' ' + label if label else ''
        re_uid = new_network('RE %s%s' % (ref, tail), _resistance(values, 're_earth' + suffix, 're_ohm' + suffix))
        # An isolated neutral keeps RE in its (hidden) field, for when it is
        # earthed later; the analysis ignores it while isolated. Where the
        # protective conductors are earthed follows from the system
        # (earthnetworks.pe_network_of), as version 1 stored it.
        neutral = re_uid
        if _v1_value(values, 'neutral_earthing' + suffix, constants.NEUTRAL_SOLID) != constants.NEUTRAL_ISOLATED:
            linked = (_v1_value(values, 'neutral_body' + suffix, NEUTRAL_BODY_LINKED)
                      == NEUTRAL_BODY_LINKED)
            if not linked:
                neutral = new_network('RB %s%s' % (ref, tail),
                                      _resistance(values, 'rb_earth' + suffix, 'rb_ohm' + suffix))
        result['neutral_network' + suffix] = neutral
        result['body_network' + suffix] = re_uid
    return result


def _grid_needs_network(fields):
    """True for grid fields still in the version 1 form (``rb_ohm`` or
    *Electrode*, no ``neutral_network``). Files saved as version 2 before
    the grid moved to a network (development builds of 2026-12-14) have
    them too, so the conversion is also run on those."""
    return 'neutral_network' not in fields


def migrate_v1_to_v2(document, pages):
    """Step 2: version 1 ``pages`` with the network fields of version 2.
    Returns ``(networks, pages)``: the project's network list (``{uid:
    record}``) and new pages; the arguments are not changed.

    Each element's version 1 inputs give its networks by
    :func:`v1_networks` (one RE per source winding, an RB for
    a *Separate* neutral, one network per busbar electrode), so the earth
    model is that of phase 1. Network uids are numbered in page and
    element order, so a file migrates to the same list every time."""
    default_system = (document.get('proj_fields', {}).get('Earthing', {})
                      .get('default_earthing_system', {}).get('value', 'TN-S'))
    pages = copy.deepcopy(pages)
    networks = dict()

    def new_network(name, r):
        return earthnetworks.add_network(networks, name, r)

    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            code = element.get('code')
            if not isinstance(fields, dict):
                continue
            if code == 'element_busbar':
                old = V1_BUSBAR_CODES
            elif code == 'element_grid':
                if not _grid_needs_network(fields):
                    continue
                old = V1_GRID_CODES
            elif earthnetworks.winding_suffixes(code):
                old = tuple(c + s for c in V1_WINDING_CODES for s in earthnetworks.winding_suffixes(code))
            else:
                continue
            values = {key: field.get('value') for key, field in fields.items() if isinstance(field, dict)}
            ref = str(values.get('ref') or '').strip()
            new = v1_networks(code, values, ref, default_system, new_network)
            for key in old:
                fields.pop(key, None)
            if code == 'element_busbar':
                new.setdefault(BUSBAR_NETWORK_CODE, constants.EARTH_NETWORK_NONE)
            for key, uid in new.items():
                _set(fields, key, uid)
    return networks, pages


def migrate_v2_grids(document, pages, networks):
    """Grids of a version 2 file saved before the grid neutral moved to a
    network (see :func:`_grid_needs_network`): converted as in
    :func:`migrate_v1_to_v2`, adding to ``networks`` (changed in place).
    Returns the new pages; nothing changes for current files."""
    pages = copy.deepcopy(pages)
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            if element.get('code') != 'element_grid' or not isinstance(fields, dict) \
                    or not _grid_needs_network(fields):
                continue
            values = {key: field.get('value') for key, field in fields.items() if isinstance(field, dict)}
            new = v1_networks('element_grid', values, str(values.get('ref') or '').strip(), 'TN-S',
                              lambda name, r: earthnetworks.add_network(networks, name, r))
            for key in V1_GRID_CODES:
                fields.pop(key, None)
            for key, value in new.items():
                _set(fields, key, value)
    return pages


# Generic line fields added or given new defaults by ADR 0056, with the
# value a stored line meant before: R values at 20 degC, no return conductor
# distance, and the earlier element defaults. A stored line that lacks one
# of them gets it, so it keeps its meaning instead of taking the new
# default of a new line.
LINE_V0_VALUES = {
    'type': ('Under Ground', 'str'),
    'conductor_material': ('Copper', 'str'),
    'insulation_material': ('PVC', 'str'),
    'r_ohm_per_km': (0.1, 'float'),
    'x_ohm_per_km': (0.1, 'float'),
    'c_nf_per_km': (0, 'float'),
    'g_us_per_km': (0, 'float'),
    'r0n_ohm_per_km': (0.1, 'float'),
    'x0n_ohm_per_km': (0.1, 'float'),
    'c0n_nf_per_km': (0, 'float'),
    'r0g_ohm_per_km': (0.1, 'float'),
    'x0g_ohm_per_km': (0.1, 'float'),
    'c0g_nf_per_km': (0, 'float'),
    'r_temp_degree': (20, 'float'),
    'working_temp_degree': (70, 'float'),
    'endtemp_degree': (160, 'float'),
    'max_i_ka': (0.1, 'float'),
    'phase_sc_current_rating': (10, 'float'),
    'cpe_sc_current_rating': (10, 'float'),
    'return_distance_mm': (0, 'float'),
}

# IS 7098-2 library cables (line.csv, A2XFY) as every version up to ADR 0056
# stored them, and their corrected values: designation -> (R1, R0g before,
# armour rating before, R0g after, armour rating after). Before, R0g counted
# the armour once (R1 + 1.1*R_armour) and the armour rating used k = 62;
# after, R0g = R1 + 3*1.1*R_armour (R1 at 90 degC) and k = 46.55 (ADR 0056).
A2XFY_CORRECTIONS = {
    '3x95 A2XFY, 11kV': (0.41, 1.5053, 9.11, 4.383, 6.84),
    '3x120 A2XFY, 11kV': (0.325, 1.3555, 9.68, 4.0628, 7.27),
    '3x150 A2XFY, 11kV': (0.265, 1.2481, 10.15, 3.8307, 7.62),
    '3x185 A2XFY, 11kV': (0.211, 1.1415, 10.72, 3.5861, 8.05),
    '3x240 A2XFY, 11kV': (0.162, 1.0216, 11.61, 3.2799, 8.72),
    '3x300 A2XFY, 11kV': (0.13, 0.9491, 12.18, 3.1011, 9.15),
    '3x95 A2XFY, 22kV': (0.41, 1.3782, 10.3, 3.9218, 7.74),
    '3x120 A2XFY, 22kV': (0.325, 1.2555, 10.72, 3.7001, 8.05),
    '3x150 A2XFY, 22kV': (0.265, 1.1566, 11.19, 3.4992, 8.4),
    '3x185 A2XFY, 22kV': (0.211, 1.0481, 11.92, 3.2474, 8.95),
    '3x240 A2XFY, 22kV': (0.162, 0.9319, 12.96, 2.9546, 9.73),
    '3x300 A2XFY, 22kV': (0.13, 0.8731, 13.43, 2.8254, 10.08),
    '3x95 A2XFY, 33kV': (0.41, 1.2155, 12.38, 3.3318, 9.3),
    '3x120 A2XFY, 33kV': (0.325, 1.092, 13.01, 3.1069, 9.77),
    '3x150 A2XFY, 33kV': (0.265, 0.9996, 13.58, 2.9295, 10.2),
    '3x185 A2XFY, 33kV': (0.211, 0.9212, 14.05, 2.7869, 10.55),
    '3x240 A2XFY, 33kV': (0.162, 0.8279, 14.98, 2.5772, 11.25),
    '3x300 A2XFY, 33kV': (0.13, 0.7757, 15.45, 2.4722, 11.61),
}


def _migrate_cable_temperatures(fields):
    """*Line (Custom Geometry)* as a cable (C40): Ti 70 and Tf 200 degC were the defaults of
    a bare conductor, which a cable got as well. It gets the temperatures of its insulation.
    Any other pair was entered by the user and stays. No insulation has this pair, so
    a user hardly means it for a cable."""
    laying_type = _value(fields, 'laying_type', '') or ''
    multicore = 'multicore with armour' in laying_type
    if not multicore and 'with screen' not in laying_type:
        return
    if (_value(fields, 'working_temp_degree'), _value(fields, 'endtemp_degree')) != (70, 200):
        return
    # The insulation is a field of the multicore cable only. Single core cables are XLPE
    insulation = _value(fields, 'insulation_material', 'PVC') if multicore else 'XLPE/EPR'
    data = standards.conductors()['insulations'].get(insulation)
    if data:
        _set(fields, 'working_temp_degree', data['max_operating_degC'], 'float')
        _set(fields, 'endtemp_degree', data['max_short_circuit_degC'], 'float')
        log.info('migrate_line_data - temperatures of cable %s set to those of %s (C40)', _value(fields, 'ref', ''), insulation)


def _migrate_cable_choices(fields):
    """*Cable (IEC)*: two entries of selection lists that were corrected"""
    # 0.8 was the label of the row 0.7 K.m/W, with the same factors (ADR 0034)
    if _value(fields, 'soil_thermal_resistivity') == 0.8:
        fields['soil_thermal_resistivity']['value'] = 0.7
    # Bunched cables have rows for 9, 12, 16 and 20 cables (Table B.52.17 row 1).
    # Only the single layers of method C still have '>8'
    if _value(fields, 'no_in_group') == '>8' and not str(_value(fields, 'laying_type_sub')).startswith('Single layer'):
        fields['no_in_group']['value'] = '9'


def migrate_line_data(pages):
    """Step 3 (every version, ADR 0056): stored generic lines
    (``element_line``) with the line data fields of the current version.
    Returns new pages; the argument is not changed.

    * A missing field gets the value it meant before (LINE_V0_VALUES): the
      R values at 20 degC, no return distance, the earlier defaults.
    * A line that still holds an IS 7098-2 library cable as the library
      gave it (designation, R1, R0n, R0g and armour rating all as before)
      gets the corrected armour return and rating, and the temperatures,
      materials and C0 of the library item. Its R values are 90 degC
      values. Any other line keeps its values.
    * A custom geometry cable: see _migrate_cable_temperatures.
    * An IEC cable: see _migrate_cable_choices.
    All look at the stored values only, so a current file is unchanged."""
    pages = copy.deepcopy(pages)
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            if element.get('code') == 'element_line_custom' and isinstance(fields, dict):
                _migrate_cable_temperatures(fields)
            if element.get('code') == 'element_line_cable' and isinstance(fields, dict):
                _migrate_cable_choices(fields)
            if element.get('code') != 'element_line' or not isinstance(fields, dict):
                continue
            # Step 3a: the earlier armour return of a library cable
            correction = A2XFY_CORRECTIONS.get(_value(fields, 'designation'))
            if correction and 'r_temp_degree' not in fields:
                r_1, r_0_old, cpe_old, r_0_new, cpe_new = correction
                stored = [_value(fields, code) for code in ('r_ohm_per_km', 'r0n_ohm_per_km', 'r0g_ohm_per_km',
                                                            'cpe_sc_current_rating')]
                if stored == [r_1, r_0_old, r_0_old, cpe_old]:
                    c_1 = _value(fields, 'c_nf_per_km', 0)
                    for code, value, field_type in (
                            ('r0n_ohm_per_km', r_0_new, 'float'), ('r0g_ohm_per_km', r_0_new, 'float'),
                            ('cpe_sc_current_rating', cpe_new, 'float'), ('r_temp_degree', 90, 'float'),
                            ('working_temp_degree', 90, 'float'), ('endtemp_degree', 250, 'float'),
                            ('c0n_nf_per_km', c_1, 'float'), ('c0g_nf_per_km', c_1, 'float'),
                            ('conductor_material', 'Aluminium', 'str'),
                            ('insulation_material', 'XLPE/EPR', 'str')):
                        _set(fields, code, value, field_type)
                    log.info('migrate_line_data - armour return of %s corrected (ADR 0056)',
                             _value(fields, 'ref', ''))
            # Step 3b: fields a stored line does not have
            for code, (value, field_type) in LINE_V0_VALUES.items():
                if code not in fields:
                    _set(fields, code, value, field_type)
    return pages


# Element fields given new defaults by ADR 0063 (owner 2026-12-21), with the
# value a stored element meant before. Stored files hold every field an
# element had when saved, so only a field that was added later can be
# missing; it gets its earlier default here instead of the new default of
# a new element, so the stored results stay as they were.
ELEMENT_V0_VALUES = {
    'element_line_bus': {
        'conductor_material': ('Copper', 'str'),
        'r_ohm_per_km': (0.1, 'float'),
        'x_ohm_per_km': (0.1, 'float'),
        'r_n_ohm_per_km': (0.1, 'float'),
        'x_n_ohm_per_km': (0.1, 'float'),
        'r_pe_ohm_per_km': (0.1, 'float'),
        'x_p_pe_ohm_per_km': (0.5, 'float'),
        'i_cw': (1, 'float'),
        'i_pk': (2, 'float'),
        'max_i_ka': (0.1, 'float'),
        # R values were taken as 20 degC values before the field existed
        'r_temp_degree': (20, 'float'),
        'width_mm': (0, 'float'),
        'height_mm': (0, 'float'),
    },
    'element_grid': {
        'rx_min': (0, 'float'),
        'r0x0_min': (0, 'float'),
        # Stored grids had no clearing time: 0 (not given) keeps the
        # maximum disconnection time they were checked with (ADR 0064)
        'fault_clear_time': (0, 'float'),
    },
    'element_staticgenerator': {
        'k': (0.1, 'float'),
    },
    # New single phase elements take the phase of their circuit (ADR 0086)
    'element_single_phase_staticgenerator': {
        'k': (0.1, 'float'),
        'phase': ('A', 'str'),
    },
    'element_single_phase_load': {
        'phase': ('A', 'str'),
    },
    'element_async_motor_1ph': {
        'phase': ('A', 'str'),
    },
}


# System voltage of transformer windings {field: rated voltage}. Before the
# fields existed the network ran at the rated voltage
SYSTEM_VOLTAGES = {
    'element_transformer': {'vn_lv_sys_kv': 'vn_lv_kv'},
    'element_transformer3w': {'vn_mv_sys_kv': 'vn_mv_kv', 'vn_lv_sys_kv': 'vn_lv_kv'},
}

# Fields of a bus trunking library row (line_busbar.csv) that must still
# hold the library values for a stored element to count as that item
BUS_TRUNKING_MATCH = ('r_ohm_per_km', 'x_ohm_per_km', 'r_n_ohm_per_km', 'x_n_ohm_per_km',
                      'r_pe_ohm_per_km', 'x_p_pe_ohm_per_km')


def _bus_trunking_library():
    """``{designation: row}`` of the bundled bus trunking library: the
    items earlier versions offered (the user library may differ)"""
    rows = {}
    for items in load_database(abs_path('database', 'line_busbar.csv')).values():
        for row in items.values():
            rows[row['designation']] = row
    return rows


def _library_bus_trunking(fields, library):
    """The library row a stored bus trunking still holds unchanged, or None"""
    row = library.get(_value(fields, 'designation'))
    if row is None:
        return None
    try:
        if all(float(_value(fields, code)) == float(row[code]) for code in BUS_TRUNKING_MATCH):
            return row
    except (TypeError, ValueError, KeyError):
        return None
    return None


def migrate_element_defaults(pages):
    """Step 3 (every version, ADR 0063): a stored element without a field
    whose default changed gets the value it meant before
    (ELEMENT_V0_VALUES). Returns new pages; the argument is not changed.
    Fields that are stored keep their values.

    A bus trunking stored before *Temperature of R values* existed that
    still holds a library item (designation and R, X values as the library
    gives them) gets the item's temperature (40 degC) and conductor
    material instead: its R values are the catalogue's 40 degC values
    (owner 2026-12-21, as ADR 0056 did for the A2XFY cables)."""
    pages = copy.deepcopy(pages)
    library = None
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            for code, rated in SYSTEM_VOLTAGES.get(element.get('code'), {}).items():
                if code not in fields and rated in fields:
                    _set(fields, code, fields[rated]['value'], 'float')
            values = ELEMENT_V0_VALUES.get(element.get('code'))
            if not values or not isinstance(fields, dict):
                continue
            # Step 3a: library bus trunking, R at the catalogue's 40 degC
            if element.get('code') == 'element_line_bus' and 'r_temp_degree' not in fields:
                if library is None:
                    library = _bus_trunking_library()
                row = _library_bus_trunking(fields, library)
                if row is not None:
                    _set(fields, 'r_temp_degree', float(row['r_temp_degree']), 'float')
                    _set(fields, 'conductor_material', row['conductor_material'], 'str')
                    log.info('migrate_element_defaults - library bus trunking %s: R at %s degC',
                             _value(fields, 'ref', ''), row['r_temp_degree'])
            # Step 3b: fields a stored element does not have
            for code, (value, field_type) in values.items():
                if code not in fields:
                    _set(fields, code, value, field_type)
    return pages


def migrate_earthing_design(pages):
    """Step 3 (every version, ADR 0105): a stored layout without a standard for the current density gets the one it had
    before, which followed the limits of the voltages: ENA EREC S34 with those of ENA TS 41-24. All others had IS 3043,
    the default. Returns new pages; the argument is not changed."""
    name = 'proj_design_%s.json' % earthing_layout.MODULE
    page = pages.get(name)
    # Data of a newer program is kept as stored
    if not isinstance(page, dict) or page.get('schema') not in range(1, earthing_layout.SCHEMA + 1):
        return pages
    page = copy.deepcopy(page)
    data = page.get('data')
    layouts = data.get('layouts') if isinstance(data, dict) else None
    for layout in layouts if isinstance(layouts, list) else []:
        values = layout.get('values') if isinstance(layout, dict) else None
        if isinstance(values, dict) and values.get('limit') == earthing_layout.LIMIT_TS4124:
            values.setdefault('density_limit', earthing_layout.DENSITY_S34)
    return {**pages, name: page}


# Load profile of a new element, for one stored without the field
DEFAULT_PROFILE = next(iter(constants.DEFAULT_LOAD_PROFILE))


def migrate_load_profiles(pages):
    """Step 3 (every version): an element that names no load profile of its
    project gets the first one. Older versions stored the value 0 for
    generators and motors, and kept the name of a deleted profile. They used
    the first profile for both, so the results stay. Returns new pages; the
    argument is not changed."""
    # A block has no profiles of its own: pasting it into a project does the same
    profiles = list(pages.get('proj_loadprofiles.json') or ())
    if not profiles:
        return pages
    pages = copy.deepcopy(pages)
    for name, page in pages.items():
        if not name.startswith('proj_drawing_page_') or not isinstance(page, list) or len(page) < 2:
            continue
        for element in page[1].get('elements', []):
            fields = element.get('fields')
            if (element.get('code') in constants.LOADPROFILE_CODES and isinstance(fields, dict)
                    and _value(fields, 'load_profile', DEFAULT_PROFILE) not in profiles):
                _set(fields, 'load_profile', profiles[0], 'graph')
    return pages


def finish_v0_to_v1(document, pages):
    """Step 4: move each busbar electrode at a source node to the source
    windings there (ADR 0043 section 7). Returns new ``(document, pages)``.

    Which elements are at one node follows from the whole drawing. The data
    has the current form by now, so it is loaded into a project of its own,
    which is only asked for its network. The changes go into the stored data.

    In version 0 the busbar ``r_grid`` at a source node earthed the source
    neutral. It becomes the substation earth RE of a transformer or
    generator (the neutral linked to it), or RB of a grid in parallel with
    its old ``r_b``. With several windings at one node each gets n times
    the value, so that together they keep the old resistance (rule E-19
    then asks for one combined entry). Only in-service windings take it;
    otherwise the electrode stays on the busbar. The busbar's network
    leaves the list."""
    # Step 1: nodes of the network, and the sources in service at them
    project = ProjectModel()
    project.set_model(document, pages)
    network = NetworkModel.of_project(project)
    graph = network.graph_with_status
    if graph is None:
        return document, pages
    in_service = {data.get('key') for _u, _v, data in graph.edges(data=True)}
    windings = {}
    for gnode, ekey, suffix in network.source_windings():
        if ekey in in_service:
            windings.setdefault(gnode, []).append((ekey, suffix))

    # Step 2: the stored data to change. The key of an element is (sheet, number on the sheet)
    pages = copy.deepcopy(pages)
    networks = earthnetworks.networks_from_storage(document['proj_earth_networks'])
    sheets = [page for name, page in pages.items() if name.startswith('proj_drawing_page_')]

    def stored_fields(ekey):
        return sheets[ekey[0]][1]['elements'][ekey[1]]['fields']

    def busbar_network(ekey):
        uid = _value(stored_fields(ekey), BUSBAR_NETWORK_CODE)
        return uid if uid in networks and networks[uid]['r_earth'] > 0 else None

    # Step 3: for each source node with busbar electrodes, move them
    for gnode, ekeys in network.topology.busbars_by_node().items():
        if gnode not in windings:
            continue
        uids = [busbar_network(ekey) for ekey in ekeys if busbar_network(ekey)]
        if not uids:
            continue
        r = 1/sum(1/networks[uid]['r_earth'] for uid in uids)
        share = r*len(windings[gnode])
        for ekey, suffix in windings[gnode]:
            fields = stored_fields(ekey)
            if network.base_elements[ekey].code == 'element_grid':
                # The grid's RB network: in parallel with an RB it had
                # (version 0 *Electrode*), else the electrode replaces the
                # ideal earth; an isolated neutral becomes earthed
                rb_uid = fields['neutral_network']['value']
                r_old = networks[rb_uid]['r_earth']
                networks[rb_uid]['r_earth'] = 1/(1/share + 1/r_old) if r_old > 0 else share
                fields['neutral_earthing']['value'] = constants.NEUTRAL_SOLID
            else:
                # The winding's own RE becomes the electrode; the neutral on
                # it (*Linked*), so the protective conductors are too
                re_uid = fields['body_network' + suffix]['value']
                networks[re_uid]['r_earth'] = share
                fields['neutral_network' + suffix]['value'] = re_uid
        for ekey in ekeys:
            fields = stored_fields(ekey)
            networks.pop(fields[BUSBAR_NETWORK_CODE]['value'], None)
            fields[BUSBAR_NETWORK_CODE]['value'] = constants.EARTH_NETWORK_NONE
        log.info('finish_v0_to_v1 - busbar electrode at node %s moved to its sources', gnode)
    return {**document, 'proj_earth_networks': earthnetworks.stored_networks(networks)}, pages
