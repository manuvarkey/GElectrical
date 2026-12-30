#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# equipment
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

"""What an element is to a solver: plain data of the equipment (ADR 0087).

Each element describes itself with these classes (``ElementModel.equipment``).
They hold physical values only, no words or conventions of a solver, and know
neither elements, networks nor solvers. The translation to pandapower is in
:mod:`gelectrical.model.powerengine.translation`.

The second part describes the conductors of a line or switching device
(:class:`Section`: phases, neutral and protective conductor; ADR 0086), with the
formulas that work out the impedances of a line with the earth as a conductor
(Carson, IEC 60909-3; ADR 0038)."""

import math
from dataclasses import dataclass, replace

import numpy as np

# Poles of a switching device that switch the neutral (ADR 0053)
NEUTRAL_SWITCHING_POLES = ('SPN', 'DP', 'TPN', 'FP')


@dataclass(frozen=True, kw_only=True)
class Equipment:
    """``name`` is the reference of the element, ``terminals`` are the numbers of
    its terminals that the equipment is connected to"""
    name: str
    terminals: tuple = (0,)
    in_service: bool = True


@dataclass(frozen=True, kw_only=True)
class BusbarData(Equipment):
    """A busbar: a node with a name. ``n_pe_joined``: its N and PE bars are joined"""
    n_pe_joined: bool = False


@dataclass(frozen=True, kw_only=True)
class SwitchData(Equipment):
    """A switching device, or one way of a changeover switch. ``poles`` as entered
    (SP, SPN, DP, TP, TPN, FP), None for a device without this input"""
    closed: bool
    poles: str = None
    terminals: tuple = (0, 1)

    @property
    def switches_neutral(self):
        """True if the neutral is interrupted when the device is open. Any other
        device leaves the neutral joined (ADR 0053)."""
        return self.poles in NEUTRAL_SWITCHING_POLES


@dataclass(frozen=True, kw_only=True)
class LoadData(Equipment):
    """A three phase load with the same power in each phase"""
    sn_mva: float
    cos_phi: float
    inductive: bool
    scaling: float


@dataclass(frozen=True, kw_only=True)
class PhaseLoadData(Equipment):
    """A load with the power of each phase (A, B, C). ``connection``: 'wye'
    (phase to neutral) or 'delta'"""
    sn_mva: float
    p_mw: tuple
    q_mvar: tuple
    connection: str = 'wye'
    scaling: float


@dataclass(frozen=True, kw_only=True)
class SinglePhaseLoadData(Equipment):
    """A load on one phase and neutral (``phase``: A, B or C) or between two
    phases (A-B, B-C or C-A). None: the element leaves the phase to its circuit,
    and the network gives it (:class:`CircuitPhases`)"""
    sn_mva: float
    p_mw: float
    q_mvar: float
    phase: str = None
    scaling: float


@dataclass(frozen=True, kw_only=True)
class MotorData(Equipment):
    """An asynchronous motor: ``load`` is what it draws in operation, the other
    values give its share in a short circuit (IEC 60909-0 3.8).
    ``k``: starting current / rated current, ``rx``: R/X of the motor."""
    load: LoadData
    p_mech_mw: float
    cos_phi: float
    efficiency_percent: float
    k: float
    rx: float
    vn_kv: float


@dataclass(frozen=True, kw_only=True)
class CurrentSourceMotorData(Equipment):
    """The older motor element: a power drawn from the network, and in a short
    circuit a current of ``k`` times the rated current"""
    sn_mva: float
    p_mw: float
    q_mvar: float
    k: float
    rx: float


@dataclass(frozen=True, kw_only=True)
class StaticGeneratorData(Equipment):
    """A source that feeds a fixed power, the same in each phase.
    ``k``: short circuit current / rated current."""
    sn_mva: float
    p_mw: float
    q_mvar: float
    k: float


@dataclass(frozen=True, kw_only=True)
class SinglePhaseStaticGeneratorData(Equipment):
    """A source that feeds a fixed power into one phase, or between two phases.
    ``phase``: as for :class:`SinglePhaseLoadData`"""
    sn_mva: float
    p_mw: float
    q_mvar: float
    phase: str = None


@dataclass(frozen=True, kw_only=True)
class GeneratorData(Equipment):
    """A synchronous generator. ``z_neutral_ohm``: impedance between its neutral
    point and earth.

    0 means *not known* for ``x2_pu`` and for the two currents of a three phase fault at the
    terminals, in multiples of the rated current: ``ik_sustained``, which the excitation keeps
    up, and ``ik_lowest``, the lowest one at any time of the fault."""
    vm_pu: float
    vn_kv: float
    p_mw: float
    sn_mva: float
    cos_phi: float
    xdss_pu: float
    rdss_ohm: float
    x0_pu: float
    r0_ohm: float
    z_neutral_ohm: complex
    x2_pu: float = 0
    ik_sustained: float = 0
    ik_lowest: float = 0

    @property
    def lasting_current(self):
        """The current (x rated current) that a three phase fault at the terminals never falls
        below, or 0 if it is not known"""
        if not self.ik_lowest > 0:
            return 0
        return min(self.ik_lowest, self.ik_sustained) if self.ik_sustained > 0 else self.ik_lowest


@dataclass(frozen=True, kw_only=True)
class GridData(Equipment):
    """The supply network at its connection point, with its largest and
    smallest short circuit power and the ratios R/X, X0/X and R0/X0"""
    vn_kv: float
    vm_pu: float
    va_degree: float
    s_sc_max_mva: float
    s_sc_min_mva: float
    rx_max: float
    rx_min: float
    r0x0_max: float
    x0x_max: float
    r0x0_min: float
    x0x_min: float


@dataclass(frozen=True, kw_only=True)
class TransformerData(Equipment):
    """A transformer with two windings, terminals HV and LV.

    ``vn_lv_kv`` is the rated voltage of the LV winding, ``vn_lv_sys_kv`` the
    nominal voltage of the network on it. ``mag0_ratio`` is Zm0/Z0.
    ``z_neutral_ohm``: impedance between the LV neutral point and earth. The
    tap changer has its neutral position at 0."""
    terminals: tuple = (0, 1)
    sn_mva: float
    vn_hv_kv: float
    vn_lv_kv: float
    vn_lv_sys_kv: float
    vk_percent: float
    vkr_percent: float
    vk0_percent: float
    vkr0_percent: float
    mag0_ratio: float
    mag0_rx: float
    si0_hv_partial: float
    vector_group: str
    shift_degree: float
    pfe_kw: float
    i0_percent: float
    tap_side: str
    tap_min: int
    tap_max: int
    tap_pos: int
    tap_step_percent: float
    oltc: bool
    z_neutral_ohm: complex


@dataclass(frozen=True, kw_only=True)
class Transformer3wData(Equipment):
    """A transformer with three windings, terminals HV, MV and LV. Voltages as in
    :class:`TransformerData`."""
    terminals: tuple = (0, 1, 2)
    sn_hv_mva: float
    sn_mv_mva: float
    sn_lv_mva: float
    vn_hv_kv: float
    vn_mv_kv: float
    vn_lv_kv: float
    vn_mv_sys_kv: float
    vn_lv_sys_kv: float
    vk_hv_percent: float
    vk_mv_percent: float
    vk_lv_percent: float
    vkr_hv_percent: float
    vkr_mv_percent: float
    vkr_lv_percent: float
    shift_mv_degree: float
    shift_lv_degree: float
    pfe_kw: float
    i0_percent: float


@dataclass(frozen=True, kw_only=True)
class SinglePhaseTransformerData(Equipment):
    """A single-phase transformer with two windings, terminals primary and secondary.
    ``phase`` says between which conductors the primary is, as for
    :class:`SinglePhaseLoadData`. The secondary is a two-wire circuit of its own.
    The voltages are the rated ones between the two poles of each winding."""
    terminals: tuple = (0, 1)
    phase: str = None
    sn_kva: float
    vn_hv_kv: float
    vn_lv_kv: float
    vk_percent: float
    p_load_w: float   # load loss at rated current
    p_iron_w: float
    i0_percent: float

    @property
    def z_ohm(self):
        """Short circuit impedance (Ohm) as seen from the secondary. None if the
        load loss alone gives more than Usc, which no transformer can have"""
        r_percent = self.p_load_w/(self.sn_kva*1e3)*100
        if r_percent > self.vk_percent:
            return None
        percent = complex(r_percent, math.sqrt(self.vk_percent**2 - r_percent**2))
        return percent/100*(self.vn_lv_kv*1e3)**2/(self.sn_kva*1e3)

    @property
    def s_no_load_va(self):
        """Power (VA) without load at the rated voltage: iron loss and magnetising power"""
        s_va = self.i0_percent/100*self.sn_kva*1e3
        return complex(self.p_iron_w, math.sqrt(max(s_va**2 - self.p_iron_w**2, 0)))


@dataclass(frozen=True, kw_only=True)
class LineData(Equipment):
    """A line, cable or bus trunking of ``parallel`` equal circuits. Values are
    for one circuit and km.

    ``r``, ``x``: positive sequence. ``r0n``, ``x0n``: zero sequence with the
    current coming back in the neutral. ``r0g``, ``x0g``: zero sequence of an
    earth fault, with the current coming back in the protective conductor or
    the earth. Resistances with ``_20`` are at 20 degC, the others at working
    temperature."""
    terminals: tuple = (0, 1)
    overhead: bool
    length_km: float
    parallel: int
    r_ohm_per_km: float
    r_20_ohm_per_km: float
    x_ohm_per_km: float
    c_nf_per_km: float
    g_us_per_km: float
    r0n_ohm_per_km: float
    r0n_20_ohm_per_km: float
    x0n_ohm_per_km: float
    c0n_nf_per_km: float
    r0g_20_ohm_per_km: float
    x0g_ohm_per_km: float
    c0g_nf_per_km: float
    working_temp_degree: float
    endtemp_degree: float
    max_i_ka: float
    df: float


@dataclass(frozen=True, kw_only=True)
class ShuntData(Equipment):
    """A shunt (capacitor, reactor) with its power at the voltage ``vn_kv``"""
    p_mw: float
    q_mvar: float
    vn_kv: float


@dataclass(frozen=True, kw_only=True)
class ImpedanceData(Equipment):
    """An impedance between two nodes, in per unit of ``sn_mva``"""
    terminals: tuple = (0, 1)
    rft_pu: float
    xft_pu: float
    rft0_pu: float
    xft0_pu: float
    sn_mva: float


@dataclass(frozen=True, kw_only=True)
class WardData(Equipment):
    """Ward equivalent of a network: a constant power and a constant impedance"""
    ps_mw: float
    qs_mvar: float
    pz_mw: float
    qz_mvar: float


@dataclass(frozen=True, kw_only=True)
class ExtendedWardData(WardData):
    """Ward equivalent with a voltage source ``vm_pu`` behind an impedance"""
    r_ohm: float
    x_ohm: float
    vm_pu: float


# What the two solvers tell each other about a zone (ADR 0087 D5)

@dataclass(frozen=True, kw_only=True)
class SourceData:
    """A source of a zone: a voltage behind the impedances ``z1`` and ``z0``
    (Ohm). ``e_v`` is the voltage from the neutral point to L1 (complex, V); L2
    and L3 follow it by 120 and 240 degrees."""
    z1: complex
    z0: complex
    e_v: complex = 0j


@dataclass(frozen=True, eq=False, kw_only=True)
class SourceNetwork:
    """All that feeds a zone, seen from its source nodes ``nodes``: admittance
    matrices (1/Ohm) between them, with the zone itself taken away.

    An element beside the diagonal comes from what two sources have in common, for
    example one grid behind two transformers. ``y1`` and ``y0`` are the matrices of
    the positive and zero sequence. ``y0_star`` is ``y0`` without the impedances
    between the neutral points and earth: what a fault to the neutral meets."""
    nodes: tuple
    y1: np.ndarray
    y0: np.ndarray
    y0_star: np.ndarray


@dataclass(frozen=True, kw_only=True)
class ZoneLoad:
    """The power that a zone takes from a source, for the phases L1, L2 and L3"""
    p_mw: tuple
    q_mvar: tuple


@dataclass(frozen=True, kw_only=True)
class Load:
    """A load at a node between the conductors ``a`` and ``b``: phase and N, or two
    phases. ``s_va`` is its power (complex, VA) at the voltage ``u_v`` (V) between
    them, negative for a generator that feeds a fixed power. With
    ``constant_power`` it takes this power at any voltage, otherwise it is an
    impedance."""
    node: object
    a: str
    b: str
    s_va: complex
    u_v: float
    constant_power: bool = True


# Conductors of a line or switching device ------------------------------------

L1, L2, L3, N, PE = 'L1', 'L2', 'L3', 'N', 'PE'
PHASES = (L1, L2, L3)
CONDUCTORS = (*PHASES, N, PE)

# Section kinds (explained in gelectrical.model.zonesolver)
COUPLED = 'coupled'   # metallic return with conductor data
PHASE = 'phase'       # metallic return without data: loop Z_m, return ends joined
EARTH = 'earth'       # no metallic return: loop with earth return
ZERO = 'zero'         # closed switching device: all conductors joined
BOND = 'bond'         # open switching device: PE joined, phases open

# Neutral of a section
NO_NEUTRAL = 'none'            # there is none, or the open device switches it
OWN_NEUTRAL = 'own'            # a conductor of its own
PEN_NEUTRAL = 'pen'            # the protective conductor is also the neutral
UNKNOWN_NEUTRAL = 'unknown'    # there is one, but its data gives no impedance

# R0n and X0n (Ohm/km) from which a line has no neutral. The line data uses this
# value for "none", as pandapower needs a number
OPEN_ZERO_SEQUENCE = 10000


# Carson earth terms (IEC 60909-3), per km

def earth_resistance_per_km(f_hz):
    """Earth return resistance R_e = omega*mu_0/8, Ohm/km"""
    return math.pi**2*f_hz*1e-4


def earth_return_depth(rho_ohm_m, f_hz):
    """Equivalent earth return depth delta = 658.5*sqrt(rho/f), m"""
    return 658.5*math.sqrt(rho_ohm_m/f_hz)


def reactance_per_km(f_hz, depth_m, distance_m):
    """omega*mu_0/(2*pi)*ln(delta/d), Ohm/km"""
    return 4*math.pi*f_hz*1e-4*math.log(depth_m/distance_m)


@dataclass
class Section:
    """The conductors of one line or switching device. Impedances are in Ohm for
    the whole section, parallel circuits included.

    The three phases are alike, so a few values give the whole matrix:

    * ``z_cc``: a phase conductor, ``z_pp``: between two phases,
    * ``z_ss``: the protective conductor, ``z_cs``: between it and a phase,
    * ``z_nn``: the neutral, ``z_cn``: between it and a phase, ``z_ns``: between
      it and the protective conductor.

    Each includes the earth return, as a conductor and the earth form its loop.
    ``neutral`` says what the neutral is (OWN_NEUTRAL and so on).

    ``y_1`` and ``y_0`` are the capacitance and leakage of the line (1/Ohm), for the
    positive and the zero sequence. Only a load flow uses them."""
    kind: str = ZERO
    z_cc: complex = 0j
    z_ss: complex = 0j
    z_cs: complex = 0j
    z_pp: complex = 0j
    neutral: str = NO_NEUTRAL
    z_nn: complex = 0j
    z_cn: complex = 0j
    z_ns: complex = 0j
    y_1: complex = 0j
    y_0: complex = 0j

    @property
    def metallic(self):
        """True if the section has a metallic return"""
        return self.kind != EARTH

    @property
    def z_loop(self):
        """Fault loop impedance that pandapower uses for the section"""
        if self.kind == COUPLED:
            return self.z_cc - 2*self.z_cs + self.z_ss
        return self.z_cc

    @property
    def z_1(self):
        """Positive sequence impedance: a phase less its coupling with another"""
        return self.z_cc - self.z_pp

    @property
    def z_0(self):
        """Zero sequence impedance of the earth fault loop (2*Z1 + Z0)/3 = z_loop"""
        return 3*self.z_loop - 2*self.z_1

    @property
    def conductors(self):
        """The conductors with an impedance. A PEN counts as the PE."""
        if self.kind in (ZERO, BOND):
            return ()
        neutral = (N,) if self.neutral == OWN_NEUTRAL else ()
        return (*PHASES, *neutral, *((PE,) if self.kind == COUPLED else ()))

    @property
    def joined(self):
        """The conductors that join both ends without an impedance"""
        neutral = (N,) if self.neutral == OWN_NEUTRAL else ()
        return {ZERO: (*PHASES, *neutral, PE), BOND: (*neutral, PE), PHASE: (PE,)}.get(self.kind, ())

    def matrix(self, conductors):
        """Impedance matrix (Ohm) of ``conductors``, a part of
        :attr:`conductors`. The others carry no current."""
        return np.array([[self._impedance(a, b) for b in conductors] for a in conductors], dtype=complex)

    def z_between_phases_and(self, conductor):
        """Impedance between a phase and ``conductor`` (N or PE), 0 for a phase"""
        return {N: self.z_cn, PE: self.z_cs}.get(conductor, 0j)

    def _impedance(self, a, b):
        """Self impedance (Ohm) of a conductor, or the mutual one between two of them"""
        if a == b:
            return {N: self.z_nn, PE: self.z_ss}.get(a, self.z_cc)
        if N in (a, b):
            return self.z_ns if PE in (a, b) else self.z_cn
        return self.z_cs if PE in (a, b) else self.z_pp


ZERO_SECTION = Section(ZERO, neutral=OWN_NEUTRAL)
BOND_SECTION = Section(BOND, neutral=OWN_NEUTRAL)           # the neutral runs through
OPEN_NEUTRAL_SECTION = Section(BOND, neutral=NO_NEUTRAL)    # the device switches the neutral


def with_phases_and_neutral(section, z_1, z_0n, pen=False, z_cn=None):
    """``section`` with the coupling between its phases and with its neutral
    (ADR 0086 D2). ``z_1`` and ``z_0n`` (Ohm, whole section) are Z1 and the zero
    sequence impedance with the current coming back in the neutral, None for a
    line without a neutral. ``pen``: the neutral is the protective conductor.
    ``z_cn`` is the coupling of the neutral with a phase.

    Everything follows from the definitions of Z1 and Z0:

    * Z1 = Z_cc - Z_pp gives the coupling between the phases.
    * Z0n = 3*(Z_cc - 2*Z_cn + Z_nn) - 2*Z1 gives the neutral. Without ``z_cn``
      the neutral lies at the same distance from the phases as they do from each
      other, Z_cn = Z_pp. Then Z_nn = (Z0n - Z1)/3 + Z_cn.

    No line data gives the coupling of the neutral with the protective conductor.
    It is taken equal to that of a phase. It has no effect where N and PE are
    joined at one point only."""
    section = replace(section, z_pp=section.z_cc - z_1)
    if pen:
        return replace(section, neutral=PEN_NEUTRAL)
    if z_0n is None:
        return section
    if z_0n.real <= z_1.real:
        return replace(section, neutral=UNKNOWN_NEUTRAL)
    z_cn = section.z_pp if z_cn is None else z_cn
    return replace(section, neutral=OWN_NEUTRAL, z_cn=z_cn, z_ns=section.z_cs if section.kind == COUPLED else z_cn,
                   z_nn=(z_0n - z_1)/3 - section.z_pp + 2*z_cn)


def section_from_loop(z_m_per_km, r_ph_per_km, s_ph_mm2, d_cs_mm, length_km, parallel, f_hz, rho_ohm_m):
    """COUPLED section of a line from its metallic fault loop.

    ``z_m_per_km`` is the loop pandapower uses (phase + return). Z_cc and Z_cs
    follow from the phase resistance and the phase to return distance, and
    Z_ss is chosen so that Z_cc - 2*Z_cs + Z_ss = Z_m. That way the model
    gives pandapower's loop back when there are no electrodes. Parallel
    circuits divide the impedances; the line adds the coupling between
    them through the earth (:func:`with_parallel_mutual`)."""
    r_e = earth_resistance_per_km(f_hz)
    depth = earth_return_depth(rho_ohm_m, f_hz)
    r_c = max(math.sqrt(max(s_ph_mm2, 0)/math.pi), 0.5)/1000
    d_cs = max(d_cs_mm, 0.5)/1000
    z_cc = complex(r_ph_per_km + r_e, reactance_per_km(f_hz, depth, 0.7788*r_c))
    z_cs = complex(r_e, reactance_per_km(f_hz, depth, d_cs))
    z_ss = z_m_per_km - z_cc + 2*z_cs
    scale = length_km/max(parallel, 1)
    return Section(COUPLED, z_cc*scale, z_ss*scale, z_cs*scale)


def earth_coupling_per_km(f_hz, rho_ohm_m, d_mm):
    """Mutual impedance per km between a conductor and a return conductor at
    distance ``d_mm``, both with earth return: Re + j*omega*mu_0/(2*pi)*ln(De/d)"""
    depth = earth_return_depth(rho_ohm_m, f_hz)
    return complex(earth_resistance_per_km(f_hz), reactance_per_km(f_hz, depth, max(d_mm, 0.5)/1000))


def parallel_mutual_per_km(f_hz, rho_ohm_m, parallel, spacing_m):
    """Earth coupling Z_m (Ohm/km) between the circuits of a line with
    ``parallel`` circuits side by side in a row, ``spacing_m`` apart
    (backlog C30). 0 for one circuit or when the spacing is not given.

    The circuits share one earth path, so each is coupled to the others
    through the earth: Z_m = Re + j*omega*mu_0/(2*pi)*ln(De/d) (Carson,
    IEC 60909-3), with d the geometric mean distance between the circuits
    (s for two, 1.26*s for three in a row). Within the distance between
    circuits the phase and the return conductor of a circuit are at about
    the same place, so one Z_m serves all four mutual terms."""
    if parallel <= 1 or spacing_m <= 0:
        return 0j
    gaps = [j - i for i in range(parallel) for j in range(i + 1, parallel)]
    gmd = spacing_m*math.exp(sum(math.log(g) for g in gaps)/len(gaps))
    return earth_coupling_per_km(f_hz, rho_ohm_m, gmd*1000)


def with_parallel_mutual(section, z_mutual, parallel):
    """``section`` (n circuits together) with the coupling between the
    circuits added: (n-1)/n * Z_m to Z_cc, Z_cs and Z_ss, ``z_mutual`` the
    Z_m of the whole length (Ohm). The metallic loop
    Z_cc - 2*Z_cs + Z_ss does not change; only the shared earth path does."""
    if not z_mutual or parallel <= 1 or section.kind != COUPLED:
        return section
    z = z_mutual*(parallel - 1)/parallel
    return Section(COUPLED, section.z_cc + z, section.z_ss + z, section.z_cs + z)


def section_from_split(z_ph_per_km, z_pe_per_km, d_mm, length_km, f_hz, rho_ohm_m):
    """COUPLED section of a line whose data give the phase and the return
    conductor impedances separately (bus trunking, ADR 0047 section 2d).

    ``z_ph_per_km`` and ``z_pe_per_km`` are the published phase and PE
    impedances: each is a conductor's own impedance less its coupling with
    the other. Adding the earth coupling Z_cs to both keeps the metallic loop
    Z_cc - 2*Z_cs + Z_ss = z_ph + z_pe, the published loop."""
    z_cs = earth_coupling_per_km(f_hz, rho_ohm_m, d_mm)
    return Section(COUPLED, (z_cs + z_ph_per_km)*length_km, (z_cs + z_pe_per_km)*length_km, z_cs*length_km)
