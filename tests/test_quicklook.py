# SPDX-License-Identifier: BSD-3-Clause
"""Quick-look functions on a tiny synthetic size-distribution file."""
import tempfile
import unittest
from pathlib import Path

import netCDF4
import numpy as np

from arrayprobe import quicklook

PNG = bytes([0x89]) + b"PNG" + bytes([0x0D, 0x0A, 0x1A, 0x0A])


def write_sd(path, count):
    n_t, n_b = count.shape
    mid = 10.0 * 1.5 ** np.arange(n_b)
    with netCDF4.Dataset(str(path), "w", format="NETCDF3_CLASSIC") as ds:
        ds.createDimension("time", n_t)
        ds.createDimension("bin", n_b)
        t = ds.createVariable("time", "f8", ("time",))
        t[:] = 120000 + np.arange(n_t)
        for name in ("bin_min", "bin_mid", "bin_max", "bin_dD"):
            v = ds.createVariable(name, "f8", ("bin",))
            v.units = "micrometers"
            v[:] = mid
        c = ds.createVariable("count", "f8", ("time", "bin"))
        c[:] = count
        conc = ds.createVariable("conc_minR", "f8", ("time", "bin"))
        conc.units = "cm-3 cm-1"
        conc[:] = count * 0.1
        n = ds.createVariable("n", "f8", ("time",))
        n.units = "cm-3"
        n[:] = count.sum(axis=1) * 0.01


class TestQuicklook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.count = np.arange(1, 13, dtype=float).reshape(3, 4)
        cls.path = Path(cls._tmp.name) / "sd.nc"
        write_sd(cls.path, cls.count)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_psd_png_signature(self):
        self.assertEqual(quicklook.psd_png(self.path)[:8], PNG)

    def test_timeseries_png_signature(self):
        self.assertEqual(quicklook.timeseries_png(self.path)[:8], PNG)
        self.assertEqual(quicklook.timeseries_png(self.path, variable="count")[:8], PNG)

    def test_summary_matches_written_array(self):
        self.assertEqual(quicklook.summary(self.path),
                         {"seconds": 3, "bins": 4, "total_count": int(self.count.sum())})

    def test_unknown_variable_is_named(self):
        with self.assertRaises(quicklook.QuicklookError) as cm:
            quicklook.timeseries_png(self.path, variable="nope")
        self.assertIn("'nope'", str(cm.exception))

    def test_file_without_count_raises(self):
        p = Path(self._tmp.name) / "bare.nc"
        with netCDF4.Dataset(str(p), "w") as ds:
            ds.createDimension("time", 1)
            ds.createVariable("time", "f8", ("time",))[:] = [0]
        with self.assertRaises(quicklook.QuicklookError):
            quicklook.summary(p)

    def test_imports_no_triage_server(self):
        src = Path(quicklook.__file__).read_text(encoding="utf8")
        self.assertNotIn("import triage_server", src)
        self.assertNotIn("from arrayprobe.triage_server", src)


if __name__ == "__main__":
    unittest.main()
