#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# choice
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

"""Balanced or unbalanced load flow (ADR 0086)

A circuit with one or two phases needs an unbalanced load flow, so that is run
whatever the project setting is. Where it cannot be run, the balanced one is
used, and the messages here say so: nothing is replaced without a word."""

from typing import NamedTuple

from ...core import constants
from ..powerengine.loadflow import unbalanced_obstacles
from ..studyresults import NOTE_GENERATOR, NOTE_NO_DATA, NOTE_NO_REFERENCE, NOTE_NO_SUPPLY, NOTE_NOT_POSSIBLE, NOTE_OPEN_NEUTRAL
from ..twowire import OTHER_SUPPLY
from .diversity import busbars_passed_by

TITLE = 'Load Flow'


class Message(NamedTuple):
    """``kind``: 'info' or 'warning'"""
    text: str
    kind: str
    ekeys: tuple


class LoadFlowChoice(NamedTuple):
    """``three_phase``: run it unbalanced. ``solves_circuits`` is False if there
    are circuits that this run cannot give the currents and voltages of."""
    three_phase: bool
    solves_circuits: bool
    messages: tuple

    def with_result(self, network, result):
        """This choice with the messages about the :class:`LoadFlowResult`: the parts that have no result, and
        the tap changers at a limit"""
        return self._replace(messages=(*self.messages, *unsolved_messages(network, result.unsolved),
                                       *tap_messages(network, result.taps)))

    def diagnostics(self):
        """The messages as a group of diagnostic messages"""
        if not self.messages:
            return {}
        return {TITLE: [[{'message': message.text, 'type': message.kind}, [['element', list(message.ekeys)]]]
                        for message in self.messages]}


def choose_load_flow(power_network, unbalanced_setting, diversity=False, time_series=False):
    """The :class:`LoadFlowChoice` for ``power_network`` (:class:`PowerNetwork`).
    ``unbalanced_setting`` is the project setting. ``diversity`` and ``time_series``: how the loads are taken."""
    choice, network = _choose(power_network, unbalanced_setting), power_network.network
    messages = [*choice.messages, *_circuits_left_out(network)]
    if choice.three_phase or time_series:
        messages += _fixed_taps(network, 'a time series' if time_series else 'an unbalanced load flow')
    if diversity:
        messages += _factors_left_out(network)
    return choice._replace(messages=tuple(messages))


def _choose(power_network, unbalanced_setting):
    """The choice for the three phase network. What is behind a single-phase transformer
    plays no part in it: such a circuit is calculated in both runs."""
    network = power_network.network
    circuits = network.circuit_phases
    # Step 1: which circuits need an unbalanced run
    starts = circuits.reduced_starts()
    special = bool(starts or circuits.joined)
    if not special and not unbalanced_setting:
        return LoadFlowChoice(False, True, _divided_loads(network))

    # Step 2: what stands against it. A run as set leaves out only the parts with a generator
    # (:mod:`unsupplied`)
    reasons = [('the phase of these elements is open', circuits.open_loads)]
    if special:
        reasons += [('circuits with different phases are connected together by', circuits.joined),
                    ('these elements do not fit the phases of their circuit',
                     {ekey for ekey in circuits.misfits | circuits.load_misfits if ekey not in network.two_wire.ekeys})]
    reasons += unbalanced_obstacles(power_network, generators=special)
    reasons = [(reason, ekeys) for reason, ekeys in reasons if ekeys]

    # Step 3: run it, or say why the balanced one is used
    if reasons:
        lost = (' Loading, losses and voltage drop of the circuits with one or two phases are not calculated.'
                if special else '')
        return LoadFlowChoice(False, not special, tuple(
            Message('The load flow was run balanced instead of unbalanced, because %s: %s.%s'
                    % (reason, network.names(ekeys), lost), 'warning', tuple(sorted(ekeys)))
            for reason, ekeys in reasons))
    if unbalanced_setting:
        return LoadFlowChoice(True, True, ())
    text = ('The load flow was run unbalanced, although the project setting is balanced, because these circuits have '
            'one or two phases: %s.' % network.names(starts))
    return LoadFlowChoice(True, True, (Message(text, 'info', tuple(sorted(starts))),))


def unsolved_messages(network, unsolved):
    """``[Message]`` of the parts of the network without a load flow result
    (:class:`UnsolvedZones`)"""
    messages = []
    problems = {NOTE_NOT_POSSIBLE + str(circuit.problem) for circuit in network.two_wire.circuits.values()}
    for item in unsolved:
        if item.reason in problems:
            continue  # said already when the load flow was chosen
        if item.reason == NOTE_NO_SUPPLY:
            continue  # the diagnostics have a message for each such part (powerengine/diagnostics.py)
        if item.reason == NOTE_GENERATOR:
            messages.append(Message(
                'An unbalanced load flow is not possible with a generator in service: %s. The part of the network with it '
                'has no load flow results, and the rules that need them are not checked. A balanced load flow is possible.'
                % network.names(item.causes), 'warning', item.causes))
            continue
        if item.reason == NOTE_NO_REFERENCE:
            messages.append(Message(
                'No grid or generator holds the voltage where these inverters (static generators) are connected: %s. This part of '
                'the network has no load flow results, and the rules that need them are not checked.'
                % network.names(item.causes), 'warning', item.causes))
            continue
        where = network.names(item.busbars) if item.busbars else 'part of the network'
        when = ' at %s h' % ', '.join(map(str, item.hours)) if item.hours else ''
        if item.reason == NOTE_NO_DATA:
            text = ('The load flow was not calculated for %s, because the current is shared between neutral and '
                    'protective conductors, and these lines lack data for it: %s. Enter the impedance of the neutral, '
                    'and the distance between phase and protective conductor.' % (where, network.names(item.causes)))
        elif item.reason == NOTE_OPEN_NEUTRAL:
            text = ('The load flow was not calculated for %s, because these loads are connected from phase to neutral, '
                    'but no neutral conductor reaches them: %s. Their voltages are not defined.'
                    % (where, network.names(item.causes)))
        else:
            text = ('The load flow found no solution for %s%s. The loads may be too large for the lines.'
                    % (where, when))
        text += ' All that is supplied together with it has no load flow results, and the rules that need them are not checked.'
        messages.append(Message(text, 'warning', tuple(sorted(item.busbars or item.ekeys))))
    return messages


def tap_messages(network, taps):
    """``[Message]`` of the on-load tap changers that cannot hold the voltage. ``taps``: ``{ekey: TapPosition}``"""
    return [Message('The on-load tap changer of %s is at its limit (tap position %d), but the voltage on the %s side is still '
                    '%g %% of the nominal voltage.' % (network.names([ekey]), tap.position, tap.side.upper(), round(tap.vm_pu*100, 2)),
                    'warning', (ekey,)) for ekey, tap in taps.items() if not tap.holds]


def _fixed_taps(network, run):
    """The warning about the on-load tap changers in a ``run`` that does not simulate them (C37)"""
    ekeys = tuple(ekey for ekey, element in sorted(network.base_elements.items()) if element.code == 'element_transformer'
                  and element.fields['oltc']['value'] and network.element_in_service(ekey))
    if not ekeys:
        return ()
    return (Message('The on-load tap changers of these transformers are not simulated in %s: %s. Their taps stay at the set '
                    'position, so the voltages below them can be different in practice.' % (run, network.names(ekeys)),
                    'warning', ekeys),)


def _factors_left_out(network):
    """The warning about busbars whose diversity factor is not used (C38)"""
    passed_by = busbars_passed_by(network)
    if not passed_by:
        return ()
    loads = set().union(*passed_by.values())
    return (Message('The diversity factors of these busbars are not used: %s. Loads below them are also supplied on a way '
                    'around them, so the part of the load that each busbar carries is not known: %s. The currents are '
                    'therefore those without the reduction.' % (network.names(passed_by), network.names(loads)),
                    'warning', tuple(sorted(passed_by))),)


def _divided_loads(network):
    """The warning about single phase elements in a balanced run"""
    ekeys = tuple(ekey for ekey, element in sorted(network.base_elements.items())
                  if element.code in constants.SINGLE_PHASE_CODES
                  and network.element_in_service(ekey)
                  and ekey not in network.two_wire.ekeys
                  and network.circuit_phases.of_circuit(ekey) is not None)
    if not ekeys:
        return ()
    return (Message('The load flow was run balanced, so the power of these single phase elements is divided over the '
                    'three phases: %s. The current and voltage drop of their circuits are then too low. Set Circuit '
                    'phases at the start of these circuits.' % network.names(ekeys), 'warning', ekeys),)


def _circuits_left_out(network):
    """The warnings about circuits behind single-phase transformers that are not calculated"""
    messages = []
    for circuit in network.two_wire.circuits.values():
        if circuit.problem is None:
            continue
        load = ('Its load is missing in the currents of the network above.' if circuit.problem == OTHER_SUPPLY else
                'The network above has the load of this circuit without its losses.')
        messages.append(Message('The circuit behind %s was not calculated: %s. %s'
                                % (network.names([circuit.ekey]), circuit.problem, load), 'warning', (circuit.ekey,)))
    return tuple(messages)
