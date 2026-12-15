# SPDX-License-Identifier: BSD-3-Clause
"""``rejectionflag`` in ``.pbp.nc`` carries CF flag attributes.

The column is a sum of bits, so ``flag_masks`` is used; values are unchanged.
"""
from __future__ import annotations

import os
import tempfile
import unittest

import netCDF4
import numpy as np

from arrayprobe_soda2 import pbp_writer as pw
from arrayprobe_soda2.reject import REJECT_BITS


class TestRejectionflagAttrs(unittest.TestCase):
    def test_constants_agree(self) -> None:
        meanings = pw.REJECTIONFLAG_MEANINGS.split()
        self.assertEqual(len(meanings), len(pw.REJECTIONFLAG_MASKS))
        self.assertEqual(len(meanings), len(REJECT_BITS))
        self.assertEqual(len(set(meanings)), len(meanings))
        self.assertEqual([m & 0xFF for m in pw.REJECTIONFLAG_MASKS], list(REJECT_BITS))

    def test_written_file_carries_attributes(self) -> None:
        op = {"outdir": tempfile.gettempdir() + os.sep, "date": "09062016",
              "starttime": 61.0, "stoptime": 120.0, "ncdfparticlefile": 1}
        date = {"month": "09", "day": "06", "year": "2016"}
        with tempfile.TemporaryDirectory() as tmp:
            fn = os.path.join(tmp, "x.pbp.nc")
            pw.open_pbp_ncdf(fn, op, date).close()
            with netCDF4.Dataset(fn) as nc:
                v = nc.variables["rejectionflag"]
                self.assertEqual(v.dtype, np.int8)
                self.assertTrue(v.long_name)
                self.assertEqual(v.longname,
                                 "Particle rejection code (see soda2_reject.pro for codes)")
                self.assertEqual(v.flag_masks.dtype, np.int8)
                meanings = v.flag_meanings.split()
                self.assertEqual(len(meanings), len(v.flag_masks))
                for m in meanings:
                    self.assertRegex(m, r"^[A-Za-z0-9_]+$")


if __name__ == "__main__":
    unittest.main()
