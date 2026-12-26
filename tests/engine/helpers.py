"""Helpers shared by the engine tests"""

from gelectrical.core import constants
from gelectrical.model.powerengine.translation import translate


def pandapower_values(element, mode=constants.POWER_MODEL_POWERFLOW):
    """What pandapower is given for an element, in the network of ``mode``"""
    (data,) = element.equipment()
    return translate(data, mode)[1]
