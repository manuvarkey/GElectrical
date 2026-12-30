#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# translation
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

"""Equipment data in the words of pandapower (ADR 0087).

One function for each class of :mod:`gelectrical.core.equipment`. It returns the
pandapower table and the arguments of the function that adds a row to it. What
pandapower expects, and what changes between its versions, is dealt with here
and nowhere else."""

from ...core import constants
from ...core import equipment as eq


def translate(data, mode):
    """``(table, arguments)`` of ``data`` in the network of ``mode``
    (``constants.POWER_MODEL_*``). None for equipment that has no part in it."""
    return TRANSLATIONS[type(data)](data, mode)


def _same(data, *names):
    """The values that pandapower knows by the same name"""
    return {name: getattr(data, name) for name in ('name', 'in_service', *names)}


def _by_phase(name, unit, values):
    """``p_a_mw``, ``p_b_mw``, ``p_c_mw`` of the values of the three phases"""
    return {'%s_%s_%s' % (name, phase, unit): value for phase, value in zip('abc', values)}


def _busbar(data, mode):
    # The voltage follows from the sources. A busbar without any keeps 0
    return 'bus', {'name': data.name, 'vn_kv': 0, 'type': 'b'}


def _switch(data, mode):
    return 'switch', {'name': data.name, 'closed': data.closed, 'et': 'b'}


def _load(data, mode):
    # pandapower names the generator side: a load that takes reactive power is underexcited
    return 'load', {**_same(data, 'sn_mva', 'cos_phi', 'scaling'),
                    'mode': 'underexcited' if data.inductive else 'overexcited'}


def _phase_load(data, mode):
    return 'asymmetric_load', {**_same(data, 'sn_mva', 'scaling'), 'type': data.connection,
                               **_by_phase('p', 'mw', data.p_mw), **_by_phase('q', 'mvar', data.q_mvar)}


def phase_parts(phase):
    """How the power of a single phase element is divided over the three columns of
    pandapower, see :func:`_on_phase`"""
    if phase is None:
        return 1/3, 1/3, 1/3
    return tuple(int(part == phase) for part in (('A-B', 'B-C', 'C-A') if '-' in phase else 'ABC'))


def _on_phase(data):
    """Connection and power of a single phase load or generator. pandapower
    takes a power between two phases as one side of a delta: the side AB is
    phase a, BC is b, and CA is c.

    Without a phase the power is divided equally. This is for the balanced load
    flow only, which uses the sum: the unbalanced one does not run then
    (:mod:`gelectrical.model.studies.choice`)."""
    delta = data.phase is not None and '-' in data.phase
    parts = phase_parts(data.phase)
    return {'type': 'delta' if delta else 'wye',
            **_by_phase('p', 'mw', [data.p_mw*part if part else 0 for part in parts]),
            **_by_phase('q', 'mvar', [data.q_mvar*part if part else 0 for part in parts])}


def _single_phase_load(data, mode):
    return 'asymmetric_load', {**_same(data, 'sn_mva', 'scaling'), **_on_phase(data)}


def _motor(data, mode):
    if mode == constants.POWER_MODEL_POWERFLOW:
        return _load(data.load, mode)
    # IEC 60909-0 3.8: the motor is the impedance
    # Z_M = 1/(ILR/IrM)*UrM^2/SrM (R_M/X_M given) behind the network
    # voltage c*Un/sqrt(3), so its current carries the voltage factor
    # c. pandapower's motor element is that model, with
    # SrM = PrM/(eta*cos phi) from the rated values (backlog C34,
    # ADR 0051; a static generator of type motor is a current source
    # of k*In without c).
    return 'motor', {**_same(data, 'cos_phi', 'efficiency_percent', 'rx', 'vn_kv'), 'pn_mech_mw': data.p_mech_mw,
                     'cos_phi_n': data.cos_phi, 'efficiency_n_percent': data.efficiency_percent, 'lrc_pu': data.k}


def _current_source_motor(data, mode):
    # pandapower's static generator of type motor, which feeds a negative power
    return 'sgen', {**_same(data, 'sn_mva', 'k', 'rx'), 'p_mw': -data.p_mw, 'q_mvar': -data.q_mvar, 'type': 'motor'}


def _static_generator(data, mode):
    # pandapower < 3.5 defaulted to 'wye'; newer versions default to None,
    # which the unbalanced load flow ignores
    return 'sgen', {**_same(data, 'sn_mva', 'p_mw', 'q_mvar', 'k'), 'type': 'wye'}


def _single_phase_static_generator(data, mode):
    return 'asymmetric_sgen', {**_same(data, 'sn_mva'), **_on_phase(data)}


def _generator(data, mode):
    # X0, R0 and the neutral impedance have no input here (shortcircuit.with_equivalent_grids)
    return 'gen', _same(data, 'vm_pu', 'vn_kv', 'p_mw', 'sn_mva', 'cos_phi', 'xdss_pu', 'rdss_ohm')


def _grid(data, mode):
    return 'ext_grid', _same(data, 'vm_pu', 'va_degree', 's_sc_max_mva', 's_sc_min_mva', 'rx_max', 'rx_min',
                             'r0x0_max', 'x0x_max', 'r0x0_min', 'x0x_min')


def _transformer(data, mode):
    """Transformer with two windings: pandapower has the same names, except for the
    magnetising impedance and the impedance in the neutral point"""
    values = {name: value for name, value in _same(
        data, 'sn_mva', 'vn_hv_kv', 'vn_lv_kv', 'vkr_percent', 'vk_percent', 'pfe_kw', 'i0_percent', 'vector_group',
        'vk0_percent', 'vkr0_percent', 'mag0_rx', 'si0_hv_partial', 'tap_side', 'tap_max', 'tap_min', 'tap_pos',
        'tap_step_percent', 'oltc', 'shift_degree').items() if name != 'in_service'}
    # pandapower >= 3.4 reads the ratio Zm0/Z0 as a percentage
    # pandapower >= 3.0 uses the tap position only with a tap changer type. 'Ratio' changes the voltage and not the phase angle
    values.update(mag0_percent=data.mag0_ratio*100, tap_neutral=0, tap_changer_type='Ratio', xn_ohm=data.z_neutral_ohm.imag)
    # RN only when given, as pandapower makes a column for it
    if data.z_neutral_ohm.real:
        values['rn_ohm'] = data.z_neutral_ohm.real
    return 'trafo', values


def _transformer3w(data, mode):
    names = [name for name in data.__dataclass_fields__
             if name not in ('terminals', 'in_service', 'vn_mv_sys_kv', 'vn_lv_sys_kv')]
    return 'trafo3w', {name: getattr(data, name) for name in names}


def _single_phase_transformer(data, mode):
    # In the load flow a load at its primary, whose power follows from the circuit behind
    # (studies/twowireflow.py). It feeds no fault of the three phase network
    if mode != constants.POWER_MODEL_POWERFLOW:
        return None
    return 'asymmetric_load', {**_same(data), 'sn_mva': data.sn_kva/1e3,
                               'type': 'delta' if '-' in (data.phase or '') else 'wye',
                               **_by_phase('p', 'mw', (0.0,)*3), **_by_phase('q', 'mvar', (0.0,)*3)}


def _line(data, mode):
    # Short circuit networks use conductor resistances at 20 degC (IEC 60909-0
    # eq. 14); pandapower applies endtemp_degree for the minimum case (ADR 0034).
    # The load flow uses those at working temperature.
    load_flow = mode == constants.POWER_MODEL_POWERFLOW
    values = {'r_ohm_per_km': data.r_ohm_per_km if load_flow else data.r_20_ohm_per_km}
    if mode == constants.POWER_MODEL_GROUNDFAULT:
        values.update(r0_ohm_per_km=data.r0g_20_ohm_per_km, x0_ohm_per_km=data.x0g_ohm_per_km,
                      c0_nf_per_km=data.c0g_nf_per_km)
    else:
        values.update(r0_ohm_per_km=data.r0n_ohm_per_km if load_flow else data.r0n_20_ohm_per_km,
                      x0_ohm_per_km=data.x0n_ohm_per_km, c0_nf_per_km=data.c0n_nf_per_km)
    return 'line', {**_same(data, 'length_km', 'x_ohm_per_km', 'c_nf_per_km', 'g_us_per_km', 'endtemp_degree',
                            'max_i_ka', 'df', 'parallel'), **values,
                    'temperature_degree_celsius': data.working_temp_degree,
                    'type': 'ol' if data.overhead else 'cs'}


def _shunt(data, mode):
    return 'shunt', _same(data, 'p_mw', 'q_mvar', 'vn_kv')


def _impedance(data, mode):
    return 'impedance', _same(data, 'rft_pu', 'xft_pu', 'rft0_pu', 'xft0_pu', 'sn_mva')


def _ward(data, mode):
    return 'ward', _same(data, 'ps_mw', 'qs_mvar', 'pz_mw', 'qz_mvar')


def _extended_ward(data, mode):
    return 'xward', _same(data, 'ps_mw', 'qs_mvar', 'pz_mw', 'qz_mvar', 'r_ohm', 'x_ohm', 'vm_pu')


TRANSLATIONS = {
    eq.BusbarData: _busbar,
    eq.SwitchData: _switch,
    eq.LoadData: _load,
    eq.PhaseLoadData: _phase_load,
    eq.SinglePhaseLoadData: _single_phase_load,
    eq.MotorData: _motor,
    eq.CurrentSourceMotorData: _current_source_motor,
    eq.StaticGeneratorData: _static_generator,
    eq.SinglePhaseStaticGeneratorData: _single_phase_static_generator,
    eq.GeneratorData: _generator,
    eq.GridData: _grid,
    eq.TransformerData: _transformer,
    eq.Transformer3wData: _transformer3w,
    eq.SinglePhaseTransformerData: _single_phase_transformer,
    eq.LineData: _line,
    eq.ShuntData: _shunt,
    eq.ImpedanceData: _impedance,
    eq.WardData: _ward,
    eq.ExtendedWardData: _extended_ward,
}
