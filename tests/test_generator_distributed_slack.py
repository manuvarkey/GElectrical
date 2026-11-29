"""Regression coverage for generator distributed-slack configuration."""

import pandas as pd
import pandapower as pp
import pytest

from gelectrical.elementmodel.generator import Generator
from gelectrical.model.pandapower import _distributed_slack_enabled


def test_generator_exports_slack_configuration():
    generator = Generator()
    generator.fields['slack']['value'] = True
    generator.fields['slack_weight']['value'] = 2.5
    model = generator.get_power_model('G1')[0][2]
    assert model['slack'] is True
    assert model['slack_weight'] == 2.5


def test_distributed_slack_uses_generator_weight():
    net = pp.create_empty_network()
    source_bus = pp.create_bus(net, vn_kv=20.0)
    generator_bus = pp.create_bus(net, vn_kv=20.0)
    pp.create_ext_grid(net, bus=source_bus, vm_pu=1.0)
    pp.create_line_from_parameters(
        net, from_bus=source_bus, to_bus=generator_bus, length_km=1.0,
        r_ohm_per_km=0.1, x_ohm_per_km=0.1, c_nf_per_km=0.0,
        max_i_ka=1.0,
    )
    generator_index = pp.create_gen(
        net, bus=generator_bus, p_mw=0.2, vm_pu=1.0,
        slack=True, slack_weight=3.0,
    )
    pp.create_load(net, bus=generator_bus, p_mw=1.0, q_mvar=0.2)
    pp.runpp(net, calculate_voltage_angles=True, distributed_slack=True)
    generator_share = net.res_gen.at[generator_index, 'p_mw'] - net.gen.at[generator_index, 'p_mw']
    external_grid_share = net.res_ext_grid['p_mw'].sum()
    assert generator_share > 0.0
    assert external_grid_share > 0.0
    assert generator_share / external_grid_share == pytest.approx(3.0, rel=1e-3)


def test_generator_defaults_preserve_single_slack_behavior():
    model = Generator().get_power_model('G1')[0][2]
    assert model['slack'] is False
    assert model['slack_weight'] == 1.0


def test_out_of_service_slack_generator_is_ignored():
    generators = pd.DataFrame({'slack': [True], 'slack_weight': [0.0], 'in_service': [False]})
    assert _distributed_slack_enabled(generators) is False


def test_invalid_active_slack_weight_is_rejected():
    generators = pd.DataFrame({'slack': [True], 'slack_weight': [0.0], 'in_service': [True]})
    with pytest.raises(ValueError, match='positive finite slack weights'):
        _distributed_slack_enabled(generators)
