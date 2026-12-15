# SPDX-License-Identifier: BSD-3-Clause
"""Run page "Save settings": the form written as a run file in the working folder and read
back by the run-file loader. No processing run starts."""

import tempfile
import tomllib
import unittest
from pathlib import Path

from arrayprobe import run_page

PORT = 8765
LOCAL = {"Host": f"127.0.0.1:{PORT}", "Origin": f"http://127.0.0.1:{PORT}"}


class TestSaveSettings(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.raw = self.root / "base.2DS"
        self.raw.write_bytes(b"\0")
        self.out = self.root / "out"
        self.out.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _form(self, **kw):
        form = {"engine": "3.5", "preset": run_page.preset_choices()[0], "raw": str(self.raw),
                "out": str(self.out), "name": "demo", "stages": "23",
                "profile": run_page.profile_choices()[0]}
        form.update(kw)
        return form

    def test_round_trip_form_save_load(self):
        form = self._form()
        status, reply = run_page.save_settings(form, LOCAL, PORT, self.root)
        self.assertEqual(status, 200, reply)
        path = Path(reply["path"])
        self.assertEqual(path, self.root / "demo.run.toml")
        # The saved file is exactly what Launch would write.
        self.assertEqual(path.read_text(encoding="utf-8"), run_page.build_toml(form))
        values, problem = run_page.load_values(str(path), self.root)
        self.assertIsNone(problem)
        for key in ("engine", "preset", "profile", "out", "stages"):
            self.assertEqual(values[key], form[key], key)
        self.assertEqual(values["raw"], str(self.raw))

    def test_saved_file_is_valid_toml_naming_the_engine(self):
        _, reply = run_page.save_settings(self._form(), LOCAL, PORT, self.root)
        with open(reply["path"], "rb") as fh:
            self.assertEqual(tomllib.load(fh)["run"]["engine"], "3.5")

    def test_never_overwrites(self):
        paths = [run_page.save_settings(self._form(), LOCAL, PORT, self.root)[1]["path"]
                 for _ in range(3)]
        self.assertEqual([Path(p).name for p in paths],
                         ["demo.run.toml", "demo-2.run.toml", "demo-3.run.toml"])
        first = (self.root / "demo.run.toml").read_text(encoding="utf-8")
        self.assertEqual(first, run_page.build_toml(self._form()))

    def test_refuses_a_name_that_leaves_the_folder(self):
        outside = self.root.parent / "escaped.run.toml"
        for name in ("../escaped", str(outside.with_suffix("")), "..", "a/b"):
            status, reply = run_page.save_settings(self._form(file=name), LOCAL, PORT,
                                                   self.root)
            self.assertEqual(status, 400, name)
            self.assertFalse(reply["ok"])
        self.assertFalse(outside.exists())
        self.assertEqual(list(self.root.glob("*.run.toml")), [])

    def test_refuses_a_target_resolving_outside(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        link = self.root / "demo.run.toml"
        try:
            link.symlink_to(Path(other.name) / "demo.run.toml")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable here")
        status, reply = run_page.save_settings(self._form(), LOCAL, PORT, self.root)
        self.assertEqual(status, 403, reply)
        self.assertEqual(list(Path(other.name).iterdir()), [])

    def test_cross_origin_refused(self):
        foreign = {"Host": f"127.0.0.1:{PORT}", "Origin": "http://evil.example"}
        status, reply = run_page.save_settings(self._form(), foreign, PORT, self.root)
        self.assertEqual(status, 403)
        self.assertEqual(list(self.root.glob("*.run.toml")), [])

    def test_invalid_form_is_refused_as_the_dry_run_refuses_it(self):
        form = self._form(preset="no-such")
        status, reply = run_page.save_settings(form, LOCAL, PORT, self.root)
        self.assertEqual(status, 400)
        self.assertEqual(reply["errors"], run_page.validate_form(form))
        self.assertEqual(list(self.root.glob("*.run.toml")), [])

    def test_page_has_the_save_button_and_route(self):
        page = run_page.render_form()
        self.assertIn('<button type="button" id="save">Save settings</button>', page)
        self.assertIn("'/run/save'", page)


if __name__ == "__main__":
    unittest.main()
