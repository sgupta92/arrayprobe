# SPDX-License-Identifier: BSD-3-Clause
"""Per-second counts of the particle-provenance flags in a processed file.

Read-only. The flag names and masks come from the variable's own ``flag_meanings`` and
``flag_masks`` attributes, so a file with a different layout is read as it describes itself.
"""

from __future__ import annotations

import os

import numpy as np

from .particle_provenance import VARIABLE_NAME

#: The per-particle clock sizeDist bins on.
TIME_VARIABLE = "Time"


def per_second(proc_path: str | os.PathLike[str]) -> dict[str, np.ndarray]:
    """Count, for each second, the particles that carry each provenance flag.

    Returns ``{"second": ..., <flag token>: ...}`` with one entry per second that holds at
    least one particle, in ascending order, and one count array per ``flag_meanings`` token
    of the file's ``particle_provenance`` variable.

    The seconds come from the per-particle ``Time`` variable, the one
    ``sizedist.py`` reads for every probe type except probetype 1
    (``sizedist.py:1583-1585``; probetype 1 reads ``particle_time`` at ``:1583``, which is
    all zero in v3.5 2D-S products and is not used here). ``Time`` is the image record's time
    of day as HHMMSS and is converted to seconds of day as ``h*3600 + m*60 + s``. No midnight
    correction is applied, so a file crossing midnight reports the post-midnight seconds
    as small values.

    ``flag_masks`` is stored as int8; it is compared as uint8 so that the top bit is 128,
    not -128. Raises ``KeyError`` naming the variable when ``particle_provenance`` or
    ``Time`` is absent from the file.
    """
    import netCDF4

    with netCDF4.Dataset(os.fspath(proc_path), "r") as ds:
        for name in (VARIABLE_NAME, TIME_VARIABLE):
            if name not in ds.variables:
                raise KeyError(
                    f"{os.fspath(proc_path)!r} has no variable {name!r}; "
                    "it was written without particle provenance"
                    if name == VARIABLE_NAME
                    else f"{os.fspath(proc_path)!r} has no variable {name!r}"
                )
        prov_var = ds.variables[VARIABLE_NAME]
        time_var = ds.variables[TIME_VARIABLE]
        prov_var.set_auto_maskandscale(False)
        time_var.set_auto_maskandscale(False)
        prov = np.asarray(prov_var[:]).reshape(-1).astype(np.int8).view(np.uint8)
        hhmmss = np.asarray(time_var[:]).reshape(-1).astype(np.int64)
        masks = np.asarray(prov_var.getncattr("flag_masks")).reshape(-1)
        meanings = str(prov_var.getncattr("flag_meanings")).split()

    masks_u = masks.astype(np.int8).view(np.uint8)
    if len(masks_u) != len(meanings):
        raise ValueError(
            f"flag_masks has {len(masks_u)} entries but flag_meanings has {len(meanings)}"
        )
    secs = (hhmmss // 10000) * 3600 + ((hhmmss // 100) % 100) * 60 + hhmmss % 100
    uniq, inverse = np.unique(secs, return_inverse=True)
    out: dict[str, np.ndarray] = {"second": uniq}
    for token, mask in zip(meanings, masks_u, strict=True):
        hit = (prov & mask) != 0
        out[token] = np.bincount(inverse, weights=hit, minlength=len(uniq)).astype(np.int64)
    return out
