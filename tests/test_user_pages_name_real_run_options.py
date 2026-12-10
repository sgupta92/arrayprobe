# SPDX-License-Identifier: BSD-3-Clause
"""A user page never tells ``arrayprobe run`` users to pass an option ``arrayprobe run`` rejects.

0.2.0's "Choosing an engine" page gave ``--stray-pixel off`` and ``--protective off`` as the way
to turn off engine 3.5's default-on corrections. Both are batch-driver options
(``python -m arrayprobe.driver.run_flight``); ``arrayprobe run`` rejects them, so a reader who
followed the page got an argument error. The working off-switch is a key in the run file's
``[enhancements]`` table (``stray_pixel_fix = false``, ``protective = false``, ...), which
``arrayprobe run`` reads and hands to the driver.

Two checks, both read from the parser itself rather than from a list kept here:

1. every ``--option`` on a written ``arrayprobe run ...`` command line, in the README, the
   package README or a ``docs/*.md`` page, is one ``arrayprobe run`` accepts;
2. every ``--option`` in the "Turn it off" column of the default-on table (between the
   ``default-on`` markers) is one ``arrayprobe run`` accepts, so the table's off-switches work
   from the public command.

Pages that document the batch driver itself may name its options; this test does not police
prose, only command lines and the off-switch column.
"""
from __future__ import annotations

import argparse
import re
import unittest
from pathlib import Path

from arrayprobe import cli


def _root() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        if (parent / "docs" / "27-choosing-an-engine.md").is_file():
            return parent
    return None


ROOT = _root()
OPTION = re.compile(r"(?<![\w-])(--[a-z0-9][a-z0-9-]*)")
RUN_LINE = re.compile(r"arrayprobe run\b([^`\n|]*)")


def _run_options() -> set[str]:
    top = cli.build_parser()
    sub = next(a for a in top._actions if isinstance(a, argparse._SubParsersAction))
    run = sub.choices["run"]
    return {s for parser in (top, run) for a in parser._actions for s in a.option_strings}


def _user_pages() -> list[Path]:
    assert ROOT is not None
    pages = [ROOT / "README.md", ROOT / "docs" / "developer" / "PACKAGE_README.md"]
    pages += sorted((ROOT / "docs").glob("*.md"))
    return [p for p in pages if p.is_file()]


@unittest.skipIf(ROOT is None, "the docs tree is not beside this test")
class UserPagesNameRealRunOptions(unittest.TestCase):

    def setUp(self) -> None:
        self.ok = _run_options()

    def test_the_parser_is_read(self) -> None:
        # The check below is only as good as the option set it compares against.
        self.assertIn("--yes", self.ok)
        self.assertIn("--enhancements", self.ok)
        self.assertNotIn("--stray-pixel", self.ok)

    def test_every_option_on_an_arrayprobe_run_command_line_exists(self) -> None:
        bad, seen = [], 0
        for page in _user_pages():
            text = page.read_text(encoding="utf-8")
            for i, line in enumerate(text.splitlines(), 1):
                for m in RUN_LINE.finditer(line):
                    for opt in OPTION.findall(m.group(1)):
                        seen += 1
                        if opt not in self.ok:
                            bad.append(f"{page.relative_to(ROOT)}:{i}: {opt}")
        self.assertGreater(seen, 0, "no arrayprobe run command line found; the scan is broken")
        self.assertEqual(bad, [], "options `arrayprobe run` rejects, given on a command line")

    def test_the_default_on_off_switches_work_from_arrayprobe_run(self) -> None:
        page = ROOT / "docs" / "27-choosing-an-engine.md"
        text = page.read_text(encoding="utf-8")
        start, end = text.index("<!-- default-on:begin -->"), text.index("<!-- default-on:end -->")
        rows = [r for r in text[start:end].splitlines() if r.startswith("|")][2:]
        self.assertGreater(len(rows), 5, "the default-on table was not found")
        bad = []
        for row in rows:
            off = row.strip().strip("|").split("|")[-1]
            bad += [f"{row[:60]}... {opt}" for opt in OPTION.findall(off) if opt not in self.ok]
        self.assertEqual(bad, [], "off-switches `arrayprobe run` rejects")

    def test_the_check_fires_on_the_0_2_0_wording(self) -> None:
        # The row as 0.2.0 first shipped it must fail the off-switch check.
        old = ("| 3.5 | `stray_pixel_fix` | every probe | `--stray-pixel off`, or "
               "`[enhancements] stray_pixel_fix = false` |")
        off = old.strip().strip("|").split("|")[-1]
        self.assertEqual([o for o in OPTION.findall(off) if o not in self.ok], ["--stray-pixel"])


if __name__ == "__main__":
    unittest.main()
