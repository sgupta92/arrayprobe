# SPDX-License-Identifier: BSD-3-Clause
"""Driver-side switch for the hollow-window correction (window centred): the resolver, the stamp
fragment and the currency comparison against stamps written before the key existed."""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from tests import _run_flight_state

from arrayprobe.driver import run_flight

FIXTURE = Path(__file__).resolve().parent / "data" / "demo_flight_v35_proc.call"


def setUpModule():
    _run_flight_state.preserve_module(run_flight)


class TestResolver(unittest.TestCase):
    def test_v35_default_is_the_constant(self):
        self.assertIs(run_flight.resolve_hollow_window("3.5"),
                      run_flight.HOLLOW_WINDOW_FIX_DEFAULT)
        with mock.patch.object(run_flight, "HOLLOW_WINDOW_FIX_DEFAULT", True):
            self.assertTrue(run_flight.resolve_hollow_window("3.5"))
        with mock.patch.object(run_flight, "HOLLOW_WINDOW_FIX_DEFAULT", False):
            self.assertFalse(run_flight.resolve_hollow_window("3.5"))
            self.assertTrue(run_flight.resolve_hollow_window("3.5", "on"))
            self.assertTrue(run_flight.resolve_hollow_window("3.5", None, True))

    def test_cli_off_and_config_false_turn_it_off(self):
        self.assertFalse(run_flight.resolve_hollow_window("3.5", "off"))
        self.assertFalse(run_flight.resolve_hollow_window("3.5", None, False))
        self.assertTrue(run_flight.resolve_hollow_window("3.5", "on", False))

    def test_protective_off_turns_it_off(self):
        self.assertFalse(run_flight.resolve_hollow_window("3.5", None, None, "off"))
        self.assertFalse(run_flight.resolve_hollow_window("3.5", "on", None, "off"))
        self.assertTrue(run_flight.resolve_hollow_window("3.5", "on", None, "on"))

    def test_v314_never_gets_it(self):
        self.assertFalse(run_flight.resolve_hollow_window("3.1.4"))
        self.assertFalse(run_flight.resolve_hollow_window("3.1.4", "off"))
        with self.assertRaises(ValueError):
            run_flight.resolve_hollow_window("3.1.4", "on")
        with self.assertRaises(ValueError):
            run_flight.resolve_hollow_window("3.1.4", None, True)


class TestStampFragment(unittest.TestCase):
    def test_on_and_off(self):
        with mock.patch.object(run_flight, "ENGINE", "3.5"):
            with mock.patch.object(run_flight, "HOLLOW_WINDOW", True):
                self.assertEqual(run_flight.hollow_window_fragment(), " hollow_window=on")
            with mock.patch.object(run_flight, "HOLLOW_WINDOW", False):
                # An uncorrected run writes no key, so its stamp is unchanged.
                self.assertEqual(run_flight.hollow_window_fragment(), "")

    def test_v314_stamp_carries_no_key(self):
        with mock.patch.object(run_flight, "ENGINE", "3.1.4"), \
                mock.patch.object(run_flight, "HOLLOW_WINDOW", True):
            self.assertEqual(run_flight.hollow_window_fragment(), "")


class TestOldStampReadsOff(unittest.TestCase):
    def setUp(self):
        self.old = FIXTURE.read_text(encoding="utf-8").strip()
        self.assertIn("engine=3.5", self.old)
        self.assertNotIn("hollow_window=", self.old)

    def test_absent_equals_off(self):
        self.assertTrue(run_flight._stamps_equivalent(self.old, f"{self.old} hollow_window=off"))

    def test_absent_is_not_on(self):
        self.assertFalse(run_flight._stamps_equivalent(self.old, f"{self.old} hollow_window=on"))


if __name__ == "__main__":
    unittest.main()
