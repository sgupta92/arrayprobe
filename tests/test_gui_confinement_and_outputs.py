# SPDX-License-Identifier: BSD-3-Clause
"""The GUI's folder confinement, its frozen output list and its provenance checkbox."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_run_page_core import _uiops_form

from arrayprobe import cli, run_page

RUN_ID = "20260101-120000-demo"


class TestGuiBrowseRoot(unittest.TestCase):
    def _run_gui(self, *extra: str):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "work"
            args = cli.build_parser().parse_args(
                ["gui", "--workdir", str(work), "--no-browser", *extra])
            with mock.patch.object(cli.triage_module, "run") as run, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(args.func(args), 0)
            return work.resolve(), run.call_args.kwargs

    def test_picker_is_confined_to_the_working_folder_by_default(self):
        work, kw = self._run_gui()
        self.assertEqual(kw["browse_root"], work)

    def test_browse_anywhere_lifts_the_confinement(self):
        _, kw = self._run_gui("--browse-anywhere")
        self.assertIsNone(kw["browse_root"])


class TestLoadValuesConfined(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name) / "root"
        self.root.mkdir()

    def tearDown(self):
        self._td.cleanup()

    def test_a_file_outside_the_root_is_not_opened(self):
        outside = Path(self._td.name) / "outside.toml"
        outside.write_text("[run]\nengine = \"3.5\"\n", encoding="utf-8")
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            values, problem = run_page.load_values(str(outside), self.root)
        self.assertEqual((values, problem), ({}, run_page.LOAD_OUTSIDE))

    def test_a_refused_file_gets_the_generic_message_not_its_contents(self):
        bad = self.root / "bad.toml"
        bad.write_text("[run]\nengine = \"SECRET-VALUE-42\"\n", encoding="utf-8")
        values, problem = run_page.load_values(str(bad), self.root)
        self.assertEqual(values, {})
        self.assertEqual(problem, run_page.LOAD_REFUSED)
        self.assertNotIn("SECRET-VALUE-42", problem)


class TestFrozenOutputs(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.out = Path(self._td.name) / "out"
        self.out.mkdir()
        (self.out / "flight.sd.nc").write_bytes(b"x")
        self.log = self.out / "run.log"
        self.record = {"run_id": RUN_ID, "pid": 1, "argv": [], "toml": "",
                       "log": str(self.log), "out": str(self.out), "engine": "3.5",
                       "started": "2020-01-01T00:00:00+00:00"}
        run_page.write_record(self.out, self.record)

    def tearDown(self):
        self._td.cleanup()

    def _saved(self):
        path = self.out / run_page.RUNS_DIR / RUN_ID / "run.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def test_running_run_has_no_list_and_the_page_says_so(self):
        rec = run_page.freeze_outputs(self.out, self.record, {"state": "running"})
        self.assertNotIn("outputs", rec)
        self.assertNotIn("outputs", self._saved())
        self.assertIn("listed once the run has ended",
                      run_page.render_results(rec, {"call_files": []}))

    def test_ended_run_freezes_once_and_a_later_file_stays_off(self):
        rec = run_page.freeze_outputs(self.out, self.record, {"state": "finished"})
        self.assertEqual(rec["outputs"], ["flight.sd.nc"])
        self.assertEqual(self._saved()["outputs"], ["flight.sd.nc"])
        (self.out / "later.sd.nc").write_bytes(b"y")
        again = run_page.freeze_outputs(self.out, self._saved(), {"state": "finished"})
        self.assertEqual(again["outputs"], ["flight.sd.nc"])
        page = run_page.render_results(again, {"call_files": []})
        self.assertIn("flight.sd.nc", page)
        self.assertNotIn("later.sd.nc", page)


class TestOnlySizeDistributionsArePlotted(unittest.TestCase):
    """A stage-2 decode is a .nc output too; the end-to-end run on the demo flight showed its
    plot link 404ing (2026-12-12), so plots go only to files holding conc_minR."""

    def setUp(self):
        import netCDF4
        import numpy as np
        from tests.test_quicklook import write_sd

        self._td = tempfile.TemporaryDirectory()
        self.out = Path(self._td.name) / "out"
        self.out.mkdir()
        write_sd(self.out / "flight.sd.nc", np.arange(1, 13, dtype=float).reshape(3, 4))
        with netCDF4.Dataset(self.out / "flight.H.nc", "w") as ds:
            ds.createDimension("time", 2)
            ds.createVariable("data", "i4", ("time",))[:] = [0, 1]
        log = self.out / "run.log"
        log.write_text(f"=== {RUN_ID} exited 0 2026-01-01T12:00:09 ===\n", encoding="utf-8")
        self.record = {"run_id": RUN_ID, "pid": 1, "argv": [], "toml": "", "log": str(log),
                       "out": str(self.out), "engine": "3.5",
                       "started": "2020-01-01T00:00:00+00:00"}
        run_page.write_record(self.out, self.record)

    def tearDown(self):
        self._td.cleanup()

    def test_decode_is_listed_but_not_plotted(self):
        rec = run_page.freeze_outputs(self.out, self.record, {"state": "finished"})
        self.assertIn("flight.H.nc", rec["outputs"])
        self.assertEqual(rec["plots"], ["flight.sd.nc"])
        page = run_page.render_results(rec, {"call_files": []})
        self.assertIn("psd.png?file=flight.sd.nc", page)
        self.assertNotIn("psd.png?file=flight.H.nc", page)

    def test_png_route_refuses_the_decode_and_serves_the_size_distribution(self):
        self.assertEqual(run_page.get_run_png(self.out, RUN_ID, "psd", "flight.H.nc")[0], 404)
        status, png = run_page.get_run_png(self.out, RUN_ID, "psd", "flight.sd.nc")
        self.assertEqual(status, 200)
        self.assertEqual(png[:4], b"\x89PNG")


class TestProvenanceCheckbox(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_form_offers_the_checkbox_unticked(self):
        page = run_page.render_form()
        self.assertIn('name="provenance"', page)
        self.assertNotIn('name="provenance" value="1" checked', page)

    def test_ticked_forwards_on_and_unticked_forwards_nothing(self):
        on = run_page.build_argv(_uiops_form(self.tmp, provenance=True), "r.toml",
                                 dry_run=False)
        self.assertEqual(on[on.index("--provenance") + 1], "on")
        off = run_page.build_argv(_uiops_form(self.tmp), "r.toml", dry_run=False)
        self.assertNotIn("--provenance", off)

    def test_refused_on_an_engine_other_than_3_5(self):
        errors = run_page.validate_form(_uiops_form(self.tmp, engine="3.1.4",
                                                    port_validation=True, provenance=True))
        self.assertIn("particle provenance is written by engine 3.5 only", errors)
        self.assertNotIn("particle provenance is written by engine 3.5 only",
                         run_page.validate_form(_uiops_form(self.tmp, provenance=True)))

    def test_arrayprobe_run_forwards_provenance_to_the_driver(self):
        args = cli.build_parser().parse_args(["run", "x.toml", "--provenance", "on"])
        self.assertEqual(args.provenance, "on")
        self.assertIsNone(cli.build_parser().parse_args(["run", "x.toml"]).provenance)
        self.assertIn("provenance", cli._RUN_VALUE_OVERRIDES)


if __name__ == "__main__":
    unittest.main()
