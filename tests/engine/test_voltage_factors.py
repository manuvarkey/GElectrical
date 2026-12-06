"""IEC 60909 voltage factors of the line-to-ground calculation (ADR 0033)

The line-to-ground short circuit current is recalculated in
``PandaPowerModel.run_linetoground_sccalc`` (earthing resistance). Its
voltage factors must be the ones pandapower uses for the three-phase
calculation (IEC 60909-0:2016 Table 1).
"""

import numpy as np
import pytest
from pandapower.build_bus import _add_c_to_ppc
from pandapower.pypower.idx_bus import BASE_KV
from pandapower.pypower.idx_bus_sc import C_MAX, C_MIN

from gelectrical.model.pandapower import voltage_factors

VOLTAGES_KV = (0.23, 0.4, 0.415, 0.433, 0.999, 1.0, 3.3, 11, 33, 110)


def pandapower_factors(lv_tol_percent):
    ppc = {'bus': np.zeros((len(VOLTAGES_KV), max(BASE_KV, C_MAX, C_MIN) + 1))}
    ppc['bus'][:, BASE_KV] = VOLTAGES_KV
    _add_c_to_ppc({'_options': {'lv_tol_percent': lv_tol_percent}}, ppc)
    return [(c_max, c_min) for c_max, c_min in ppc['bus'][:, [C_MAX, C_MIN]]]


@pytest.mark.parametrize('lv_tol_percent', [6, 10])
def test_factors_match_pandapower(lv_tol_percent):
    expected = pandapower_factors(lv_tol_percent)
    actual = [voltage_factors(vn_kv, lv_tol_percent) for vn_kv in VOLTAGES_KV]
    assert np.allclose(actual, expected)


def test_table_values():
    assert voltage_factors(0.415, 6) == (1.05, 0.95)
    assert voltage_factors(0.415, 10) == (1.1, 0.9)
    assert voltage_factors(11, 6) == (1.1, 1.0)


def test_unsupported_tolerance():
    with pytest.raises(ValueError):
        voltage_factors(0.415, 8)
