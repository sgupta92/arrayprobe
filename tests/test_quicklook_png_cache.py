# SPDX-License-Identifier: BSD-3-Clause
"""The quick-look PNG cache returns the rendered bytes unchanged and re-renders when the file
changes (new mtime or size)."""
import os
import tempfile
import unittest
from pathlib import Path

from arrayprobe import run_page


class TestQuicklookPngCache(unittest.TestCase):
    def setUp(self):
        run_page._PNG_CACHE.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "a.sd.nc"
        self.path.write_bytes(b"one")
        self.calls = []

    def tearDown(self):
        run_page._PNG_CACHE.clear()
        self.tmp.cleanup()

    def make(self, path, *, dark):
        self.calls.append((path, dark))
        return b"PNG" + path.read_bytes() + (b"d" if dark else b"l")

    def test_repeat_is_identical_and_not_re_rendered(self):
        first = run_page.cached_quicklook_png(self.path, "psd", self.make, dark=False)
        second = run_page.cached_quicklook_png(self.path, "psd", self.make, dark=False)
        self.assertEqual(first, b"PNGonel")
        self.assertEqual(first, second)
        self.assertEqual(len(self.calls), 1)

    def test_kind_and_theme_are_separate_entries(self):
        light = run_page.cached_quicklook_png(self.path, "psd", self.make, dark=False)
        dark = run_page.cached_quicklook_png(self.path, "psd", self.make, dark=True)
        run_page.cached_quicklook_png(self.path, "timeseries", self.make, dark=False)
        self.assertNotEqual(light, dark)
        self.assertEqual(len(self.calls), 3)

    def test_changed_file_invalidates(self):
        run_page.cached_quicklook_png(self.path, "psd", self.make, dark=False)
        self.path.write_bytes(b"three")
        st = self.path.stat()
        os.utime(self.path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
        again = run_page.cached_quicklook_png(self.path, "psd", self.make, dark=False)
        self.assertEqual(again, b"PNGthreel")
        self.assertEqual(len(self.calls), 2)

    def test_cache_is_bounded(self):
        for i in range(run_page._PNG_CACHE_MAX + 5):
            run_page.cached_quicklook_png(self.path, f"k{i}", self.make, dark=False)
        self.assertLessEqual(len(run_page._PNG_CACHE), run_page._PNG_CACHE_MAX)

    def test_get_run_png_routes_through_the_cache(self):
        import inspect
        src = inspect.getsource(run_page.get_run_png)
        self.assertIn("cached_quicklook_png(", src)
        self.assertIn("except Exception", src)


class TestRunPageFollowups(unittest.TestCase):
    def test_poll_script_switches_the_elapsed_label(self):
        js = run_page._POLL_JS
        self.assertIn("getElementById('elapsedlabel')", js)
        self.assertIn("'Running for':'Took'", js)

    def test_raw_and_airspeed_files_are_described(self):
        for name in ("base160906064017.2DS", "x.HVPS", "f.CIP", "g.2DC", "h.2DP"):
            self.assertEqual(run_page._what_it_is(name), "Raw probe file (input)", name)
        for name in ("base160906.tas.csv", "flight_tas.csv", "base160101000000.aircraft.cdf"):
            self.assertEqual(run_page._what_it_is(name), "Aircraft data (true airspeed)", name)
        self.assertEqual(run_page._what_it_is("a.sd.nc"),
                         "Size distribution: particle counts per size bin, every second")

    def test_raw_suffixes_cover_every_extension_the_package_reads(self):
        from arrayprobe import inventory
        from arrayprobe.cli import _load_run_flight
        from arrayprobe.tools import make_demo_flight
        rf = _load_run_flight()
        accepted = set(rf.RAW_EXTENSION_PROBES)
        for table in rf.S2_FORMATS.values():
            accepted |= set(table)
        accepted |= {"." + s for s in rf._PMS_NATIVE_SUFFIX.values()}
        accepted |= {"." + s for s in inventory._SPEC_SUFFIXES + inventory._DMT_SUFFIXES}
        accepted.add(".2d")                       # inventory.guess_format's PMS suffix
        self.assertEqual(accepted - set(run_page.RAW_PROBE_SUFFIXES), set())
        aircraft = make_demo_flight.demo_aircraft_path(Path("base160101000000.2DS")).name
        self.assertEqual(run_page._what_it_is(aircraft), "Aircraft data (true airspeed)")

    def test_css_has_no_colour_outside_the_theme_variables(self):
        import re
        body = re.sub(r":root\{[^}]*\}", "", run_page._CSS)
        found = re.findall(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(|hsla?\(|\b(?:white|black)\b(?!-)", body)
        self.assertEqual(found, [])
        light, dark = re.findall(r":root\{([^}]*)\}", run_page._CSS)
        names = lambda block: set(re.findall(r"(--[\w-]+):", block))  # noqa: E731
        self.assertEqual(names(dark) - names(light), set())
        self.assertEqual(names(light) - {"color-scheme"} - names(dark), set())

    def test_figure_cards_follow_the_theme(self):
        css = Path(run_page.__file__).read_text(encoding="utf-8")
        self.assertIn(".plots figure{margin:0;background:var(--fig-bg);", css)
        self.assertNotIn(".plots figure{margin:0;background:#fff", css)


if __name__ == "__main__":
    unittest.main()
