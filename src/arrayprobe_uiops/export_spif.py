# SPDX-License-Identifier: BSD-3-Clause
"""Write a v3.5 2D-S decode as a SPIF file (Single Particle Image Format).

Opt-in: nothing here runs unless called. Particles come from
``export_oap.particles_from_decode`` unchanged. Layout per
https://graemenott.github.io/SPIF/spif_definition.html (read 2026-12-12):
root -> instrument channel group (``H`` or ``V``) -> ``core`` and ``raw``.

Orientation: ``width`` is pixels across the image (the 128-diode axis),
``height`` is slices; ``image`` holds each image row-major (slice by slice).
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from arrayprobe_uiops.export_oap import N_DIODES, particles_from_decode

UNKNOWN_COMMENT = "not known to arrayprobe; pass a value"

#: 2D-S instrument constants, read from the two engines' own probe tables.
#: Both agree on resolution (10 um), diode count (128) and arm separation
#: (UIOPS v3.5 sizeDist.m:210-212 ``armdst=63.``; SODA-2 soda2_probespecs.pro:949
#: ``armwidth=6.3`` cm). The wavelength is in SODA-2 only (:955 ``0.785e-6`` m).
#: Neither table carries antishatter tips, resolution uncertainty or the array
#: clock rate, so those stay unknown (fill) unless passed.
CONSTANTS_2DS = {"resolution": 10.0, "arm_separation": 63.0, "wavelength": 785.0}
CONSTANTS_SOURCE = ("resolution and arm_separation: UIOPS v3.5 sizeDist.m:210-212 and "
                    "SODA-2 soda2_probespecs.pro:947-949 (they agree); wavelength: "
                    "SODA-2 soda2_probespecs.pro:955")
_FLOAT_FILL = -9999.0
_GROUP = {b"SH": "H", b"SV": "V"}


def write_spif_2ds(decode: str | Path, out: str | Path, *, title: str = "2D-S images",
                   resolution: float = CONSTANTS_2DS["resolution"],
                   wavelength: float | None = CONSTANTS_2DS["wavelength"],
                   arm_separation: float | None = CONSTANTS_2DS["arm_separation"],
                   antishatter_tips: bool | None = None,
                   resolution_err: float | None = None,
                   array_rate: float | None = None) -> int:
    """Write ``decode`` (a v3.5 2D-S S2 decode) to ``out``; return the image count.

    Other probes are refused by ``particles_from_decode``. Resolution, arm
    separation and wavelength default to ``CONSTANTS_2DS``; the constants no
    engine table carries default to None and are written as their fill value.
    """
    import netCDF4

    probe_id, parts = particles_from_decode(decode)
    if not parts:
        raise ValueError(f"{Path(decode).name}: no particles to write")
    times = [_dt.datetime(p.stamp.year, p.stamp.month, p.stamp.day, p.stamp.hour,
                          p.stamp.minute, p.stamp.second, p.stamp.msec * 1000)
             for p in parts]
    t0 = times[0]
    ns = np.array([(t - t0) / _dt.timedelta(microseconds=1) * 1000.0 for t in times])
    heights = np.array([p.shaded.shape[0] for p in parts], dtype=np.uint32)
    flat = np.concatenate([np.asarray(p.shaded, dtype=np.uint8).ravel() for p in parts])
    start = np.concatenate([[0], np.cumsum(heights.astype(np.uint64) * N_DIODES)[:-1]])

    with netCDF4.Dataset(Path(out), "w", format="NETCDF4") as ds:
        ds.Conventions = "SPIF"
        ds.comment = ("The SPIF specification publishes no version number "
                      "(only the template SPIF-n.m), so none is written.")
        ds.title = title
        ds.source = "arrayprobe_uiops.export_spif"
        g = ds.createGroup(_GROUP[probe_id])
        g.instrument_name = "2DS"
        g.instrument_channel = _GROUP[probe_id]
        g.raw_filenames = Path(decode).name
        g.comment = "Default instrument constants from " + CONSTANTS_SOURCE
        g.createDimension("pixel", None)
        g.createDimension("bit", 2)
        v = g.createVariable("value", "i4", ("bit",))
        v.long_name = "Value of shadow level in image array"
        v.ancillary_variables = "shadow"
        v[:] = [0, 1]
        s = g.createVariable("shadow", "f4", ("bit",))
        s.long_name = "Fractional obscuration of photodiode array for each bit value"
        s[:] = [0.0, 1.0]
        st = g.createVariable("start_time", "f8")
        st.long_name = "Reference datetime of image data"
        st.units = "seconds since " + t0.strftime("%Y-%m-%d %H:%M:%S")
        st.assignValue(0.0)

        def scalar(name: str, dtype: str, value: Any, units: str | None, long_name: str,
                   fill: Any) -> None:
            var = g.createVariable(name, dtype, fill_value=fill)
            var.long_name = long_name
            if units:
                var.units = units
            if value is None:
                var.comment = UNKNOWN_COMMENT
            else:
                var.assignValue(value)

        scalar("resolution", "f4", resolution, "micrometer",
               "Physical resolution of array pixels", _FLOAT_FILL)
        g["resolution"].ancillary_variables = "instrument/resolution_err"
        scalar("resolution_err", "f4", resolution_err, "micrometer",
               "Uncertainty of physical resolution of array pixels", _FLOAT_FILL)
        scalar("array_rate", "f4", array_rate, "hertz",
               "Maximum temporal clocking rate of the imaging array.", _FLOAT_FILL)
        scalar("array_size", "i4", N_DIODES, None,
               "Number of pixels across the imaging array, may be 1d or 2d.", -1)
        scalar("image_size", "i4", None, None, "Number of pixels across an image, may be "
               "1d or 2d. If fixed size then number of pixels, if variable size then "
               "_FillValue", 0)
        del g["image_size"].comment
        scalar("wavelength", "f4", wavelength, "nanometer", "Operating wavelength of laser "
               "used for shadowing/imaging the particles", _FLOAT_FILL)
        scalar("arm_separation", "f4", arm_separation, "millimeter",
               "Physical distance between probe arms", _FLOAT_FILL)
        scalar("antishatter_tips", "i1",
               None if antishatter_tips is None else int(antishatter_tips), None,
               "Use of antishatter-, or Korolev-, tips on probe arms", -1)

        c = g.createGroup("core")
        c.createDimension("image_num", None)
        img = c.createVariable("image", "u1", ("pixel",))
        img.long_name = "Flattened 1d array of images"
        img[:] = flat
        ts = c.createVariable("timestamp", "f8", ("image_num",))
        ts.standard_name = "time"
        ts.timezone = "UTC"
        ts.long_name = "image arrival time in nanoseconds from reference start time"
        ts.units = "nanoseconds since " + t0.strftime("%Y-%m-%d %H:%M:%S")
        ts.ancillary_variables = "instrument/start_time"
        ts.comment = ("The time of the decoded record holding the image (millisecond "
                      "resolution); the 32-bit particle timing counter is not converted.")
        ts[:] = ns
        for name, dtype, data, ln, units in (
                ("startpixel", "u8", start, "Array index of first image slice", None),
                ("width", "u4", np.full(len(parts), N_DIODES), "Number of pixels across "
                 "image", "pixels"),
                ("height", "u4", heights, "Number of slices/lines in image", "lines")):
            var = c.createVariable(name, dtype, ("image_num",))
            var.long_name = ln
            if units:
                var.units = units
            var[:] = data
        ov = c.createVariable("overload", "i4", ("image_num",))
        ov.long_name = "Data quality flag for each image"
        ov.flag_values = "0, 1"
        ov.flag_meanings = "good bad"
        ov.comment = "The decode exposes no per-particle overload flag; 0 is written for all."
        ov[:] = np.zeros(len(parts), dtype=np.int32)

        r = g.createGroup("raw")
        r.createDimension("buffer", None)
        r.comment = "Raw buffers are not carried by the decode; this group is empty."
    return len(parts)


def main(argv: Sequence[str] | None = None) -> int:
    """``python -m arrayprobe_uiops.export_spif DECODE OUT``: one channel, one file.

    Opt-in: writes ``OUT`` and nothing else, and changes no product.
    """
    import argparse

    ap = argparse.ArgumentParser(
        prog="python -m arrayprobe_uiops.export_spif",
        description="Write a v3.5 2D-S stage-2 decode (<flight>.H.nc or .V.nc) as a SPIF "
                    "netCDF-4 file. Writes OUT only; no product changes.")
    ap.add_argument("decode", help="the v3.5 decoder's output file for one channel")
    ap.add_argument("out", help="the SPIF file to write (refused if it exists)")
    ap.add_argument("--title", default="2D-S images")
    for flag, key, units in (("--resolution", "resolution", "micrometres"),
                             ("--wavelength", "wavelength", "nanometres"),
                             ("--arm-separation", "arm_separation", "millimetres")):
        ap.add_argument(flag, type=float, default=CONSTANTS_2DS[key],
                        help=f"in {units}; default {CONSTANTS_2DS[key]:g} from the engines' "
                             "probe tables")
    ap.add_argument("--resolution-err", type=float, default=None,
                    help="in micrometres; no default (written as fill)")
    ap.add_argument("--array-rate", type=float, default=None,
                    help="in hertz; no default (written as fill)")
    ap.add_argument("--antishatter-tips", choices=("yes", "no"), default=None,
                    help="no default (written as fill)")
    args = ap.parse_args(argv)
    out = Path(args.out)
    if out.exists():
        ap.error(f"{out} exists; refusing to overwrite")
    tips = None if args.antishatter_tips is None else args.antishatter_tips == "yes"
    try:
        n = write_spif_2ds(args.decode, out, title=args.title, resolution=args.resolution,
                           wavelength=args.wavelength, arm_separation=args.arm_separation,
                           antishatter_tips=tips, resolution_err=args.resolution_err,
                           array_rate=args.array_rate)
    except ValueError as exc:
        ap.error(str(exc))
    print(f"{out}: {n} images")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
