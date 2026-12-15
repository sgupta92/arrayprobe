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



# ---------------------------------------------------------------------------------------------
# Prose: a paragraph that names a batch-driver-only option says it is the batch driver's.
# ---------------------------------------------------------------------------------------------

DRIVER_WORDS = ("batch driver", "run_flight")
PROSE_SKIP = {"13-cli-reference.md"}   # the generated --help of every subcommand


class _Parsed(Exception):
    pass


def _driver_options() -> set[str]:
    """The batch driver's options, read from its own parser.

    The driver builds its parser inside ``main``; ``parse_args`` is intercepted so the built
    parser is captured before anything runs.
    """
    from unittest import mock

    from arrayprobe.driver import run_flight

    def grab(self, *args, **kwargs):
        raise _Parsed(self)

    with mock.patch.object(argparse.ArgumentParser, "parse_args", grab):
        try:
            run_flight.main(["x.2DS"])
        except _Parsed as got:
            return {s for a in got.args[0]._actions for s in a.option_strings}
    raise AssertionError("the batch driver returned without parsing its arguments")


def _public_options() -> set[str]:
    """Every option of ``arrayprobe`` and of every subcommand, nested ones included."""
    out, todo = set(), [cli.build_parser()]
    while todo:
        parser = todo.pop()
        for a in parser._actions:
            out.update(a.option_strings)
            if isinstance(a, argparse._SubParsersAction):
                todo.extend(a.choices.values())
    return out


def _driver_only() -> set[str]:
    return _driver_options() - _public_options()


def _paragraphs(text: str):
    """Yield (first line number, lines) for each paragraph outside fenced code blocks."""
    block, start, fenced = [], 0, False
    for i, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            if block:
                yield start, block
            block = []
            continue
        if fenced:
            continue
        if line.strip():
            if not block:
                start = i
            block.append(line)
        elif block:
            yield start, block
            block = []
    if block:
        yield start, block


def _prose_hits(text: str, only: set[str]) -> list[tuple[int, str]]:
    hits = []
    for start, lines in _paragraphs(text):
        if any(w in " ".join(lines).lower() for w in DRIVER_WORDS):
            continue
        for k, line in enumerate(lines):
            hits += [(start + k, opt) for opt in OPTION.findall(line) if opt in only]
    return hits


def _prose_pages() -> list[Path]:
    assert ROOT is not None
    pages = [p for p in sorted((ROOT / "docs").glob("*.md")) if p.name not in PROSE_SKIP]
    pages.append(ROOT / "docs" / "developer" / "PACKAGE_README.md")
    return [p for p in pages if p.is_file()]


# Paragraphs that name a batch-driver-only option without saying so, as of this check's
# arrival: (page, option). Each entry goes when its page is reworded; an entry that no longer
# occurs fails test_every_known_hit_still_occurs, so the list only shrinks.
KNOWN_HITS: set[tuple[str, str]] = {
    # KNOWN_HITS_BEGIN
    # KNOWN_HITS_END
}


@unittest.skipIf(ROOT is None, "the docs tree is not beside this test")
class ProseNamesTheBatchDriver(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.only = _driver_only()
        cls.hits: dict[tuple[str, str], list[int]] = {}
        for page in _prose_pages():
            rel = page.relative_to(ROOT).as_posix()
            for line, opt in _prose_hits(page.read_text(encoding="utf-8"), cls.only):
                cls.hits.setdefault((rel, opt), []).append(line)

    def test_the_driver_only_set_is_read_from_both_parsers(self) -> None:
        self.assertIn("--tas-source", self.only)
        self.assertIn("--stray-pixel", self.only)
        # Accepted by a public subcommand somewhere, so not driver-only.
        for opt in ("--out", "--preset", "--engine", "--tas-file", "--probe-case"):
            self.assertNotIn(opt, self.only, opt)

    def test_no_new_paragraph_names_a_driver_only_option_unlabelled(self) -> None:
        new = sorted(f"{page}:{line}: {opt}" for (page, opt), lines in self.hits.items()
                     if (page, opt) not in KNOWN_HITS for line in lines)
        self.assertEqual(new, [], "a paragraph names a batch-driver-only option without "
                                  "saying 'batch driver' (or run_flight)")

    def test_every_known_hit_still_occurs(self) -> None:
        stale = sorted(f"{page}: {opt}" for page, opt in KNOWN_HITS
                       if (page, opt) not in self.hits)
        self.assertEqual(stale, [], "KNOWN_HITS entries that no longer occur; remove them")

    def test_the_check_fires_on_a_planted_page(self) -> None:
        bare = "Pass `--tas-source probe` to read the airspeed from the probe."
        said = "The batch driver takes `--tas-source probe` to read the airspeed."
        fenced = "```" + chr(10) + "python -m x --tas-source probe" + chr(10) + "```"
        nl2 = chr(10) * 2
        self.assertEqual(_prose_hits(bare, self.only), [(1, "--tas-source")])
        self.assertEqual(_prose_hits(said, self.only), [])
        self.assertEqual(_prose_hits("Intro." + nl2 + bare, self.only), [(3, "--tas-source")])
        self.assertEqual(_prose_hits(fenced, self.only), [])


if __name__ == "__main__":
    unittest.main()


def setUpModule():
    # Restore the driver's UPPER_CASE globals when this module finishes: the option set is
    # read by calling run_flight.main up to argument parsing.
    from tests import _run_flight_state

    from arrayprobe.driver import run_flight
    _run_flight_state.preserve_module(run_flight)
