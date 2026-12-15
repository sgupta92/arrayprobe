# SPDX-License-Identifier: BSD-3-Clause
"""``run_flight --decision-record``: the driver's route to the v3.5 image step's decision record.

Off (the default) leaves the .call stamp as it was and writes no record. On writes the CSV beside
the particle file (the particle file's path with ``.decisions.csv`` appended) and stamps
``decision_record=on``. It is refused with ``--chunks`` or ``--jobs`` and under any engine but
3.5, with exit status 2.
"""
from __future__ import annotations

import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tests import _run_flight_state
from tests import test_run_from_config_v35 as _v35_run

from arrayprobe.driver import run_flight


def setUpModule():
    _run_flight_state.preserve_module(run_flight)


class TestStampFragment(unittest.TestCase):
    def test_on_names_the_key(self):
        with mock.patch.object(run_flight, "ENGINE", "3.5"), \
                mock.patch.object(run_flight, "DECISION_RECORD", True):
            self.assertEqual(run_flight.decision_record_fragment(), " decision_record=on")

    def test_off_adds_nothing(self):
        with mock.patch.object(run_flight, "ENGINE", "3.5"), \
                mock.patch.object(run_flight, "DECISION_RECORD", False):
            self.assertEqual(run_flight.decision_record_fragment(), "")

    def test_v314_adds_nothing(self):
        with mock.patch.object(run_flight, "ENGINE", "3.1.4"), \
                mock.patch.object(run_flight, "DECISION_RECORD", True):
            self.assertEqual(run_flight.decision_record_fragment(), "")


class TestEngine35Run(_v35_run._RunFlightStateIsolated):
    @classmethod
    def setUpClass(cls):
        _v35_run.setUpModule()

    def _run(self, *extra, expect=0):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        raw = root / "base160101000000.2DS"
        _v35_run.make_demo_flight.build_demo_flight(raw, n_seconds=3)
        _v35_run._aircraft(root / "aircraft.cdf")
        toml = _v35_run._toml(root, "234c", engine="3.5", profile="stock-v3.5",
                              tas_file="aircraft.cdf", shattering=None, borrowed=True)
        rf = _v35_run.run_flight
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rf.main([str(raw), "--config", str(toml), "--engine", "3.5",
                          "--preset", "DEMO_2DS_H", "--out", str(root / "_decoded"), *extra])
        self.assertEqual(rc, expect, buf.getvalue()[-2000:])
        return root / "_decoded" / "proc.base160101000000.H.nc", buf.getvalue()

    def test_default_run_writes_no_record_and_no_key(self):
        proc, _ = self._run()
        self.assertFalse(Path(str(proc) + ".decisions.csv").exists())
        self.assertNotIn("decision_record=", _v35_run.run_flight.read_stamp(proc))

    def test_on_run_writes_the_csv_beside_the_proc_file_and_stamps_it(self):
        proc, _ = self._run("--decision-record")
        rec = Path(str(proc) + ".decisions.csv")
        self.assertTrue(rec.exists())
        self.assertGreater(rec.stat().st_size, 0)
        self.assertIn(" decision_record=on", _v35_run.run_flight.read_stamp(proc))

    def test_refused_with_chunks(self):
        _, out = self._run("--decision-record", "--chunks", "2", expect=2)
        self.assertIn("--decision-record", out)

    def test_refused_with_jobs(self):
        _, out = self._run("--decision-record", "--jobs", "2", expect=2)
        self.assertIn("--decision-record", out)


if __name__ == "__main__":
    unittest.main()
