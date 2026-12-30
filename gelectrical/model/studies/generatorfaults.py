#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Which current and which X2 each synchronous generator has in a fault (ADR 0094 stage 2).

The first current of a generator falls within a fraction of a second. Then its excitation keeps
up a smaller one, the *sustained* current, if it can. Before that the current is often lower
still for a moment. A device has to trip at the smallest current, so the smallest fault is
calculated with the lowest current of the data sheet (option E of the ADR). The largest fault
keeps the first current.

A part of the network is what lines, transformers and closed switches join. In each part:

* **The smallest fault is known** if a grid feeds it, or a generator whose lowest current is
  known. A generator without this value counts as 0 there. The real fault is not smaller.
* **It is not known** if only generators without this value feed the part. The currents are then
  too high: they come from the sustained current where it is known, else from the first current,
  as for the largest fault. A check that fails with them fails for certain. No check
  can pass on them (``ruleinfo.Rule.smallest_fault``).

**X2** is exact only where one generator is the only source. With other sources the current of an
unbalanced fault comes out a few percent too low (``shortcircuit.generator_impedances``). That is the
safe side for a known smallest fault, and not for the largest one. So other generators have X2 only in
the first, and X''d elsewhere. X''d gives a larger current, as X2 is not below it."""

from typing import NamedTuple

from ..ruleinfo import NO_LOWEST_CURRENT


class GeneratorFaults(NamedTuple):
    """``currents`` is ``{case: {generator ekey: x rated current}}`` for the 'max' and 'min' case, 0 for
    one that is left out. One that is not in it counts with its first current. ``x2`` is
    ``{case: generators that count with their X2}``. ``unknown`` is ``{gnode: missing data}`` of the
    nodes whose smallest fault is not known. ``only_generators`` are the nodes that only
    generators feed and whose smallest fault is known."""
    currents: dict
    x2: dict
    unknown: dict
    only_generators: frozenset


def generator_faults(power_network):
    """The :class:`GeneratorFaults` of a :class:`PowerNetwork`"""
    elements, two_wire = power_network.network.base_elements, power_network.network.two_wire
    currents, unknown, only_generators = {}, {}, set()
    single, known = set(), set()
    for part in power_network.parts:
        data = {ekey: power_network.equipment[power_network.elements[ekey]] for ekey in part.generators}
        if len(data) == 1 and not part.grids:
            single |= data.keys()
        if part.grids or any(generator.lasting_current for generator in data.values()):
            currents.update({ekey: generator.lasting_current for ekey, generator in data.items()})
            known |= data.keys()
            only_generators |= part.nodes if not part.grids else frozenset()
        elif data:
            currents.update({ekey: generator.ik_sustained for ekey, generator in data.items() if generator.ik_sustained > 0})
            refs = ', '.join(sorted(elements[ekey].fields['ref']['value'] for ekey in data))
            unknown.update(dict.fromkeys(part.nodes, NO_LOWEST_CURRENT % refs))
    # The circuits behind single-phase transformers are not in the network of pandapower
    for circuit in two_wire.circuits.values():
        if circuit.primary in unknown:
            unknown.update(dict.fromkeys(circuit.nodes, unknown[circuit.primary]))
    return GeneratorFaults({'max': {}, 'min': currents}, {'max': single, 'min': single | known}, unknown,
                           frozenset(only_generators))
