#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# studyresults
#
#  Copyright 2026 Manu Varkey <manuvarkey@gmail.com>
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3 of the License, or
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

"""Results of the load flow and short circuit runs (ADR 0087).

Two things are in this module:

* the plain values of each run: :class:`LoadFlowResult`, :class:`TimeSeriesResult`,
  :class:`SymmetricalFaultResult` and :class:`EarthFaultResult`. They do not say
  how they were calculated.
* :class:`StudyResults`, which holds the runs of one analysis. It is the one place
  that turns their values into result fields with captions, units and decimals.

The inspector lists the results in the order in which they are written, so do not
change the order without a reason. Tooltips are added later, when all results are
known (``elementmodel.tooltips.assign_result_tooltips``)."""

import cmath
import copy
import functools
import operator
from dataclasses import dataclass, field
from typing import NamedTuple

import numpy as np

from ..core import constants
from ..core.fields import get_field_dict
from .circuitphases import letters
from .earthvoltages import BASIS_NO_NEUTRAL_FAULT
from .ruleinfo import NO_FAULT_CURRENT, NO_INVERTER_FAULT


# Why load flow results are missing, as shown with the results of a node or element
NOTE_NOT_CONVERGED = 'Not calculated: no solution was found for this part of the network'
NOTE_NO_DATA = 'Not calculated: the data of a neutral or protective conductor is not known'
NOTE_OPEN_NEUTRAL = 'Not calculated: no neutral conductor reaches some of the loads'
NOTE_NOT_POSSIBLE = 'Not calculated: '  # followed by the problem of a two-wire circuit (twowire.py)
NOTE_NO_REFERENCE = 'Not calculated: no grid or generator holds the voltage here'
NOTE_NO_SUPPLY = 'Not calculated: no grid or generator in service supplies this part of the network'
NOTE_GENERATOR = 'Not calculated: an unbalanced load flow is not possible with a generator in service'
NOTE_NO_NEUTRAL = 'IN not calculated: the impedance of a neutral is not known'


def missing_fault_current(element):
    """Why there is no fault current at ``element`` (an element or a node), in the words of the
    rules. None where a grid or generator in service supplies it. The load flow found this out."""
    note = element.res_fields.get('load_flow_note', {}).get('value')
    return {NOTE_NO_SUPPLY: NO_FAULT_CURRENT, NOTE_NO_REFERENCE: NO_INVERTER_FAULT}.get(note)


def without_supply(element):
    """True if no grid or generator in service supplies ``element`` (an element or a node).
    Solar inverters alone are no supply here: they cannot hold the voltage."""
    return missing_fault_current(element) is not None


# Plain values of the runs

class ElementFlow(NamedTuple):
    """Load flow values of one element. ``kind`` says which values there are:
    'line', 'trafo', 'load', ... Powers are in MW and MVAr, currents in kA."""
    kind: str
    values: dict  # {quantity: value}, in a time series {quantity: [value of each hour]}


class UnsolvedZones(NamedTuple):
    """Zones without a load flow result, and with them all that is supplied together
    with them. ``reason`` is one of the NOTE_ texts. ``busbars`` are those of the
    zones, ``causes`` the lines with missing data, the loads without a neutral, or the
    generators and inverters (none without any supply), ``nodes`` and ``ekeys`` what has no result, ``hours``
    those of a time series."""
    reason: str
    busbars: tuple
    causes: tuple
    nodes: tuple
    ekeys: tuple
    hours: tuple = ()


@dataclass
class LoadFlowResult:
    """One load flow. ``three_phase`` is True for an unbalanced run.

    ``nodes`` is ``{gnode: {quantity: value}}`` with the voltage (``vm_pu``,
    ``va_degree``) and the voltage drop from the source of the voltage zone in
    percent (``drop``). An unbalanced run has them for each phase (``vm_a_pu``,
    ``va_a_degree``, ``drop_a``, ...), and between two phases (``vm_ab_pu``, ...).
    It also has the voltages of N and PE in V
    (``u_n_pe_v``, ``u_pe_v``) where they exist. ``elements`` is ``{ekey:
    ElementFlow}``. A line has ``i_n_ka`` and ``i_pe_ka`` for the conductors that it
    has, None where the value is not known. ``unsolved`` holds the :class:`UnsolvedZones`: their nodes and
    elements are not in the result. ``taps`` is ``{ekey: TapPosition}``
    (powerengine/loadflow.py) of the on-load tap changers that the run controlled."""
    three_phase: bool
    nodes: dict
    elements: dict
    unsolved: tuple = ()
    taps: dict = field(default_factory=dict)


@dataclass
class TimeSeriesResult(LoadFlowResult):
    """A load flow for each of the hours ``hours``. Every value is a list with
    one entry for each hour."""
    hours: range = range(0)


class SymmetricalFault(NamedTuple):
    """Faults between the phases at one node: currents in kA, the impedance
    Z1 in Ohm"""
    ik3_max: float
    ik3_min: float
    ip3_max: float
    ik2_min: float
    z1_max: complex
    z1_min: complex


@dataclass
class SymmetricalFaultResult:
    """The faults without earth contact, ``nodes`` is ``{gnode: SymmetricalFault}``.
    ``smallest_unknown`` is ``{gnode: missing data}`` of the nodes whose smallest fault is not
    known. Its currents are then too high (:mod:`studies.generatorfaults`)."""
    nodes: dict
    smallest_unknown: dict = field(default_factory=dict)


class EarthFault(NamedTuple):
    """The line to earth fault at one node: currents in kA, impedances in Ohm.

    ``ik1_max`` and ``ik1_min`` are None where the return path could not be
    solved: no value means that no check can pass on it (ADR 0066 section 3).
    ``basis`` says in words what the return path is (None: nothing to say).
    ``c_min`` is the voltage factor of the smallest fault. The impedances are
    those before the correction of the return path."""
    ik1_max: float
    ik1_min: float
    basis: str
    z1_max: complex = None
    z1_min: complex = None
    z0_max: complex = None
    z0_min: complex = None
    c_min: float = None
    vn_kv: float = None


class NeutralFault(NamedTuple):
    """The fault between phase and neutral at one node: currents in kA. Both are
    None where the impedance of a neutral in the loop is not known, or for the reason
    ``basis``."""
    ik_max: float
    ik_min: float
    basis: str = None


@dataclass
class EarthFaultResult:
    """The line to earth faults of a network.

    ``nodes`` is ``{gnode: EarthFault}``. ``corrections`` are the corrections of
    the return path, with the voltages and currents of the earth networks for a
    fault current of 1 (see :meth:`ReturnPathModel.corrections`). ``return_path``
    is the :class:`ReturnPathModel` that they come from. ``line_fault_ka`` is
    ``{line ekey: (max, min)}``: the current (kA) of a fault onto a return conductor
    that is connected at the source end only (ADR 0046). ``neutral`` is
    ``{gnode: NeutralFault}`` of the nodes with a neutral. This fault comes from the
    same run, but it is not a fault to earth. ``smallest_unknown`` is that of
    :class:`SymmetricalFaultResult`. ``lasting_ka`` is ``{gnode: kA}`` where only generators
    feed the fault: the current that it never falls below, None where it is not known. It gives the
    clearing time of a fault whose voltage comes from the largest current."""
    nodes: dict
    corrections: dict
    return_path: object
    line_fault_ka: dict = field(default_factory=dict)
    neutral: dict = field(default_factory=dict)
    smallest_unknown: dict = field(default_factory=dict)
    lasting_ka: dict = field(default_factory=dict)

    @functools.cached_property
    def fault_ka(self):
        """``{gnode: kA}``: the largest line to earth fault current of the nodes
        that have one"""
        return {gnode: fault.ik1_max for gnode, fault in self.nodes.items() if fault.ik1_max is not None}


# How a result is worked out from the values of the run

def _round(values, decimals):
    (value,) = values
    return round(value, decimals)


def _sum(values):
    return functools.reduce(operator.add, values)


def _rounded_sum(values, decimals):
    return round(_sum(values), decimals)


def _rounded_max(values, decimals):
    return round(max(values), decimals)


def _halves(values):
    middle = len(values)//2
    return values[:middle], values[middle:]


def _power_factor(values, decimals):
    """Values: P of each phase, then Q of each phase"""
    p, q = (_sum(half) for half in _halves(values))
    s = (p**2 + q**2)**0.5
    return round(p/s if abs(s) > 1e-4 else 0, decimals)


def _percentage(values, decimals):
    """Values: the losses of each phase, then the power of each phase"""
    a, b = (_sum(half) for half in _halves(values))
    return round(a/b*100 if abs(b) > 1e-4 else 0, decimals)


def _voltage_difference(values, decimals):
    """Values: voltage (pu) of both ends of a line, then their angles"""
    v1, v2, angle1, angle2 = values
    return round(abs(cmath.rect(v1, np.deg2rad(angle1)) - cmath.rect(v2, np.deg2rad(angle2)))*100, decimals)


class _Field(NamedTuple):
    """One result field of a single load flow, made from ``quantities``"""
    code: str
    caption: str
    unit: str
    decimals: int
    quantities: str  # separated by blanks
    how: object = _round


def _phases(pattern, letters='abc'):
    """``'p_%s_mw'`` gives ``'p_a_mw p_b_mw p_c_mw'``"""
    return ' '.join(pattern % phase for phase in letters)


# Result fields of a single load flow, by kind of element
_POWER = (_Field('p_mw', 'P', 'MW', 4, 'p_mw'),
          _Field('q_mvar', 'Q', 'MVAr', 4, 'q_mvar'),
          _Field('pf', 'PF', '', 2, 'p_mw q_mvar', _power_factor))
_TRANSFORMER_3W = (_Field('p_hv_mw', 'P HV', 'MW', 4, 'p_hv_mw'),
                   _Field('q_hv_mvar', 'Q HV', 'MVAr', 4, 'q_hv_mvar'),
                   _Field('p_mv_mw', 'P MV', 'MW', 4, 'p_mv_mw'),
                   _Field('q_mv_mvar', 'Q MV', 'MVAr', 4, 'q_mv_mvar'),
                   _Field('p_lv_mw', 'P LV', 'MW', 4, 'p_lv_mw'),
                   _Field('q_lv_mvar', 'Q LV', 'MVAr', 4, 'q_lv_mvar'),
                   _Field('loading_percent_max', '% Loading', '%', 1, 'loading_percent'),
                   _Field('pl_mw_max', 'P loss', 'MW', 5, 'pl_mw'))
_TWO_PORT = (_Field('p_from_mw', 'P', 'MW', 4, 'p_from_mw'),
             _Field('q_from_mvar', 'Q', 'MVAr', 4, 'q_from_mvar'),
             _Field('pl_mw', 'P loss', 'MW', 4, 'pl_mw'))
# A single-phase transformer has the same values in both runs
_TRANSFORMER_1PH = (_Field('p_hv_mw', 'P', 'MW', 4, 'p_hv_mw'),
                    _Field('q_hv_mvar', 'Q', 'MVAr', 4, 'q_hv_mvar'),
                    _Field('pf', 'PF', '', 2, 'p_hv_mw q_hv_mvar', _power_factor),
                    _Field('loading_percent_max', '% Loading', '%', 1, 'loading_percent'),
                    _Field('pl_mw_max', 'P loss', 'MW', 5, 'pl_mw'))
_BALANCED = {
    **dict.fromkeys(('ext_grid', 'load', 'sgen', 'shunt', 'ward', 'xward', 'storage'), _POWER),
    'gen': (*_POWER, _Field('vm_pu', 'V', 'pu', 2, 'vm_pu'), _Field('va_degree', 'V angle', '°', 1, 'va_degree')),
    'trafo': (_Field('p_hv_mw', 'P', 'MW', 4, 'p_hv_mw'),
              _Field('q_hv_mvar', 'Q', 'MVAr', 4, 'q_hv_mvar'),
              _Field('loading_percent_max', '% Loading', '%', 1, 'loading_percent'),
              _Field('pl_mw_max', 'P loss', 'MW', 5, 'pl_mw')),
    'trafo3w': _TRANSFORMER_3W,
    'trafo_1ph': _TRANSFORMER_1PH,
    'impedance': _TWO_PORT,
    'dcline': _TWO_PORT,
    'line': (_Field('p_from_mw', 'P', 'MW', 4, 'p_from_mw'),
             _Field('q_from_mvar', 'Q', 'MVAr', 4, 'q_from_mvar'),
             _Field('pf', 'PF', '', 2, 'p_from_mw q_from_mvar', _power_factor),
             _Field('loading_percent_max', '% Loading', '%', 1, 'loading_percent'),
             _Field('pl_mw_max', 'P loss', 'MW', 5, 'pl_mw'),
             _Field('pl_perc_max', '% P Loss', '%', 2, 'pl_mw p_from_mw', _percentage),
             _Field('delv_max', 'ΔV', '%', 2, 'vm_from_pu vm_to_pu va_from_degree va_to_degree', _voltage_difference)),
}
_PHASE_POWER = (_Field('p_mw', 'P', 'MW', 4, _phases('p_%s_mw'), _rounded_sum),
                _Field('pf', 'PF', '', 2, _phases('p_%s_mw') + ' ' + _phases('q_%s_mvar'), _power_factor),
                _Field('p_a_mw', 'Pa', 'MW', 4, 'p_a_mw'),
                _Field('p_b_mw', 'Pb', 'MW', 4, 'p_b_mw'),
                _Field('p_c_mw', 'Pc', 'MW', 4, 'p_c_mw'))
_UNBALANCED = {
    **dict.fromkeys(('load', 'sgen', 'storage'), _POWER),
    **dict.fromkeys(('ext_grid', 'asymmetric_load', 'asymmetric_sgen'), _PHASE_POWER),
    'trafo': (_Field('p_hv_mw', 'P', 'MW', 4, _phases('p_%s_hv_mw'), _rounded_sum),
              _Field('pf', 'PF', '', 2, _phases('p_%s_hv_mw') + ' ' + _phases('q_%s_hv_mvar'), _power_factor),
              _Field('loading_percent_max', '% Loading', '%', 1, 'loading_percent'),
              _Field('pl_mw_max', 'P loss', 'MW', 5, _phases('pl_%s_mw'), _rounded_sum)),
    'trafo3w': _TRANSFORMER_3W,
    'trafo_1ph': _TRANSFORMER_1PH,
    'shunt': _POWER,
    'line': (_Field('p_from_mw', 'P', 'MW', 4, _phases('p_%s_from_mw'), _rounded_sum),
             _Field('q_from_mvar', 'Q', 'MVAr', 4, _phases('q_%s_from_mvar'), _rounded_sum),
             _Field('pf', 'PF', '', 2, _phases('p_%s_from_mw') + ' ' + _phases('q_%s_from_mvar'), _power_factor),
             _Field('p_a_from_mw', 'Pa', 'MW', 4, 'p_a_from_mw'),
             _Field('p_b_from_mw', 'Pb', 'MW', 4, 'p_b_from_mw'),
             _Field('p_c_from_mw', 'Pc', 'MW', 4, 'p_c_from_mw'),
             _Field('loading_percent_max', '% Loading', '%', 1, 'loading_percent'),
             _Field('pl_mw_max', 'P loss', 'MW', 5, _phases('pl_%s_mw'), _rounded_sum),
             _Field('pl_perc_max', '% P Loss', '%', 2, _phases('pl_%s_mw') + ' ' + _phases('p_%s_from_mw'), _percentage),
             # Phase, neutral and PE currents, all parallel circuits (ADR 0040, 0086)
             _Field('i_ka_max', 'I (max phase)', 'kA', 4, _phases('i_%s_ka'), _rounded_max),
             _Field('i_n_ka_max', 'IN', 'kA', 4, 'i_n_ka'),
             _Field('i_pe_ka_max', 'I PE', 'kA', 4, 'i_pe_ka')),
}
# Voltages of N and PE of a node in an unbalanced run
_NODE_RETURN = (_Field('u_n_pe_v_max', 'U N-PE', 'V', 2, 'u_n_pe_v'), _Field('u_pe_v_max', 'U PE', 'V', 2, 'u_pe_v'))
# Values that only some lines and nodes have
_OPTIONAL = frozenset(('i_n_ka', 'i_pe_ka', 'u_n_pe_v', 'u_pe_v'))


@functools.lru_cache
def _line_of_circuit(letters):
    """Fields of a line of a circuit with one or two phases (``letters``: 'a',
    'ab'), from an unbalanced run: the values of these phases only, as the
    others have no conductor. Without a neutral there is no neutral current."""
    p, q, loss = (_phases(pattern, letters) for pattern in ('p_%s_from_mw', 'q_%s_from_mvar', 'pl_%s_mw'))
    fields = (_Field('p_from_mw', 'P', 'MW', 4, p, _rounded_sum),
              _Field('q_from_mvar', 'Q', 'MVAr', 4, q, _rounded_sum),
              _Field('pf', 'PF', '', 2, p + ' ' + q, _power_factor),
              _Field('loading_percent_max', '% Loading', '%', 1, _phases('loading_%s_percent', letters), _rounded_max),
              _Field('pl_mw_max', 'P loss', 'MW', 5, loss, _rounded_sum),
              _Field('pl_perc_max', '% P Loss', '%', 2, loss + ' ' + p, _percentage),
              _Field('i_ka_max', 'I (max phase)', 'kA', 4, _phases('i_%s_ka', letters), _rounded_max))
    returns = _UNBALANCED['line'][-2:]
    return fields + (returns if len(letters) == 1 else returns[1:])


# What a balanced run cannot give for a circuit with one or two phases: it
# divides the load over three phases
_NOT_OF_CIRCUIT = ('loading_percent_max', 'loading_percent', 'pl_mw_max', 'pl_mw', 'pl_perc_max', 'pl_perc', 'delv_max')


# Results of a time series. The functions get one row of hours for each quantity

def _hourly_maximum(rows):
    return list(np.max(rows, axis=0))


def _hourly_largest(rows):
    """The largest size of the values, whatever their sign"""
    return list(np.max(np.abs(rows), axis=0))


def _hourly_sum(rows):
    return list(np.sum(rows, axis=0))


def _hourly_percentage(rows):
    """Rows: the losses of each phase, then the power of each phase"""
    a, b = (np.sum(half, axis=0) for half in _halves(rows))
    return list(np.divide(a, b, out=np.zeros_like(a), where=(np.abs(b) > 1e-8))*100)


def _hourly_power_factor(rows):
    """Rows: P of each phase, then Q of each phase"""
    p, q = (np.sum(half, axis=0) for half in _halves(rows))
    p = np.abs(p)
    s = np.sqrt(p**2 + q**2)
    return list(np.divide(p, s, out=np.ones_like(p), where=(np.abs(s) > 1e-8)))


class _Curve(NamedTuple):
    """One curve of a graph: the values of a quantity over the day"""
    quantity: str
    caption: str
    unit: str
    decimals: int
    code: str


class _Combined(NamedTuple):
    """A graph with one curve worked out from several quantities. ``stats``:
    also give the average, the largest or the smallest value of the day."""
    code: str
    caption: str
    unit: str
    decimals: int
    quantities: str
    how: object
    stats: tuple = ()


class _Stats(NamedTuple):
    """The average or largest value of the day of one quantity"""
    curve: _Curve
    stats: tuple


def _graph_and_stats(curve, stats=('max',), caption=None):
    """The graph of one quantity, and its largest value (``caption``: under
    another name)"""
    return ((curve,), _Stats(curve._replace(caption=caption or curve.caption), stats))


_LOADING = _Curve('loading_percent', '% Loading', '%', 1, 'loading_percent')
_LOSS = _graph_and_stats(_Curve('pl_mw', 'P loss', 'MW', 5, 'pl_mw'), caption='P Loss')
_POWER_SERIES = ((_Curve('p_mw', 'P', 'MW', 4, 'p_mw'), _Curve('q_mvar', 'Q', 'MVAr', 4, 'q_mvar')),
                 _Combined('pf', 'PF', '', 2, 'p_mw q_mvar', _hourly_power_factor))
_TRANSFORMER_3W_SERIES = tuple((_Curve('p_%s_mw' % side, 'P ' + side.upper(), 'MW', 4, 'p_%s_mw' % side),
                                _Curve('q_%s_mvar' % side, 'Q ' + side.upper(), 'MVAr', 4, 'q_%s_mvar' % side))
                               for side in ('hv', 'mv', 'lv'))
_TWO_PORT_SERIES = ((_Curve('p_from_mw', 'P', 'MW', 4, 'p_from_mw'),), (_Curve('pl_mw', 'P loss', 'MW', 4, 'pl_mw'),))


def _phase_curves(pattern):
    return tuple(_Curve(pattern % phase, 'P' + phase, 'MW', 4, pattern % phase) for phase in 'abc')


# What is shown of a time series, by kind of element: a tuple of curves is one graph
_TRANSFORMER_1PH_SERIES = (
    (_Curve('p_hv_mw', 'P', 'MW', 4, 'p_hv_mw'), _Curve('q_hv_mvar', 'Q', 'MVAr', 4, 'q_hv_mvar')),
    _Combined('pf_hv', 'PF', '', 2, 'p_hv_mw q_hv_mvar', _hourly_power_factor, ('avg', 'min')),
    *_graph_and_stats(_LOADING, caption='% Loading (max)'), *_LOSS)
_BALANCED_SERIES = {
    **dict.fromkeys(('ext_grid', 'load', 'sgen', 'shunt', 'ward', 'xward', 'storage'), _POWER_SERIES),
    'gen': (*_POWER_SERIES, (_Curve('vm_pu', 'V', 'pu', 3, 'vm_pu'),),
            (_Curve('va_degree', 'V angle', '°', 1, 'va_degree'),)),
    'trafo': ((_Curve('p_hv_mw', 'P', 'MW', 4, 'p_hv_mw'), _Curve('q_hv_mvar', 'Q', 'MVAr', 4, 'q_hv_mvar')),
              *_graph_and_stats(_LOADING, caption='% Loading (max)'), *_LOSS),
    'trafo3w': (*_TRANSFORMER_3W_SERIES, *_graph_and_stats(_LOADING, caption='% Loading (max)'), *_LOSS),
    'trafo_1ph': _TRANSFORMER_1PH_SERIES,
    'impedance': _TWO_PORT_SERIES,
    'dcline': _TWO_PORT_SERIES,
    'line': ((_Curve('p_from_mw', 'P', 'MW', 4, 'p_from_mw'),),
             _Combined('pf', 'PF', '', 2, 'p_from_mw q_from_mvar', _hourly_power_factor),
             *_graph_and_stats(_LOADING, caption='% Loading (max)'),
             *_graph_and_stats(_Curve('pl_mw', 'P Loss', 'MW', 5, 'pl_mw')),
             _Combined('pl_perc', '% P Loss', '%', 2, 'pl_mw p_from_mw', _hourly_percentage, ('max',))),
}
_PHASE_POWER_SERIES = (
    _Combined('p_mw', 'P', 'MW', 4, _phases('p_%s_mw'), _hourly_sum, ('avg', 'max')),
    _Combined('pf', 'PF', '', 2, _phases('p_%s_mw') + ' ' + _phases('q_%s_mvar'), _hourly_power_factor, ('avg', 'min')),
    _phase_curves('p_%s_mw'))
_UNBALANCED_SERIES = {
    **dict.fromkeys(('load', 'sgen', 'storage'), _POWER_SERIES),
    **dict.fromkeys(('ext_grid', 'asymmetric_load', 'asymmetric_sgen'), _PHASE_POWER_SERIES),
    'trafo': (_Combined('p_hv_mw', 'P', 'MW', 4, _phases('p_%s_hv_mw'), _hourly_sum, ('avg', 'max')),
              _Combined('pf_hv', 'PF', '', 2, _phases('p_%s_hv_mw') + ' ' + _phases('q_%s_hv_mvar'),
                        _hourly_power_factor, ('avg', 'min')),
              _phase_curves('p_%s_hv_mw'), *_graph_and_stats(_LOADING, ('avg', 'max')),
              _Combined('pl_mw', 'P Loss', 'MW', 5, _phases('pl_%s_mw'), _hourly_sum, ('max',))),
    'trafo3w': (*_TRANSFORMER_3W_SERIES, *_graph_and_stats(_LOADING), *_LOSS),
    'trafo_1ph': _TRANSFORMER_1PH_SERIES,
    'shunt': _POWER_SERIES,
    'line': (_Combined('p_hv_mw', 'P', 'MW', 4, _phases('p_%s_from_mw'), _hourly_sum, ('avg', 'max')),
             _Combined('pf', 'PF', '', 2, _phases('p_%s_from_mw') + ' ' + _phases('q_%s_from_mvar'),
                       _hourly_power_factor, ('avg', 'min')),
             _phase_curves('p_%s_from_mw'), *_graph_and_stats(_LOADING, ('avg', 'max')),
             _Combined('pl_mw', 'P Loss', 'MW', 5, _phases('pl_%s_mw'), _hourly_sum, ('max',)),
             _Combined('pl_perc', '% P Loss', '%', 2, _phases('pl_%s_mw') + ' ' + _phases('p_%s_from_mw'),
                       _hourly_percentage, ('max',)),
             # Phase and neutral currents, maximum over the time steps (ADR 0040)
             _Combined('i_ka', 'I (max phase)', 'kA', 4, _phases('i_%s_ka'), _hourly_largest, ('max',)),
             *_graph_and_stats(_Curve('i_n_ka', 'IN', 'kA', 4, 'i_n_ka')),
             *_graph_and_stats(_Curve('i_pe_ka', 'I PE', 'kA', 4, 'i_pe_ka'))),
}
_BALANCED_NODE_SERIES = _graph_and_stats(_Curve('drop', 'ΔV', '%', 2, 'delv_perc'))


@functools.lru_cache
def _line_series_of_circuit(letters):
    """As :func:`_line_of_circuit`, for a time series"""
    p, q, loss = (_phases(pattern, letters) for pattern in ('p_%s_from_mw', 'q_%s_from_mvar', 'pl_%s_mw'))
    entries = (_Combined('p_hv_mw', 'P', 'MW', 4, p, _hourly_sum, ('avg', 'max')),
               _Combined('pf', 'PF', '', 2, p + ' ' + q, _hourly_power_factor, ('avg', 'min')),
               _Combined('loading_percent', '% Loading', '%', 1, _phases('loading_%s_percent', letters), _hourly_maximum,
                         ('avg', 'max')),
               _Combined('pl_mw', 'P Loss', 'MW', 5, loss, _hourly_sum, ('max',)),
               _Combined('pl_perc', '% P Loss', '%', 2, loss + ' ' + p, _hourly_percentage, ('max',)),
               _Combined('i_ka', 'I (max phase)', 'kA', 4, _phases('i_%s_ka', letters), _hourly_largest, ('max',)))
    returns = _UNBALANCED_SERIES['line'][-4:]
    return entries + (returns if len(letters) == 1 else returns[2:])


_UNBALANCED_NODE_SERIES = (tuple(_Curve('drop_%s' % phase, 'ΔV%s' % phase, '%', 2, 'delv_perc_%s' % phase) for phase in 'abc'),
                           _Combined('delv_perc', 'ΔV', '%', 2, _phases('drop_%s'), _hourly_maximum, ('max',)))
_NODE_RETURN_SERIES = (*_graph_and_stats(_Curve('u_n_pe_v', 'U N-PE', 'V', 2, 'u_n_pe_v')),
                       *_graph_and_stats(_Curve('u_pe_v', 'U PE', 'V', 2, 'u_pe_v')))


def _quantities(entries):
    """Names of the quantities that the entries of a series are made from"""
    names = []
    for entry in entries:
        if isinstance(entry, _Combined):
            names += entry.quantities.split()
        elif not isinstance(entry, _Stats):
            names += [curve.quantity for curve in entry]
    return tuple(dict.fromkeys(names))


def series_quantities():
    """``{kind: quantities}`` that a balanced time series has to keep for each hour.
    Other kinds of element have no hourly results."""
    return {kind: _quantities(entries) for kind, entries in _BALANCED_SERIES.items()}


def _present(entries, values):
    """``entries`` of a field table or a series without the optional quantities that
    ``values`` does not have"""
    def quantity(entry):
        if isinstance(entry, _Stats):
            return entry.curve.quantity
        return entry.quantities if isinstance(entry, (_Field, _Combined)) else entry[0].quantity
    return [entry for entry in entries if quantity(entry) not in _OPTIONAL or _known(values.get(quantity(entry)))]


def _known(value):
    """False for None, and for a series with None in it"""
    return value is not None and not (isinstance(value, list) and None in value)


def _without(entries, codes):
    """``entries`` of a field table or a series without those of ``codes``"""
    def code(entry):
        if isinstance(entry, _Stats):
            return entry.curve.code
        return entry.code if isinstance(entry, (_Field, _Combined)) else entry[0].code
    return tuple(entry for entry in entries if code(entry) not in codes)


# Writing the fields of a time series

def _statistics(values, decimals):
    """``{'avg', 'max', 'min'}`` of the hours"""
    return {'avg': round(sum(values)/len(values), decimals), 'max': round(max(values), decimals),
            'min': round(min(values), decimals)}


def statistics_text(statistics, write=str):
    """The text of ``statistics`` above a graph, one line for each curve. ``write`` makes the text of a number"""
    lines = []
    for curve in statistics:
        numbers = '[%s | μ: %s | %s]' % (write(curve['min']), write(curve['avg']), write(curve['max']))
        lines.append(curve['label'] + ': ' + numbers if curve['label'] else numbers)
    return '\n'.join(lines)


def _put_statistics(fields, code, caption, unit, decimals, stats, wanted):
    """The field with one of the ``stats`` of :func:`_statistics`, chosen by the names ``wanted``"""
    # All of them have the same code, so the last one wanted is the one kept
    for name in ('avg', 'max', 'min'):
        if name in wanted:
            fields[code + '_max'] = get_field_dict('float', '%s (%s)' % (caption, name), unit, stats[name], decimal=decimals)


def _put_graph(fields, curves, values, hours):
    """One graph with a curve for each of ``curves``"""
    model, statistics, lows, highs = [], [], [], []
    for curve in curves:
        rounded = [round(value, curve.decimals) for value in values[curve.quantity]]
        stats = _statistics(rounded, curve.decimals)
        margin = (stats['max'] - stats['min'])*0.1
        statistics.append({'label': curve.caption if len(curves) > 1 else '', **stats})
        lows.append(stats['min'] - margin)
        highs.append(stats['max'] + margin)
        model.append({'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': curve.caption, 'xval': hours, 'yval': rounded})
    caption = ', '.join(curve.caption for curve in curves)
    unit = ', '.join(curve.unit for curve in curves)
    code = ','.join(curve.code for curve in curves)
    fields[code] = get_field_dict('graph', caption, unit, [statistics_text(statistics), model], decimal=curves[-1].decimals)
    fields[code]['statistics'] = statistics
    fields[code]['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, (min(lows), max(highs), 0.1), 'Time (h)',
                                     caption + ' (' + unit + ')', {})


def _put_combined(fields, entry, values, hours):
    """A graph with one curve worked out from several quantities"""
    combined = entry.how(np.array([values[quantity] for quantity in entry.quantities.split()]))
    combined = list(np.round(combined, entry.decimals))
    stats = _statistics(combined, entry.decimals)
    statistics = [{'label': '', **stats}]
    margin = (stats['max'] - stats['min'])*0.1
    model = [{'mode': constants.GRAPH_DATATYPE_PROFILE, 'title': entry.caption, 'xval': hours, 'yval': combined}]
    fields[entry.code] = get_field_dict('graph', entry.caption, entry.unit, [statistics_text(statistics), model],
                                        decimal=entry.decimals)
    fields[entry.code]['statistics'] = statistics
    fields[entry.code]['graph_options'] = (constants.GRAPH_LOAD_TIME_LIMITS, (stats['min'] - margin, stats['max'] + margin),
                                           'Time (h)', entry.caption + ' (' + entry.unit + ')', {})
    _put_statistics(fields, entry.code, entry.caption, entry.unit, entry.decimals, stats, entry.stats)


def _put_series(fields, entries, values, hours):
    """The fields of ``entries`` from ``values`` ``{quantity: [value of each hour]}``. An entry is a
    group of curves in one graph, a :class:`_Combined` or a :class:`_Stats`."""
    for entry in entries:
        if isinstance(entry, _Combined):
            _put_combined(fields, entry, values, hours)
        elif isinstance(entry, _Stats):
            curve = entry.curve
            stats = _statistics(values[curve.quantity], curve.decimals)
            _put_statistics(fields, curve.code, curve.caption, curve.unit, curve.decimals, stats, entry.stats)
        else:
            _put_graph(fields, entry, values, hours)


# Writing the fields of a load flow and of the faults

def _phasor(size, angle):
    return str(round(size, 4)) + ' < ' + str(round(angle, 2))


def _put_node_voltages(fields, values, three_phase, phases):
    """Voltage and voltage drop of a node in a single load flow. ``phases`` are
    those of its circuit: a circuit with one or two phases has one voltage, from
    the phase to neutral or between the two phases. That of two wires is between
    the poles, and has no letter of a phase"""
    if phases == constants.PHASES_TWO_WIRE:
        three_phase = False
    if three_phase and phases != constants.PHASES_ABC:
        pair = letters(phases)
        fields['vm_%s_pu' % pair] = get_field_dict('str', 'V' + pair, 'pu < °', _phasor(
            values['vm_%s_pu' % pair], values['va_%s_degree' % pair]))
        fields['delv_perc_max'] = get_field_dict('float', 'ΔV', '%', values['drop_%s' % pair], decimal=2)
        return
    if not three_phase:
        fields['vm_pu'] = get_field_dict('str', 'V', 'pu < °', _phasor(values['vm_pu'], values['va_degree']))
        fields['delv_perc_max'] = get_field_dict('float', 'ΔV', '%', values['drop'], decimal=2)
        return
    for phase in 'abc':
        fields['vm_%s_pu' % phase] = get_field_dict('str', 'V' + phase, 'pu < °', _phasor(
            values['vm_%s_pu' % phase], values['va_%s_degree' % phase]))
    drops = [values['drop_%s' % phase] for phase in 'abc']
    fields['delv_perc_max'] = get_field_dict('float', 'ΔV', '%', max(drops), decimal=2)
    for phase, drop in zip('abc', drops):
        fields['delv_perc_%s' % phase] = get_field_dict('float', 'ΔV' + phase, '%', drop, decimal=2)
    fields['unbalance_perc'] = get_field_dict('float', 'Voltage unbalance', '%', values['unbalance_percent'], decimal=2)


def _put_impedance(fields, code, caption, z):
    fields[code] = get_field_dict('str', caption, 'Ω', str(round(z.real, 4)) + ' + j' + str(round(z.imag, 4)))


class StudyResults:
    """The results of the runs of one analysis.

    ``load_flow``, ``symmetrical_faults`` and ``earth_faults`` are the plain
    values of the runs, None for a run that was not made. ``node_results``
    (``{gnode: result fields}``) and ``element_results`` (``{ekey: result
    fields}``) are what the user sees of them."""

    def __init__(self):
        self.node_results = {}
        self.element_results = {}
        self.load_flow = None  # LoadFlowResult or TimeSeriesResult
        self.symmetrical_faults = None
        self.earth_faults = None
        self.return_path = None  # ReturnPathModel of the runs, which share its zones
        self.load_flow_choice = None  # LoadFlowChoice: how the load flow was run, and why
        self._node_phases = {}  # {gnode: phases} and {ekey: phases} of the circuits with one or
        self._element_phases = {}  # two phases, None where the phases are not clear
        self._between_phases = set()  # single phase elements between two phases

    def _node(self, gnode):
        return self.node_results.setdefault(gnode, {})

    def add_network(self, node_voltages, ekeys, circuits=None, two_wire=None):
        """The nominal voltages ``{gnode: kV}`` of the calculated network (0: not known, so
        none is shown), and the elements ``ekeys`` that take part in it. ``circuits`` are the
        :class:`CircuitPhases` of the network; without them all is three phase.
        ``two_wire`` are the :class:`TwoWireCircuits`, which are not in the network of
        pandapower."""
        # Step 1: the nodes with their nominal voltage, and the elements
        if two_wire is not None:
            node_voltages = {**node_voltages, **{gnode: circuit.vn_kv for gnode, circuit in two_wire.nodes.items()}}
            ekeys = [*ekeys, *sorted(two_wire.ekeys)]
        for gnode, vn_kv in node_voltages.items():
            node = self._node(gnode)
            if vn_kv:
                node['vn_kv'] = get_field_dict('float', 'Vn', 'kV', vn_kv, decimal=3)
        for gnode, circuit in (two_wire.nodes if two_wire is not None else {}).items():
            # Not shown: the coordination view compares currents on both sides with it
            self._node(gnode)['vn_curves_kv'] = get_field_dict('float', 'Vn for curves', 'kV', circuit.vn_curves_kv,
                                                               decimal=3, status_enable=False)
        for ekey in ekeys:
            self.element_results.setdefault(ekey, {})
        if circuits is None:
            return

        # Step 2: the phases of nodes and elements that are not on a three phase circuit. None
        # where circuits with different phases are connected together
        self._node_phases = {**circuits.reduced_nodes(), **dict.fromkeys(circuits.unclear_nodes())}
        for ekey in self.element_results:
            gnode = circuits.carrying_node(ekey)
            if gnode is not None and circuits.has_supply(gnode):
                phases = circuits.of_circuit(ekey) if circuits.is_single_phase(ekey) else circuits.of_element(ekey)
                if circuits.is_single_phase(ekey) and '-' in (circuits.of_element(ekey) or ''):
                    self._between_phases.add(ekey)
                if phases != constants.PHASES_ABC:
                    self._element_phases[ekey] = phases
        if two_wire is not None:
            # Also where the circuit has no supply, from which the phases follow otherwise
            self._node_phases.update(dict.fromkeys(two_wire.nodes, constants.PHASES_TWO_WIRE))
            self._element_phases.update(dict.fromkeys(two_wire.ekeys, constants.PHASES_TWO_WIRE))

        # Step 3: show them, where they are clear
        for results, found in ((self.node_results, self._node_phases), (self.element_results, self._element_phases)):
            for key, phases in found.items():
                if phases is not None and key in results:
                    results[key]['circuit_phases'] = get_field_dict('str', 'Circuit phases', '', phases)

    def _entries(self, ekey, kind, three_phase, tables, of_circuit):
        """What is shown of the load flow of an element: its entries in the
        ``tables`` of a balanced and an unbalanced run. ``of_circuit`` makes those of
        the lines of a circuit with one or two phases."""
        entries = tables[three_phase].get(kind, ())
        phases = self._element_phases.get(ekey, constants.PHASES_ABC)
        if kind == 'line' and phases == constants.PHASES_TWO_WIRE:
            return of_circuit(letters(phases))
        # A single-phase transformer and what is behind it have their real values also in a balanced run
        if kind == 'trafo_1ph' or phases == constants.PHASES_TWO_WIRE:
            return entries
        if not three_phase:
            return entries if phases == constants.PHASES_ABC else _without(entries, _NOT_OF_CIRCUIT)
        if kind == 'line' and phases != constants.PHASES_ABC:
            return of_circuit(letters(phases))
        # The power of each phase says something only for a load on phases A, B and C
        if kind.startswith('asymmetric') and (phases != constants.PHASES_ABC or ekey in self._between_phases):
            return entries[:2]
        return entries

    def add_load_flow(self, result):
        """Results of a :class:`LoadFlowResult`"""
        self.load_flow = result
        for gnode, values in result.nodes.items():
            phases = self._node_phases.get(gnode, constants.PHASES_ABC)
            if result.three_phase or phases in (constants.PHASES_ABC, constants.PHASES_TWO_WIRE):
                _put_node_voltages(self._node(gnode), values, result.three_phase, phases)
                self._put_values(self._node(gnode), self._node_returns(_NODE_RETURN, phases), values)
        for ekey, (kind, values) in result.elements.items():
            self._put_values(self.element_results[ekey], self._entries(
                ekey, kind, result.three_phase, (_BALANCED, _UNBALANCED), _line_of_circuit), values)
        for ekey, tap in result.taps.items():
            self.element_results[ekey]['tap_result'] = get_field_dict('str', 'Tap position', '', '%d (limits %d to %d)' % (
                tap.position, tap.lowest, tap.highest))
        self._add_notes(result)

    @staticmethod
    def _put_values(fields, entries, values):
        for item in _present(entries, values):
            value = item.how([values[quantity] for quantity in item.quantities.split()], item.decimals)
            fields[item.code] = get_field_dict('float', item.caption, item.unit, value)

    @staticmethod
    def _node_returns(entries, phases):
        """``entries`` of the voltages of N and PE. A circuit of two phases has no neutral."""
        return entries[len(entries)//2:] if '-' in (phases or '') else entries

    def _add_notes(self, result):
        """Say why results are missing"""
        def note(fields, text):
            fields['load_flow_note'] = get_field_dict('str', 'Load flow', '', text)
        for item in result.unsolved:
            for gnode in item.nodes:
                note(self._node(gnode), item.reason)
            for ekey in item.ekeys:
                note(self.element_results[ekey], item.reason)
        for ekey, (_kind, values) in result.elements.items():
            if 'i_n_ka' in values and not _known(values['i_n_ka']):
                note(self.element_results[ekey], NOTE_NO_NEUTRAL)

    def add_time_series(self, result):
        """Graphs and largest values of a :class:`TimeSeriesResult`"""
        self.load_flow = result
        for gnode, values in result.nodes.items():
            phases = self._node_phases.get(gnode, constants.PHASES_ABC)
            if phases == constants.PHASES_ABC:
                entries = _UNBALANCED_NODE_SERIES if result.three_phase else _BALANCED_NODE_SERIES
            elif phases == constants.PHASES_TWO_WIRE:
                entries = _BALANCED_NODE_SERIES
            elif result.three_phase:
                # One voltage drop, as in a balanced run
                entries, values = _BALANCED_NODE_SERIES, {'drop': values['drop_%s' % letters(phases)]}
            else:
                continue
            _put_series(self._node(gnode), entries, values, result.hours)
            if result.three_phase or phases == constants.PHASES_TWO_WIRE:
                returns = self._node_returns(_NODE_RETURN_SERIES, phases)
                _put_series(self._node(gnode), _present(returns, result.nodes[gnode]), result.nodes[gnode], result.hours)
        for ekey, (kind, values) in result.elements.items():
            entries = self._entries(ekey, kind, result.three_phase, (_BALANCED_SERIES, _UNBALANCED_SERIES),
                                    _line_series_of_circuit)
            _put_series(self.element_results[ekey], _present(entries, values), values, result.hours)
        self._add_notes(result)

    def add_symmetrical_faults(self, result, show_impedances=False):
        """Fault currents of a :class:`SymmetricalFaultResult`"""
        self.symmetrical_faults = result
        for gnode, fault in result.nodes.items():
            fields = self._node(gnode)
            if show_impedances:
                _put_impedance(fields, 'zk_ohm_max', 'Z12 (sym, max)', fault.z1_max)
                _put_impedance(fields, 'zk_ohm_min', 'Z12 (sym, min)', fault.z1_min)
            # A circuit with one or two phases has no three phase fault, so it is
            # not shown there. The values are kept: the line to line fault of a
            # circuit of two phases comes from them (NodeFaults.between_max)
            phases = self._node_phases.get(gnode) or constants.PHASES_ABC
            shown = phases == constants.PHASES_ABC
            for code, caption, value in (('ikss_ka_3ph_max', 'Isc (sym, max)', fault.ik3_max),
                                         ('ikss_ka_3ph_min', 'Isc (sym, min)', fault.ik3_min),
                                         ('ipss_ka_3ph_max', 'Isc (pk, max)', fault.ip3_max)):
                fields[code] = get_field_dict('float', caption, 'kA', value, decimal=2, status_enable=shown)
            # A line to line fault needs two phases
            if len(letters(phases)) > 1:
                fields['ikss_ka_2ph_min'] = get_field_dict('float', 'Isc (L-L, min)', 'kA', fault.ik2_min, decimal=2)
        self._add_smallest_unknown(result)

    def add_earth_faults(self, result, show_impedances=False):
        """Fault currents of an :class:`EarthFaultResult`"""
        self.earth_faults = result
        for gnode, fault in result.nodes.items():
            fields = self._node(gnode)
            if fault.ik1_max is None:
                # Only the reason, no value (ADR 0066 section 3)
                fields['lg_return_path'] = get_field_dict('str', 'L-G return path', '', fault.basis)
                fields.pop('ikss_ka_1ph_max', None)
                fields.pop('ikss_ka_1ph_min', None)
                continue
            if show_impedances:
                _put_impedance(fields, 'zk_ohm_1ph_max', 'Z12 (L-G, max)', fault.z1_max)
                _put_impedance(fields, 'zk_ohm_1ph_min', 'Z12 (L-G, min)', fault.z1_min)
                _put_impedance(fields, 'zk0_ohm_1ph_max', 'Z0 (L-G, max)', fault.z0_max)
                _put_impedance(fields, 'zk0_ohm_1ph_min', 'Z0 (L-G, min)', fault.z0_min)
            if fault.basis:
                fields['lg_return_path'] = get_field_dict('str', 'L-G return path', '', fault.basis)
            fields['ikss_ka_1ph_max'] = get_field_dict('float', 'Isc (L-G, max)', 'kA', fault.ik1_max, decimal=2)
            fields['ikss_ka_1ph_min'] = get_field_dict('float', 'Isc (L-G, min)', 'kA', fault.ik1_min, decimal=2)
        self._add_neutral_faults(result.neutral)
        self._add_smallest_unknown(result)

    def _add_smallest_unknown(self, result):
        """The data without which the smallest faults are not known, at the nodes of ``result``"""
        for gnode in result.nodes.keys() & result.smallest_unknown.keys():
            self._node(gnode)['smallest_fault_missing'] = get_field_dict(
                'str', 'Isc (min) too high, missing data', '', result.smallest_unknown[gnode])

    def _add_neutral_faults(self, neutral):
        """Fault currents between phase and neutral ``{gnode: NeutralFault}``. A
        circuit of two phases has no neutral."""
        for gnode, fault in neutral.items():
            if '-' in (self._node_phases.get(gnode) or ''):
                continue
            fields = self._node(gnode)
            # The second conductor of a two-wire circuit is a pole, not a neutral
            caption = 'Pole to pole' if self._node_phases.get(gnode) == constants.PHASES_TWO_WIRE else 'L-N'
            if fault.ik_max is None:
                fields['ln_fault_path'] = get_field_dict('str', caption + ' fault path', '', fault.basis or BASIS_NO_NEUTRAL_FAULT)
                continue
            fields['ikss_ka_ln_max'] = get_field_dict('float', 'Isc (%s, max)' % caption, 'kA', fault.ik_max, decimal=2)
            fields['ikss_ka_ln_min'] = get_field_dict('float', 'Isc (%s, min)' % caption, 'kA', fault.ik_min, decimal=2)

    def copy_to_elements(self, network):
        """Write the results to the elements of ``network``. Protection devices,
        lines and loads also get the voltage of their node, and busbars all
        results of their node."""
        with_voltage = [code for code in constants.PROTECTION_ELEMENT_CODES + constants.DAMAGE_ELEMENT_CODES
                        if code not in constants.TRAFO_ELEMENT_CODES]
        for ekey, element in network.base_elements.items():
            if element.code == 'element_busbar':
                node = self.node_results[network.element_nodes(ekey)[0]]
                self.element_results.setdefault(ekey, {}).update(copy.deepcopy(node))
            elif ekey in self.element_results and element.code in with_voltage:
                node = self.node_results[network.element_nodes(ekey)[0]]
                for code in ('vn_kv', 'vn_curves_kv'):
                    if code in node:
                        self.element_results[ekey][code] = copy.deepcopy(node[code])
            if ekey in self.element_results:
                element.res_fields = self.element_results[ekey]
