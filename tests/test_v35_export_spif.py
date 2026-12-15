# SPDX-License-Identifier: BSD-3-Clause
"""SPIF export of a v3.5 2D-S decode: round trip and required names."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from arrayprobe_uiops.export_oap import particles_from_canvas
from arrayprobe_uiops.export_spif import CONSTANTS_2DS, UNKNOWN_COMMENT, write_spif_2ds

DATA = Path(__file__).parent / "data"
DECODE = DATA / "2DS_decoded_synthetic.nc"


class TestSpifRoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import netCDF4

        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "demo.spif.nc"
        cls.n = write_spif_2ds(DECODE, cls.out)
        with netCDF4.Dataset(DECODE) as ds:
            ds.set_auto_mask(False)
            data = np.asarray(ds.variables["data"][:])
        cls.expected = [s for t in range(data.shape[0])
                        for s, _ in particles_from_canvas(data[t].T)]
        cls.ds = netCDF4.Dataset(cls.out)
        cls.ds.set_auto_mask(False)
        cls.g = next(iter(cls.ds.groups.values()))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.ds.close()
        cls.tmp.cleanup()

    def test_images_rebuild_exactly(self) -> None:
        c = self.g["core"]
        image = c["image"][:]
        start, width, height = c["startpixel"][:], c["width"][:], c["height"][:]
        self.assertEqual(self.n, len(self.expected))
        self.assertGreater(self.n, 0)
        for i, exp in enumerate(self.expected):
            got = image[int(start[i]):int(start[i]) + int(width[i]) * int(height[i])]
            np.testing.assert_array_equal(got.reshape(int(height[i]), int(width[i])), exp)

    def test_required_names_present(self) -> None:
        names = json.loads((DATA / "spif_required_names.json").read_text(encoding="utf-8"))
        for a in names["root_attributes"]:
            self.assertIn(a, self.ds.ncattrs())
        for v in names["instrument_variables"]:
            self.assertIn(v, self.g.variables)
        for d in names["instrument_dimensions"]:
            self.assertIn(d, self.g.dimensions)
        for grp in names["groups"]:
            self.assertIn(grp, self.g.groups)
        core = self.g["core"]
        for d in names["core_dimensions"]:
            self.assertIn(d, {**core.dimensions, **self.g.dimensions})
        for v in names["core_variables"]:
            self.assertIn(v, core.variables)
        for a in names["timestamp_attributes"]:
            self.assertIn(a, core["timestamp"].ncattrs())
        for d in names["raw_dimensions"]:
            self.assertIn(d, self.g["raw"].dimensions)

    def test_unknown_constants_are_fill(self) -> None:
        for name in ("antishatter_tips", "resolution_err", "array_rate"):
            var = self.g[name]
            self.assertEqual(var[...].item(), var._FillValue, name)
            self.assertEqual(var.comment, UNKNOWN_COMMENT)
        self.assertTrue((self.g["core"]["overload"][:] == 0).all())
        self.assertEqual(self.ds.Conventions, "SPIF")

    def test_engine_table_constants_written(self) -> None:
        # Values read from UIOPS v3.5 sizeDist.m:210-212 and SODA-2
        # soda2_probespecs.pro:947-955, typed here independently of the module.
        self.assertEqual(CONSTANTS_2DS, {"resolution": 10.0, "arm_separation": 63.0,
                                         "wavelength": 785.0})
        for name, value in (("resolution", 10.0), ("arm_separation", 63.0),
                            ("wavelength", 785.0)):
            self.assertAlmostEqual(float(self.g[name][...]), value, places=4, msg=name)
            self.assertNotIn("comment", self.g[name].ncattrs())
        self.assertIn("sizeDist.m:210-212", self.g.comment)

    def test_other_probe_refused(self) -> None:
        with self.assertRaisesRegex(ValueError,
                                    "not a v3.5 2D-S decode|export-oap writes 2D-S"):
            write_spif_2ds(DATA / "s7c_2dc_octave_decoded.nc",
                           Path(self.tmp.name) / "x.nc")


if __name__ == "__main__":
    unittest.main()
