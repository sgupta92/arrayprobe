# SPDX-License-Identifier: BSD-3-Clause
"""The run record inside every v3.5 netCDF product (0.3.0, COPS lesson 1).

``run_flight.write_stamp`` writes the ``.call`` text into the product as the global
attributes ``arrayprobe_call`` and ``arrayprobe_call_sha256`` before writing the sidecar,
so a copied file still says how it was made. Pinned here: (1) the demo flight under engine
3.5 carries, in every netCDF product with a sidecar, exactly the sidecar's text and its
hash; (2) a v3.1.4 write leaves the file untouched; (3) a 64 KiB attribute round-trips in
NETCDF3_CLASSIC.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from netCDF4 import Dataset
from tests._driver_state import restore, snapshot

from arrayprobe import cli
from arrayprobe.driver import run_flight as rf


def _classic(path: Path) -> Path:
    with Dataset(path, "w", format="NETCDF3_CLASSIC") as ds:
        ds.createDimension("x", 3)
        v = ds.createVariable("v", "f8", ("x",))
        v[:] = [1.0, 2.0, 3.0]
        ds.setncattr("Creation Time", "now")
    return path


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class TestDemoProductsCarryTheirCall(unittest.TestCase):
    """End to end on the dense demo flight (engine 3.5, about 10-30 s)."""

    def test_every_netcdf_product_carries_its_sidecar_text(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "demo"
            out, err = io.StringIO(), io.StringIO()
            saved = snapshot()
            try:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = cli.main(["demo", str(folder)])
            finally:
                restore(saved)
            self.assertEqual(rc, 0, out.getvalue()[-2000:])
            checked = 0
            for sidecar in sorted(folder.rglob("*.call")):
                product = sidecar.with_name(sidecar.name[: -len(".call")])
                if not (product.is_file() and rf._is_netcdf(product)):
                    continue
                text = sidecar.read_text().strip()
                self.assertTrue(text.startswith("engine=3.5"), text[:80])
                with Dataset(product) as ds:
                    self.assertIn(rf.CALL_ATTR, ds.ncattrs(), product.name)
                    self.assertEqual(ds.getncattr(rf.CALL_ATTR), text, product.name)
                    self.assertEqual(ds.getncattr(rf.CALL_SHA_ATTR), _sha(text), product.name)
                checked += 1
            self.assertGreaterEqual(checked, 2, "expected at least the proc and sd products")


class TestWriteStampUnit(unittest.TestCase):
    def test_v35_write_puts_text_and_hash_inside_before_the_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            p = _classic(Path(d) / "x.nc")
            label = "engine=3.5 stage=sd counts=1"
            with mock.patch.object(rf, "ENGINE", "3.5"):
                rf.write_stamp(p, label)
            with Dataset(p) as ds:
                self.assertEqual(ds.getncattr(rf.CALL_ATTR), label)
                self.assertEqual(ds.getncattr(rf.CALL_SHA_ATTR), _sha(label))
                self.assertEqual(ds.data_model, "NETCDF3_CLASSIC")
            self.assertEqual(rf.read_stamp(p), label)

    def test_v314_engine_leaves_the_file_byte_identical(self):
        with tempfile.TemporaryDirectory() as d:
            p = _classic(Path(d) / "x.nc")
            before = p.read_bytes()
            with mock.patch.object(rf, "ENGINE", "3.1.4"):
                rf.write_stamp(p, "engine=3.1.4 stage=sd")
            self.assertEqual(p.read_bytes(), before)
            self.assertEqual(rf.read_stamp(p), "engine=3.1.4 stage=sd")

    def test_v314_label_under_another_engine_global_is_still_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            p = _classic(Path(d) / "x.nc")
            before = p.read_bytes()
            with mock.patch.object(rf, "ENGINE", "3.5"):
                rf.write_stamp(p, "engine=3.1.4 stage=proc")
            self.assertEqual(p.read_bytes(), before)

    def test_non_netcdf_output_gets_only_the_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.csv"
            p.write_bytes(b"a,b\n1,2\n")
            with mock.patch.object(rf, "ENGINE", "3.5"):
                rf.write_stamp(p, "engine=3.5 stage=hk")
            self.assertEqual(p.read_bytes(), b"a,b\n1,2\n")
            self.assertEqual(rf.read_stamp(p), "engine=3.5 stage=hk")


class TestClassicLongAttribute(unittest.TestCase):
    def test_64_kib_attribute_round_trips_in_netcdf3_classic(self):
        text = ("engine=3.5 " + "k=v " * 20000)[: 64 * 1024]
        self.assertEqual(len(text.encode("utf-8")), 64 * 1024)
        with tempfile.TemporaryDirectory() as d:
            p = _classic(Path(d) / "x.nc")
            rf.write_call_attribute(p, text)
            with Dataset(p) as ds:
                self.assertEqual(ds.data_model, "NETCDF3_CLASSIC")
                self.assertEqual(ds.getncattr(rf.CALL_ATTR), text)
                self.assertEqual(ds.getncattr(rf.CALL_SHA_ATTR), _sha(text))
                self.assertEqual(list(ds.variables["v"][:]), [1.0, 2.0, 3.0])


class TestReaderFallsBackToTheInFileCopy(unittest.TestCase):
    """read_stamp / output_state with the in-file copy (design, reader section)."""

    LABEL = "engine=3.5 stage=sd counts=1"

    def _stamped(self, d: str) -> Path:
        p = _classic(Path(d) / "x.nc")
        with mock.patch.object(rf, "ENGINE", "3.5"):
            rf.write_stamp(p, self.LABEL)
        return p

    def test_sidecar_removed_reads_the_stamp_from_the_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._stamped(d)
            rf.call_path(p).unlink()
            self.assertEqual(rf.read_stamp(p), self.LABEL)
            self.assertEqual(rf.output_state(p, self.LABEL), "current")

    def test_sidecar_edited_to_differ_is_stale(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._stamped(d)
            other = "engine=3.5 stage=sd counts=2"
            rf.call_path(p).write_text(other + "\n")
            self.assertEqual(rf.output_state(p, other), "stale")

    def test_bad_in_file_hash_with_no_sidecar_is_unstamped(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._stamped(d)
            rf.call_path(p).unlink()
            with Dataset(p, "a") as ds:
                ds.setncattr(rf.CALL_SHA_ATTR, "0" * 64)
            self.assertIsNone(rf.read_stamp(p))
            self.assertEqual(rf.output_state(p, self.LABEL), "unstamped")

    def test_bad_in_file_hash_does_not_make_a_good_sidecar_stale(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._stamped(d)
            with Dataset(p, "a") as ds:
                ds.setncattr(rf.CALL_ATTR, "engine=3.5 tampered")
            self.assertEqual(rf.output_state(p, self.LABEL), "current")


if __name__ == "__main__":
    unittest.main()


def _run_demo_copy(folder: Path, *extra: str) -> None:
    """Write the dense demo flight into ``folder`` and run it under engine 3.5."""
    from arrayprobe.tools import make_demo_flight

    raw = folder / "base160101000000.2DS"
    with contextlib.redirect_stdout(io.StringIO()):
        make_demo_flight.main([str(raw), "--dense", "--with-config"])
    out, err = io.StringIO(), io.StringIO()
    saved = snapshot()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(["run", str(folder / "run.toml"), str(raw), "--yes", *extra])
    finally:
        restore(saved)
    if rc != 0:
        raise AssertionError((out.getvalue() + err.getvalue())[-2000:])


def _call_texts(folder: Path) -> dict[str, tuple[str, str]]:
    """Product name -> (sidecar text, in-file text) for every netCDF product with a sidecar."""
    found = {}
    for sidecar in sorted(folder.rglob("*.call")):
        product = sidecar.with_name(sidecar.name[: -len(".call")])
        if not (product.is_file() and rf._is_netcdf(product)):
            continue
        with Dataset(product) as ds:
            found[product.name] = (sidecar.read_text().strip(),
                                   ds.getncattr(rf.CALL_ATTR))
    return found


def _strip(text: str, folder: Path) -> str:
    return text.replace(str(folder), "<out>").replace(folder.as_posix(), "<out>")


class TestSerialAndChunkedCarryTheSameCall(unittest.TestCase):
    """A chunked run merges its chunk files, so its product must be stamped like a serial one."""

    def test_in_file_call_matches_apart_from_the_sidecar_differences(self):
        with tempfile.TemporaryDirectory() as d:
            serial, chunked = Path(d) / "serial", Path(d) / "chunked"
            serial.mkdir()
            chunked.mkdir()
            _run_demo_copy(serial)
            _run_demo_copy(chunked, "--chunks", "2")
            a, b = _call_texts(serial), _call_texts(chunked)
            self.assertGreaterEqual(len(a), 2)
            self.assertEqual(sorted(a), sorted(b))
            for name in a:
                with self.subTest(product=name):
                    side_a, file_a = a[name]
                    side_b, file_b = b[name]
                    self.assertEqual(file_a, side_a)
                    self.assertEqual(file_b, side_b)
                    self.assertEqual(_strip(file_a, serial), _strip(file_b, chunked))
