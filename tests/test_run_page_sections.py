# SPDX-License-Identifier: BSD-3-Clause
"""Run page: optional sections written from ``section.key`` form entries."""

import tempfile
import unittest
from pathlib import Path

from tests.test_run_page_core import _uiops_form

from arrayprobe import run_page
from arrayprobe.config import load_config

_HEADS = ("[enhancements]", "[outputs]", "[tas]", "[time_offset]", "[v35]", "[combine]")


class TestSections(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def _load(self, form):
        self.assertEqual(run_page.validate_form(form), [])
        path = self.tmp / "run.toml"
        path.write_text(run_page.build_toml(form), encoding="utf-8")
        return load_config(path)

    def test_each_section_round_trips(self):
        form = _uiops_form(self.tmp, **{
            "enhancements.some_switch": "on", "outputs.zarr": True,
            "outputs.arm": "faithful", "tas.cutoff_mps": "200", "tas.source": "auto",
            "time_offset.evidence": "checked", "time_offset.tas_clock": "probe",
            "time_offset.seconds": "3", "v35.iQC": "1", "combine.borrowed": "true"})
        text = run_page.build_toml(form)
        for head in _HEADS:
            self.assertIn(head, text)
        cfg = self._load(form)
        self.assertEqual(cfg.enhancements, {"some_switch": True})

    def test_unknown_key_refused(self):
        form = _uiops_form(self.tmp, **{"tas.nonsense": "1"})
        errs = run_page.validate_form(form)
        self.assertTrue(any("tas.nonsense" in e for e in errs), errs)
        with self.assertRaises(ValueError):
            run_page.build_toml(form)

    def test_wrong_kind_refused(self):
        for key, value in (("v35.iQC", "abc"), ("tas.cutoff_mps", "fast"),
                           ("outputs.zarr", "maybe")):
            errs = run_page.validate_form(_uiops_form(self.tmp, **{key: value}))
            self.assertTrue(any(key in e for e in errs), (key, errs))

    def test_engine_mismatch_refused(self):
        form = _uiops_form(self.tmp, **{"v35.iQC": 1, "engine": "3.1.4",
                                        "port_validation": True})
        errs = run_page.validate_form(form)
        self.assertTrue(any("v35.iQC" in e for e in errs), errs)

    def test_nothing_written_when_empty(self):
        form = _uiops_form(self.tmp, **{"tas.source": "", "outputs.zarr": None})
        text = run_page.build_toml(form)
        for head in _HEADS:
            self.assertNotIn(head, text)

    def test_soda2_outputs_round_trip(self):
        raw = self.tmp / "x.2DS"
        raw.write_bytes(b"")
        form = {"engine": "soda2", "probe": run_page.probe_choices_soda2()[0], "name": "s",
                "raw": str(raw), "out": str(self.tmp / "o"), "outputs.zarr": "true", "rate": 1.0}
        self.assertIsNotNone(self._load(form))


if __name__ == "__main__":
    unittest.main()
