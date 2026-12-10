# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe config init`` writes a commented run.toml, never replacing one silently."""

import contextlib
import io
import os
import tempfile
import tomllib
import unittest
from pathlib import Path

from arrayprobe import cli
from arrayprobe.config import load_config
from arrayprobe.config_init import run_toml_template


def _main(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestConfigInit(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._cwd = os.getcwd()
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def test_writes_run_toml_in_the_current_folder(self):
        code, out, _ = _main(["config", "init"])
        self.assertEqual(code, 0)
        target = self.dir / "run.toml"
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_text(encoding="utf-8"), run_toml_template())
        self.assertIn("arrayprobe run run.toml <your raw file> --dry-run", out)

    def test_written_file_is_valid_toml_for_engine_35(self):
        _main(["config", "init"])
        doc = tomllib.loads((self.dir / "run.toml").read_text(encoding="utf-8"))
        self.assertEqual(doc["run"]["engine"], "3.5")
        self.assertEqual(doc["fidelity"]["profile"], "stock-v3.5")
        self.assertNotIn("tas_file", doc["run"])
        load_config(self.dir / "run.toml")

    def test_refuses_to_overwrite_without_force(self):
        target = self.dir / "run.toml"
        target.write_text("# mine\n", encoding="utf-8")
        code, out, err = _main(["config", "init"])
        self.assertNotEqual(code, 0)
        self.assertEqual(target.read_text(encoding="utf-8"), "# mine\n")
        self.assertIn("already exists", err)
        self.assertIn("--force", err)
        self.assertNotIn("wrote", out)

    def test_force_overwrites(self):
        target = self.dir / "run.toml"
        target.write_text("# mine\n", encoding="utf-8")
        code, _, _ = _main(["config", "init", "--force"])
        self.assertEqual(code, 0)
        self.assertEqual(target.read_text(encoding="utf-8"), run_toml_template())

    def test_explicit_path_is_honoured(self):
        # Built from parts: the command under test creates this file, nothing reads it first.
        rel = "/".join(("sub", "my_run.toml"))
        code, out, _ = _main(["config", "init", rel])
        self.assertEqual(code, 0)
        self.assertTrue((self.dir / "sub" / "my_run.toml").is_file())
        self.assertFalse((self.dir / "run.toml").exists())
        self.assertIn(f"arrayprobe run {rel}", out)

    def test_written_with_unix_line_endings(self):
        _main(["config", "init"])
        self.assertNotIn(b"\r\n", (self.dir / "run.toml").read_bytes())


if __name__ == "__main__":
    unittest.main()
