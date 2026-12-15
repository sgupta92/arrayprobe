# SPDX-License-Identifier: BSD-3-Clause
"""Bit layout of ``arrayprobe_uiops.particle_provenance``."""
import re
import unittest

import numpy as np

from arrayprobe_uiops import particle_provenance as pp


class TestLayout(unittest.TestCase):
    def test_masks_are_unique_powers_of_two(self):
        self.assertEqual(len(set(pp.MASKS)), len(pp.MASKS))
        for m in pp.MASKS:
            self.assertTrue(m > 0 and (m & (m - 1)) == 0, m)

    def test_meanings_count_equals_masks_count(self):
        self.assertEqual(len(pp.MEANINGS), len(pp.MASKS))
        self.assertEqual(len(set(pp.MEANINGS)), len(pp.MEANINGS))

    def test_tokens_are_cf_legal(self):
        for t in pp.MEANINGS:
            self.assertRegex(t, re.compile(r"^[A-Za-z0-9_]+$"))

    def test_all_values_fit_int8_non_negative(self):
        total = 0
        for m in pp.MASKS:
            total |= m
        self.assertLessEqual(total, 127)
        spec = pp.variable_spec()
        fm = spec["attributes"]["flag_masks"]
        self.assertEqual(fm.dtype, np.int8)
        self.assertEqual(fm.tolist(), list(pp.MASKS))
        self.assertEqual(spec["dtype"], "i1")

    def test_stamp_names_layout_version(self):
        self.assertEqual(pp.STAMP_ON, f"on:v{pp.LAYOUT_VERSION}")
        self.assertEqual(pp.STAMP_OFF, "off")

    def test_encode_decode_round_trip(self):
        for value in range(64):
            self.assertEqual(pp.encode(pp.decode(value)), value)
        with self.assertRaises(ValueError):
            pp.decode(64)
        with self.assertRaises(KeyError):
            pp.encode(["not_a_flag"])


def _ring(n, h, width=20, height=20):
    a = np.zeros((height, width), dtype=bool)
    a[5:5 + n, 5:5 + n] = True
    o = (n - h) // 2
    a[5 + o:5 + o + h, 5 + o:5 + o + h] = False
    return a


class TestRejectPathBits(unittest.TestCase):
    """One synthetic image per decision path; each sets its bit and no other."""

    @staticmethod
    def _cfg(rej_zero_area):
        from arrayprobe_uiops.reject_core import RejectConfig
        return RejectConfig(rej_zero_area=rej_zero_area, rej_split=True, rej_hollow=True,
                            shadowed_area=25, max_edge_img_ar=6, max_comp_img_ar=5)

    def test_zero_area_fallthrough(self):
        from arrayprobe_uiops.reject import calculate_reject_unified
        r = calculate_reject_unified(np.zeros((6, 8), dtype=bool), "i", 0, self._cfg(False))
        self.assertEqual(r.reject_status, "0")
        self.assertEqual(r.path, pp.ACCEPTED_BY_ZERO_AREA_FALLTHROUGH)

    def test_zero_area_rejected_when_configured_sets_no_bit(self):
        from arrayprobe_uiops.reject import calculate_reject_unified
        r = calculate_reject_unified(np.zeros((6, 8), dtype=bool), "i", 0, self._cfg(True))
        self.assertEqual((r.reject_status, r.path), ("z", 0))

    def test_hollow_small_hole(self):
        from arrayprobe_uiops.reject import calculate_reject_unified
        r = calculate_reject_unified(_ring(5, 1), "i", 1, self._cfg(False))
        self.assertEqual(r.reject_status, "0")
        self.assertEqual(r.path, pp.ACCEPTED_BY_HOLLOW_SMALL_HOLE)

    def test_hollow_large_hole_sets_no_bit(self):
        from arrayprobe_uiops.reject import calculate_reject_unified
        r = calculate_reject_unified(_ring(8, 4), "i", 1, self._cfg(False))
        self.assertEqual((r.reject_status, r.path), ("H", 0))

    def test_not_hollow_has_zero_path(self):
        from arrayprobe_uiops.reject import calculate_reject_unified
        r = calculate_reject_unified(_ring(8, 4), "i", 0, self._cfg(False))
        self.assertEqual(r.path, 0)

    def test_hollow_side_recompute_sets_only_its_bit(self):
        # Diamond ring touching diode 1 in a single slice: center_in == 1,
        # touching_edge != "0", is_hollow == 1 (reject.py side-view recompute).
        from arrayprobe_uiops.reject import calculate_reject_unified
        a = np.zeros((9, 20), dtype=bool)
        for r in range(9):
            for c in range(9):
                if 2 <= abs(r - 4) + abs(c - 4) <= 4:
                    a[r, c] = True
        r = calculate_reject_unified(a, "i", 1, self._cfg(False))
        self.assertEqual(r.center_in, 1)
        self.assertEqual(r.path, pp.HOLLOW_SIDE_RECOMPUTE_RAN)

    def test_hollow_size_rule_override_sets_only_its_bit(self):
        from arrayprobe_uiops.hollow_size_rule import HollowSizeRule, size_um_from_minr
        from arrayprobe_uiops.measure import RecordGeometry, measure_record
        from arrayprobe_uiops.reject_core import RejectConfig
        cfg = RejectConfig(rej_zero_area=False, rej_split=True, rej_hollow=True,
                           shadowed_area=25, max_edge_img_ar=6, max_comp_img_ar=5)
        img = np.zeros((20, 20), dtype=bool)
        img[5:12, 5:12] = True
        img[7:10, 7:10] = False
        diodesize = 0.025

        def geom(rule):
            return RecordGeometry(diodesize=diodesize, diodenum=20, tas_ratio=1.0,
                                  i_new_habit=0, probename="CIP", hollow_size_rule=rule)

        base = measure_record([img], geom(HollowSizeRule()), cfg).particles[0]
        self.assertEqual(base.is_hollow, 1)
        self.assertEqual(base.provenance_path & pp.HOLLOW_SIZE_RULE_OVERRODE, 0)
        # threshold read off the particle's own size: size >= threshold bypasses
        rule = HollowSizeRule(enabled=True,
                              threshold_um=size_um_from_minr(base.minR, diodesize))
        got = measure_record([img], geom(rule), cfg).particles[0]
        self.assertEqual(got.provenance_path, pp.HOLLOW_SIZE_RULE_OVERRODE)


try:
    import netCDF4
except ImportError:  # pragma: no cover
    netCDF4 = None


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestWrittenWithCfAttributes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path

        from tests.test_v35_stray_pixel_engine import _run

        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.n_off = _run(tmp / "off.nc")
        cls.n_on = _run(tmp / "on.nc", particle_provenance=True)
        with netCDF4.Dataset(str(tmp / "off.nc")) as ds:
            cls.off_vars = set(ds.variables)
            cls.off_att = set(ds.ncattrs())
        with netCDF4.Dataset(str(tmp / "on.nc")) as ds:
            ds.set_auto_maskandscale(False)
            cls.on_vars = set(ds.variables)
            cls.on_att = {k: ds.getncattr(k) for k in ds.ncattrs()}
            v = ds.variables[pp.VARIABLE_NAME]
            cls.dtype = v.dtype
            cls.dims = v.dimensions
            cls.size = v.shape[0]
            cls.masks = np.asarray(v.getncattr("flag_masks"))
            cls.meanings = v.getncattr("flag_meanings")
            cls.units = v.getncattr("Units")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_variable_and_attribute_only_when_on(self):
        self.assertNotIn(pp.VARIABLE_NAME, self.off_vars)
        self.assertNotIn("arrayprobe_particle_provenance", self.off_att)
        self.assertIn(pp.VARIABLE_NAME, self.on_vars)
        self.assertEqual(self.on_att["arrayprobe_particle_provenance"], pp.STAMP_ON)
        self.assertEqual(self.on_vars - {pp.VARIABLE_NAME}, self.off_vars)

    def test_type_dimension_and_length(self):
        self.assertEqual(self.dtype, np.dtype("int8"))
        self.assertEqual(self.dims, ("time",))
        self.assertEqual(self.size, self.n_on)
        self.assertEqual(self.n_on, self.n_off)

    def test_flag_attributes(self):
        self.assertEqual(self.masks.dtype, np.dtype("int8"))
        self.assertEqual(list(self.masks), list(pp.MASKS))
        self.assertEqual(self.meanings, " ".join(pp.MEANINGS))
        self.assertEqual(self.units, "--")


def _read_all(path):
    with netCDF4.Dataset(str(path)) as ds:
        ds.set_auto_maskandscale(False)
        return ({n: np.array(v[:]) for n, v in ds.variables.items()},
                {k: str(ds.getncattr(k)) for k in ds.ncattrs()})


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestOffIsBitIdentical(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path

        from tests.test_v35_stray_pixel_engine import _run

        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        _run(tmp / "off.nc", particle_provenance=False)
        _run(tmp / "on.nc", particle_provenance=True)
        cls.off, cls.g_off = _read_all(tmp / "off.nc")
        cls.on, cls.g_on = _read_all(tmp / "on.nc")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_every_variable_is_equal(self):
        self.assertGreater(len(self.off), 0)
        for name, a in self.off.items():
            with self.subTest(variable=name):
                self.assertIn(name, self.on)
                self.assertTrue(np.array_equal(
                    a, self.on[name], equal_nan=a.dtype.kind in "fc"))

    def test_global_attributes_are_equal_except_the_two(self):
        skip = {"Creation Time", "arrayprobe_particle_provenance"}
        a = {k: v for k, v in self.g_off.items() if k not in skip}
        b = {k: v for k, v in self.g_on.items() if k not in skip}
        self.assertEqual(a, b)


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestStrayBitsMatchCounts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        from pathlib import Path

        from tests.test_v35_stray_pixel_engine import _run

        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        _run(tmp / "fix.nc", stray_pixel_fix=True, particle_provenance=True)
        _run(tmp / "nofix.nc", stray_pixel_fix=False, particle_provenance=True)
        cls.fix, _ = _read_all(tmp / "fix.nc")
        cls.nofix, _ = _read_all(tmp / "nofix.nc")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_fix_on_bits_follow_counts(self):
        bits = self.fix[pp.VARIABLE_NAME].astype(np.int64)
        counts = self.fix["image_stray_pixels_removed"]
        self.assertGreater(len(bits), 0)
        removed = (bits & pp.STRAY_PIXELS_REMOVED) != 0
        self.assertTrue(np.array_equal(removed, counts > 0))
        self.assertTrue(np.all((bits & pp.STRAY_PIXEL_CORRECTION_RAN) != 0))

    def test_fix_off_sets_neither_bit(self):
        bits = self.nofix[pp.VARIABLE_NAME].astype(np.int64)
        both = pp.STRAY_PIXELS_REMOVED | pp.STRAY_PIXEL_CORRECTION_RAN
        self.assertTrue(np.all((bits & both) == 0))


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestJitProvenanceMatches(unittest.TestCase):
    def test_jit_and_plain_agree(self):
        import tempfile
        from pathlib import Path

        try:
            import numba  # noqa: F401
        except ImportError:
            self.skipTest("numba not installed")
        from tests.test_v35_stray_pixel_engine import _run

        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            _run(tmp / "plain.nc", particle_provenance=True, jit=False)
            _run(tmp / "jit.nc", particle_provenance=True, jit=True)
            a, _ = _read_all(tmp / "plain.nc")
            b, _ = _read_all(tmp / "jit.nc")
        self.assertTrue(np.array_equal(a[pp.VARIABLE_NAME], b[pp.VARIABLE_NAME]))


def _chunk_and_merge(tmp, provenance_flags, merge_flag, n_chunks=3):
    """Serial run and ``n_chunks`` chunks of the 12-record CIP fixture, merged.

    ``provenance_flags`` is one setting per chunk; returns (serial, merged) paths.
    """
    from pathlib import Path

    from arrayprobe_uiops.imgproc import imgproc_sm_v35, merge_chunks_v35
    from arrayprobe_uiops.measure import STOCK_V35_REJECT_CONFIG

    inp = Path(__file__).resolve().parent / "data" / "s6_dmt_synthetic_octave_golden.nc"
    with netCDF4.Dataset(str(inp)) as ds:
        n_records = len(ds.dimensions["time"])
    n_every = -(-n_records // n_chunks)
    common = {"iNewHabit": 0, "software": "TEST", "creation_time": "2000/01/01 00:00:00"}

    def run(out, n, every, flag):
        return imgproc_sm_v35(
            str(inp), str(out), "CIP", n, every, "TEST", iNewHabit=0,
            reject_config=STOCK_V35_REJECT_CONFIG, tas_time=None, tas=None,
            software="TEST", creation_time=common["creation_time"],
            stray_pixel_fix=True, particle_provenance=flag)

    serial = tmp / "serial.nc"
    run(serial, 1, n_records, merge_flag)
    chunks = []
    for k, flag in zip(range(1, n_chunks + 1), provenance_flags, strict=True):
        path = tmp / f"chunk{k}.nc"
        run(path, k, n_every, flag)
        chunks.append(str(path))
    merged = tmp / "merged.nc"
    merge_chunks_v35(
        chunks, str(merged), projectname="TEST", infile=str(inp), probename="CIP",
        stray_pixel_fix=True, particle_provenance=merge_flag, **common)
    return serial, merged


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestChunkedEqualsSerial(unittest.TestCase):
    def test_chunked_column_and_every_other_variable_equal_serial(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            serial, merged = _chunk_and_merge(Path(d), [True] * 3, True)
            a, _ = _read_all(serial)
            b, _ = _read_all(merged)
        self.assertIn(pp.VARIABLE_NAME, b)
        self.assertGreater(len(a[pp.VARIABLE_NAME]), 0)
        self.assertTrue(np.array_equal(a[pp.VARIABLE_NAME], b[pp.VARIABLE_NAME]))
        self.assertEqual(list(a), list(b))
        for name, x in a.items():
            with self.subTest(variable=name):
                self.assertTrue(np.array_equal(x, b[name], equal_nan=x.dtype.kind in "fc"))


@unittest.skipIf(netCDF4 is None, "netCDF4 not installed")
class TestMixedChunksRefused(unittest.TestCase):
    def test_a_chunk_without_the_column_is_refused(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(
                ValueError, "particle_provenance"):
            _chunk_and_merge(Path(d), [True, False, True], True)

    def test_a_chunk_with_the_column_is_refused_when_off(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(
                ValueError, "particle_provenance"):
            _chunk_and_merge(Path(d), [False, True, False], False)


if __name__ == "__main__":
    unittest.main()
