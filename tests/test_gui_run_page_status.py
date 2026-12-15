# SPDX-License-Identifier: BSD-3-Clause
"""The run page tells the user how a run is going: elapsed time, how long ago output was
last written, "still running" rather than an empty exit code, a failure card quoting the
cause, a results button once finished, and an explained state for a step a successful run
did not need (``arrayprobe.run_page``)."""

import datetime as dt
import tempfile
import unittest
from pathlib import Path

from arrayprobe import run_page

RID = "20261212-180000-demo"
LOG_OK = ["[18:00:01] S2 start x", "[18:00:02] S2 done x", "[18:00:02] S3 start x",
          "[18:00:05] S3 done x", "[18:00:05] S4 start x", "[18:00:06] S4 done x"]


class _Base(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def record(self, lines, seconds_ago=30):
        out = self.tmp / "out"
        out.mkdir(exist_ok=True)
        log = out / "_runs" / RID / "run.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        started = dt.datetime.now().astimezone() - dt.timedelta(seconds=seconds_ago)
        return {"run_id": RID, "pid": 4242, "log": str(log), "out": str(out),
                "started": started.isoformat(timespec="seconds")}


class TheStatusCarriesTiming(_Base):
    def test_a_running_run_reports_elapsed_seconds(self):
        st = run_page.run_status(self.record(LOG_OK[:3]), alive=lambda pid: True)
        self.assertEqual(st["state"], "running")
        self.assertGreaterEqual(st["elapsed_s"], 29)
        self.assertLess(st["elapsed_s"], 600)

    def test_output_age_is_none_until_a_file_is_written(self):
        rec = self.record(LOG_OK[:1])
        st = run_page.run_status(rec, alive=lambda pid: True)
        self.assertIsNone(st["output_age_s"])
        (Path(rec["out"]) / "base.proc.nc").write_bytes(b"x")
        st = run_page.run_status(rec, alive=lambda pid: True)
        self.assertIsNotNone(st["output_age_s"])
        self.assertLess(st["output_age_s"], 600)

    def test_durations_read_as_words(self):
        self.assertEqual(run_page._hms(5), "5 s")
        self.assertEqual(run_page._hms(125), "2 min 5 s")
        self.assertEqual(run_page._hms(3725), "1 h 2 min 5 s")
        self.assertEqual(run_page._hms(None), "–")
        self.assertEqual(run_page._age(None), "none yet")


class TheEndStatesAreExplained(_Base):
    def test_a_step_a_finished_run_did_not_need_is_not_needed(self):
        st = run_page.run_status(self.record(LOG_OK + [f"=== {RID} exited 0 now ==="]),
                                 alive=lambda pid: False)
        combine = [s for s in st["stages"] if s["stage"] == "S4c"][0]
        self.assertEqual(st["state"], "finished")
        self.assertEqual(combine["state"], "not needed")
        html = run_page.render_run(self.record(LOG_OK), st)
        self.assertIn(">not needed<", html)
        self.assertNotIn("0 files", html.split('id="stages"')[1].split("</ol>")[0]
                         .split("Combine")[1])

    def test_a_step_a_failed_run_never_reached_is_not_run(self):
        st = run_page.run_status(self.record(LOG_OK[:3] + [f"=== {RID} exited 2 now ==="]),
                                 alive=lambda pid: False)
        states = {s["stage"]: s["state"] for s in st["stages"]}
        self.assertEqual(states["S3"], "failed")
        self.assertEqual(states["S4c"], "not run")

    def test_a_dead_process_without_an_exit_line_is_stopped(self):
        st = run_page.run_status(self.record(LOG_OK[:2]), alive=lambda pid: False)
        self.assertEqual(st["state"], "stopped")


class ThePageShowsIt(_Base):
    def test_running_page_says_still_running_and_hides_the_result_and_failure(self):
        rec = self.record(LOG_OK[:3])
        html = run_page.render_run(rec, run_page.run_status(rec, alive=lambda pid: True))
        self.assertIn("still running", html)
        self.assertNotIn(">None<", html)
        self.assertIn('id="see" class="button" href="/runs/' + RID + '/results" hidden', html)
        self.assertIn('id="fail" class="card verdict" data-kind="fail" role="alert" hidden', html)
        self.assertIn('id="elapsed"', html)
        self.assertIn('id="age"', html)

    def test_finished_page_offers_the_results(self):
        rec = self.record(LOG_OK + [f"=== {RID} exited 0 now ==="])
        html = run_page.render_run(rec, run_page.run_status(rec, alive=lambda pid: False))
        self.assertIn('id="see" class="button" href="/runs/' + RID + '/results">', html)

    def test_failed_page_quotes_the_cause_in_the_failure_card(self):
        rec = self.record(LOG_OK[:3] + ["FAILED: no TAS for 12 seconds",
                                        f"=== {RID} exited 2 now ==="])
        html = run_page.render_run(rec, run_page.run_status(rec, alive=lambda pid: False))
        card = html.split('id="fail"')[1].split("</section>")[0]
        self.assertNotIn(" hidden", card.split(">")[0])
        self.assertIn("FAILED: no TAS for 12 seconds", card)

    def test_stopped_page_explains_the_likely_cause(self):
        rec = self.record(LOG_OK[:2])
        html = run_page.render_run(rec, run_page.run_status(rec, alive=lambda pid: False))
        self.assertIn("stopped without finishing", html)

    def test_the_poll_script_handles_a_lost_server(self):
        self.assertIn(".catch(", run_page._POLL_JS)
        self.assertIn("Lost contact with the arrayprobe server", run_page._POLL_JS)


class TheSummaryTellsWhatHappened(_Base):
    def test_a_running_run_names_the_stage_in_hand_and_what_is_not_reached(self):
        rec = self.record(LOG_OK[:3])
        st = run_page.run_status(rec, alive=lambda pid: True)
        card = run_page.render_summary(rec, st)
        self.assertIn("What happened", card)
        self.assertIn("Reading the raw probe file: done, took 1 s.", card)
        self.assertIn("Image processing: running now", card)
        self.assertIn("Size distribution: not reached yet.", card)
        self.assertIn('id="summary"', run_page.render_run(rec, st))

    def test_a_finished_run_gives_durations_and_the_output_count(self):
        rec = self.record(LOG_OK + [f"=== {RID} exited 0 now ==="])
        rec["outputs"] = ["a.nc", "b.nc"]
        st = run_page.run_status(rec, alive=lambda pid: False)
        card = run_page.render_summary(rec, st)
        self.assertIn("Image processing: done, took 3 s.", card)
        self.assertIn("2 output files written", card)
        self.assertNotIn("particles kept", card)
        self.assertNotIn("Combining", card)

    def test_a_finished_run_gives_the_particles_kept(self):
        rec = self.record(LOG_OK + [f"=== {RID} exited 0 now ==="])
        rec["outputs"] = ["proc.nc"]
        rec["rejects"] = ["proc.nc"]
        st = run_page.run_status(rec, alive=lambda pid: False)
        from unittest import mock
        rows = [("0", 90, "accepted"), ("a", 10, "area ratio")]
        with mock.patch("arrayprobe.quicklook.reject_counts", return_value=rows):
            card = run_page.render_summary(rec, st)
        self.assertIn("90 of 100 particles kept (90.00 %).", card)

    def test_a_failed_run_quotes_the_last_error_and_points_to_the_log(self):
        rec = self.record(LOG_OK[:3] + ["FAILED: no TAS for 12 seconds",
                                        f"=== {RID} exited 2 now ==="])
        st = run_page.run_status(rec, alive=lambda pid: False)
        card = run_page.render_summary(rec, st)
        self.assertIn("The last error in the log: FAILED: no TAS for 12 seconds", card)
        self.assertIn("the full log is below", card)
        self.assertIn("Image processing: stopped part-way.", card)
        self.assertNotIn("3.1.4", card)


if __name__ == "__main__":
    unittest.main()
