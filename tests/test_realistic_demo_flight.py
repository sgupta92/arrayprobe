# SPDX-License-Identifier: BSD-3-Clause
"""The realistic-looking synthetic demo flight is deterministic, stateless and labelled.

Fast tests on a 12-second build (about 0.3 s). The full 110-second default build
takes about 20 s and is pinned here as constants only, not built.
"""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np

from arrayprobe.tools import make_realistic_demo_flight as m
from arrayprobe.tools.make_demo_flight import demo_aircraft_path

#: numpy version the digests below were measured with; numpy does not promise
#: identical Generator streams across feature releases.
PINNED_NUMPY = "2.5.3"
SHA_12S = "4571d0cdc41f3d93c996a04c22e10c37339879bce8efb94a8d1747545828de14"
BYTES_12S = 98736
STATS_12S = {"particles": 468, "bursts": 0, "edge": 18}
#: The default 110-second build, measured with numpy 2.5.3 (not built here).
SHA_110S = "3284a2128e82ec0bc2eda6a9be5071fd199eaff33d88cd12f9e0764196630b28"
STATS_110S = {"particles": 19274, "bursts": 6, "edge": 673}


def _sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class TestDeterminism(unittest.TestCase):
    def test_same_seed_same_bytes_and_other_seed_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, sa = m.build_realistic_demo_flight(Path(tmp) / "a.2DS", n_seconds=12)
            b, sb = m.build_realistic_demo_flight(Path(tmp) / "b.2DS", n_seconds=12)
            c, _ = m.build_realistic_demo_flight(Path(tmp) / "c.2DS", n_seconds=12, seed=1)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(sa, sb)
            self.assertNotEqual(_sha(a), _sha(c))

    def test_digest_and_stats_are_pinned(self):
        if np.__version__ != PINNED_NUMPY:
            self.skipTest(f"digest pinned for numpy {PINNED_NUMPY}, running {np.__version__}")
        with tempfile.TemporaryDirectory() as tmp:
            p, stats = m.build_realistic_demo_flight(Path(tmp) / "a.2DS", n_seconds=12)
            self.assertEqual(p.stat().st_size, BYTES_12S)
            self.assertEqual(_sha(p), SHA_12S)
            self.assertEqual(stats, STATS_12S)


class TestNoModuleState(unittest.TestCase):
    def test_truth_is_returned_only_on_request(self):
        self.assertFalse(hasattr(m, "LAST_TRUE_D"))
        with tempfile.TemporaryDirectory() as tmp:
            _, plain = m.build_realistic_demo_flight(Path(tmp) / "a.2DS", n_seconds=12)
            p, stats = m.build_realistic_demo_flight(Path(tmp) / "b.2DS", n_seconds=12,
                                                     return_truth=True)
            self.assertNotIn("true_d_um", plain)
            truth = stats["true_d_um"]
            self.assertEqual(len(truth), 12)
            self.assertTrue(all(((d >= m.D_MIN_UM) & (d <= m.D_MAX_UM)).all() for d in truth))
            # No bursts in 12 s, so every particle written is one true diameter
            # (a packet too large for a record is skipped, hence <=).
            self.assertEqual(stats["bursts"], 0)
            self.assertLessEqual(stats["particles"], sum(d.size for d in truth))
            self.assertEqual(p.read_bytes(),
                             (Path(tmp) / "a.2DS").read_bytes())

    def test_clear_air_has_far_fewer_particles_than_cloud(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, stats = m.build_realistic_demo_flight(Path(tmp) / "a.2DS", n_seconds=40,
                                                     return_truth=True)
        n = [d.size for d in stats["true_d_um"]]
        clear, cloud = np.mean(n[:5]), np.mean(n[20:35])
        self.assertLess(clear * 5, cloud)


class TestAircraftFile(unittest.TestCase):
    def test_aircraft_file_covers_the_flight_and_is_labelled_synthetic(self):
        import netCDF4

        with tempfile.TemporaryDirectory() as tmp:
            raw, _ = m.build_realistic_demo_flight(Path(tmp) / "base160101000000.2DS",
                                                   n_seconds=12)
            out = m.write_realistic_aircraft(raw, n_seconds=12)
            self.assertEqual(Path(out), Path(demo_aircraft_path(raw)))
            with netCDF4.Dataset(str(out)) as ds:
                t = np.asarray(ds["Time"][:])
                tas = np.asarray(ds["TAS"][:])
                self.assertIn("SYNTHETIC", ds.getncattr("source"))
                self.assertEqual(ds.getncattr("synthetic"), "yes")
        self.assertEqual(t[0], 55950.0)   # 05:59:50, ten seconds before 06:00:00
        self.assertEqual(t[-1], 60021.0)  # 06:00:21, ten seconds after the last 06:00:11
        self.assertEqual(t.size, 32)
        self.assertTrue(np.all(np.abs(tas - m.TAS_MPS) < 5))


class TestCommandLine(unittest.TestCase):
    """``arrayprobe make-demo-flight --realistic``, through the CLI and the tool."""

    def _cli(self, argv):
        import contextlib
        import io

        from arrayprobe.cli import main as cli_main
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = cli_main(argv)
            except SystemExit as exc:
                rc = exc.code
        return rc, out.getvalue(), err.getvalue()

    def test_realistic_writes_raw_and_synthetic_aircraft(self):
        import netCDF4

        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "base160101000000.2DS"
            rc, out, _ = self._cli(["make-demo-flight", str(raw), "--realistic",
                                    "--seconds", "8"])
            self.assertEqual(rc, 0)
            self.assertTrue(raw.is_file() and raw.stat().st_size > 0)
            self.assertIn("SYNTHETIC", out)
            self.assertIn("not a measurement", out)
            aircraft = Path(demo_aircraft_path(raw))
            self.assertTrue(aircraft.is_file())
            with netCDF4.Dataset(str(aircraft)) as ds:
                self.assertEqual(ds.getncattr("synthetic"), "yes")
                self.assertIn("SYNTHETIC", ds.getncattr("source"))
                self.assertEqual(ds["Time"].size, 8 + 20)

    def test_realistic_with_dense_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "base160101000000.2DS"
            rc, _, err = self._cli(["make-demo-flight", str(raw), "--realistic", "--dense"])
            self.assertEqual(rc, 2)
            self.assertIn("--realistic and --dense", err)
            self.assertFalse(raw.exists())

    def test_too_short_realistic_flight_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "base160101000000.2DS"
            rc, _, err = self._cli(["make-demo-flight", str(raw), "--realistic",
                                    "--seconds", "1"])
            self.assertEqual(rc, 2)
            self.assertIn("--seconds must be at least 2", err)
            self.assertFalse(raw.exists())

    def test_seconds_default_depends_on_the_kind(self):
        from arrayprobe.tools import make_demo_flight as tool
        self.assertEqual(tool.REALISTIC_DEFAULT_SECONDS, 110)
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "base160101000000.2DS"
            rc, out, _ = self._cli(["make-demo-flight", str(raw)])
            self.assertEqual(rc, 0)
            self.assertIn("(5 synthetic seconds", out)


if __name__ == "__main__":
    unittest.main()
