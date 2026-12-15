# SPDX-License-Identifier: BSD-3-Clause
"""The ``python -m arrayprobe_uiops.export_spif`` entry point, on the tracked synthetic decode."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import netCDF4

from arrayprobe_uiops.export_spif import main

DECODE = Path(__file__).parent / "data" / "2DS_decoded_synthetic.nc"


class TestExportSpifEntryPoint(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(list(argv))
        return code, buf.getvalue()

    def test_writes_file_and_reports_count(self) -> None:
        out = self.dir / "a.spif.nc"
        code, text = self._run(str(DECODE), str(out))
        self.assertEqual(code, 0)
        self.assertTrue(out.is_file())
        self.assertRegex(text, r": [1-9][0-9]* images")

    def test_flags_override_the_table_defaults(self) -> None:
        out = self.dir / "b.spif.nc"
        self._run(str(DECODE), str(out), "--arm-separation", "70", "--wavelength", "783",
                  "--antishatter-tips", "yes", "--array-rate", "20000000")
        with netCDF4.Dataset(out) as ds:
            g = next(iter(ds.groups.values()))
            self.assertAlmostEqual(float(g["arm_separation"][...]), 70.0, places=4)
            self.assertAlmostEqual(float(g["wavelength"][...]), 783.0, places=3)
            self.assertEqual(int(g["antishatter_tips"][...]), 1)
            self.assertAlmostEqual(float(g["array_rate"][...]), 2.0e7, delta=1.0)

    def test_refuses_to_overwrite(self) -> None:
        out = self.dir / "c.spif.nc"
        out.write_bytes(b"keep")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            self._run(str(DECODE), str(out))
        self.assertEqual(cm.exception.code, 2)
        self.assertEqual(out.read_bytes(), b"keep")

    def test_refuses_a_non_2ds_decode(self) -> None:
        bad = Path(__file__).parent / "data" / "s7c_2dc_octave_decoded.nc"
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            self._run(str(bad), str(self.dir / "d.spif.nc"))
        self.assertEqual(cm.exception.code, 2)
        self.assertFalse((self.dir / "d.spif.nc").exists())


if __name__ == "__main__":
    unittest.main()
