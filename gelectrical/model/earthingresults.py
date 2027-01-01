#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# earthingresults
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

"""Results of the earthing calculations (ADR 0037 to 0039, 0062, 0064).

The one place that knows the result codes, captions and tooltips of the
earthing results. Nothing is calculated here, except the ratio r = IE / 3I0.
The values come from :class:`earthing.EarthingModel`,
:class:`itfaults.ItFaults` and :class:`hvfaultchecks.HvFaultStudy`.

The results are written to two places: the elements (``res_fields``), and the
node results, which are shown on the node elements. The inspector lists the
results in the order in which they are written, so do not change the order
without a reason.
"""

from ..core import constants
from ..core.fields import get_field_dict

# Tooltips of the earthing results. Captions are the symbols of the
# standards (IEC 61936-1, IEC 60364-4-44); the tooltip says in plain words
# what the value is. HV: above 1 kV, LV: up to 1 kV.
TOOLTIP_UE = 'Voltage of the earth electrode here against remote earth, for an earth fault at this node.'
TOOLTIP_IE = 'Part of the earth fault current at this node that flows into the earth electrode here.'
TOOLTIP_UE_RECEIVED = 'Highest voltage of the earth electrode here, for an earth fault at another node of the same voltage.'
TOOLTIP_UTP = 'Permissible touch voltage for the time the HV earth fault lasts.'
TOOLTIP_R = 'Reduction factor r: share of the earth fault current at this node that flows into the earth here.'
TOOLTIP_UE_LIMIT = 'Highest UE that needs no touch voltage measures: UTp for the time the fault here lasts.'
TOOLTIP_U12_LIMIT = ('Highest permissible U1 or U2 here (U0: LV line to earth voltage).\n'
                     'Fault up to 5 s: U0 + 1200 V\n'
                     'Fault over 5 s: U0 + 250 V')
# Fault duration tF (ADR 0064). A permissible voltage depends on how long the
# fault lasts, so each one is shown with its time and where that time comes from.
TOOLTIP_TF_UE = 'How long the earth fault at this node lasts: the time UE permissible is read for.'
TOOLTIP_TF_UE_BASIS = 'Which fault and which protective device give the time tF (UE permissible).'
TOOLTIP_TF_UTP = 'How long the HV earth fault used for UTp here lasts: the time UTp is read for.'
TOOLTIP_TF_UTP_BASIS = 'Which HV fault and which protective device give the time tF (UTp).'
TOOLTIP_TF_U12 = 'How long the HV earth fault used for U1/U2 permissible here lasts: the time the limit is read for.'
TOOLTIP_TF_U12_BASIS = 'Which HV fault and which protective device give the time tF (U1/U2 permissible).'
# Fault from a phase onto a return conductor that is connected at the source end
# only (ADR 0046). The largest and smallest current each have their own tooltip.
TOOLTIP_RETURN_FAULT_MAX = ('Fault current for a phase touching the return conductor (armour, screens) at the far end '
                            'of the cable, maximum case. The conductor is earthed at the source end only.')
TOOLTIP_RETURN_FAULT_MIN = ('Fault current for a phase touching the return conductor (armour, screens) at the far end '
                            'of the cable, minimum case, used for the disconnection check. The conductor is earthed '
                            'at the source end only.')
TOOLTIP_UF_BOARD = 'Voltage on the metal enclosures of LV equipment here, for the worst HV earth fault.'
TOOLTIP_U1_BOARD = ('Voltage between live parts and enclosure of the LV equipment here, in the substation, for the '
                    'worst HV earth fault: the rise of the neutral against the enclosures, plus U0.')
TOOLTIP_U2_BOARD = ('Voltage between live parts and enclosure of the LV equipment here, for the worst HV earth fault: '
                    'the rise of the neutral against the enclosures, plus U0.')
TOOLTIP_HV_SHARE = ('Part of an LV earth fault current that the HV protection sees, after the voltage ratio.\n'
                    '<i>Dyn, Yzn</i>: 0.577\n'
                    '<i>Yyn</i>: 0.667\n'
                    '<i>YNyn</i>: 1')


def write_node_results(node_results, earthing, it_faults):
    """Add the earthing values to the node results: UE, IE and r of the HV
    earths, and the second fault current of the IT nodes.

    Call this before the node results are copied to the elements."""
    # Step 1: HV earths. LV nodes are left out (ADR 0062), as an LV earth is
    # checked by other rules (RA and the touch voltage).
    for node, result in earthing.earth_potentials.items():
        vn_kv = earthing.node_voltage(node)
        if vn_kv is None or vn_kv <= constants.LV_LIMIT_KV:
            continue
        res = node_results[node]
        # A UE of 0 is shown too. It means that the whole fault current returns
        # through metallic conductors and none through the earth.
        if result['epr_v'] is not None:
            res['epr_v'] = get_field_dict('float', 'UE', 'V', result['epr_v'], decimal=0, tooltip=TOOLTIP_UE)
            res['i_e_ka'] = get_field_dict('float', 'IE', 'kA', result['i_e_ka'], decimal=3, tooltip=TOOLTIP_IE)
            # Reduction factor r = IE / 3I0: the share of the fault
            # current that flows into the earth here (IEC 61936-1)
            if result['i_k1_ka']:
                res['r_reduction'] = get_field_dict('float', 'r', '', result['i_e_ka']/result['i_k1_ka'],
                                                    decimal=3, tooltip=TOOLTIP_R)
        # UE for faults at other nodes, if there are such faults
        if result['epr_received_v'] is not None:
            res['epr_received_v'] = get_field_dict('float', 'UE (other faults, max)', 'V', result['epr_received_v'],
                                                   decimal=0, tooltip=TOOLTIP_UE_RECEIVED)
    # Step 2: the second fault at the IT nodes
    for node, fault in it_faults.second.items():
        res = node_results.setdefault(node, dict())
        # No current where the exposed parts are connected to no earth
        if fault['i_ka'] is not None:
            res['ikss_ka_2nd_min'] = get_field_dict('float', 'Isc (IT 2nd fault, min)', 'kA', fault['i_ka'], decimal=2)
        res['it_exposed_parts'] = get_field_dict(
            'str', 'IT exposed parts', '', 'Not connected to earth' if fault['i_ka'] is None else
            'Interconnected' if fault['interconnected'] else 'In groups')


def write_element_results(node_results, earthing, it_faults, hv_faults):
    """Add the earthing results to the elements.

    Every element gets its earthing system. Lines and loads also get their
    disconnection time limit, and IT busbars the result of the first fault. The
    voltages of HV earth faults are written to the elements and to the node
    results."""
    net = earthing.network

    # Step 1: system of every element, time limit of lines and loads
    for ekey, element in net.base_elements.items():
        if element.code in constants.NON_ELEMENT_CODES or earthing.element_node(ekey) is None:
            continue
        res = element.res_fields
        res['earthing_system'] = get_field_dict('str', 'Earthing system', '', earthing.system_label(ekey))
        if element.code in constants.LINE_ELEMENT_CODES + constants.LOAD_ELEMENT_CODES:
            limit, basis = earthing.disconnection_limit(ekey, earthing.node_voltage(earthing.element_node(ekey)))
            res['disc_time_limit'] = get_field_dict('float', 'Disconnection time limit', 's', limit)
            res['disc_time_basis'] = get_field_dict('str', 'Disconnection time limit basis', '', basis)
        # Fault from a phase onto a return conductor that is connected at the
        # source end only (ADR 0046). The disconnection check uses it.
        if ekey in earthing.line_faults:
            i_max, i_min = earthing.line_faults[ekey]
            res['ikss_ka_1ph_ret_max'] = get_field_dict('float', 'Isc (L-G onto return conductor, max)', 'kA',
                                                        i_max, decimal=2, tooltip=TOOLTIP_RETURN_FAULT_MAX)
            res['ikss_ka_1ph_ret_min'] = get_field_dict('float', 'Isc (L-G onto return conductor, min)', 'kA',
                                                        i_min, decimal=2, tooltip=TOOLTIP_RETURN_FAULT_MIN)

    # Step 2: IT first fault at the IT check points
    for ekey, result in it_faults.first.items():
        res = net.base_elements[ekey].res_fields
        res['it_c_total_uf'] = get_field_dict('float', 'IT: capacitance to earth', 'µF', round(result['c_total_uf'], 6))
        if result['id_a'] is not None:
            res['it_id_a'] = get_field_dict('float', 'IT: first fault current Id', 'A', round(result['id_a'], 6))
            res['it_u_touch_v'] = get_field_dict('float', 'IT: touch voltage RA x Id', 'V', round(result['u_touch_v'], 6))
        else:
            res['it_id_a'] = get_field_dict('str', 'IT: first fault current Id', 'A', 'Not verifiable')

    # Step 3: voltages of HV earth faults (ADR 0045, ADR 0062)
    write_hv_fault_results(node_results, net, hv_faults)

    # Step 4: the part of an LV earth fault current that flows on the HV side of
    # each two-winding transformer
    for ekey, element in net.base_elements.items():
        nodes = net.element_nodes(ekey)
        if element.code == 'element_transformer' and len(nodes) == 2 and nodes[1] in earthing.hv_side_factors:
            element.res_fields['lg_hv_factor'] = get_field_dict(
                'float', 'L-G fault current share on HV side', '', earthing.hv_side_factors[nodes[1]], decimal=3,
                tooltip=TOOLTIP_HV_SHARE)


def write_hv_fault_results(node_results, net, hv_faults):
    """Write the voltages of HV earth faults and their limits (ADR 0062, ADR
    0064):

    * HV nodes: the limit of UE (rule E-14).
    * LV nodes inside the substation: U1 and its limit (E-22).
    * LV busbars elsewhere: Uf and its limit UTp (E-15), U2 and its limit
      (E-22).

    Each limit is written with the fault duration tF it is read for, and with the
    fault and device that give this time. The values are written to the busbars at
    the node and to the node results."""
    busbars = net.topology.busbars_by_node()

    def put(gnode, ekeys, code, field):
        # Write one result to the busbars and to the node
        for ekey in ekeys:
            net.base_elements[ekey].res_fields[code] = dict(field)
        if gnode in node_results:
            node_results[gnode][code] = dict(field)

    def put_time(gnode, ekeys, code, caption, check, tooltips):
        # Write the fault duration tF of a limit, and which fault and device
        # give it
        put(gnode, ekeys, code + '_t_s', get_field_dict('float', 'tF (%s)' % caption, 's', check.t_f,
                                                        decimal=2, tooltip=tooltips[0]))
        put(gnode, ekeys, code + '_basis', get_field_dict('str', 'tF basis (%s)' % caption, '', check.basis,
                                                          tooltip=tooltips[1]))

    # Step 1: UE permissible on the HV nodes that show UE
    for gnode, (check, _ekey) in hv_faults.hv_earths.items():
        ekeys = busbars.get(gnode, [])
        put(gnode, ekeys, 'ue_limit_v',
            get_field_dict('float', 'UE permissible', 'V', check.limit, decimal=0, tooltip=TOOLTIP_UE_LIMIT))
        put_time(gnode, ekeys, 'ue_limit', 'UE permissible', check, (TOOLTIP_TF_UE, TOOLTIP_TF_UE_BASIS))
    # Step 2: the LV nodes, with U1 inside the substation, and Uf, UTp and U2
    # elsewhere
    for ekey, gnode, inside, uf, us in hv_faults.boards:
        ekeys = busbars.get(gnode, [ekey] if ekey is not None else [])
        if inside:
            put(gnode, ekeys, 'u1_v', get_field_dict('float', 'U1', 'V', us.value, decimal=0,
                                                     tooltip=TOOLTIP_U1_BOARD))
        else:
            put(gnode, ekeys, 'uf_v', get_field_dict('float', 'Uf', 'V', uf.value, decimal=0,
                                                     tooltip=TOOLTIP_UF_BOARD))
            put(gnode, ekeys, 'u_tp_v', get_field_dict('float', 'UTp', 'V', uf.limit, decimal=0,
                                                       tooltip=TOOLTIP_UTP))
            put_time(gnode, ekeys, 'u_tp', 'UTp', uf, (TOOLTIP_TF_UTP, TOOLTIP_TF_UTP_BASIS))
            put(gnode, ekeys, 'u2_v', get_field_dict('float', 'U2', 'V', us.value, decimal=0,
                                                     tooltip=TOOLTIP_U2_BOARD))
        put(gnode, ekeys, 'u12_limit_v', get_field_dict('float', 'U1/U2 permissible', 'V', us.limit, decimal=0,
                                                        tooltip=TOOLTIP_U12_LIMIT))
        put_time(gnode, ekeys, 'u12_limit', 'U1/U2 permissible', us, (TOOLTIP_TF_U12, TOOLTIP_TF_U12_BASIS))
