#!/usr/bin/env python3
"""Numbers of ADR 0094: networks that only generators supply.

    pixi run -e test python tools/generator_supply_study.py loadflow
    pixi run -e test python tools/generator_supply_study.py unbalanced
    pixi run -e test python tools/generator_supply_study.py decay

``loadflow``: what pandapower does with generators without a grid, and the sharing of the
load by rating that the ADR proposes. ``unbalanced``: a grid of pandapower in place of a
generator, against a solution of its own, and two sets that share an unbalanced load.
``decay``: fault currents of the alternators in ``source/generator_alternators.csv``.

It uses no code of the application."""

import csv
import math
import os
import sys
import warnings

import numpy as np
import pandapower as pp

SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'source', 'generator_alternators.csv')
VN = 0.415  # kV
# Impedance of the test lines, Ohm/km
LINE = {'r_ohm_per_km': 0.1, 'x_ohm_per_km': 0.08, 'c_nf_per_km': 0, 'max_i_ka': 1,
        'r0_ohm_per_km': 0.4, 'x0_ohm_per_km': 0.3, 'c0_nf_per_km': 0}
LOAD = np.array([0.3 + 0.15j, 0.2 + 0.1j, 0.2 + 0.1j])  # MVA of the phases, unbalanced


def feeder(net, count, km=0.05):
    """``count`` buses in a row, joined by lines"""
    buses = [pp.create_bus(net, VN) for _ in range(count)]
    for first, second in zip(buses, buses[1:]):
        pp.create_line_from_parameters(net, first, second, km, **LINE)
    return buses


# Balanced load flow

def loadflow():
    def case(name, places, distributed=False, second_island=False):
        """``places``: (bus, MVA, slack) of the generators on a feeder of three buses"""
        net = pp.create_empty_network()
        buses = feeder(net, 3)
        pp.create_load(net, buses[2], 0.6, 0.3)
        for bus, sn_mva, slack in places:
            pp.create_gen(net, buses[bus], 0, 1.0, sn_mva=sn_mva, slack=slack, slack_weight=sn_mva)
        if second_island:
            other = feeder(net, 2)
            pp.create_load(net, other[1], 0.1, 0.05)
            pp.create_gen(net, other[0], 0, 1.0, sn_mva=0.25, slack=True, slack_weight=0.25)
        try:
            pp.runpp(net, distributed_slack=distributed)
            print('%-48s' % name, ', '.join('%.3f MW %+.3f MVAr' % (g.p_mw, g.q_mvar) for g in net.res_gen.itertuples()))
        except (UserWarning, NotImplementedError) as error:
            print('%-48s' % name, type(error).__name__, str(error)[:90])

    case('One set, no slack', [(0, 1, False)])
    case('One set, slack', [(0, 1, True)])
    case('1 and 0.5 MVA, one busbar, both slack', [(0, 1, True), (0, 0.5, True)])
    case('The same, distributed slack', [(0, 1, True), (0, 0.5, True)], distributed=True)
    case('50 m apart, both slack', [(0, 1, True), (1, 0.5, True)])
    case('The same, distributed slack', [(0, 1, True), (1, 0.5, True)], distributed=True)
    case('Two islands, slack', [(0, 1, True)], second_island=True)
    case('Two islands, distributed slack', [(0, 1, True)], distributed=True, second_island=True)
    share_by_rating()


def share_by_rating():
    """One set is the reference, the other has its part of P and Q by rating as a fixed power.
    A second island and a part with a grid are in the same network"""
    net = pp.create_empty_network()
    islands = []
    for ratings, p_mw in (((1, 0.5), 0.6), ((0.25, 0.125), 0.1)):
        buses = feeder(net, 3)
        pp.create_load(net, buses[2], p_mw, p_mw/2)
        islands.append((pp.create_ext_grid(net, buses[0]), pp.create_sgen(net, buses[1], 0, 0), ratings[1]/sum(ratings)))
    buses = feeder(net, 2)
    pp.create_ext_grid(net, buses[0])
    pp.create_load(net, buses[1], 0.2, 0.1)
    print('\nReference and fixed parts by rating, two islands and a grid in one run:')
    change, count = 1, 0
    while change > 1e-8:
        pp.runpp(net)
        change, count = 0, count + 1
        for reference, other, part in islands:
            for column in ('p_mw', 'q_mvar'):
                own = net.sgen.at[other, column]
                wanted = part*(net.res_ext_grid.at[reference, column] + own)
                change = max(change, abs(wanted - own))
                net.sgen.at[other, column] = wanted
        print('  run %d: largest change %.1e MVA' % (count, change))
    for reference, other, _part in islands:
        print('  %.4f MW %.4f MVAr and %.4f MW %.4f MVAr' % (*net.res_ext_grid.loc[reference], *net.res_sgen.loc[other]))


# Unbalanced load flow

A = np.exp(2j*np.pi/3)
SEQUENCES = np.array([[1, 1, 1], [1, A**2, A], [1, A, A**2]])  # zero, positive, negative -> phases


def grid(net, bus, sn_mva, x2, x0, r2=0.0255, r0=0.0):
    """A grid with the negative and zero sequence impedance (pu) of a generator"""
    z2 = abs(complex(r2, x2))*VN**2/sn_mva
    return pp.create_ext_grid(net, bus, s_sc_max_mva=1.1*VN**2/z2, rx_max=r2/x2, x0x_max=x0/x2, r0x0_max=r0/x0)


def add_load(net, bus):
    pp.create_asymmetric_load(net, bus, type='wye', **{'%s_%s_%s' % (name, phase, unit): value for name, unit, values in (
        ('p', 'mw', LOAD.real), ('q', 'mvar', LOAD.imag)) for phase, value in zip('abc', values)})


def by_phase(row, pattern):
    return np.array([row[pattern % phase] for phase in 'abc'])


def unbalanced():
    print('700 kW + 350 kvar behind 100 m of line, 1 MVA set, X2 = 0.17. Power of the source per phase, kW')
    for x0 in (0.05, 0.17, 0.3):
        net = pp.create_empty_network()
        buses = feeder(net, 2, km=0.1)
        add_load(net, buses[1])
        grid(net, buses[0], 1, 0.17, x0, r0=0.15*x0)
        pp.runpp_3ph(net, tolerance_mva=1e-10)
        # The solution of its own: positive sequence voltage held at the terminals, Z2 and Z0 behind them
        def matrix(z0, z1, z2):
            return SEQUENCES @ np.diag([z0, z1, z2]) @ np.linalg.inv(SEQUENCES)
        line = matrix(*(np.array([0.4 + 0.3j, 0.1 + 0.08j, 0.1 + 0.08j])*0.1))
        source = matrix(complex(0.15*x0, x0)*VN**2, 0, complex(0.0255, 0.17)*VN**2)
        e = VN/math.sqrt(3)*np.array([1, A**2, A])
        u = e
        for _ in range(500):
            current = np.conj(LOAD/u)
            u = e - (line + source) @ current
        terminal = e - source @ current
        own = (terminal*np.conj(current)).real*1e3
        bus = net.res_bus_3ph.loc[buses[0]]
        print('  X0 = %.2f: voltages differ by %.0e pu. Own %s, line %s, pandapower\'s grid %s' % (
            x0, np.abs(by_phase(bus, 'vm_%s_pu') - np.abs(terminal)/abs(e[0])).max(), own.round(1),
            (by_phase(net.res_line_3ph.iloc[0], 'p_%s_from_mw')*1e3).round(1),
            (by_phase(net.res_ext_grid_3ph.iloc[0], 'p_%s_mw')*1e3).round(1)))

    # Two sets: voltage and angle of the second one until it has its third of P and Q
    net = pp.create_empty_network()
    buses = feeder(net, 3)
    add_load(net, buses[2])
    grid(net, buses[0], 1, 0.17, 0.05)
    second = grid(net, buses[1], 0.5, 0.17, 0.05)

    def error(setting):
        net.ext_grid.loc[second, ['vm_pu', 'va_degree']] = setting
        pp.runpp_3ph(net, tolerance_mva=1e-9)
        power = np.array([[by_phase(row, 'p_%s_mw').sum(), by_phase(row, 'q_%s_mvar').sum()]
                          for _index, row in net.res_ext_grid_3ph.iterrows()])
        return power[1] - power.sum(axis=0)/3

    print('Sets of 1 and 0.5 MVA, 50 m apart, shares by rating:')
    setting, steps = np.array([1.0, 0.0]), np.array([1e-4, 1e-2])
    for count in range(1, 9):
        now = error(setting)
        print('  step %d: %.5f pu, %.4f degree, share off by %.0e MVA' % (count, *setting, abs(now).max()))
        if abs(now).max() < 1e-8:
            break
        slope = np.column_stack([(error(setting + step) - now)/step.sum() for step in np.diag(steps)])
        setting = setting - np.linalg.solve(slope, now)


# Fault currents

def decay():
    with open(SOURCE, encoding='utf-8') as file:
        rows = [row for row in csv.DictReader(file, delimiter=';') if row['voltage_v'] in ('415', '11000')]

    def value(row, name):
        return float(row[name]) if row[name] else None

    def data(row):
        xd = value(row, 'Xd_sat') or value(row, 'Xd_unsat')
        x0 = value(row, 'X0_used') if row['X0_used'] else value(row, 'X0_sat')
        return (value(row, "X''d_sat"), value(row, "X'd_sat"), xd, value(row, 'X2_sat'), x0,
                value(row, "T''d_s"), value(row, "T'd_s"))

    machines = [found for found in map(data, rows) if None not in found]

    def show(name, values):
        values = sorted(values)
        print('%-44s %6.2f %6.2f %6.2f' % (name, values[0], values[len(values)//2], values[-1]))

    def current(machine, t, earth):
        """In pu of In at the terminals, field as at no load, no forcing. ``earth``: L-N"""
        x_ss, x_s, x, x2, x0, t_ss, t_s = machine
        more, factor = (x2 + x0, 3) if earth else (0, 1)
        t_ss *= (x_ss + more)/(x_s + more)*x_s/x_ss
        t_s *= (x_s + more)/(x + more)*x/x_s
        return factor*((1/(x_ss + more) - 1/(x_s + more))*math.exp(-t/t_ss)
                       + (1/(x_s + more) - 1/(x + more))*math.exp(-t/t_s) + 1/(x + more))

    print('%d alternators at 415 V or 11 kV: smallest, median, largest' % len(machines))
    show("X2/X''d", [m[3]/m[0] for m in machines])
    show('First L-N with X2, part of that of today', [(2*m[0] + m[4])/(m[0] + m[3] + m[4]) for m in machines])
    show('First L-L with X2, part of that of today', [2*m[0]/(m[0] + m[3]) for m in machines])
    for earth in (False, True):
        for t in (0, 0.02, 0.05, 0.1, 0.2, 0.4, 5):
            show('%s without forcing after %g s, x In' % ('L-N' if earth else 'Three phase', t),
                 [current(m, t, earth) for m in machines])
    show('Sustained L-L, Ik3 = 3 In, x In', [math.sqrt(3)/(1/3 + m[3]) for m in machines])
    show('Sustained L-N, Ik3 = 3 In, x In', [3/(1/3 + m[3] + m[4]) for m in machines])


if __name__ == '__main__':
    commands = {'loadflow': loadflow, 'unbalanced': unbalanced, 'decay': decay}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    warnings.filterwarnings('ignore')
    commands[sys.argv[1]]()
