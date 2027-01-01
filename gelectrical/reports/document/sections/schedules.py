#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# context
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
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

"""Schedules: the main values of all elements of a kind in one table (ADR 0071
D3). Values, limits and states are those of the results, the results overlay
and the rules check; nothing is calculated here."""

from ....core import constants
from ....model import resultoverlay
from ....model.shortcircuitdata import prospective_i2t, prospective_peak_ka
from ..columns import W_FLAG, W_NAME, W_NUM, W_REF, W_TEXT, Column, ColumnTable
from ..content import Cell, Text
from ..context import STATUS, judged, reference, result
from ..formatting import natural_key
from ..loads import load_phase, load_values
from .base import SectionKind, table_blocks

SELECTIVITY_NOTE = ('Is is the largest fault current at which a device opens and the protection device above it '
                    'stays closed. Selectivity is total when Is is at least Ik max, the largest fault at the '
                    'device (capped at its breaking capacity), partial otherwise. Ik min is the lowest fault in '
                    'the circuit the device protects, line to line or line to earth as the earthing allows. Is '
                    'comes from the trip curves, or above the instantaneous trip of the upstream device from the '
                    'let-through energy (upstream fuse), the cut-off peak (upstream breaker) or the short-time '
                    'withstand Icw, where the devices have that data. The prospective peak (κ × √2 × Ik max, '
                    'with the peak factor κ of the fault; where κ is not known, n × Ik max with the factor n of '
                    'IEC 60947-2) and I²t (Ik max² × 0.01 s, without the DC part of the fault current) are what '
                    'the fault would let through with no limiting device.')
VOLTAGES_NOTE = ('UE: voltage of the earth electrode against remote earth, for an earth fault at the node. UE received: '
                 'the highest for an earth fault at another node. UE permissible: the highest UE that needs no touch '
                 'voltage measures. Uf: voltage on the enclosures of LV equipment for the worst HV earth fault, and UTp '
                 'the permissible touch voltage. U1 and U2: power frequency overvoltage on LV equipment in the '
                 'substation and in the installation for that fault. Nodes without these voltages are not listed.')
STATES_NOTE = 'Red: over the limit or failed. Orange: above 80 % of the limit, partly met, or a warning.'

_REF = Column('ref', 'Reference', weight=W_REF)
_NODE = Column('node', 'Node', numeric=True, weight=W_FLAG)
_BUSBAR = Column('busbar', 'Busbar', weight=W_NAME)
_CHECKS = Column('checks', 'Rules check', weight=W_TEXT + 2)
_TIME = Column('disc_time', 'Trip time', 's', decimals=2, weight=W_NUM)
_TIME_LIMIT = Column('disc_time_limit', 'Permitted time', 's', decimals=2, weight=W_NUM + 1)
_IK1_MIN = Column('ik1_min', 'Ik1 min', 'kA', decimals=2, weight=W_NUM)

TABLES = (
    ColumnTable('schedule_lines', 'Lines', (
        _REF,
        Column('designation', 'Designation', weight=1.5*W_TEXT),
        Column('nodes', 'Nodes', weight=W_NUM),
        Column('parallel', 'Parallel lines', numeric=True, weight=W_NUM),
        Column('length', 'Length', 'm', decimals=1, weight=W_NUM),
        Column('loading', 'Loading', '%', decimals=1, weight=W_NUM),
        Column('drop', '\u0394V at load end', '%', decimals=2, weight=W_NUM),
        Column('loss', 'P loss', '%', decimals=2, weight=W_NUM),
        Column('ik3_max', 'Ik3 max, supply end', 'kA', decimals=2, weight=W_NUM + 1),
        Column('ik1_min', 'Ik1 min, load end', 'kA', decimals=2, weight=W_NUM + 1),
        _TIME, _TIME_LIMIT, _CHECKS)),
    ColumnTable('schedule_transformers', 'Transformers', (
        _REF,
        Column('name', 'Name', weight=1.5*W_TEXT),
        Column('rating', 'Rating', 'MVA', numeric=True, weight=W_NUM),
        Column('voltage', 'Voltage', 'kV', numeric=True, weight=W_TEXT + 2),
        Column('vector_group', 'Vector group', weight=W_NUM),
        Column('uk', 'uk', '%', numeric=True, weight=W_NUM),
        Column('loading', 'Loading', '%', decimals=1, weight=W_NUM),
        Column('loss', 'P loss', 'kW', decimals=2, weight=W_NUM),
        Column('earthing', 'LV earthing', weight=W_NUM), _CHECKS)),
    ColumnTable('schedule_nodes', 'Nodes and busbars', (
        _NODE, _BUSBAR,
        Column('vn', 'Vn', 'kV', decimals=3, weight=W_NUM),
        Column('drop', '\u0394V', '%', decimals=2, weight=W_NUM),
        Column('unbalance', 'Voltage unbalance', '%', decimals=2, weight=W_NUM + 1),
        Column('ik3_max', 'Ik3 max', 'kA', decimals=2, weight=W_NUM),
        Column('ik3_min', 'Ik3 min', 'kA', decimals=2, weight=W_NUM),
        Column('ip_max', 'ip max', 'kA', decimals=2, weight=W_NUM),
        Column('ik1_max', 'Ik1 max', 'kA', decimals=2, weight=W_NUM), _IK1_MIN)),
    ColumnTable('schedule_voltages', 'Earth fault voltages', (
        _NODE, _BUSBAR,
        Column('ue', 'UE', 'V', decimals=0, weight=W_NUM),
        Column('ue_limit', 'UE permissible', 'V', decimals=0, weight=W_NUM + 1),
        Column('ue_received', 'UE received', 'V', decimals=0, weight=W_NUM + 1),
        Column('uf', 'Uf', 'V', decimals=0, weight=W_NUM),
        Column('utp', 'UTp', 'V', decimals=0, weight=W_NUM),
        Column('u1', 'U1', 'V', decimals=0, weight=W_NUM),
        Column('u2', 'U2', 'V', decimals=0, weight=W_NUM),
        Column('u12_limit', 'U1, U2 permissible', 'V', decimals=0, weight=W_NUM + 1)), note=VOLTAGES_NOTE),
    ColumnTable('schedule_devices', 'Protection devices', (
        _REF,
        Column('type', 'Type', weight=1.5*W_TEXT),
        Column('poles', 'Poles', weight=W_FLAG),
        Column('In', 'In', 'A', numeric=True, weight=W_NUM),
        Column('Isc', 'Breaking capacity', 'kA', numeric=True, weight=W_NUM + 1),
        Column('ik_max', 'Ik max', 'kA', decimals=2, weight=W_NUM),
        Column('ik_min', 'Ik min', 'kA', decimals=2, weight=W_NUM),
        Column('selectivity', 'Selectivity', weight=W_TEXT), _CHECKS)),
    ColumnTable('schedule_selectivity', 'Selectivity', (
        Column('ref', 'Device', weight=W_REF),
        Column('upstream', 'Upstream device', weight=W_REF + 1),
        Column('ik_max', 'Ik max', 'kA', decimals=2, weight=W_NUM),
        Column('ik_min', 'Ik min', 'kA', decimals=2, weight=W_NUM),
        Column('peak', 'Prospective peak', 'kA', decimals=2, weight=W_TEXT),
        Column('i2t', 'Prospective I\u00b2t', 'A\u00b2s', numeric=True, weight=W_TEXT),
        Column('is', 'Is', 'kA', decimals=2, weight=W_NUM),
        Column('method', 'Is from', weight=1.5*W_TEXT),
        Column('selectivity', 'Selectivity', weight=W_TEXT)), note=SELECTIVITY_NOTE),
    ColumnTable('schedule_loads', 'Loads', (
        Column('ref', 'Reference', weight=W_REF + 1),
        Column('item', 'Type', weight=W_TEXT),
        Column('name', 'Name', weight=W_NAME), _NODE,
        Column('sn_kva', 'Rating', 'kVA', decimals=2, total=True, weight=W_NUM + 1),
        Column('cos_phi', 'PF', numeric=True, weight=W_NUM + 1),
        Column('sa', 'Sa', 'kVA', numeric=True, weight=W_TEXT),
        Column('sb', 'Sb', 'kVA', numeric=True, weight=W_TEXT),
        Column('sc', 'Sc', 'kVA', numeric=True, weight=W_TEXT),
        Column('load_profile', 'Load profile', weight=W_TEXT),
        Column('drop', '\u0394V', '%', decimals=2, weight=W_NUM), _IK1_MIN, _TIME, _TIME_LIMIT, _CHECKS)),
)

SELECTIVITY_STATUS = {word: STATUS[state] for word, state in resultoverlay.SELECTIVITY_STATES.items()}


def _elements(context, codes):
    """``[(key, element)]`` of the given codes by reference"""
    return sorted(((key, element) for key, element in context.elements.items() if element.code in codes),
                  key=lambda item: natural_key(reference(item[1])))


def _checks(context):
    """``cell(key)``: the worst result of the rules check for an element"""
    found = resultoverlay.rule_values(context.rule_results or (), settings=context.rules_settings)

    def cell(key):
        entry = found.get(key)
        return Cell(entry['text'], status=STATUS[entry['state']]) if entry else None
    return cell


def _value(element, code):
    field = element.fields.get(code)
    return None if field is None or field['value'] in ('', 'None') else field['value']


def _only(nodes):
    """The node if there is one only: a line fed from both ends has none"""
    return next(iter(nodes)) if len(nodes) == 1 else None


def _times(element):
    limit = result(element, 'disc_time_limit')
    return {'disc_time': judged(result(element, 'disc_time'), limit), 'disc_time_limit': limit}


def _selectivity(word):
    return Cell(word, status=SELECTIVITY_STATUS.get(word, '')) if word else None


def _line_rows(context):
    checks, rows = _checks(context), []
    for key, element in _elements(context, constants.LINE_ELEMENT_CODES):
        sides = context.network.topology.sides(key)
        start, end = _only(sides.source), _only(sides.load)
        nodes = [start, end] if start and end else context.network.element_nodes(key)
        rows.append({'ref': reference(element), 'designation': _value(element, 'designation'),
                     'nodes': (' \u2192 ' if start and end else ' - ').join(map(str, nodes)),
                     'parallel': element.fields['parallel']['value'], 'length': element.fields['length_km']['value']*1000,
                     'loading': judged(result(element, 'loading_percent_max'), context.limit('loading')),
                     'drop': context.node_value(end, 'delv_perc_max'),
                     'loss': judged(result(element, 'pl_perc_max'), context.limit('line_loss')),
                     'ik3_max': context.node_value(start, 'ikss_ka_3ph_max'),
                     'ik1_min': context.node_value(end, 'ikss_ka_1ph_min'), 'checks': checks(key), **_times(element)})
    return rows


def _transformer_rows(context):
    checks, rows = _checks(context), []
    for key, element in _elements(context, constants.TRAFO_ELEMENT_CODES):
        voltages = [_value(element, code) for code in ('vn_hv_kv', 'vn_mv_kv', 'vn_lv_kv')]
        loss = result(element, 'pl_mw_max')
        kva = _value(element, 'sn_kva')
        rows.append({'ref': reference(element), 'name': _value(element, 'name'),
                     'rating': _value(element, 'sn_mva') or _value(element, 'sn_hv_mva') or kva and kva/1000,
                     'voltage': ' / '.join('%g' % kv for kv in voltages if kv is not None),
                     'vector_group': _value(element, 'vector_group'), 'uk': _value(element, 'vk_percent'),
                     'loading': judged(result(element, 'loading_percent_max'), context.limit('loading')),
                     'loss': None if loss is None else float(loss)*1000,
                     'earthing': result(element, 'earthing_system'), 'checks': checks(key)})
    return rows


def _busbars(context):
    """``{node: references of its busbars}``"""
    found = {}
    for key, element in _elements(context, ('element_busbar',)):
        for gnode in context.network.element_nodes(key):
            found.setdefault(gnode, []).append(reference(element))
    return {gnode: ', '.join(references) for gnode, references in found.items()}


def _node_rows(context):
    busbars, limit = _busbars(context), context.limit('voltage_drop')
    codes = {'vn': 'vn_kv', 'unbalance': 'unbalance_perc', 'ik3_max': 'ikss_ka_3ph_max', 'ik3_min': 'ikss_ka_3ph_min',
             'ip_max': 'ipss_ka_3ph_max', 'ik1_max': 'ikss_ka_1ph_max', 'ik1_min': 'ikss_ka_1ph_min'}
    return [{'node': gnode, 'busbar': busbars.get(gnode), 'drop': judged(context.node_value(gnode, 'delv_perc_max'), limit),
             **{key: context.node_value(gnode, code) for key, code in codes.items()}}
            for gnode in sorted(context.node_results)]


def _voltage_rows(context):
    busbars, rows = _busbars(context), []
    for gnode in sorted(context.node_results):
        value = {code: context.node_value(gnode, code) for code in
                 ('epr_v', 'ue_limit_v', 'epr_received_v', 'uf_v', 'u_tp_v', 'u1_v', 'u2_v', 'u12_limit_v')}
        if any(value[code] is not None for code in ('epr_v', 'epr_received_v', 'uf_v', 'u1_v', 'u2_v')):
            rows.append({'node': gnode, 'busbar': busbars.get(gnode),
                         'ue': judged(value['epr_v'], value['ue_limit_v']), 'ue_limit': value['ue_limit_v'],
                         'ue_received': value['epr_received_v'],
                         'uf': judged(value['uf_v'], value['u_tp_v']), 'utp': value['u_tp_v'],
                         'u1': judged(value['u1_v'], value['u12_limit_v']),
                         'u2': judged(value['u2_v'], value['u12_limit_v']), 'u12_limit': value['u12_limit_v']})
    return rows


def _device_rows(context):
    checks, rows = _checks(context), []
    for key, element in _elements(context, constants.PROTECTION_ELEMENT_CODES):
        breaking = _value(element, 'Isc')
        rows.append({'ref': reference(element), 'poles': _value(element, 'poles'), 'In': _value(element, 'In'),
                     'type': ' '.join(str(part) for part in (_value(element, 'type'), _value(element, 'subtype')) if part),
                     'Isc': breaking, 'ik_max': judged(result(element, 'ik_max_ka'), breaking),
                     'ik_min': result(element, 'ik_min_ka'), 'selectivity': _selectivity(result(element, 'sel_result')),
                     'checks': checks(key)})
    return rows


def _selectivity_rows(context):
    """Selectivity of each device with its upstream device (ADR 0059)"""
    rows = []
    for key, element in _elements(context, constants.PROTECTION_ELEMENT_CODES):
        found = context.analysis.selectivity.result(key)
        if found is None:
            continue
        # Prospective (non-limiting) values at Ik max, for reference (ADR 0059
        # addendum A1): the peak as in the checks, I2t = Ik2 x 0.01 s, no DC part (kappa 1)
        ik_ka = found.ik_max_a/1000
        rows.append({'ref': reference(element),
                     'upstream': reference(context.elements[found.upstream]) if found.upstream in context.elements else Cell(None),
                     'ik_max': ik_ka, 'ik_min': context.analysis.fault_zones.ik_min(key),
                     'peak': prospective_peak_ka(ik_ka, found.kappa),
                     'i2t': Cell(prospective_i2t(ik_ka, 1, 50), decimals=0, fixed=True, thousands=True), 'is': found.is_a/1000,
                     'method': '%s, %s' % (found.method, found.note) if found.note else found.method,
                     'selectivity': _selectivity(found.result)})
    return rows


def _load_rows(context):
    checks, rows, limit = _checks(context), [], context.limit('voltage_drop')
    for key, element in _elements(context, constants.LOAD_ELEMENT_CODES):
        gnode = _only(set(context.network.element_nodes(key)))
        profile = context.load_profiles[constants.profile_key(element.fields['load_profile']['value'], context.load_profiles)]
        phase = load_phase(element)
        between = ', ' + phase if phase and '-' in phase else ''     # the power columns cannot show it
        rows.append({'ref': reference(element), 'item': element.name + between, 'name': _value(element, 'name'), 'node': gnode,
                     'load_profile': profile[0],
                     'drop': judged(context.node_value(gnode, 'delv_perc_max'), limit),
                     'ik1_min': context.node_value(gnode, 'ikss_ka_1ph_min'), 'checks': checks(key),
                     **load_values(element), **_times(element)})
    return rows


ROWS = {'schedule_lines': _line_rows, 'schedule_transformers': _transformer_rows, 'schedule_nodes': _node_rows,
        'schedule_voltages': _voltage_rows, 'schedule_devices': _device_rows,
        'schedule_selectivity': _selectivity_rows, 'schedule_loads': _load_rows}


class SchedulesSection(SectionKind):
    kind = 'schedules'
    label = default_title = 'Schedules'
    default_orientation = 'landscape'
    tables = TABLES
    needs_results = True

    def build(self, context, section):
        blocks = table_blocks(context, section, TABLES, ROWS)
        return [Text((STATES_NOTE,), 'note'), *blocks] if blocks else []
