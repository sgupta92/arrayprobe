# SPDX-License-Identifier: BSD-3-Clause
"""A raw file the combine stage cannot read a date from is refused at preflight, not at combine.

The combine stage takes the flight date and start time from characters 5-16 of the raw file's name
(``base<YYMMDDHHMMSS>``). A file renamed to ``myflight.2DS`` used to decode, process and size,
then end in an ``int()`` traceback at combine (0.2.0 cold-reader review, 2026-12-08). The
preflight now names the file and what the name must look like, before any stage runs.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from arrayprobe.driver import run_flight


class CombineStemProblems(unittest.TestCase):

    def test_a_probe_written_name_passes(self):
        for name in ("base160906064017.2DS", "base160101000000.2DS", "imag190828120000.CIP"):
            with self.subTest(name=name):
                self.assertEqual([], run_flight.combine_stem_problems([Path(name)]))

    def test_a_renamed_file_is_named_with_the_shape_it_needs(self):
        for name in ("myflight.2DS", "base1609.2DS", "base16090606401x.2DS"):
            with self.subTest(name=name):
                lines = run_flight.combine_stem_problems([Path(name)])
                self.assertEqual(1, len(lines))
                self.assertIn(name, lines[0])
                self.assertIn("YYMMDDHHMMSS", lines[0])

    def test_the_check_agrees_with_what_combine_reads(self):
        # flight_group is the date key combine groups by; a passing name yields six digits.
        stem = "base160906064017"
        self.assertEqual([], run_flight.combine_stem_problems([Path(stem + ".2DS")]))
        self.assertEqual("160906", run_flight.flight_group(stem))


class ARawFileWhereTheSettingsGo(unittest.TestCase):
    """``arrayprobe run myflight.2DS`` used to answer only "TOML must be UTF-8"."""

    def _error(self, name: str) -> str:
        import tempfile

        from arrayprobe.config import ConfigError, _read_toml
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(b"\x00\x01\xfe\xff binary probe records")
            with self.assertRaises(ConfigError) as cm:
                _read_toml(path)
        return str(cm.exception)

    def test_a_raw_file_gets_the_argument_order(self):
        self.assertIn("arrayprobe run <run.toml> <raw file>", self._error("myflight.2DS"))

    def test_a_toml_file_gets_no_such_hint(self):
        self.assertNotIn("<raw file>", self._error("run.toml"))


if __name__ == "__main__":
    unittest.main()
