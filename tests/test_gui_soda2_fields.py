# SPDX-License-Identifier: BSD-3-Clause
"""The SODA-2 form fields written by ``run_page.build_toml`` reach ``[soda2]`` typed."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from arrayprobe import config, run_page


class TestSoda2Fields(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        raw = self.tmp / "base.2DS"
        raw.write_bytes(b"")
        self.form = {"engine": "soda2", "probe": run_page.probe_choices_soda2()[0],
                     "raw": str(raw), "out": str(self.tmp / "o"), "name": "s", "rate": "1.0"}

    def load(self, **over):
        form = {**self.form, **over}
        path = self.tmp / "run.toml"
        path.write_text(run_page.build_toml(form), encoding="utf-8")
        return config.load_config(path).soda2

    def test_added_fields_load_with_their_types(self):
        t = self.load(rate="2", fixedtas="100.5", pth="C:/x/tas.dat", stretchcorrect=True,
                      endbins="0 10 20.5", smethod="areasize", water="1", dofreject="2",
                      keeplargest="3", inttime_reject=True, eawmethod=True, stuckbits=False,
                      apply_psc=True, apply_psc_sizelimit="50", res="10", yres="10.5",
                      dofconst="8", savfile=False, asciipsdfile=True, ncdfparticlefile="2",
                      particlefile=False, filetag="x")
        self.assertEqual(t["rate"], 2)
        self.assertIsInstance(t["rate"], int)
        self.assertEqual(t["fixedtas"], 100.5)
        self.assertEqual(t["pth"], "C:/x/tas.dat")
        self.assertEqual(t["endbins"], [0, 10, 20.5])
        self.assertEqual(t["smethod"], "areasize")
        for k, v in (("water", 1), ("dofreject", 2), ("keeplargest", 3), ("stretchcorrect", 1),
                     ("inttime_reject", 1), ("stuckbits", 0), ("apply_psc", 1), ("savfile", 0),
                     ("asciipsdfile", 1), ("ncdfparticlefile", 2), ("particlefile", 0)):
            self.assertEqual(t[k], v, k)
            self.assertIsInstance(t[k], int, k)
        self.assertEqual(t["eawmethod"], "allin")
        self.assertEqual(t["apply_psc_sizelimit"], 50)
        self.assertEqual((t["res"], t["yres"], t["dofconst"]), (10, 10.5, 8))
        self.assertEqual(t["filetag"], "x")
        self.assertEqual(self.load(eawmethod=False)["eawmethod"], "centerin")

    def test_rate_float_stays_float(self):
        self.assertIsInstance(self.load(rate="1.0")["rate"], float)

    def test_blank_fields_write_nothing(self):
        base = self.load()
        t = self.load(**{k: "" for k in run_page.SODA2_FORM_FIELDS if k != "rate"})
        self.assertEqual(t, base)
        for k in run_page.SODA2_FORM_FIELDS:
            if k not in ("rate", "res", "yres", "dofconst"):  # these three come from the probe row
                self.assertNotIn(k, t, k)

    def errors(self, **over):
        return run_page.validate_form({**self.form, **over},
                                      soda2_probes=(self.form["probe"],))

    def test_time_fields_must_be_numbers(self):
        for key in ("starttime", "stoptime", "timeoffset"):
            self.assertEqual(self.errors(**{key: "3600"}), [], key)
            self.assertTrue(any(key in e for e in self.errors(**{key: "noon"})), key)

    def test_rate_is_required(self):
        self.assertEqual(self.errors(), [])
        for blank in ("", None):
            self.assertTrue(any("rate" in e for e in self.errors(rate=blank)))
        self.assertTrue(any("rate" in e for e in self.errors(rate="fast")))

    def test_bad_values_are_refused(self):
        self.assertTrue(any("endbins" in e for e in self.errors(endbins="0 10 5")))
        self.assertTrue(any("smethod" in e for e in self.errors(smethod="round")))
        self.assertTrue(any("water" in e for e in self.errors(water="7")))

    def test_date_must_be_a_real_eight_digit_date(self):
        for good in ("20160906", "09062016"):
            self.assertEqual(self.errors(date=good), [], good)
        for bad in ("noon", "2016-09-06", "20161332", "../x"):
            self.assertIn("date must be 8 digits, YYYYMMDD or MMDDYYYY",
                          self.errors(date=bad), bad)

    def test_filetag_cannot_leave_the_output_folder(self):
        for good in ("", "run_1.a"):
            self.assertEqual(self.errors(filetag=good), [], good)
        for bad in ("../x", "a/b", "a\\b"):
            self.assertTrue(any("filetag" in e for e in self.errors(filetag=bad)), bad)


if __name__ == "__main__":
    unittest.main()
