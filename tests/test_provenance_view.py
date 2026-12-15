# SPDX-License-Identifier: BSD-3-Clause
"""per_second reads flag counts per second from a processed file's own attributes."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

try:
    import netCDF4
except ImportError:  # pragma: no cover
    netCDF4 = None

from arrayprobe_uiops import particle_provenance as pp
from arrayprobe_uiops import provenance_view


def _write(path, times, prov, with_prov=True):
    with netCDF4.Dataset(str(path), "w", format="NETCDF3_CLASSIC") as ds:
        ds.createDimension("n", len(times))
        t = ds.createVariable("Time", "i4", ("n",))
        t[:] = times
        if with_prov:
            v = ds.createVariable(pp.VARIABLE_NAME, "i1", ("n",))
            v.flag_masks = np.array(pp.MASKS, dtype=np.int8)
            v.flag_meanings = " ".join(pp.MEANINGS)
            v[:] = np.array(prov, dtype=np.uint8).view(np.int8)


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestPerSecondMatchesBincount(unittest.TestCase):
    def test_counts_match_bincount_with_two_bits_and_top_bit(self):
        top = 128
        times = [10000, 10000, 10000, 10001, 10001, 10100]  # 3600, 3601, 3660
        prov = [
            pp.STRAY_PIXELS_REMOVED,
            pp.STRAY_PIXEL_CORRECTION_RAN | pp.HOLLOW_SIDE_RECOMPUTE_RAN,
            0,
            top,
            pp.STRAY_PIXEL_CORRECTION_RAN,
            0,
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "proc.nc"
            _write(p, times, prov)
            # a layout with the top bit named: rewrite attributes
            with netCDF4.Dataset(str(p), "a") as ds:
                v = ds.variables[pp.VARIABLE_NAME]
                v.flag_masks = np.array([*pp.MASKS, top], dtype=np.uint8).view(np.int8)
                v.flag_meanings = " ".join([*pp.MEANINGS, "top_bit"])
            out = provenance_view.per_second(p)
        self.assertEqual(out["second"].tolist(), [3600, 3601, 3660])
        self.assertEqual(out["stray_pixel_correction_ran"].tolist(), [1, 1, 0])
        self.assertEqual(out["stray_pixels_removed"].tolist(), [1, 0, 0])
        self.assertEqual(out["hollow_side_recompute_ran"].tolist(), [1, 0, 0])
        self.assertEqual(out["top_bit"].tolist(), [0, 1, 0])
        idx = np.array([0, 0, 0, 1, 1, 2])
        arr = np.array(prov, dtype=np.uint8)
        for token, mask in zip([*pp.MEANINGS, "top_bit"], [*pp.MASKS, top], strict=True):
            expect = np.bincount(idx, weights=(arr & mask) != 0, minlength=3)
            self.assertEqual(out[token].tolist(), expect.astype(int).tolist())
        self.assertEqual(set(out), {"second", *pp.MEANINGS, "top_bit"})

    def test_missing_variable_raises_clearly(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "proc.nc"
            _write(p, [10000], [0], with_prov=False)
            with self.assertRaises(KeyError) as cm:
                provenance_view.per_second(p)
        self.assertIn(pp.VARIABLE_NAME, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
