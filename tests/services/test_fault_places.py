"""Places of an earth fault and grid earthing (ADR 0066), end to end.

The network: an 11 kV grid G1 with its neutral earth RB, the grid bus B1,
a screened cable W1 to the HV node B2 of transformer T1 (substation earth RE,
linked LV neutral), and an LV feeder behind it.

Expected values come from hand calculations: the grid's Z1 and Z0 from its
data, the screen's self impedance Z_ss from its section (the input of the
return path model, not its output), and series and parallel resistances.

* Grid fault place: a fault at the grid bus returns through the return layer
  at the bus: Ik1 = sqrt(3)*c*Un/|2*Z1 + Z0 + 3*Z_RE|.
* Grid earthing: the return layer at the grid bus is always on the grid's
  neutral earth, so the declared system does not change any fault current.
* Open-end place: a fault onto a screen connected at the grid bus only
  returns through metal to the grid neutral, without RB.
"""

import math
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'baseline'))

from build_earthing_project import Builder, cable, mcb  # noqa: E402

TREFOIL = 'UG cable - \n1 core with screen\nTrefoil'
F = 50
RHO = 100
RE = 1.0   # substation earth of T1
RB = 0.5   # grid neutral earth
RA = 2.0   # electrode of the grid busbar B1 on a network of its own
C_MAX, C_MIN = 1.1, 1.0   # voltage factors above 1 kV (IEC 60909-0)

# The old code gives other values for these cases; ADR 0066 changes them


def _project(tmp_path, screen='Connected at both ends', system='Default', neutral='Electrode', bus_electrode=None):
    """Build the network. ``screen`` is the return conductor option of W1.
    ``bus_electrode`` puts the exposed parts of B1 on an electrode of their
    own (``'own'``, RA) or on the grid's neutral earth network (``'grid'``)."""
    from modern.backend.runtime import Runtime
    from modern.backend.services.settings import SettingsStore
    from gelectrical import persistence, undo
    from gelectrical.model.project import ProjectModel

    tmp_path.mkdir(parents=True, exist_ok=True)
    runtime = Runtime(emit=lambda event: None, settings=SettingsStore(str(tmp_path), persist=False))
    try:
        runtime.call('project.new')
        b = Builder(runtime)
        grid = dict(ref='G1', neutral_earthing=neutral, earthing_system=system)
        if neutral == 'Electrode':
            grid['rb_ohm'] = RB
        busbar = dict(ref='B1', n_btm=1)
        if bus_electrode == 'own':
            busbar.update(earth_electrode='Local electrode', r_electrode=RA)
        _point, uids = b.chain((96, 40), [
            ('element_grid', grid),
            ('element_busbar', busbar),
            ('element_line_custom', dict(ref='W1', laying_type=TREFOIL, conductor_material='Copper',
                                         conductor_cross_section=240, dims_dia=18.4, dims_d=0.045,
                                         screen_dia=42, screen_cross_section=25, return_conductor=screen,
                                         length_km=2)),
            ('element_busbar', dict(ref='B2', n_btm=1)),
            ('element_transformer', dict(ref='T1', earthing_system='TN-S', re_earth='Electrode', re_ohm=RE)),
            ('element_busbar', dict(ref='B3', n_btm=1)),
            mcb('Q1', 63, poles='TPN'),
            cable('W2', 16, cpe='As an additional core\nin cable/ conduit', cpe_cross_section=16),
            ('element_busbar', dict(ref='B4', n_btm=1)),
            mcb('Q2', 16),
            ('element_load', dict(ref='X1', sn_kva=5)),
        ])
        if bus_electrode == 'grid':
            # The busbar's exposed parts on the network of the grid neutral
            listed = runtime.call('earthnetworks.get')
            rb_uid = next(item['uid'] for item in listed
                          if item['name'].startswith('RB G1') and item['r_earth'] == RB)
            runtime.call('drawing.set_fields', {'uids': [uids[1]], 'values': {'earth_network': rb_uid}})
        sim = {'run_powerflow': True, 'run_sc_sym': True, 'run_sc_gf': True}
        runtime.call('project.set_settings', {'values': {'Simulation': sim}})
        path = str(tmp_path / 'places.gepro')
        runtime.call('project.save_as', {'path': path})
    finally:
        runtime.close()
    model = ProjectModel(stack=undo.Stack())
    persistence.load_project(model, path)
    return model


def _run(model):
    from gelectrical.analysis import pipeline
    pipeline.run_analysis(model)
    pipeline.run_rules_check(model)
    network = model.networkmodel
    refs = {e.fields['ref']['value']: k for k, e in network.base_elements.items() if 'ref' in e.fields}

    def node(ref):
        return model.results.node_results[network.element_nodes(refs[ref])[0]]
    return network, refs, node


def _grid_impedances(network, refs, case):
    """Z1 and Z0 of the grid (Ohm) from its data, for the maximum or the
    minimum case (IEC 60909-0: Z = c*Un^2/Sk'')"""
    g = network.base_elements[refs['G1']].fields
    suffix = '_max' if case == 'max' else '_min'
    c = C_MAX if case == 'max' else C_MIN
    u_n = g['vn_kv']['value']*1000
    z_1 = c*u_n**2/(g['s_sc' + suffix + '_mva']['value']*1e6)
    x_1 = z_1/math.sqrt(1 + g['rx' + suffix]['value']**2)
    x_0 = g['x0x' + suffix]['value']*x_1
    return complex(g['rx' + suffix]['value']*x_1, x_1), complex(g['r0x0' + suffix]['value']*x_0, x_0), c, u_n


def _grid_fault_ka(network, refs, z_re, case='max'):
    """Ik1 (kA) of a fault at the grid bus through the return impedance z_re"""
    z1, z0, c, u_n = _grid_impedances(network, refs, case)
    return math.sqrt(3)*c*u_n/abs(2*z1 + z0 + 3*z_re)/1000


def _screen_z_ss(network, refs, case):
    """Self impedance of W1's screen with earth return (Ohm)"""
    from gelectrical.model.zonesolver import line_section
    return line_section(network.base_elements[refs['W1']], F, RHO, case).z_ss


def _parallel(*values):
    return 1/sum(1/v for v in values)


# Grid fault place

@pytest.mark.parametrize('system', ['Default', 'TT'])
def test_grid_bus_without_outgoing_screen_returns_through_rb(tmp_path, system):
    """No conductor leaves the bus connected: Z_RE = RB, as in ADR 0060, for
    a TN and a TT grid"""
    network, refs, node = _run(_project(tmp_path, screen='Not connected', system=system))
    b1 = node('B1')
    for case in ('max', 'min'):
        assert b1['ikss_ka_1ph_' + case]['value'] == pytest.approx(_grid_fault_ka(network, refs, RB, case), rel=1e-6)
    i_k1 = _grid_fault_ka(network, refs, RB)
    assert b1['epr_v']['value'] == pytest.approx(i_k1*1000*RB, rel=1e-6)
    assert b1['i_e_ka']['value'] == pytest.approx(i_k1, rel=1e-6)


def test_bus_electrode_on_its_own_network_is_in_parallel(tmp_path):
    """A busbar electrode RA on another network than the grid neutral:
    Z_RE = RB in parallel with RA"""
    network, refs, node = _run(_project(tmp_path, screen='Not connected', bus_electrode='own'))
    z_re = _parallel(RB, RA)
    i_k1 = _grid_fault_ka(network, refs, z_re)
    assert node('B1')['ikss_ka_1ph_max']['value'] == pytest.approx(i_k1, rel=1e-6)
    assert node('B1')['epr_v']['value'] == pytest.approx(i_k1*1000*z_re, rel=1e-6)


def test_bus_electrode_on_the_grid_network_counts_once(tmp_path):
    """The busbar on the same earth network as the grid neutral: one body of
    earth, Z_RE = RB (before ADR 0066 it was counted twice: RB/2)"""
    network, refs, node = _run(_project(tmp_path, screen='Not connected', bus_electrode='grid'))
    i_k1 = _grid_fault_ka(network, refs, RB)
    assert node('B1')['ikss_ka_1ph_max']['value'] == pytest.approx(i_k1, rel=1e-6)
    assert node('B1')['epr_v']['value'] == pytest.approx(i_k1*1000*RB, rel=1e-6)


@pytest.mark.parametrize('system', ['Default', 'TT'])
def test_outgoing_screen_shares_the_grid_bus_fault(tmp_path, system):
    """W1's screen connected at both ends joins the bus to T1's substation
    earth RE: Z_RE = RB in parallel with (Z_ss + RE). UE at the bus goes
    down and Ik1 goes up (backlog C63)"""
    network, refs, node = _run(_project(tmp_path, system=system))
    b1 = node('B1')
    for case in ('max', 'min'):
        z_re = _parallel(RB, _screen_z_ss(network, refs, case) + RE)
        assert b1['ikss_ka_1ph_' + case]['value'] == pytest.approx(_grid_fault_ka(network, refs, z_re, case),
                                                                   rel=1e-6)
    z_re = _parallel(RB, _screen_z_ss(network, refs, 'max') + RE)
    i_k1 = _grid_fault_ka(network, refs, z_re)
    assert b1['epr_v']['value'] == pytest.approx(i_k1*1000*abs(z_re), rel=1e-6)
    # Only the share through RB is earth current at the bus
    assert b1['i_e_ka']['value'] == pytest.approx(i_k1*abs(z_re)/RB, rel=1e-6)
    assert b1['epr_v']['value'] < i_k1*1000*RB


def test_isolated_grid_neutral_drives_no_earth_fault_current(tmp_path):
    """An isolated grid neutral has no earth connection: no fault current
    at the grid bus (the first fault of an IT system)"""
    network, refs, node = _run(_project(tmp_path, neutral='Isolated'))
    assert node('B1')['ikss_ka_1ph_max']['value'] == 0


# Grid earthing: the declared system sets no connection

def test_declared_grid_system_does_not_change_fault_currents(tmp_path):
    """The return layer at the grid bus is on the grid neutral earth for TN
    and TT alike, so every L-G fault current is the same. Before ADR 0066 a
    TT grid's return layer was off RB, so faults at B2 returned through RE,
    the earth and RB"""
    results = {}
    for system in ('TN-S', 'TT'):
        network, refs, node = _run(_project(tmp_path / system, system=system))
        results[system] = {ref: (node(ref)['ikss_ka_1ph_max']['value'], node(ref)['ikss_ka_1ph_min']['value'])
                           for ref in ('B1', 'B2', 'B3', 'B4')}
    for ref, values in results['TN-S'].items():
        assert results['TT'][ref] == pytest.approx(values, rel=1e-12), ref


# Open-end place

def test_screen_open_at_far_end_from_the_grid_bus_has_no_rb_in_the_loop(tmp_path):
    """W1's screen connected at the grid bus only: a phase touching it at
    the far end returns on the screen to the substation earth bar, where the
    grid neutral is, through metal. The loop is the grid's loop plus W1's
    metallic loop; RB is not in it (the old closed form added it)"""
    network, refs, _node = _run(_project(tmp_path, screen='Connected at source end only'))
    w1 = network.base_elements[refs['W1']]
    faults = network.project.analysis.earthing.line_faults[refs['W1']]
    for index, case in enumerate(('max', 'min')):
        z1, z0, c, u_n = _grid_impedances(network, refs, case)
        loop = (2*z1 + z0)/3 + w1.metallic_loop_impedance(case)
        assert faults[index] == pytest.approx(c*u_n/math.sqrt(3)/abs(loop)/1000, rel=1e-6), case


# A return path that cannot be solved (ADR 0066 section 3)

def test_unsolved_return_path_gives_no_earth_fault_value(tmp_path, monkeypatch):
    """When the return path of the LV zone cannot be solved, its nodes get no
    L-G fault current and the reason in *L-G return path*. No estimate takes
    its place. The disconnection check of W2 must not pass on the L-L fault
    alone: Ik min of Q1 is not known, and the rule is not checked."""
    from gelectrical.analysis import pipeline
    from gelectrical.model import earthvoltages
    from gelectrical.model.ruleinfo import MissingData
    from gelectrical.model.zonesolver import solver
    model = _project(tmp_path)
    monkeypatch.setattr(solver.ZoneModel, 'solve', lambda self: None)
    network, refs, node = _run(model)
    b4 = node('B4')
    assert b4['lg_return_path']['value'] == earthvoltages.BASIS_UNSOLVED
    assert 'ikss_ka_1ph_min' not in b4 and 'ikss_ka_1ph_max' not in b4
    assert b4['ikss_ka_2ph_min']['value'] > 0
    context = network.project.analysis
    assert context.fault_zones.ik_min(refs['Q1']) is None
    assert context.fault_zones.ik_min(refs['Q2']) is None
    t_s, basis = context.disconnection.time(refs['W2'])
    assert t_s is None and basis == 'Earth fault current not solved: not checked'
    with pytest.raises(MissingData):
        context.disconnection.trip_values(refs['W2'], refs['Q1'])
    # P-01 for W2 has no fault current to compare: it is not checked, and the
    # message names the missing earth fault current
    messages = pipeline.run_rules_check(model)
    status = [category.rsplit(' - ', 1)[1] for category, items in messages.items() for message, _elements in items
              if (message['message'] if isinstance(message, dict) else message).startswith('P-01 ')
              and 'W2' in (message['message'] if isinstance(message, dict) else message).rsplit('Elements: ', 1)[1]]
    assert status == ['Not checked']
    texts = [message['message'] for category, items in messages.items() if category.endswith(' - Not checked')
             for message, _elements in items if message['message'].startswith('P-01 ')]
    assert any('Missing data: earth fault current, which could not be worked out here' in text for text in texts)


def test_rule_groups_get_their_own_severity():
    """The four rules check groups read apart in the message view: Failed is
    an error, Warnings a warning, Not checked information and Passed a
    success (ADR 0065 D3)."""
    from modern.backend.dto import message_list
    results = {'Electrical Rules Check - %s' % group: [({'message': 'X-01 Rule\nElements: W1', 'type': 'error'}, [])]
               for group in ('Failed', 'Warnings', 'Not checked', 'Passed')}
    messages = message_list(results, {}, lambda n: n)
    assert [m['severity'] for m in messages] == ['error', 'warning', 'info', 'success']
