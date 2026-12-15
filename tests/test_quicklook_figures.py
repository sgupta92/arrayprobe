# SPDX-License-Identifier: BSD-3-Clause
"""Quick-look figures: PNG output, notes on degenerate data, reject-code counts."""
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import netCDF4
import numpy as np

from arrayprobe import quicklook

PNG = bytes([0x89]) + b"PNG" + bytes([0x0D, 0x0A, 0x1A, 0x0A])
DATA = Path(__file__).resolve().parent / "data"
PROC = DATA / "demo_flight_v35_proc.nc"
SD = DATA / "demo_flight_v35_sd.nc"


def write_sd(path, conc, n):
    n_t, n_b = conc.shape
    with netCDF4.Dataset(str(path), "w", format="NETCDF3_CLASSIC") as ds:
        ds.arrayprobe_engine = "test-engine"
        ds.createDimension("time", n_t)
        ds.createDimension("bin", n_b)
        ds.createVariable("time", "f8", ("time",))[:] = 235958 + np.arange(n_t)
        mid = ds.createVariable("bin_mid", "f8", ("bin",))
        mid.units = "millimeter"
        mid[:] = 0.01 * 1.5 ** np.arange(n_b)
        ds.createVariable("count", "f8", ("time", "bin"))[:] = conc
        c = ds.createVariable("conc_minR", "f8", ("time", "bin"))
        c.units = "cm-4"
        c[:] = conc
        v = ds.createVariable("n", "f8", ("time",))
        v.units = "cm-3"
        v[:] = n


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def notes(self, func, *args):
        """Run ``func`` and return the PNG plus every note it drew."""
        seen = []
        real = quicklook._note
        with mock.patch.object(quicklook, "_note",
                               side_effect=lambda ax, text: (seen.append(text), real(ax, text))):
            png = func(*args)
        self.assertTrue(png.startswith(PNG))
        return png, seen


class TestDemoFiles(_Base):
    def test_psd_png_on_the_demo(self):
        self.notes(quicklook.psd_png, SD)

    def test_timeseries_png_on_the_demo(self):
        self.notes(quicklook.timeseries_png, SD)

    def test_rejects_png_on_the_demo(self):
        _, seen = self.notes(quicklook.rejects_png, PROC)
        self.assertEqual(seen, [])

    def test_reject_counts_match_a_direct_count(self):
        with netCDF4.Dataset(str(PROC)) as ds:
            raw = np.ma.filled(np.ma.asarray(ds.variables["image_auto_reject"][:]), -1).ravel()
        direct = Counter(int(v) for v in raw if v >= 0)
        got = {(ord(c) if len(c) == 1 and not c.isdigit() else int(c)): n
               for c, n, _ in quicklook.reject_counts(PROC)}
        self.assertEqual(got, dict(direct))
        self.assertEqual(sum(n for _, n, _ in quicklook.reject_counts(PROC)), len(raw[raw >= 0]))

    def test_footer_names_file_engine_and_version(self):
        from arrayprobe import __version__
        with netCDF4.Dataset(str(PROC)) as ds:
            footer = quicklook._provenance(ds, PROC)
            engine = str(ds.getncattr("arrayprobe_engine"))
        self.assertIn(PROC.name, footer)
        self.assertIn(engine, footer)
        self.assertIn(__version__, footer)


class TestDegenerate(_Base):
    def test_single_bin_distribution_carries_a_note(self):
        conc = np.zeros((3, 5))
        conc[:, 2] = 1.0
        path = self.tmp / "one.nc"
        write_sd(path, conc, np.ones(3))
        _, seen = self.notes(quicklook.psd_png, path)
        self.assertTrue(any("single point" in s for s in seen), seen)

    def test_empty_distribution_carries_a_note(self):
        path = self.tmp / "empty.nc"
        write_sd(path, np.zeros((3, 5)), np.zeros(3))
        _, seen = self.notes(quicklook.psd_png, path)
        self.assertTrue(any("nothing to plot" in s for s in seen), seen)

    def test_flat_series_carries_a_note(self):
        path = self.tmp / "flat.nc"
        write_sd(path, np.ones((4, 3)), np.full(4, 4.7e-4))
        _, seen = self.notes(quicklook.timeseries_png, path)
        self.assertTrue(any("constant" in s for s in seen), seen)

    def test_one_point_series_carries_a_note(self):
        path = self.tmp / "point.nc"
        write_sd(path, np.ones((1, 3)), np.ones(1))
        _, seen = self.notes(quicklook.timeseries_png, path)
        self.assertTrue(any("too few" in s for s in seen), seen)

    def test_varying_series_has_no_note(self):
        path = self.tmp / "vary.nc"
        write_sd(path, np.ones((4, 3)), np.arange(4.0))
        _, seen = self.notes(quicklook.timeseries_png, path)
        self.assertEqual(seen, [])


def png_size(png):
    """(width, height) in pixels from a PNG's IHDR chunk."""
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


class TestStyle(_Base):
    def test_psd_and_series_are_card_sized_at_2x(self):
        for png in (quicklook.psd_png(SD), quicklook.timeseries_png(SD)):
            self.assertTrue(png.startswith(PNG))
            w, h = png_size(png)
            self.assertTrue(1100 <= w <= 1400 and 700 <= h <= 950, (w, h))

    def test_rejects_png_is_at_least_card_width(self):
        w, h = png_size(quicklook.rejects_png(PROC))
        self.assertTrue(1100 <= w <= 1400 and h >= 700, (w, h))

    def test_dark_keyword_changes_the_image(self):
        for func, path in ((quicklook.psd_png, SD), (quicklook.timeseries_png, SD),
                           (quicklook.rejects_png, PROC)):
            light = func(path)
            dark = func(path, dark=True)
            self.assertTrue(dark.startswith(PNG))
            self.assertEqual(png_size(light), png_size(dark))
            self.assertNotEqual(light, dark)

    def test_dark_figure_still_draws_degenerate_notes(self):
        path = self.tmp / "flat.nc"
        write_sd(path, np.ones((4, 3)), np.full(4, 2.0))
        seen = []
        real = quicklook._note
        with mock.patch.object(quicklook, "_note",
                               side_effect=lambda ax, text: (seen.append(text), real(ax, text))):
            quicklook.timeseries_png(path, dark=True)
            quicklook.psd_png(self.tmp / "flat.nc", dark=True)
        self.assertTrue(any("constant" in s for s in seen), seen)

    def test_style_is_not_left_in_the_global_rc(self):
        import matplotlib
        before = dict(matplotlib.rcParams)
        quicklook.psd_png(SD, dark=True)
        self.assertEqual(matplotlib.rcParams["figure.facecolor"], before["figure.facecolor"])
        self.assertEqual(matplotlib.rcParams["axes.spines.top"], before["axes.spines.top"])

    def test_bin_edges_follow_the_file_or_bracket_the_midpoints(self):
        with netCDF4.Dataset(str(SD)) as ds:
            mid = quicklook._floats(ds.variables["bin_mid"])
            edges = quicklook._bin_edges(ds, mid)
        self.assertEqual(edges.size, mid.size + 1)
        self.assertTrue(np.all(edges[:-1] <= mid) and np.all(mid <= edges[1:]))


class TestUnitsAndAxes(unittest.TestCase):
    def test_millimetres_become_micrometres(self):
        self.assertEqual(quicklook._TO_UM["millimeter"], 1e3)
        self.assertEqual(quicklook._pretty_units("cm-3"), "cm$^{-3}$")
        self.assertEqual(quicklook._pretty_units("micrometers"), "µm")



class TestShortSpanTicks(unittest.TestCase):
    def test_a_two_minute_series_gets_at_most_seven_labelled_ticks(self):
        import datetime as dt

        import matplotlib.dates as mdates
        import matplotlib.pyplot as plt

        from arrayprobe import quicklook
        for span in (25, 45, 110, 120):
            fig, ax = plt.subplots()
            t0 = dt.datetime(2016, 9, 2, 6, 0, 0)
            ax.plot([t0, t0 + dt.timedelta(seconds=span)], [0, 1])
            quicklook._time_axis(ax, float(span))
            lo, hi = ax.get_xlim()
            ticks = [x for x in ax.xaxis.get_major_locator()() if lo <= x <= hi]
            self.assertLessEqual(len(ticks), 7, (span, [mdates.num2date(x) for x in ticks]))
            plt.close(fig)

if __name__ == "__main__":
    unittest.main()
