# SPDX-License-Identifier: BSD-3-Clause
"""The run page's processing chain is read from the driver's own stage lines."""
from __future__ import annotations

import unittest

from arrayprobe import run_page

#: A demo run's log as the driver wrote it (2026-12-12, engine 3.5, one file), trimmed.
FULL = """\
[15:45:43] stages: S2 read raw, S3 image processing, S4 size distribution, S4c combine
[15:45:43]   1 file(s) to process, 0 MB
[15:45:44] S2 start  base160101000000.2DS (0 MB)
[15:45:44] S2 done   base160101000000.H.nc  5 H / 0 V records  (0 s, mode=serial jobs=1)
[15:45:44] S3 start  base160101000000.H.nc (5 records, one chunk)
[15:45:44]   ...S3 1/5 records (20.0%)
[15:45:46]   ...S3 5/5 records (100.0%)
[15:45:46] S3 done   proc.base160101000000.H.nc (2 s)
[15:45:46] S4 start  proc.base160101000000.H.nc
[15:45:46] S4 done   sd.base160101000000.H.nc (0 s, engine=3.5)
[15:45:47] S4c start sd.combined.nc (1 file(s))
[15:45:47] S4c done  sd.combined.nc (0 s)
""".splitlines()


def _by_stage(lines, ended=False):
    return {s["stage"]: s for s in run_page.stage_timeline(lines, ended=ended)}


class TestStageTimeline(unittest.TestCase):
    def test_a_finished_run_shows_every_stage_done(self):
        s = _by_stage(FULL, ended=True)
        self.assertEqual([r["stage"] for r in run_page.stage_timeline(FULL)],
                         ["S2", "S3", "S4", "S4c"])
        for key in ("S2", "S3", "S4", "S4c"):
            self.assertEqual(s[key]["state"], "done", key)
            self.assertEqual(s[key]["done"], 1, key)
            self.assertEqual(s[key]["planned"], 1, key)
        self.assertEqual((s["S3"]["first"], s["S3"]["last"]), ("15:45:44", "15:45:46"))
        self.assertIsNone(s["S3"]["percent"])

    def test_image_processing_in_hand_reports_its_last_percentage(self):
        s = _by_stage(FULL[:6])
        self.assertEqual(s["S2"]["state"], "done")
        self.assertEqual(s["S3"]["state"], "running")
        self.assertEqual(s["S3"]["percent"], 20.0)
        self.assertEqual((s["S4"]["state"], s["S4c"]["state"]), ("waiting", "waiting"))

    def test_a_run_that_stopped_part_way_names_the_stage_it_stopped_in(self):
        s = _by_stage(FULL[:6], ended=True)
        self.assertEqual(s["S3"]["state"], "failed")
        self.assertIsNone(s["S3"]["percent"])
        self.assertEqual((s["S4"]["state"], s["S4c"]["state"]), ("not run", "not run"))

    def test_an_output_already_there_is_skipped_not_waiting(self):
        lines = ["[10:00:00] S2 skip   base.H.nc exists (not read this run; provenance x)",
                 "[10:00:01] S4c skip  sd.combined.nc exists (1 file(s), current)"]
        s = _by_stage(lines, ended=True)
        self.assertEqual((s["S2"]["state"], s["S2"]["skipped"]), ("skipped", 1))
        self.assertEqual(s["S4c"]["state"], "skipped")

    def test_the_run_page_draws_the_chain(self):
        status = {"state": "running", "exit_code": None, "log_tail": [], "call_files": [],
                  "stages": run_page.stage_timeline(FULL[:6])}
        page = run_page.render_run({"run_id": "r1"}, status)
        self.assertIn('<ol id="stages" class="steps">', page)
        self.assertIn("<strong>Image processing</strong>", page)
        self.assertIn('<progress max="100" value="20.0">', page)
        self.assertIn("\u00b7 20%", page)

    def test_run_status_carries_the_chain(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "run.log"
            log.write_text("\n".join(FULL + ["=== r1 exited 0 now ==="]) + "\n",
                           encoding="utf-8")
            st = run_page.run_status({"run_id": "r1", "log": str(log), "out": d, "pid": 0},
                                     alive=lambda pid: False)
        self.assertEqual(st["state"], "finished")
        self.assertEqual([s["state"] for s in st["stages"]], ["done"] * 4)


if __name__ == "__main__":
    unittest.main()
