# SPDX-License-Identifier: BSD-3-Clause
"""Per-particle provenance bit layout for the v3.5 engine's proc file.

Pure constants and helpers, no I/O. ``particle_provenance`` is a netCDF
``byte`` variable on the proc file's per-particle ``time`` dimension whose
bits record which decision path a particle took in image processing; read it
together with ``image_auto_reject`` for the verdict. Not written by engine
3.1.4. A layout change bumps ``LAYOUT_VERSION`` (and so the stamp).
"""
from __future__ import annotations

from collections.abc import Iterable

import numpy as np

LAYOUT_VERSION = 1
STAMP_ON = f"on:v{LAYOUT_VERSION}"
STAMP_OFF = "off"
VARIABLE_NAME = "particle_provenance"

STRAY_PIXEL_CORRECTION_RAN = 1
STRAY_PIXELS_REMOVED = 2
HOLLOW_SIZE_RULE_OVERRODE = 4
ACCEPTED_BY_ZERO_AREA_FALLTHROUGH = 8
ACCEPTED_BY_HOLLOW_SMALL_HOLE = 16
HOLLOW_SIDE_RECOMPUTE_RAN = 32

#: (mask, flag_meanings token), in bit order. Bit 6 (64) is reserved.
FLAGS: tuple[tuple[int, str], ...] = (
    (STRAY_PIXEL_CORRECTION_RAN, "stray_pixel_correction_ran"),
    (STRAY_PIXELS_REMOVED, "stray_pixels_removed"),
    (HOLLOW_SIZE_RULE_OVERRODE, "hollow_size_rule_overrode"),
    (ACCEPTED_BY_ZERO_AREA_FALLTHROUGH, "accepted_by_zero_area_fallthrough"),
    (ACCEPTED_BY_HOLLOW_SMALL_HOLE, "accepted_by_hollow_small_hole"),
    (HOLLOW_SIDE_RECOMPUTE_RAN, "hollow_side_recompute_ran"),
)
MASKS: tuple[int, ...] = tuple(m for m, _ in FLAGS)
MEANINGS: tuple[str, ...] = tuple(t for _, t in FLAGS)

LONG_NAME = "decision path taken for this particle in image processing"
COMMENT = ("Bit flags; combine with image_auto_reject for the verdict. "
           "Not written by engine 3.1.4.")


def variable_spec() -> dict[str, object]:
    """The variable's netCDF type, dimension and attributes (CF 1.x section 3.5)."""
    return {
        "name": VARIABLE_NAME,
        "dtype": "i1",
        "dimensions": ("time",),
        "attributes": {
            "long_name": LONG_NAME,
            "flag_masks": np.array(MASKS, dtype=np.int8),
            "flag_meanings": " ".join(MEANINGS),
            "comment": COMMENT,
            "Units": "--",
            "Description": LONG_NAME,
        },
    }


def encode(names: Iterable[str]) -> int:
    """Byte value for a set of flag tokens; an unknown token raises ``KeyError``."""
    lookup = dict(zip(MEANINGS, MASKS, strict=True))
    value = 0
    for name in names:
        value |= lookup[name]
    return value


def decode(value: int) -> list[str]:
    """Flag tokens set in ``value`` (bit order); bits outside the layout raise ``ValueError``."""
    v = int(value) & 0xFF
    known = 0
    for m in MASKS:
        known |= m
    if v & ~known:
        raise ValueError(f"bits {v & ~known:#x} are not in layout v{LAYOUT_VERSION}")
    return [t for m, t in FLAGS if v & m]
