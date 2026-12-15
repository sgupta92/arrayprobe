# SPDX-License-Identifier: BSD-3-Clause
"""The Runs page is a table: one row per recorded run, its raw file read from the run's TOML or,
for a run started as ``arrayprobe run run.toml <raw>`` (the demo), from its command line."""
import json
import tempfile
import unittest
from pathlib import Path

from arrayprobe import run_page


class TestRunFlightColumn(unittest.TestCase):
    def test_raw_file_from_the_toml(self):
        with tempfile.TemporaryDirectory() as d:
            toml = Path(d) / "run.toml"
            toml.write_text('[run]\nraw = ["C:/x/base170813.2DS", "C:/x/b.2DS"]\n',
                            encoding="utf-8")
            self.assertEqual(run_page._run_flight({"toml": str(toml)}),
                             "base170813.2DS (+1 more)")

    def test_raw_file_from_the_command_line_when_the_toml_has_none(self):
        with tempfile.TemporaryDirectory() as d:
            toml = Path(d) / "run.toml"
            toml.write_text('[run]\nengine = "3.5"\n', encoding="utf-8")
            record = {"toml": str(toml),
                      "argv": ["python", "-m", "arrayprobe", "run", str(toml),
                               str(Path(d) / "base160101000000.2DS"), "--yes"]}
            self.assertEqual(run_page._run_flight(record), "base160101000000.2DS")

    def test_nothing_readable_is_an_em_dash(self):
        self.assertEqual(run_page._run_flight({"toml": "C:/no/such/run.toml"}), "\u2014")
        self.assertEqual(run_page._run_flight({}), "\u2014")


class TestRunsPage(unittest.TestCase):
    def test_no_runs_lists_none(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("<p>none</p>", run_page.render_runs(d))

    def test_a_recorded_run_gets_a_row_with_its_link(self):
        with tempfile.TemporaryDirectory() as d:
            rid = "20261214-120000-demo"
            run_dir = Path(d) / run_page.RUNS_DIR / rid
            run_dir.mkdir(parents=True)
            (run_dir / "run.json").write_text(json.dumps({
                "run_id": rid, "engine": "3.5", "started": "2026-12-14T12:00:00-06:00",
                "argv": ["x", "run", "r.toml", "base.2DS"], "toml": "r.toml",
                "log": str(run_dir / "run.log"), "out": str(run_dir),
                "state": "launched"}), encoding="utf-8")
            html = run_page.render_runs(d)
            self.assertIn(f'href="/runs/{rid}"', html)
            self.assertIn("2026-12-14 12:00:00", html)
            self.assertIn("base.2DS", html)
            for col in ("Started", "Flight / raw file", "Engine", "State", "Time taken"):
                self.assertIn(f"<th>{col}</th>", html.replace("Flight / raw file",
                                                             "Flight / raw file"))


if __name__ == "__main__":
    unittest.main()
