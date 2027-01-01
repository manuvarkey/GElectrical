# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""What to tell the user about the trip curves that a project holds

* A project keeps a copy of each trip curve, so a correction of the library does not reach
  it. The user is told which devices this concerns, and nothing is changed (ADR 0059).
* A curve that cannot be worked out is not used (``Switch.curve_faults``).
"""

import json

from ..core.database import load_library, parse_number, validate_database_item
from .protectionduty import curve_unknown

CURVE_FIELDS = ('pcurve_l', 'pcurve_g')
# These fields say which device of the library an element is. A device that the user has
# renamed or given another rating is a device of their own, and is not compared
TEXT_FIELDS = ('type', 'subtype', 'prot_curve_type')


def old_curve_message(project):
    """What to tell the user about devices with a curve that differs from the library, or None"""
    refs = devices_with_other_curves(project.all_elements())
    if not refs:
        return None
    return ('The trip curve stored for %s differs from the library, which may have been corrected since. The results '
            'still use the stored curve. To use the curve of the library, choose the device from the library again '
            'and check its settings.' % ', '.join(refs))


def faulty_curve_message(project):
    """What to tell the user about devices whose curve cannot be worked out, or None"""
    refs = sorted({element.fields['ref']['value'] for element in project.all_elements() if _is_faulty(element)})
    if not refs:
        return None
    return ('The trip curve stored for %s has an error and is not used. Checks that need it show Not checked. '
            'Choose the device from the library again, or load a correct curve file.' % ', '.join(refs))


def _is_faulty(element):
    return 'pcurve_l' in element.fields and curve_unknown(element)


def devices_with_other_curves(elements):
    """References of the library devices in ``elements`` whose trip curve is not in the library"""
    libraries = {}
    refs = set()
    for element in elements:
        if 'pcurve_l' not in element.fields or not element.fields['custom']['value'] or _is_faulty(element):
            continue
        path = element.database_path
        if path not in libraries:
            libraries[path] = [item for items in load_library(path).values() for item in items.values()]
        # Two rows can have the same type and rating, such as one breaker in two frame sizes.
        # The curve is up to date if it is that of any of them
        curves = [_library_curves(element, item) for item in libraries[path] if _same_device(element, item)]
        if curves and _stored_curves(element) not in curves:
            refs.add(element.fields['ref']['value'])
    return sorted(refs)


def _same_device(element, item):
    return (all(element.fields[code]['value'] == item[code] for code in TEXT_FIELDS if code in item)
            and element.fields['In']['value'] == parse_number(item['In']))


def _stored_curves(element):
    return [_points(element.fields[code]['value']) for code in CURVE_FIELDS]


def _library_curves(element, item):
    values = validate_database_item(element.fields, item, element.database_path)
    return [_points(values.get(code)) for code in CURVE_FIELDS]


def _points(curve):
    """The curve without the settings of the user, in the form in which a project file stores it"""
    return json.loads(json.dumps(curve['data'])) if curve else None
