# SPDX-License-Identifier: BSD-3-Clause
"""A run launched from the page is recorded where the page lists runs, whatever its output folder.

2026-12-12: with `arrayprobe gui --workdir W` and an output folder W/out, the record went to
W/out/_runs while the page listed W/_runs, so Launch opened "unknown run" (404).
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_run_page_core import _uiops_form

from arrayprobe import run_page


class TestRecordGoesToTheRunsRoot(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.work = Path(self._td.name) / "work"
        self.work.mkdir()

    def tearDown(self):
        self._td.cleanup()

    def _launch(self, runs_root):
        form = _uiops_form(self.work, out=str(self.work / "out"))
        with mock.patch.object(run_page, "launch_detached", return_value=4321):
            return run_page.start_run(form, runs_root=runs_root)

    def test_record_is_listed_from_the_working_folder(self):
        record = self._launch(self.work)
        self.assertIn(record["run_id"], run_page.list_runs(self.work))
        self.assertEqual(run_page.read_record(self.work, record["run_id"])["out"],
                         str((self.work / "out").resolve()))
        self.assertNotIn(record["run_id"], run_page.list_runs(self.work / "out"))
        status, _ = run_page.get_run_page(self.work, record["run_id"])
        self.assertEqual(status, 200)

    def test_without_a_runs_root_the_record_stays_with_the_outputs(self):
        record = self._launch(None)
        self.assertIn(record["run_id"], run_page.list_runs(self.work / "out"))


if __name__ == "__main__":
    unittest.main()
