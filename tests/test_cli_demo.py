# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe demo`` and a bare ``arrayprobe`` (0.2.0, item 3: the first run in one command).

A first-time user types ``arrayprobe`` and gets the command to try, not argparse's error
(exit 2 before 0.2.0); ``arrayprobe demo`` makes the synthetic flight and processes it, and
must write the same files as the two commands it replaces typed by hand.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np
from netCDF4 import Dataset
from tests._driver_state import restore, snapshot
from tests._slow import slow

from arrayprobe import cli


def _quiet(argv):
    """Run the CLI with stdout and stderr captured; returns (rc, out, err)."""
    out, err = io.StringIO(), io.StringIO()
    # The demo drives the batch driver in-process; its module state (TAS_FILE naming a file in
    # this test's temporary folder, among others) is put back afterwards so no later test
    # inherits it (CI, 2026-12-08: tests/_driver_state.py).
    saved = snapshot()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(argv)
    finally:
        restore(saved)
    return rc, out.getvalue(), err.getvalue()


def _netcdf_equal(a: Path, b: Path) -> list[str]:
    """Differences between two netCDF files, the write-time attributes aside.

    The sd file spells its write time ``Creation_Time``, the others ``Creation Time``.
    """
    clock = ("Creation Time", "Creation_Time")
    diffs = []
    with Dataset(a) as da, Dataset(b) as db:
        attrs_a = {k: da.getncattr(k) for k in da.ncattrs() if k not in clock}
        attrs_b = {k: db.getncattr(k) for k in db.ncattrs() if k not in clock}
        if attrs_a.keys() != attrs_b.keys():
            diffs.append(f"{a.name}: global attribute names differ")
        else:
            diffs += [f"{a.name}: attribute {k}" for k in attrs_a
                      if str(attrs_a[k]) != str(attrs_b[k])]
        if da.variables.keys() != db.variables.keys():
            diffs.append(f"{a.name}: variable names differ")
            return diffs
        for name in da.variables:
            va, vb = da.variables[name], db.variables[name]
            va.set_auto_maskandscale(False)
            vb.set_auto_maskandscale(False)
            if not np.array_equal(va[...], vb[...], equal_nan=va.dtype.kind == "f"):
                diffs.append(f"{a.name}: variable {name}")
    return diffs


class TestBareCommand(unittest.TestCase):

    def test_bare_arrayprobe_prints_start_here_and_exits_0(self):
        rc, out, err = _quiet([])
        self.assertEqual(rc, 0)
        self.assertIn("arrayprobe demo", out)
        self.assertIn("arrayprobe --help", out)
        self.assertIn("https://sgupta92.github.io/arrayprobe/", out)
        self.assertEqual(err, "")

    def test_other_parse_errors_still_exit_2(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            cli.main(["no-such-command"])
        self.assertEqual(cm.exception.code, 2)

    def test_demo_is_listed_first_in_help(self):
        sub = next(a for a in cli.build_parser()._actions
                   if a.__class__.__name__ == "_SubParsersAction")
        self.assertEqual(next(iter(sub.choices)), "demo")


class TestDemoRefuses(unittest.TestCase):

    def test_a_folder_with_files_is_refused_and_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            keep = Path(d) / "keep.txt"
            keep.write_text("mine", encoding="utf-8")
            rc, out, err = _quiet(["demo", d])
            self.assertEqual(rc, 2)
            self.assertIn("not an empty folder", err)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["keep.txt"])

    def test_a_file_in_place_of_the_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "x"
            f.write_text("", encoding="utf-8")
            rc, _, err = _quiet(["demo", str(f)])
            self.assertEqual(rc, 2)
            self.assertIn("not an empty folder", err)


@slow
class TestDemoRuns(unittest.TestCase):
    """End to end: about 10-30 s per run on the development machine (2026-12-04)."""

    def test_demo_writes_every_listed_output(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "demo"
            rc, out, _ = _quiet(["demo", str(folder)])
            self.assertEqual(rc, 0, out[-2000:])
            for name, _what in cli.demo_outputs():
                if name.startswith("*"):
                    self.assertTrue(list(folder.glob(name)), name)
                else:
                    self.assertTrue((folder / name).is_file(), name)
                    self.assertIn(name, out)

    def test_demo_equals_the_two_commands_it_replaces(self):
        # Both runs write to the same path, one after the other: the files record their
        # input's full path ('Image Source' and others), so two folders would differ there.
        with tempfile.TemporaryDirectory() as d:
            by_hand, by_demo = Path(d) / "run", Path(d) / "kept"
            rc, out, _ = _quiet(["demo", str(by_hand)])
            self.assertEqual(rc, 0, out[-2000:])
            by_hand.rename(by_demo)
            raw = by_hand / f"{cli._DEMO_STEM}.2DS"
            self.assertEqual(_quiet(["make-demo-flight", "--dense", "--with-config",
                                     str(raw)])[0], 0)
            self.assertEqual(_quiet(["run", str(by_hand / "run.toml"), str(raw), "--yes"])[0], 0)
            diffs = []
            for a in sorted(by_demo.iterdir()):
                b = by_hand / a.name
                if a.is_dir() or a.name.endswith(".load.json"):
                    continue  # the run's own load record: the machine's state, not output
                self.assertTrue(b.exists(), a.name)
                if a.suffix in (".nc", ".cdf"):
                    diffs += _netcdf_equal(a, b)
                elif a.read_bytes() != b.read_bytes():
                    diffs.append(a.name)
            self.assertEqual(diffs, [])


if __name__ == "__main__":
    unittest.main()
