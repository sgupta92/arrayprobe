# SPDX-License-Identifier: BSD-3-Clause
"""The opt-in per-particle decision record of the v3.5 image step.

On the 12-record synthetic CIP fixture, under the stock settings:

1. The particle file is identical with the record on or off: every variable's values and
   every attribute except the creation time.
2. The record has one row per particle written, in the file's order, and each row's code
   is the reject code the file stores for that particle.
3. Off writes no record file.
"""
from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

try:
    import netCDF4
except ImportError:  # pragma: no cover
    netCDF4 = None

from arrayprobe_uiops.imgproc import DECISION_RECORD_HEADER, imgproc_sm_v35
from arrayprobe_uiops.measure import STOCK_V35_REJECT_CONFIG
from arrayprobe_uiops.reject import TRACE_FIELDS

INP = Path(__file__).resolve().parent / "data" / "s6_dmt_synthetic_octave_golden.nc"


def _run(out: Path, record: Path | None) -> None:
    with netCDF4.Dataset(str(INP)) as ds:
        n_records = len(ds.dimensions["time"])
    imgproc_sm_v35(
        str(INP), str(out), "CIP", 1, n_records, "TEST", iNewHabit=0,
        reject_config=STOCK_V35_REJECT_CONFIG, tas_time=None, tas=None,
        software="TEST", creation_time="2000/01/01 00:00:00",
        decision_record=None if record is None else str(record))


def _contents(path: Path) -> tuple[dict, dict]:
    with netCDF4.Dataset(str(path)) as ds:
        ds.set_auto_mask(False)
        vals = {k: np.asarray(v[:]) for k, v in ds.variables.items()}
        attrs = {k: ds.getncattr(k) for k in ds.ncattrs() if k != "Creation Time"}
    return vals, attrs


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TheDecisionRecord(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.off, cls.on, cls.record = tmp / "off.nc", tmp / "on.nc", tmp / "on.decisions.csv"
        _run(cls.off, None)
        _run(cls.on, cls.record)
        cls.tmp = tmp

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_the_particle_file_is_the_same_on_or_off(self):
        a_vals, a_attrs = _contents(self.off)
        b_vals, b_attrs = _contents(self.on)
        self.assertEqual(a_attrs, b_attrs)
        self.assertEqual(sorted(a_vals), sorted(b_vals))
        for name in a_vals:
            self.assertTrue(np.array_equal(a_vals[name], b_vals[name], equal_nan=True)
                            if a_vals[name].dtype.kind == "f"
                            else np.array_equal(a_vals[name], b_vals[name]), name)

    def test_one_row_per_particle_whose_code_is_the_stored_code(self):
        text = self.record.read_text(encoding="utf-8")
        self.assertTrue(text.startswith(DECISION_RECORD_HEADER))
        rows = list(csv.DictReader(text.splitlines()[1:]))
        vals, _ = _contents(self.on)
        stored = [chr(int(c)) for c in vals["image_auto_reject"]]
        self.assertGreater(len(stored), 0)
        self.assertEqual(len(rows), len(stored))
        self.assertEqual([r["code"] for r in rows], stored)
        self.assertEqual(list(rows[0]), [*TRACE_FIELDS, "code"])

    def test_off_writes_no_record(self):
        self.assertEqual(sorted(p.name for p in self.tmp.glob("*.csv")),
                         ["on.decisions.csv"])


if __name__ == "__main__":
    unittest.main()
