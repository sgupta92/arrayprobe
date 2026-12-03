# SPDX-License-Identifier: BSD-3-Clause
"""Without the v3.1.4 engine, no help text names a v3.1.4-only default, profile or claim.

The engine is made absent with its own test switch, ``ARRAYPROBE_FORCE_V314_ABSENT=1``
(``arrayprobe_uiops.engine_absence.engine_present`` reads it on every call), so the help is
the one a distribution without the engine prints. The present-engine wording is checked too,
so the gate is shown to switch rather than to have lost the sentence.
"""

from __future__ import annotations

import io
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock


def _help(main, argv) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf), mock.patch.dict(os.environ, {"COLUMNS": "100000"}):
        try:
            main(argv)
        except SystemExit:
            pass
    return buf.getvalue()


def _cli_main(argv):
    from arrayprobe import cli
    return cli.main(argv)


def _run_flight_main(argv):
    from arrayprobe.driver import run_flight
    return run_flight.main(argv)


def _flat(text: str) -> str:
    return " ".join(text.split())


def setUpModule():
    # Restore the driver's UPPER_CASE globals when this module finishes.
    from tests import _run_flight_state

    from arrayprobe.driver import run_flight
    _run_flight_state.preserve_module(run_flight)


class TestHelpWithoutTheEngine(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ARRAYPROBE_FORCE_V314_ABSENT": "1"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def _assert_clean(self, text: str) -> None:
        flat = _flat(text)
        self.assertTrue(flat, "help printed nothing")
        self.assertNotIn("Default: oracles-production,", flat)
        self.assertNotIn("STOCK_V314", flat)
        self.assertNotIn("reproduce the archived ORACLES 2016 2D-S products exactly", flat)

    def test_top_level_help_names_no_v314(self):
        text = _help(_cli_main, ["--help"])
        self._assert_clean(text)
        description = _flat(text).split("options:")[0]
        self.assertNotIn("3.1.4", description)

    def test_run_help(self):
        self._assert_clean(_help(_cli_main, ["run", "--help"]))

    def test_run_flight_help(self):
        text = _help(_run_flight_main, ["--help"])
        self.assertIn("--profile", text)
        self._assert_clean(text)


class TestHelpWithTheEngine(unittest.TestCase):
    """The gated wording still prints where the engine is installed."""

    def test_run_flight_help_keeps_the_v314_wording(self):
        from arrayprobe.driver import run_flight
        with mock.patch.object(run_flight, "_v314_engine_present", return_value=True):
            flat = _flat(_help(_run_flight_main, ["--help"]))
        self.assertIn("Default: oracles-production,", flat)
        self.assertIn("(STOCK_V314)", flat)
        self.assertIn("reproduce the archived ORACLES 2016 2D-S products exactly", flat)


if __name__ == "__main__":
    unittest.main()
