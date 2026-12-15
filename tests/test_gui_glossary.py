# SPDX-License-Identifier: BSD-3-Clause
"""The GUI glossary: one short sentence per term, escaped markup, used on the results page."""

import re
import tempfile
import unittest
from pathlib import Path

import numpy as np
from tests.test_gui_results import RUN_ID, write_proc
from tests.test_quicklook import write_sd

from arrayprobe import gui_glossary, run_page


class TestGlossary(unittest.TestCase):
    def test_every_value_is_one_short_sentence(self):
        self.assertGreaterEqual(len(gui_glossary.GLOSSARY), 15)
        for key, text in gui_glossary.GLOSSARY.items():
            with self.subTest(term=key):
                self.assertLess(len(text), 160)
                self.assertTrue(text.endswith("."))
                self.assertEqual(len(re.findall(r"[.!?](?:\s|$)", text)), 1)

    def test_term_escapes(self):
        out = gui_glossary.term("diode", '<b>"x"</b>')
        self.assertNotIn("<b>", out)
        self.assertIn("&lt;b&gt;", out)
        self.assertTrue(out.startswith('<abbr class="term" title="'))
        self.assertEqual(gui_glossary.term("unknown <i>"), "unknown &lt;i&gt;")

    def test_results_page_contains_a_term(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            out.mkdir()
            write_sd(out / "flight.sd.nc", np.arange(1, 13, dtype=float).reshape(3, 4))
            write_proc(out / "flight.proc.nc", "h" * 6 + "0" * 4)
            log = out / "run.log"
            log.write_text(f"=== {RUN_ID} exited 0 2026-01-01T12:00:09 ===\n", encoding="utf-8")
            run_page.write_record(out, {
                "run_id": RUN_ID, "pid": 1, "argv": [], "toml": "", "log": str(log),
                "out": str(out), "engine": "3.5", "started": "2020-01-01T00:00:00+00:00"})
            status, page = run_page.get_run_results(out, RUN_ID)
        self.assertEqual(status, 200)
        self.assertIn('class="term"', page)
        self.assertIn(".term{", page)


if __name__ == "__main__":
    unittest.main()
