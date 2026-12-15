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
from arrayprobe.config_init import probe_presets, run_toml_template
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

    def test_each_probe_writes_a_file_whose_preset_and_probe_agree_and_load(self):
        for probe, preset in probe_presets().items():
            with self.subTest(probe=probe):
                target = self.dir / f"run_{probe}.toml"
                code, out, err = _main(["config", "init", str(target), "--probe", probe])
                self.assertEqual(code, 0, err)
                doc = tomllib.loads(target.read_text(encoding="utf-8"))
                self.assertEqual(doc["run"]["probe"], probe)
                self.assertEqual(doc["run"]["preset"], preset)
                self.assertEqual(PRESETS[doc["run"]["preset"]].probe, probe)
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

    def test_without_probe_the_template_is_unchanged(self):
        code, _, _ = _main(["config", "init"])
        self.assertEqual(code, 0)
        text = (self.dir / "run.toml").read_text(encoding="utf-8")
        self.assertEqual(text, run_toml_template())
        self.assertNotIn("probe", tomllib.loads(text)["run"])


if __name__ == "__main__":
    unittest.main()
