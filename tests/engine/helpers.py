"""Helpers shared by the engine tests"""

from gelectrical.core import constants
from gelectrical.model.powerengine.translation import translate
from gelectrical.model.selectivity import Pair, PairCheck


def pandapower_values(element, mode=constants.POWER_MODEL_POWERFLOW):
    """What pandapower is given for an element, in the network of ``mode``"""
    (data,) = element.equipment()
    return translate(data, mode)[1]


def selectivity_limit(down, up, ik_max_a, ratio=1.0, kappa=None):
    """:meth:`PairCheck.result` of two devices, or None if a trip curve is missing"""
    check = PairCheck.of(Pair(down, up, ratio, kappa), ik_max_a)
    return check.result() if check is not None else None


def status_intervals(down, up, ik_max_a, ratio=1.0, kappa=None):
    """:meth:`PairCheck.intervals` of two devices, empty if a trip curve is missing"""
    check = PairCheck.of(Pair(down, up, ratio, kappa), ik_max_a)
    return check.intervals() if check is not None else []
