#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# logo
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
# Adapted from GEstimator modern/backend/reporting/logo.py at 505d7df
#

"""Validate an embedded logo (ADR 0031; the ``drawing_field_logo`` project
and program field): a small PNG, JPEG, GIF, WebP or static SVG ``data:``
URL. Reports never load files or network resources for it, and projects do
not depend on the author's logo path."""

import base64
import binascii
import re
from xml.etree import ElementTree

MAX_BYTES = 384 * 1024
SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"
SVG_ELEMENTS = set(
    """
svg g defs title desc use image path rect circle ellipse line polyline polygon text tspan
linearGradient radialGradient stop clipPath mask pattern symbol style
""".split()
)
LOCAL_REFERENCE = re.compile(r"#[A-Za-z0-9_.:-]+")
URL = re.compile(r"url\s*\(\s*['\"]?(#[A-Za-z0-9_.:-]+)['\"]?\s*\)", re.I)


def _safe_svg(data):
    """Allow static SVG artwork with local paint references and no external loads."""
    source = data.decode("utf-8-sig")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?(?!xml\s)", source, re.I):
        return False
    root = ElementTree.fromstring(source)
    if root.tag != SVG_NAMESPACE + "svg":
        return False
    for index, node in enumerate(root.iter()):
        tag = node.tag.removeprefix(SVG_NAMESPACE)
        if index >= 4000 or tag not in SVG_ELEMENTS:
            return False
        for key, value in node.attrib.items():
            name = key.rsplit("}", 1)[-1].lower()
            embedded_image = (
                tag == "image"
                and name == "href"
                and value.startswith(
                    (
                        "data:image/png;base64,",
                        "data:image/jpeg;base64,",
                        "data:image/gif;base64,",
                        "data:image/webp;base64,",
                    )
                )
            )
            if embedded_image:
                logo_data(value)
            if (
                name.startswith("on")
                or name == "base"
                or name in ("src", "href")
                and not embedded_image
                and not LOCAL_REFERENCE.fullmatch(value)
            ):
                return False
            if name == "style" or "url" in value.lower():
                if re.search(r"@|\\|url", URL.sub("", value), re.I):
                    return False
        if tag == "style" and re.search(r"@|\\|url", URL.sub("", node.text or ""), re.I):
            return False
    return True


def _normalize_svg(data):
    """Discard vector-editor metadata while retaining validated static artwork.

    SVG editors commonly include a public doctype and foreign metadata. Never
    resolve declarations or entities; the normalized document has neither.
    """
    source = data.decode("utf-8-sig")
    if re.search(r"<!\s*ENTITY|<!DOCTYPE[^>]*\[", source, re.I):
        return data
    source = re.sub(r"<!DOCTYPE[^>]*>", "", source, flags=re.I)
    root = ElementTree.fromstring(source)
    for parent in root.iter():
        for child in list(parent):
            if child.tag == SVG_NAMESPACE + "metadata" or not child.tag.startswith(SVG_NAMESPACE):
                parent.remove(child)
        for key in list(parent.attrib):
            if key.startswith("{") and not key.startswith(
                ("{http://www.w3.org/XML/1998/namespace}", "{http://www.w3.org/1999/xlink}")
            ):
                del parent.attrib[key]
    return ElementTree.tostring(root, encoding="utf-8")


def logo_data(value):
    """Accept a small PNG, JPEG, GIF, WebP or static SVG data URL."""
    if value == "":
        return value
    if not isinstance(value, str) or len(value) > MAX_BYTES * 4 // 3 + 64:
        raise ValueError("Choose a logo up to 384 KiB")
    prefix, separator, encoded = value.partition(",")
    signatures = {
        "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
        "data:image/jpeg;base64": b"\xff\xd8\xff",
        "data:image/gif;base64": (b"GIF87a", b"GIF89a"),
        "data:image/webp;base64": b"RIFF",
    }
    try:
        data = base64.b64decode(encoded, validate=True)
        if separator and 0 < len(data) <= MAX_BYTES:
            if prefix == "data:image/svg+xml;base64":
                if _safe_svg(data):
                    return value
                normalized = _normalize_svg(data)
                if len(normalized) <= MAX_BYTES and _safe_svg(normalized):
                    return prefix + "," + base64.b64encode(normalized).decode("ascii")
            if prefix in signatures and data.startswith(signatures[prefix]):
                if prefix != "data:image/webp;base64" or data[8:12] == b"WEBP":
                    return value
    except (binascii.Error, UnicodeError, ElementTree.ParseError):
        pass
    raise ValueError("Choose a valid PNG, JPEG, GIF, WebP or static SVG report logo")
