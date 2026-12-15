# SPDX-License-Identifier: BSD-3-Clause
"""Every file name the driver writes gets a real description on the results page's Outputs table,
never the "Output file" fallback. The endings are read from the driver's own source."""

import re
import unittest
from pathlib import Path

from arrayprobe import run_page

DRIVER = Path(run_page.__file__).parent / "driver" / "run_flight.py"
STEM = "base160101000000"


def driver_endings() -> set[str]:
    src = DRIVER.read_text(encoding="utf-8")
    found = set(re.findall(r'''f["']\{[^}"']+\}((?:\.[A-Za-z_0-9]+)+)["']''', src))
    found |= set(re.findall(r'''name \+ ["'](\.[A-Za-z.]+)["']''', src))
    found.discard(".chunk")  # a numbered part name, always followed by digits
    return found


class TestOutputDescriptions(unittest.TestCase):
    def test_the_source_scan_finds_endings(self):
        self.assertTrue({".decode", ".load.json", ".call"} <= driver_endings())

    def test_every_driver_ending_is_described(self):
        for end in sorted(driver_endings()):
            with self.subTest(end=end):
                self.assertNotEqual(run_page._what_it_is(STEM + end), "Output file")

    def test_demo_run_files_are_described(self):
        names = [f"{STEM}.H.nc", f"{STEM}.H.nc.decode", f"{STEM}.NV.csv", f"{STEM}.MK.csv",
                 f"{STEM}.load.json", f"{STEM}.tas.csv", f"proc.{STEM}.H.nc",
                 f"sd.{STEM}.H.nc", f"sd.{STEM}.H.nc.tasqc.json", f"sd.{STEM}.H.nc.call"]
        seen = set()
        for n in names:
            text = run_page._what_it_is(n)
            with self.subTest(name=n):
                self.assertNotIn(text, ("Output file", "netCDF output", "Table (CSV)"))
            seen.add(text)
        self.assertEqual(len(seen), len(names))

    def test_unknown_suffix_falls_back(self):
        self.assertEqual(run_page._what_it_is("something.xyz"), "Output file")


if __name__ == "__main__":
    unittest.main()


PRESUITE_GUARD = True
