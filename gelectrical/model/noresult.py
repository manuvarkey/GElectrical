# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Manu Varkey

"""The error of a calculation that has no result for a reason the user can act on"""


class NoResult(RuntimeError):
    """The calculation stops here. The text is shown to the user, so it says why in plain words and names
    the elements. ``ekeys``: the elements to select in the drawing"""

    def __init__(self, text, ekeys=()):
        super().__init__(text)
        self.ekeys = tuple(sorted(ekeys))
