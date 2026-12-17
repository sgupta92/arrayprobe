# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe config init --probe NAME`` fills the preset and probe from the shipped presets."""

import contextlib
import io
import os
import tempfile
import tomllib
import unittest
from pathlib import Path

from arrayprobe import cli
from arrayprobe.config import load_config
from arrayprobe.config_init import probe_presets, real_presets, run_toml_template
from arrayprobe.driver.run_flight import PRESETS


def _main(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestConfigInitProbe(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._cwd = os.getcwd()
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def test_every_shipped_probe_is_offered(self):
        self.assertEqual(set(probe_presets()), {p.probe for p in PRESETS.values()})

    def test_each_probe_writes_a_file_with_the_probe_set_and_no_preset_and_loads(self):
        for probe in probe_presets():
            with self.subTest(probe=probe):
                target = self.dir / f"run_{probe}.toml"
                code, out, err = _main(["config", "init", str(target), "--probe", probe])
                self.assertEqual(code, 0, err)
                doc = tomllib.loads(target.read_text(encoding="utf-8"))
                self.assertEqual(doc["run"]["probe"], probe)
                self.assertNotIn("preset", doc["run"])
                load_config(target)

    def test_spellings_with_a_hyphen_or_lower_case_resolve(self):
        code, _, err = _main(["config", "init", "a.toml", "--probe", "2d-s"])
        self.assertEqual(code, 0, err)
        doc = tomllib.loads((self.dir / "a.toml").read_text(encoding="utf-8"))
        self.assertEqual(doc["run"]["probe"], "2DS")

    def test_unknown_probe_exits_2_naming_the_known_ones_and_writes_nothing(self):
        code, out, err = _main(["config", "init", "--probe", "NOT_A_PROBE"])
        self.assertEqual(code, 2)
        for probe in probe_presets():
            self.assertIn(probe, err)
        self.assertFalse((self.dir / "run.toml").exists())
        self.assertNotIn("wrote", out)

    def test_probe_template_names_no_demo_preset_and_lists_the_real_ones(self):
        """P7: a real user's file never names the synthetic demo preset."""
        for probe in probe_presets():
            with self.subTest(probe=probe):
                text = run_toml_template(probe)
                self.assertNotIn("DEMO_", text)
                self.assertIn("docs/44-add-a-campaign.md", text)
                self.assertIn("docs/45-your-first-real-flight.md", text)
                for name in real_presets(probe):
                    self.assertIn(name, text)
                self.assertNotIn("preset", tomllib.loads(text)["run"])

    def test_2ds_lists_the_oracles_presets_not_the_demo(self):
        self.assertEqual(real_presets("2DS"), ["ORACLES_2016_2DS_H", "ORACLES_2017_2DS_V"])

    def test_enhancements_table_carries_one_commented_example(self):
        """P17: the empty [enhancements] table shows a key and where to confirm it."""
        for text in (run_toml_template(), run_toml_template("2DS")):
            self.assertEqual(tomllib.loads(text)["enhancements"], {})
            self.assertIn("#hollow_window_fix = true", text)
            self.assertIn(".call", text)
            self.assertIn(".enhancements.json", text)

    def test_without_probe_the_template_is_unchanged(self):
        code, _, _ = _main(["config", "init"])
        self.assertEqual(code, 0)
        text = (self.dir / "run.toml").read_text(encoding="utf-8")
        self.assertEqual(text, run_toml_template())
        self.assertNotIn("probe", tomllib.loads(text)["run"])


if __name__ == "__main__":
    unittest.main()
