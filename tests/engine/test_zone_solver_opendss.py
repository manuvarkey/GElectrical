# SPDX-License-Identifier: GPL-3.0-or-later
"""The zone solver against OpenDSS, an independent program (ADR 0086,
*Verification*). OpenDSS is a part of the test environment only.

A :class:`ZoneModel` is written as an OpenDSS circuit: L1, L2, L3, N and PE of a
node are the terminals 1 to 5 of a bus, 0 is remote earth. Both programs get the
same impedances, so this checks the equations and not the input data.

Settings of OpenDSS that matter: base frequency 50 Hz, ``x=0`` on every resistor
(a reactor without it gets an inductance), a tight tolerance, and ``ppm_antifloat=0``
for transformers, which otherwise get a shunt (ADR 0086)."""

import cmath
import math

import numpy as np
import pytest
from dss import DSS

from gelectrical.core.equipment import PEN_NEUTRAL, SourceNetwork
from gelectrical.model.zonesolver import Load, ZoneModel, zone_earth

from .zone_cases import (ALL, E, FEEDER_LOADS, SECOND_LOADS, U_N, line, line_without_neutral, load_flow, pen_line,
                         transformer, zone)

TERMINAL = {c: k for k, c in enumerate(ALL, 1)}
KM = 0.15


def _numbers(rows):
    return '(' + ' | '.join(' '.join(repr(float(v)) for v in row) for row in rows) + ')'


def _bus(node, *conductors):
    return 'b%s.%s' % (node, '.'.join(str(TERMINAL[c]) for c in conductors))


class Circuit:
    """``model`` in OpenDSS with ``loads``, and a fault of ``r_fault`` Ohm at
    ``fault`` = (node, conductor, conductor)"""

    def __init__(self, model, loads=(), fault=None, r_fault=1e-4):
        run = self._run
        run('Clear')
        run('Set DefaultBaseFrequency=50')
        self._sources(model)
        # Step 2: lines, with their matrix; joins as very small resistances
        for k, (u, w, sec) in enumerate(model.sections):
            conductors = [c for c in sec.conductors if c in model.conductors]
            z = sec.matrix(conductors)
            run('New Line.w%d bus1=%s bus2=%s phases=%d rmatrix=%s xmatrix=%s cmatrix=%s length=1 basefreq=50' % (
                k, _bus(u, *conductors), _bus(w, *conductors), len(conductors), _numbers(z.real), _numbers(z.imag),
                _numbers(0*z.real)))
            if sec.neutral == PEN_NEUTRAL:
                self._join(_bus(u, 'N'), _bus(u, 'PE'))
                self._join(_bus(w, 'N'), _bus(w, 'PE'))
        for node in model.bonds:
            self._join(_bus(node, 'N'), _bus(node, 'PE'))
        # Step 3: the earths. An earth network on both N and PE bonds them
        earth = model.earth
        for uid, r in earth.networks.items():
            run('New Reactor.r%s bus1=e%s.1 bus2=e%s.0 phases=1 r=%r x=0' % ((uid.replace(':', ''),)*3 + (r,)))
            for conductor, connected in (('PE', earth.body), ('N', earth.neutral)):
                for node, other in connected:
                    if other == uid:
                        self._join(_bus(node, conductor), 'e%s.1' % uid.replace(':', ''))
        # Step 4: loads and the fault
        for k, load in enumerate(loads):
            run('New Load.l%d bus1=%s phases=1 kv=%r kw=%r kvar=%r model=%d vminpu=0.01 vmaxpu=10' % (
                k, _bus(load.node, load.a, load.b), load.u_v/1000, load.s_va.real/1000, load.s_va.imag/1000,
                1 if load.constant_power else 2))
        if fault:
            node, a, b = fault
            run('New Fault.f bus1=%s bus2=%s phases=1 r=%r' % (_bus(node, a), _bus(node, b), r_fault))
        run('Set tolerance=1e-10')
        run('Set maxiterations=200')
        run('Solve')
        assert DSS.ActiveCircuit.Solution.Converged

    def _sources(self, model):
        """Step 1: the sources, from the N (star point) to the phases. The first
        one comes with the circuit"""
        count = 0
        for node, source in model._impedance_sources():
            z1, z0 = source.z1, source.z0
            values = ('bus1=%s bus2=%s phases=3 basekv=%r pu=1 angle=%r Z1=[%r, %r] Z0=[%r, %r] basefreq=50' % (
                _bus(node, 'L1', 'L2', 'L3'), _bus(node, 'N', 'N', 'N'), abs(source.e_v)*math.sqrt(3)/1000,
                math.degrees(cmath.phase(source.e_v)), z1.real, z1.imag, z0.real, z0.imag))
            self._run(('New Circuit.c ' if not count else 'New Vsource.s%d ' % count) + values)
            count += 1

    joins = 0

    @staticmethod
    def _run(command):
        DSS.Text.Command = command
        assert not DSS.Error.Description, (command, DSS.Error.Description)

    def _join(self, bus1, bus2):
        self.joins += 1
        self._run('New Reactor.j%d bus1=%s bus2=%s phases=1 r=1e-8 x=0' % (self.joins, bus1, bus2))

    def voltage(self, conductor, node):
        bus = DSS.ActiveCircuit.ActiveBus if DSS.ActiveCircuit.SetActiveBus('b%s' % node) >= 0 else None
        k = list(bus.Nodes).index(TERMINAL[conductor])
        return complex(*bus.Voltages[2*k:2*k + 2])

    def currents(self, element):
        """Currents (A) into the first terminal of an element"""
        DSS.ActiveCircuit.SetActiveElement(element)
        active = DSS.ActiveCircuit.ActiveCktElement
        values = active.Currents
        return [complex(values[2*k], values[2*k + 1]) for k in range(active.NumConductors)]


class TransformerCircuit(Circuit):
    """The same with Dyn transformers on one 11 kV grid as the sources, in place of
    impedances: ``transformers`` is ``{node: rating in VA}``, ``grid_va`` the short
    circuit power of the grid"""
    V_HV = 11000

    def __init__(self, model, grid_va, transformers, generators=None, **values):
        self.grid_va, self.transformers, self.generators = grid_va, transformers, generators or {}
        super().__init__(model, **values)

    def _sources(self, model):
        x = self.V_HV**2/self.grid_va/math.sqrt(1 + 0.1**2)
        self._run('New Circuit.c bus1=hv.1.2.3 bus2=hv.0.0.0 phases=3 basekv=11 pu=1 Z1=[%r, %r] Z0=[%r, %r] basefreq=50' % (
            (0.1*x, x)*2))
        for node, s_va in self.transformers.items():
            self._run('New Transformer.t%s phases=3 windings=2 buses=(hv.1.2.3 %s) conns=(delta wye) kvs=(11 %r) '
                      'kvas=(%r %r) %%rs=(0.6 0.6) xhl=%r ppm_antifloat=0' % (
                          node, _bus(node, 'L1', 'L2', 'L3', 'N'), U_N/1000, s_va/1000, s_va/1000,
                          100*math.sqrt(0.04**2 - 0.012**2)))
        # Generators: a voltage behind (Z1, Z0). A Dyn transformer turns by -30 degrees
        for node, (z1, z0) in self.generators.items():
            self._run('New Vsource.g%s bus1=%s bus2=%s phases=3 basekv=%r pu=1 angle=-30 Z1=[%r, %r] Z0=[%r, %r] basefreq=50' % (
                node, _bus(node, 'L1', 'L2', 'L3'), _bus(node, 'N', 'N', 'N'), U_N/1000, z1.real, z1.imag, z0.real, z0.imag))


def loads_at(node, powers, constant_power=True):
    return [Load(node=node, a=c, b='N', s_va=s, u_v=E, constant_power=constant_power)
            for c, s in zip(('L1', 'L2', 'L3'), powers)]


# Load flow

LOAD_FLOWS = {
    'one N-PE bond': (dict(section=line(KM), electrodes={1: 10}), loads_at(1, FEEDER_LOADS)),
    'bond at both ends': (dict(section=line(KM), electrodes={1: 10}, bonds=[1]), loads_at(1, FEEDER_LOADS)),
    'PEN': (dict(section=pen_line(KM), electrodes={1: 10}), loads_at(1, FEEDER_LOADS)),
    'broken neutral': (dict(section=line_without_neutral(KM), electrodes={1: 10}), loads_at(1, FEEDER_LOADS, False)),
    'broken neutral, bond at the board': (dict(section=line_without_neutral(KM), electrodes={1: 10}, bonds=[1]),
                                          loads_at(1, FEEDER_LOADS)),
    'phase to phase': (dict(section=line(KM)), [Load(node=1, a='L1', b='L2', s_va=30e3+8e3j, u_v=U_N),
                                                Load(node=1, a='L3', b='L1', s_va=10e3, u_v=U_N, constant_power=False)]),
    'two sources': (dict(section=line(KM), electrodes={1: 10}, bonds=[1], second=True),
                    loads_at(1, FEEDER_LOADS) + loads_at(2, SECOND_LOADS)),
}


@pytest.mark.parametrize('case', LOAD_FLOWS)
def test_load_flow(case):
    values, loads = LOAD_FLOWS[case]
    model = zone(**values)
    state, other = load_flow(model, loads), Circuit(model, loads)
    for node in model.nodes:
        for c in model.conductors:
            assert state.voltage(c, node) == pytest.approx(other.voltage(c, node), abs=2e-4), (node, c)
    for k in range(len(model.sections)):
        for i, i_dss in zip(state.line_currents(k).values(), other.currents('Line.w%d' % k)):
            assert i == pytest.approx(i_dss, abs=1e-3)
    if case == 'broken neutral':
        # Voltages of the prototype (ADR 0086, Evidence)
        assert [round(abs(state.voltage(c, 1) - state.voltage('N', 1))) for c in ('L1', 'L2', 'L3')] == [129, 285, 339]


# Faults

FAULT_ZONES = {
    'one N-PE bond': dict(section=line(KM), electrodes={1: 10}),
    'bond at both ends': dict(section=line(KM), electrodes={1: 10}, bonds=[1]),
    'PEN': dict(section=pen_line(KM), electrodes={1: 10}),
    'small neutral': dict(section=line(KM, z_nn=(0.7+0.9j)*KM), electrodes={1: 10}),
    'TT': dict(section=line(KM), electrodes={1: 10, 0: 5}, unbonded=[0]),
    'two sources': dict(section=line(KM), electrodes={1: 10}, second=True),
    'two sources and a bond at the board': dict(section=line(KM), electrodes={1: 10}, second=True, bonds=[1]),
    'two sources 300 m apart': dict(section=line(KM), electrodes={1: 10}, second=0.3, bonds=[1]),
}


@pytest.mark.parametrize('b', ['N', 'PE', 'L2'])
@pytest.mark.parametrize('case', FAULT_ZONES)
def test_faults(case, b):
    model, r_fault = zone(**FAULT_ZONES[case]), 1e-4
    faults = model.faults('L1', b)
    # The voltage before the fault, from OpenDSS too: two sources on different
    # transformers do not have quite the same. (OpenDSS holds one circuit, so its
    # values are read before the next one is made)
    before = Circuit(model)
    voltages = {node: before.voltage('L1', node) - before.voltage(b, node) for node in model.nodes}
    load = before.currents('Line.w0')
    for node in model.nodes:
        i = voltages[node]/(faults.loop(node) + r_fault)
        fault = Circuit(model, fault=(node, 'L1', b), r_fault=r_fault)
        i_dss = fault.currents('Fault.f')[0]
        assert abs(i - i_dss) < 1e-5*abs(i_dss) + 1e-5, node
        # The shares of the conductors, without the current before the fault
        shares = faults.state(node).line_currents(0).values()
        for share, with_fault, without in zip(shares, fault.currents('Line.w0'), load, strict=True):
            assert -share*i == pytest.approx(with_fault - without, abs=1e-5*abs(i_dss) + 1e-4)


def test_fault_currents_of_the_prototype():
    """Two transformers on one grid, bond and fault at the board (ADR 0086,
    *Evidence*). The fault is at the board of the feeder, node 1. With the grid
    impedance counted once for each source the current is up to 0.1 % larger"""
    feeder = grid_and_transformers(500e6, {0: 250e3, 2: 1000e3})
    for second, expected in ((True, 2591), (0.3, 2406)):
        model = zone(line(KM), {1: 10}, second=second, bonds=[1])
        for b in ('PE', 'N'):
            assert E/abs(model.changed(feeder=feeder).faults('L1', b).loop(1)) == pytest.approx(expected, abs=0.6)
            assert E/abs(model.faults('L1', b).loop(1)) == pytest.approx(expected, rel=1.2e-3)


def test_isolated_source_has_no_first_fault():
    nodes = [0, 1]
    model = ZoneModel(nodes, [(0, 1, line(KM))], zone_earth(nodes, {1: 10}, {}), conductors=ALL,
                      sources={0: [transformer(250e3)]})
    assert model.faults('L1', 'PE').loop(1) is None
    assert abs(Circuit(model, fault=(1, 'L1', 'PE')).currents('Fault.f')[0]) < 1e-3


# Two transformers on one grid (ADR 0086 D3)

def grid_and_transformers(grid_va, transformers):
    """:class:`SourceNetwork` of the transformers of :class:`TransformerCircuit`"""
    x = U_N**2/grid_va/math.sqrt(1 + 0.1**2)
    z_t = np.diag([U_N**2/s_va*complex(0.012, math.sqrt(0.04**2 - 0.012**2)) for s_va in transformers.values()])
    y1, y0 = np.linalg.inv(z_t + complex(0.1*x, x)), np.linalg.inv(z_t)
    return SourceNetwork(nodes=tuple(transformers), y1=y1, y0=y0, y0_star=y0)


@pytest.mark.parametrize('b', ['N', 'PE', 'L2'])
@pytest.mark.parametrize('second', [0.03, 0.3])
@pytest.mark.parametrize('grid_mva', [500, 5])
def test_two_transformers_on_one_grid(grid_mva, second, b):
    """A strong and a weak grid. The grid is there once, as in the matrix"""
    transformers, r_fault = {0: 250e3, 2: 1000e3}, 1e-4
    values = dict(grid_va=grid_mva*1e6, transformers=transformers)
    model = zone(line(KM), {1: 10}, second=second, bonds=[1]).changed(feeder=grid_and_transformers(**values))
    faults = model.faults('L1', b)
    before = TransformerCircuit(model, **values)
    voltages = {node: before.voltage('L1', node) - before.voltage(b, node) for node in model.nodes}
    for node in model.nodes:
        fault = TransformerCircuit(model, fault=(node, 'L1', b), r_fault=r_fault, **values)
        i, i_dss = voltages[node]/(faults.loop(node) + r_fault), fault.currents('Fault.f')[0]
        assert abs(i - i_dss) < 1e-5*abs(i_dss) + 1e-5, node


@pytest.mark.parametrize('b', ['N', 'PE', 'L2'])
@pytest.mark.parametrize('bonds', [(), (1,)])
@pytest.mark.parametrize('grid_mva', [500, 5])
def test_transformer_in_parallel_with_a_generator(grid_mva, bonds, b):
    """Generator of 1 MVA, Xd" 12 %, X0 5 %. Its Z0/Z1 differs from that of the transformer,
    so the shares of the two in the zero sequence differ too"""
    transformers, r_fault = {0: 1000e3}, 1e-4
    z1, z0 = 0.0031 + 0.12j*U_N**2/1e6, 0.0005 + 0.05j*U_N**2/1e6
    x = U_N**2/(grid_mva*1e6)/math.sqrt(1 + 0.1**2)
    z_t = U_N**2/1000e3*complex(0.012, math.sqrt(0.04**2 - 0.012**2))
    y1, y0 = np.diag([1/(z_t + complex(0.1*x, x)), 1/z1]), np.diag([1/z_t, 1/z0])
    model = zone(line(KM), {1: 10}, second=True, bonds=bonds).changed(
        feeder=SourceNetwork(nodes=(0, 2), y1=y1, y0=y0, y0_star=y0))
    faults = model.faults('L1', b)
    values = dict(grid_va=grid_mva*1e6, transformers=transformers, generators={2: (z1, z0)})
    before = TransformerCircuit(model, **values)
    voltages = {node: before.voltage('L1', node) - before.voltage(b, node) for node in model.nodes}
    for node in model.nodes:
        fault = TransformerCircuit(model, fault=(node, 'L1', b), r_fault=r_fault, **values)
        i, i_dss = voltages[node]/(faults.loop(node) + r_fault), fault.currents('Fault.f')[0]
        assert abs(i - i_dss) < 1e-4*abs(i_dss) + 1e-5, node
