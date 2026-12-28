#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# timeseries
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

"""Time series study"""

from ..graph import GraphModel
from ..powerengine import loadflow
from ..powerengine.timeseries import HourlyPowers, run_time_series
from ..studyresults import ElementFlow, TimeSeriesResult, series_quantities
from .loadflow import DROPS, circuit_pairs, pair_voltage, voltage_drop
from .twowireflow import TwoWireLoadFlow
from .unbalanced import UnbalancedLoadFlow

HOURS = range(24)


class TimeSeriesStudy:
    """A load flow of ``power_network`` (:class:`PowerNetwork`) for each hour of
    a day, with the ``load_profiles`` of the project.

    ``return_path`` as for :class:`LoadFlowStudy`. ``three_phase``: unbalanced run,
    one hour after the other. The hours of a balanced run are left to pandapower's own
    time series function, which keeps the parts of the network that do not change. With
    single-phase transformers each hour is a run of its own, as it is repeated until
    their power is known."""

    def __init__(self, power_network, return_path, load_profiles, three_phase=False):
        self.power_network = power_network
        self.return_path = return_path
        self.load_profiles = load_profiles
        self.three_phase = three_phase

    def run(self):
        """The :class:`TimeSeriesResult`"""
        drops = dict(DROPS[self.three_phase])
        pairs = circuit_pairs(self.power_network) if self.three_phase else []
        unsolved, circuit_nodes = (), {}
        if self.three_phase:
            voltages, elements, circuit_nodes, unsolved = self._run_unbalanced()
        elif self.power_network.network.two_wire:
            voltages, elements, circuit_nodes, unsolved = self._run_balanced_hours()
        else:
            voltages, elements = run_time_series(self.power_network, self.load_factors(), HOURS, tuple(drops.values()),
                                                 series_quantities())
        for pair in pairs:
            for values in voltages.values():
                values['vm_%s_pu' % pair] = [pair_voltage(*hour)[0] for hour in zip(
                    *(values[name % phase] for phase in pair for name in ('vm_%s_pu', 'va_%s_degree')))]
            drops['drop_' + pair] = 'vm_%s_pu' % pair
        nodes = {gnode: {name: values[name] for name in ('u_n_pe_v', 'u_pe_v') if name in values}
                 for gnode, values in voltages.items()}
        for gnode, values in voltages.items():
            origins = [voltages[origin] for origin in self.power_network.voltage_origins[gnode]]
            nodes[gnode].update({drop: [voltage_drop(vm_pu, [origin[voltage][hour] for origin in origins])
                                   for hour, vm_pu in enumerate(values[voltage])] for drop, voltage in drops.items()})
        # The nodes behind single-phase transformers have their voltage drop already
        nodes.update(circuit_nodes)
        return TimeSeriesResult(self.three_phase, nodes, {ekey: ElementFlow(*flow) for ekey, flow in elements.items()},
                                unsolved, HOURS)

    def _run_balanced(self):
        loadflow.run_balanced(self.power_network)
        return loadflow.results(self.power_network, False)

    def _run_unbalanced(self):
        """See :meth:`_Hours.result`"""
        with UnbalancedLoadFlow(self.power_network, self.return_path) as run:
            hours = _Hours(self)
            for hour in HOURS:
                hours.start(hour)
                hours.add(*run.run(), run.run, run.unsolved)
            return hours.result()

    def _run_balanced_hours(self):
        """The same with a balanced load flow, for a network with two-wire circuits"""
        loadflow.add_tap_controllers(self.power_network)
        hours = _Hours(self)
        for hour in HOURS:
            hours.start(hour)
            hours.add(*self._run_balanced(), self._run_balanced, tuple)
        return hours.result()

    def load_factors(self):
        """``{ekey: [factor of each hour]}`` of the elements with a load profile.
        A profile that the project does not have is replaced by its first one."""
        factors = {}
        for ekey, element in self.power_network.network.base_elements.items():
            if 'load_profile' not in element.fields:
                continue
            uid = element.fields['load_profile']['value']
            if uid not in self.load_profiles:
                uid = next(iter(self.load_profiles))
            factor = GraphModel(self.load_profiles[uid][1][0]).get_value_func()
            factors[ekey] = [factor(hour) for hour in HOURS]
        return factors


class _Hours:
    """The load flows of the single hours of a :class:`TimeSeriesStudy`, put together to series"""

    def __init__(self, study):
        self.factors = study.load_factors()
        self.powers = HourlyPowers(study.power_network, self.factors)
        self.circuits = TwoWireLoadFlow(study.power_network, study.return_path)
        self.hourly, self.unsolved = [], {}

    def start(self, hour):
        """Set the loads of an hour"""
        self.hour = hour
        self.powers.set(hour)
        self.circuits.factors = {ekey: values[hour] for ekey, values in self.factors.items()}

    def add(self, nodes, elements, run, unsolved_parts):
        """Take ``nodes`` and ``elements`` of the load flow ``run()`` of this hour, with the two-wire
        circuits. ``unsolved_parts()`` gives the :class:`UnsolvedZones` of the last run."""
        self.hourly.append(self.circuits.run(nodes, elements, run))
        for item in self.circuits.all_unsolved(unsolved_parts()):
            self.unsolved.setdefault(item, []).append(self.hour)

    def result(self):
        """``(nodes, elements, nodes of the two-wire circuits, unsolved)``. What has no result in
        one of the hours is left out."""
        def series(first, *others):
            return {name: [first[name], *(other[name] for other in others)]
                    for name in first if all(name in other for other in others)}

        nodes, elements, circuit_nodes = ({key: [hour[part][key] for hour in self.hourly] for key in self.hourly[0][part]
                                           if all(key in hour[part] for hour in self.hourly)} for part in (0, 1, 2))
        return ({gnode: series(*values) for gnode, values in nodes.items()},
                {ekey: (flows[0][0], series(*(values for _kind, values in flows))) for ekey, flows in elements.items()},
                {gnode: series(*values) for gnode, values in circuit_nodes.items()},
                tuple(item._replace(hours=tuple(hours)) for item, hours in self.unsolved.items()))
