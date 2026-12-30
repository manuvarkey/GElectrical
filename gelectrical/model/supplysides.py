# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""The fault currents of an element that is fed from both sides (ADR 0098 part 2).

A breaker between two generator sets, a transformer in parallel with another one or a line of a
ring has a supply on both sides. The fault current at its nodes is the sum of what comes from both
sides, but only one of the two parts flows through the element itself.

:class:`SupplySides` answers with one more fault calculation, in which the element is cut open into
two halves (:meth:`NetworkModel.split_element`). Each half is fed from one side and ends in a node of
its own. The fault at this end is what flows through the element from that side. A half is an
ordinary element with one supply, so all checks work on it as they are, with the devices that lie on
its side.

**Largest three phase fault:** the value of the half. It is exact between two separate sources. In a
ring a part of it takes the other way, so the real current is smaller, which is safe.

**Largest earth fault (and L-N):** the value of the half can be too low. The zero sequence current
divides between the sides in another way than the rest, so a side can carry more than it gives
alone. With the part x of the positive and negative and the part y of the zero sequence current that
come from this side, it carries (2x + y)/3 of the whole earth fault. x is known from the three phase
fault, and y is at most 1.

**Smallest fault:** not known, for the same reasons. A check that needs it can fail, as the value of
the half is what flows after the other side has tripped, but it cannot pass.
"""

import copy
from typing import NamedTuple

from ..core import constants
from ..core.fields import get_field_dict

# The elements whose rules read the fault current that flows through them
SPLIT_CODES = (*constants.PROTECTION_ELEMENT_CODES, *constants.LINE_ELEMENT_CODES, 'element_transformer')
SMALLEST_NOT_KNOWN = 'part of the smallest fault current that flows from each side of %s, which is fed from both sides'


class SupplySide(NamedTuple):
    """An element as it is fed from one side: the half ``ekey`` in the analysis ``context``"""
    context: object      # AnalysisContext of the network with the element cut open
    ekey: tuple
    feeds_loads: bool    # loads lie beyond the element, as seen from this side


class SupplySides:
    """The two sides of the elements of a network that are fed from both.

    ``results`` are the :class:`StudyResults` of the analysis, and ``analyse(network)`` makes the
    fault calculation of a network as an :class:`AnalysisContext`. Only the project can start one, so
    it gives this function. Without it, no element has sides. A calculation is made when it is first
    asked for, and then kept in ``runs``."""

    def __init__(self, network, results=None, analyse=None, runs=None):
        self.network = network
        self.results = results
        self._analyse = analyse
        self._runs = {} if runs is None else runs
        self._sides = {}

    def with_elements(self, network):
        """The same fault currents for ``network``, which has other trip curves"""
        return SupplySides(network, self.results, self._analyse, self._runs)

    def of(self, ekey):
        """The two :class:`SupplySide` of an element that is fed from both sides, else ()"""
        if ekey not in self._sides:
            self._sides[ekey] = self._work_out(ekey) if self._applies(ekey) else ()
        return self._sides[ekey]

    def _applies(self, ekey):
        return (self.network.base_elements[ekey].code in SPLIT_CODES and self._analyse is not None
                and self.results.symmetrical_faults is not None and self.results.earth_faults is not None
                and self.network.topology.is_fed_from_both_sides(ekey))

    def _work_out(self, ekey):
        from .analysiscontext import AnalysisContext  # each analysis has its sides, and a side is an analysis
        if ekey not in self._runs:
            self._runs[ekey] = self._run(ekey)
        split, other_key, context = self._runs[ekey]
        elements = self.network.base_elements
        split = split.with_elements({**elements, other_key: elements[ekey]})
        context = AnalysisContext(split, context.earthing, context.results, context.fault_zones.node_results)
        node_1, node_2 = self.network.element_nodes(ekey)
        topology = self.network.topology
        return (SupplySide(context, ekey, topology.reaches_a_load(node_2, ekey)),
                SupplySide(context, other_key, topology.reaches_a_load(node_1, ekey)))

    def _run(self, ekey):
        """The fault calculation with the element cut open, as ``(network, key of the second half,
        AnalysisContext)``"""
        # Step 1: the network with the two halves, and its faults
        split, other_key = self.network.split_element(ekey)
        context = self._analyse(split)
        node_results = context.results.node_results
        # Step 2: the faults without a known part of this side. Each node of a half stands for one
        # of the whole element. The two nodes of a device are one place
        element = self.network.base_elements[ekey]
        wholes = [[self.results.node_results[gnode]] for gnode in self.network.element_nodes(ekey)]
        if element.code in constants.PROTECTION_ELEMENT_CODES:
            wholes = [wholes[0] + wholes[1]]*2
        reason = SMALLEST_NOT_KNOWN % element.fields['ref']['value']
        for half in (ekey, other_key):
            for gnode, whole in zip(split.element_nodes(half), wholes):
                fields = node_results[gnode]
                _set_largest_earth_fault(fields, whole)
                fields.setdefault('smallest_fault_missing', get_field_dict('str', '', '', reason))
        # Step 3: the rules read the results at the nodes of the halves from the node elements
        for (page, gnode), node in split.node_elements.items():
            if page == ekey[0] and gnode in node_results:
                node = copy.copy(node)
                node.res_fields = node_results[gnode]
                split.node_elements[(page, gnode)] = node
        return split, other_key, context


def _set_largest_earth_fault(fields, whole):
    """Set the largest earth and L-N faults that flow from one side, from the results of the half
    (``fields``) and those of the whole network at the same place (a list), see the top of this module"""
    ik3, ik3_whole = fields['ikss_ka_3ph_max']['value'], whole[0]['ikss_ka_3ph_max']['value']
    x = min(ik3/ik3_whole, 1) if ik3_whole > 0 else 1
    for code in ('ikss_ka_1ph_max', 'ikss_ka_ln_max'):
        alone = fields.pop(code, None)
        found = [results[code]['value'] for results in whole if code in results]
        if alone is not None and found:
            # After the other side has tripped, the current is that of the half
            fields[code] = dict(alone, value=max(alone['value'], (2*x + 1)/3*max(found)))
