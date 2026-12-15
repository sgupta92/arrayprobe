# SPDX-License-Identifier: BSD-3-Clause
"""Driver-side helpers for the per-particle provenance stamp: the resolver, the stamp fragment and
the currency comparison against stamps written before the key existed."""
from __future__ import annotations

import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import netCDF4
import numpy as np
from tests import _run_flight_state
from tests import test_run_from_config_v35 as _v35_run

from arrayprobe.driver import run_flight
from arrayprobe_uiops import particle_provenance as pp

DATA = Path(__file__).resolve().parent / "data"
FIXTURE = DATA / "demo_flight_v35_proc.call"


def setUpModule():
    _run_flight_state.preserve_module(run_flight)


class TestStampFragment(unittest.TestCase):
    def test_on(self):
        with mock.patch.object(run_flight, "ENGINE", "3.5"), \
                mock.patch.object(run_flight, "PARTICLE_PROVENANCE", True):
            self.assertEqual(run_flight.provenance_fragment(), f" provenance={pp.STAMP_ON}")

    def test_off_adds_no_key(self):
        with mock.patch.object(run_flight, "ENGINE", "3.5"), \
                mock.patch.object(run_flight, "PARTICLE_PROVENANCE", False):
            self.assertEqual(run_flight.provenance_fragment(), "")

    def test_v314_gives_nothing(self):
        with mock.patch.object(run_flight, "ENGINE", "3.1.4"), \
                mock.patch.object(run_flight, "PARTICLE_PROVENANCE", True):
            self.assertEqual(run_flight.provenance_fragment(), "")

    def test_resolver_defaults_off_for_v35_and_cli_wins(self):
        self.assertFalse(run_flight.resolve_particle_provenance("3.5"))
        self.assertTrue(run_flight.resolve_particle_provenance("3.5", "on"))
        self.assertFalse(run_flight.resolve_particle_provenance("3.5", "off", True))
        self.assertFalse(run_flight.resolve_particle_provenance("3.5", None, False))


class TestOldStampStillCurrent(unittest.TestCase):
    def setUp(self):
        self.old = FIXTURE.read_text(encoding="utf-8").strip()
        self.assertIn("engine=3.5", self.old)
        self.assertNotIn("provenance=", self.old)

    def test_absent_equals_off(self):
        want = f"{self.old} provenance={pp.STAMP_OFF}"
        self.assertTrue(run_flight._stamps_equivalent(self.old, want))

    def test_absent_is_not_on(self):
        want = f"{self.old} provenance={pp.STAMP_ON}"
        self.assertFalse(run_flight._stamps_equivalent(self.old, want))


class TestV314Refused(unittest.TestCase):
    def test_explicit_on_is_an_error(self):
        with self.assertRaises(ValueError):
            run_flight.resolve_particle_provenance("3.1.4", "on")
        with self.assertRaises(ValueError):
            run_flight.resolve_particle_provenance("3.1.4", None, True)

    def test_otherwise_off(self):
        self.assertFalse(run_flight.resolve_particle_provenance("3.1.4"))
        self.assertFalse(run_flight.resolve_particle_provenance("3.1.4", "off"))
        self.assertFalse(run_flight.resolve_particle_provenance("3.1.4", None, False))


class TestEngine35Run(_v35_run._RunFlightStateIsolated):
    """A small engine-3.5 run through ``run_flight.main``: the flag reaches the stamp and the
    output, and the default run leaves both out."""

    @classmethod
    def setUpClass(cls):
        _v35_run.setUpModule()

    def _run(self, *extra):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        raw = root / "base160101000000.2DS"
        _v35_run.make_demo_flight.build_demo_flight(raw, n_seconds=3)
        _v35_run._aircraft(root / "aircraft.cdf")
        toml = _v35_run._toml(root, "234c", engine="3.5", profile="stock-v3.5",
                              tas_file="aircraft.cdf", shattering=None, borrowed=True)
        rf = _v35_run.run_flight
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rf.main([str(raw), "--config", str(toml), "--engine", "3.5",
                          "--preset", "DEMO_2DS_H", "--out", str(root / "_decoded"), *extra])
        self.assertEqual(rc, 0, buf.getvalue()[-2000:])
        proc = root / "_decoded" / "proc.base160101000000.H.nc"
        with netCDF4.Dataset(proc) as ds:
            has_var = pp.VARIABLE_NAME in ds.variables
        return rf.read_stamp(proc), has_var

    def test_default_run_has_no_variable_and_no_key(self):
        stamp, has_var = self._run()
        self.assertFalse(has_var)
        self.assertNotIn("provenance=", stamp)

    def test_on_run_writes_the_variable_and_the_on_fragment(self):
        stamp, has_var = self._run("--provenance", "on")
        self.assertTrue(has_var)
        self.assertIn(f" provenance={pp.STAMP_ON}", stamp)


class TestForwardedToParallelPaths(_v35_run._RunFlightStateIsolated):
    """The provenance switch reaches the ``--chunks`` and ``--jobs`` worker processes: a parallel
    run with ``--provenance on`` writes the same per-particle variable as the serial run, and the
    default writes none."""

    @classmethod
    def setUpClass(cls):
        _v35_run.setUpModule()

    def _run(self, *extra):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        raw = root / "base160101000000.2DS"
        _v35_run.make_demo_flight.build_demo_flight(raw, n_seconds=3)
        _v35_run._aircraft(root / "aircraft.cdf")
        toml = _v35_run._toml(root, "234c", engine="3.5", profile="stock-v3.5",
                              tas_file="aircraft.cdf", shattering=None, borrowed=True)
        rf = _v35_run.run_flight
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = rf.main([str(raw), "--config", str(toml), "--engine", "3.5",
                          "--preset", "DEMO_2DS_H", "--out", str(root / "_decoded"), *extra])
        self.assertEqual(rc, 0, buf.getvalue()[-2000:])
        proc = root / "_decoded" / "proc.base160101000000.H.nc"
        with netCDF4.Dataset(proc) as ds:
            values = (np.ma.getdata(ds.variables[pp.VARIABLE_NAME][:]).copy()
                      if pp.VARIABLE_NAME in ds.variables else None)
        return rf.read_stamp(proc), values

    def test_chunks_match_the_serial_run(self):
        _, serial = self._run("--provenance", "on")
        stamp, chunked = self._run("--chunks", "2", "--provenance", "on")
        self.assertIsNotNone(serial)
        self.assertIsNotNone(chunked)
        self.assertTrue(np.array_equal(serial, chunked))
        self.assertIn(f" provenance={pp.STAMP_ON}", stamp)

    def test_chunks_by_default_write_no_variable(self):
        stamp, values = self._run("--chunks", "2")
        self.assertIsNone(values)
        self.assertNotIn("provenance=", stamp)

    def test_jobs_match_the_serial_run(self):
        _, serial = self._run("--provenance", "on")
        stamp, jobbed = self._run("--jobs", "2", "--provenance", "on")
        self.assertIsNotNone(jobbed)
        self.assertTrue(np.array_equal(serial, jobbed))
        self.assertIn(f" provenance={pp.STAMP_ON}", stamp)


class TestV314Untouched(unittest.TestCase):
    def test_no_stamp_key_and_on_is_refused(self):
        with mock.patch.object(run_flight, "ENGINE", "3.1.4"), \
                mock.patch.object(run_flight, "PARTICLE_PROVENANCE", False):
            self.assertEqual(run_flight.provenance_fragment(), "")
        with self.assertRaises(ValueError):
            run_flight.resolve_particle_provenance("3.1.4", "on")


class TestChunkWorkerRejectsABadToken(_v35_run._RunFlightStateIsolated):
    """The hidden ``--_run-chunk`` worker checks its ``provenance=`` token before it opens any
    input, so a mistyped value stops the worker with a message that names the token."""

    @classmethod
    def setUpClass(cls):
        _v35_run.setUpModule()

    def _argv(self, token, out):
        return ["--_run-chunk", str(Path(out) / "none.2DS"), "2DS", "ORACLES",
                "oracles-production", "", "", "0", str(Path(out) / "out.chunk1"), "1", "500",
                "engine=3.5", token]

    def test_a_value_other_than_on_or_off_exits_naming_the_token(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit) as ctx:
                run_flight.main(self._argv("provenance=maybe", d))
        self.assertIn("provenance=", str(ctx.exception))
        self.assertIn("provenance=maybe", str(ctx.exception))


class TestOlderProductIsCurrentUnderTheDefault(unittest.TestCase):
    """A product made before the flag existed is current under a default run and re-made only
    by a run that turns the flag on."""

    def _want(self, old, on):
        with mock.patch.object(run_flight, "ENGINE", "3.5"), \
                mock.patch.object(run_flight, "PARTICLE_PROVENANCE", on):
            return old + run_flight.provenance_fragment()

    def _state(self, old, on):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "proc.base160101000000.H.nc"
            out.write_bytes(b"")
            with mock.patch.object(run_flight, "read_stamp", return_value=old):
                return run_flight.output_state(out, self._want(old, on))

    def test_run_with_the_flag_on_wants_it_redone(self):
        old = FIXTURE.read_text(encoding="utf-8").strip()
        self.assertNotIn("provenance=", old)
        self.assertFalse(run_flight._stamps_equivalent(old, self._want(old, True)))
        self.assertEqual(self._state(old, True), "stale")

    def test_default_run_keeps_it(self):
        old = FIXTURE.read_text(encoding="utf-8").strip()
        self.assertEqual(self._want(old, False), old)
        self.assertEqual(self._state(old, False), "current")


if __name__ == "__main__":
    unittest.main()
