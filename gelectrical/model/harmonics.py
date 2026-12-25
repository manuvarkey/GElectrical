# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""Harmonic currents of the loads and what they mean for the transformers
above (ADR 0084).

A load can state its harmonic currents as text, for example ``5:32 7:9``:
the 5th harmonic is 32 % of the fundamental current, the 7th is 9 %. Harmonic
currents heat a transformer more than the same current at 50 Hz, because the
eddy current loss of the windings rises with the square of the order.

The check follows IEEE C57.110 and the K-factor of UL 1561. With the currents
Ih in per unit of the rated current::

    K = sum(Ih² x h²), the fundamental included (h = 1)

- A transformer with a K-factor rating carries the load if K is not above the
  rating and the rms current is not above the rated current.
- Any other transformer is designed for the losses of a sinusoidal rated
  current, 1 + P_EC-R per unit, with P_EC-R the winding eddy loss at rated
  current as a fraction of the I²R loss. It carries the load if
  I_rms² + P_EC-R x K is not above that.

Assumptions, all on the safe side: the harmonic currents of all loads add up
in phase, and a load gives its harmonics at rated power times its demand
factor (load profiles and bus diversity are not used). The other stray losses
are not treated, as C57.110 does for dry-type transformers.
"""

import math
import re

from ..core import constants
from ..core.expressions import ExpressionError
from .ruleinfo import MissingData

MAX_ORDER = 50
# LV windings whose HV side does not pass balanced harmonics of order 3, 9,
# 15 ... on: these circulate in the delta or cancel in the zigzag
TRIPLEN_BLOCKING_GROUPS = ('Dyn', 'Yzn')
_ENTRY = re.compile(r'(\d+)\s*:\s*(\d+(?:\.\d+)?)')


class SpectrumError(ValueError):
    """The text of a harmonic spectrum cannot be read"""


def parse_spectrum(text):
    """``{order: per unit of the fundamental}`` of a text such as
    ``5:32 7:9`` (percent of the fundamental current; blanks, commas or
    semicolons between the entries). Empty for an empty text. Raises
    :class:`SpectrumError`."""
    spectrum = dict()
    for entry in re.split(r'[\s,;]+(?=\d+\s*:)', (text or '').strip(' \t\r\n,;')):
        if not entry:
            continue
        match = _ENTRY.fullmatch(entry.strip())
        if not match:
            raise SpectrumError('Cannot read %r, expected for example 5:32 7:9' % entry)
        order, percent = int(match[1]), float(match[2])
        if not 2 <= order <= MAX_ORDER or order in spectrum:
            raise SpectrumError('Harmonic order %d must be given once, between 2 and %d' % (order, MAX_ORDER))
        spectrum[order] = percent/100
    return spectrum


def k_factor(i1_pu, harmonics_pu):
    """K-factor (UL 1561) of a current with the fundamental ``i1_pu`` and
    ``{order: current}``, all in per unit of the rated current"""
    return i1_pu**2 + sum((h*i)**2 for h, i in harmonics_pu.items())


def rms(i1_pu, harmonics_pu):
    return math.sqrt(i1_pu**2 + sum(i**2 for i in harmonics_pu.values()))


def permissible_loading(i1_pu, harmonics_pu, pec_r):
    """Largest rms current in per unit of the rated current that a transformer
    without a K-factor rating carries with this harmonic content (IEEE
    C57.110). ``pec_r``: winding eddy loss in per unit of the I²R loss."""
    f_hl = k_factor(i1_pu, harmonics_pu)/rms(i1_pu, harmonics_pu)**2
    return math.sqrt((1 + pec_r)/(1 + f_hl*pec_r))


def load_phase_kva(fields, balanced):
    """Apparent power (kVA) of a load on each of the three phases, at rated
    power times demand factor. ``balanced``: the power flow spreads the
    single-phase loads over the three phases."""
    if 'p_a_kw' in fields:
        phases = [math.hypot(fields['p_%s_kw' % p]['value'], fields['q_%s_kvar' % p]['value']) for p in 'abc']
    elif 'phase' in fields:
        phases = [fields['sn_kva']['value'] if fields['phase']['value'] == p else 0 for p in 'ABC']
    else:
        phases = [fields['sn_kva']['value']/3]*3
    if balanced:
        phases = [sum(phases)/3]*3
    return [kva*fields['scaling']['value'] for kva in phases]


class Harmonics:
    """Harmonic currents of the two-winding transformers of a network, from
    the loads that state a spectrum"""

    def __init__(self, network, balanced=True):
        self.network = network
        self.balanced = balanced
        self._loads = None
        self._values = dict()

    def loads(self):
        """``{ekey: element}`` of the loads in service with a spectrum"""
        if self._loads is None:
            self._loads = {ekey: element for ekey, element in self.network.base_elements.items()
                           if element.fields.get('harmonics', {}).get('value')
                           and self.network.element_in_service(ekey)}
        return self._loads

    def _above(self, ekey):
        return self.network.topology.all_above(ekey, constants.TRAFO_ELEMENT_CODES)

    def loads_of(self, ekey):
        """``[(load element, share, no triplen)]`` of a transformer: the share
        of the load current that it carries, and whether the harmonics of
        order 3, 9, 15 ... stop at a transformer in between"""
        out = []
        for load_key, load in self.loads().items():
            above = self._above(load_key)
            if ekey not in above:
                continue
            # Step 1: transformers in parallel with this one, that is neither
            # above nor below it, share the current by their ratings
            higher = self._above(ekey)
            parallel = sum(rating_mva(element) for key, element in above.items()
                           if key == ekey or key not in higher and ekey not in self._above(key))
            share = rating_mva(above[ekey])/parallel
            # Step 2: a delta or zigzag winding between the load and this one
            blocked = any(ekey in self._above(key) and element.fields.get('vector_group', {}).get('value')
                          in TRIPLEN_BLOCKING_GROUPS for key, element in above.items() if key != ekey)
            out.append((load, share, blocked))
        return out

    def values(self, ekey):
        """Harmonic values of a transformer, or None if no load below it
        states harmonic currents: ``harmonics`` (the phase with the highest
        K-factor, per unit of the rated current), ``i1``, ``i_rms``, ``k`` and
        ``thd_percent``. Raises :class:`MissingData` if a value it needs is
        not there."""
        if self.network.base_elements[ekey].code != 'element_transformer' or not self.loads():
            return None
        if ekey not in self._values:
            try:
                self._values[ekey] = self._work_out(ekey)
            except MissingData as error:
                self._values[ekey] = error
        if isinstance(self._values[ekey], MissingData):
            raise self._values[ekey]
        return self._values[ekey]

    def _work_out(self, ekey):
        loads = self.loads_of(ekey)
        if not loads:
            return None
        transformer = self.network.base_elements[ekey]
        # Step 1: harmonic currents of each phase, added in phase
        sn_phase_kva = transformer.fields['sn_mva']['value']*1000/3
        phases = [dict(), dict(), dict()]
        for load, share, blocked in loads:
            try:
                spectrum = parse_spectrum(load.fields['harmonics']['value'])
            except SpectrumError:
                raise MissingData('readable harmonic currents of %s' % load.fields['ref']['value']) from None
            for harmonics, kva in zip(phases, load_phase_kva(load.fields, self.balanced)):
                for order, part in spectrum.items():
                    if not (blocked and order % 3 == 0):
                        harmonics[order] = harmonics.get(order, 0) + part*kva*share/sn_phase_kva
        # Step 2: the fundamental current from the power flow
        loading = transformer.res_fields.get('loading_percent_max', {}).get('value')
        if loading is None:
            raise MissingData('% Loading')
        # A result with several values (time series) counts with its largest
        i1 = max(loading)/100 if isinstance(loading, (list, tuple)) else loading/100
        harmonics = max(phases, key=lambda phase: k_factor(i1, phase))
        distortion = math.sqrt(sum(i**2 for i in harmonics.values()))
        return {'i1': i1, 'harmonics': harmonics, 'i_rms': rms(i1, harmonics), 'k': k_factor(i1, harmonics),
                'thd_percent': distortion/i1*100 if i1 > 0 else None}

    def view(self, ekey):
        """The values of one element as the rules read them (``h``)"""
        return HarmonicView(self, ekey)


def rating_mva(element):
    fields = element.fields
    return fields['sn_mva']['value'] if 'sn_mva' in fields else fields['sn_hv_mva']['value']


class HarmonicView:
    """Harmonic values of one element, read in rule expressions as ``h``"""

    def __init__(self, harmonics, ekey):
        self.harmonics = harmonics
        self.ekey = ekey

    def get(self, name):
        if name == 'applies':
            return bool(self.harmonics.loads()) and bool(self.harmonics.loads_of(self.ekey))
        if name == 'pec_r':
            percent = self.harmonics.network.base_elements[self.ekey].fields['pec_r_percent']['value']
            if not percent > 0:
                raise MissingData('winding eddy loss PEC-R of a transformer without a K-factor rating')
            return percent/100
        return (self.harmonics.values(self.ekey) or {}).get({'k_load': 'k', 'i_rms': 'i_rms'}[name])


def harmonic_view_attribute(obj, name):
    """Attribute resolver of :class:`HarmonicView` for rule expressions"""
    if name in ('applies', 'pec_r', 'k_load', 'i_rms'):
        return obj.get(name)
    raise ExpressionError('Unknown harmonic value %r' % name)


TOOLTIP_K = 'K-factor of the load current at the largest loading, in per unit of the rated current (UL 1561).'
TOOLTIP_THD = 'Harmonic currents of the loads below, added in phase, as a part of the fundamental current.'
TOOLTIP_PERMISSIBLE = 'Largest rms current this transformer carries with these harmonics (IEEE C57.110).'


def write_element_results(harmonics):
    """Add the K-factor and the distortion of the load current to the
    transformers that feed loads with harmonic currents"""
    from ..core.fields import get_field_dict
    for ekey, element in harmonics.network.base_elements.items():
        if element.code != 'element_transformer':
            continue
        try:
            values = harmonics.values(ekey)
        except MissingData:
            values = None
        if values is None:
            continue
        res = element.res_fields
        res['k_load'] = get_field_dict('float', 'K-factor of the load', '', values['k'], decimal=2, tooltip=TOOLTIP_K)
        if values['thd_percent'] is not None:
            res['thd_i_percent'] = get_field_dict('float', 'THDi', '%', values['thd_percent'], decimal=1,
                                                  tooltip=TOOLTIP_THD)
        pec_r = element.fields['pec_r_percent']['value']
        if element.fields['k_factor_rated']['value'] <= 1 and pec_r > 0 and values['i_rms'] > 0:
            permissible = permissible_loading(values['i1'], values['harmonics'], pec_r/100)*100
            res['i_harm_perm_percent'] = get_field_dict('float', 'Permissible loading with harmonics', '%', permissible,
                                                        decimal=1, tooltip=TOOLTIP_PERMISSIBLE)
