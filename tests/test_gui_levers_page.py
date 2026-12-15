# SPDX-License-Identifier: BSD-3-Clause
"""The acceptance-settings page and its figure, driven through the real ``TriageServer``."""

import http.client
import re
import shutil
import tempfile
import threading
import unittest
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path

from tests.test_quicklook import PNG

from arrayprobe import levers, run_page
from arrayprobe.triage_server import TriageServer

DATA = Path(__file__).parent / "data"
PROC = DATA / "demo_flight_v35_proc.nc"
SD = DATA / "demo_flight_v35_sd.nc"
IMAGE = DATA / "demo_flight_v314_image.cdf"
GOOD = "20260101-120000-good"
NOREJ = "20260101-130000-norej"
DRAWN = "20260101-140000-drawn"
GAPS = "20260101-150000-gaps"
GAP_VALUES = [1e-7, 2e-6, 5e-6, 1e-5, 3e-5]
MOVED = ("submitted=1&max_comp_img_ar=5&max_edge_img_ar=6&shadowed_area=25"
         "&rej_zero_area=on")
NAMES = ("rej_hollow", "max_comp_img_ar", "max_edge_img_ar", "shadowed_area", "rej_zero_area")


def make_run(root, rid, stamp_text):
    out = root / rid
    out.mkdir()
    shutil.copy(PROC, out / "f.proc.nc")
    (out / "f.proc.nc.call").write_text(stamp_text, encoding="utf-8")
    shutil.copy(SD, out / "f.sd.nc")
    toml = out / "run.toml"
    toml.write_text("[run]\n", encoding="utf-8")
    log = out / "run.log"
    log.write_text(f"=== {rid} exited 0 2026-01-01T12:00:09 ===\n", encoding="utf-8")
    run_page.write_record(root, {
        "run_id": rid, "pid": 1, "argv": [], "toml": str(toml), "log": str(log),
        "out": str(out), "engine": "3.5", "started": "2020-01-01T00:00:00+00:00",
        "outputs": ["f.proc.nc", "f.sd.nc"], "rejects": ["f.proc.nc"], "plots": ["f.sd.nc"]})


def make_drawn_run(root, rid, stamp_text):
    """A run whose particle file is named proc.f.H.nc with its decoded raw file beside it."""
    make_run(root, rid, stamp_text)
    out = root / rid
    (out / "f.proc.nc").rename(out / "proc.f.H.nc")
    (out / "f.proc.nc.call").rename(out / "proc.f.H.nc.call")
    shutil.copy(IMAGE, out / "f.H.nc")
    rec = run_page.lookup_run(root, rid)
    rec["rejects"] = ["proc.f.H.nc"]
    run_page.write_record(root, rec)


def visible_text(page):
    """The page with every ``tech`` span, then every tag (attributes included), removed."""
    page = re.sub(r'<span class="tech[^"]*">.*?</span>', "", page, flags=re.S)
    return re.sub(r"<[^>]*>", " ", page)


class TestGuiLeversPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        stamp = PROC.with_suffix(".call").read_text(encoding="utf-8")
        assert "reject=(" in stamp
        make_run(root, GOOD, stamp)
        make_run(root, NOREJ, stamp.replace("reject=(", "rejectx=("))
        make_drawn_run(root, DRAWN, stamp)
        make_run(root, GAPS, stamp)
        import netCDF4
        with netCDF4.Dataset(root / GAPS / "f.proc.nc", "a") as ds:
            ds["inter_arrival"][:] = GAP_VALUES
        cls.p = levers.load(PROC, 10.0)
        cls._saved = getattr(TriageServer, "run_root", None)
        TriageServer.run_root = root
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        TriageServer.run_root = cls._saved
        cls._tmp.cleanup()

    def _get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.putrequest("GET", path, skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}")
        conn.endheaders()
        resp = conn.getresponse()
        out = resp.status, resp.read()
        conn.close()
        return out

    @staticmethod
    def _tile(text, label):
        m = re.search(label + r"\s*<strong>\s*([\d,]+)", text)
        assert m, label
        return int(m.group(1).replace(",", ""))

    def test_default_page_matches_the_stored_codes(self):
        status, body = self._get(f"/runs/{GOOD}/levers")
        text = body.decode()
        self.assertEqual(status, 200)
        n_acc = levers.counts(self.p.code).get("0", 0)
        self.assertIn(f"Accepted <strong>{n_acc:,} of {self.p.code.size:,}", text)
        self.assertEqual(self._tile(text, "Newly accepted"), 0)
        self.assertEqual(self._tile(text, "Newly rejected"), 0)

    def test_hollow_off_accepts_the_stored_hollow_codes(self):
        q = ("submitted=1&max_comp_img_ar=5&max_edge_img_ar=6&shadowed_area=25"
             "&rej_zero_area=on")
        status, body = self._get(f"/runs/{GOOD}/levers?{q}")
        self.assertEqual(status, 200)
        c = levers.counts(self.p.code)
        self.assertEqual(self._tile(body.decode(), "Newly accepted"),
                         c.get("h", 0) + c.get("H", 0))

    def test_setting_names_only_inside_tech_spans(self):
        _, body = self._get(f"/runs/{GOOD}/levers")
        text = body.decode()
        for name in NAMES:
            self.assertIn(f'<span class="tech mono"> {name}</span>', text)
        shown = visible_text(text)
        for name in NAMES:
            self.assertNotIn(name, shown)
        self.assertIn("Reject particles the hollow test flags", shown)

    def test_png(self):
        for extra in ("", "&dark=1"):
            status, body = self._get(f"/runs/{GOOD}/levers.png?max_comp_img_ar=4{extra}")
            self.assertEqual(status, 200)
            self.assertTrue(body.startswith(PNG))

    def test_time_between_particles_section_and_count_line(self):
        status, body = self._get(f"/runs/{GAPS}/levers")
        self.assertEqual(status, 200)
        text = body.decode()
        self.assertIn("Time between particles", text)
        self.assertIn('name="intarr_us"', text)
        self.assertIn('value="6"', text)
        self.assertIn("levers_intarr.png?intarr_us=6", text)
        n = sum(1 for g in GAP_VALUES if g < 6e-6)
        self.assertIn(f"{n:,} of {len(GAP_VALUES):,} particles ({100.0 * n / 5:.2f} %)", text)
        self.assertIn("before re-acceptance", text)
        status, body = self._get(f"/runs/{GAPS}/levers?intarr_us=1")
        self.assertIn("1 of 5 particles (20.00 %)", body.decode())
        status, body = self._get(f"/runs/{GAPS}/levers?intarr_us=99999")
        self.assertIn('value="1000"', body.decode())

    def test_time_between_particles_png(self):
        status, body = self._get(f"/runs/{GAPS}/levers_intarr.png?intarr_us=3")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(PNG))
        self.assertEqual(self._get(f"/runs/{GAPS}/levers_intarr.png")[0], 200)
        self.assertEqual(self._get("/runs/20260101-000000-nope/levers_intarr.png")[0], 404)

    def test_cut_over_time_png_light_and_dark(self):
        for extra in ("", "&dark=1"):
            status, body = self._get(f"/runs/{GAPS}/levers_intarr_time.png?intarr_us=3{extra}")
            self.assertEqual(status, 200)
            self.assertTrue(body.startswith(PNG))
        self.assertEqual(self._get(f"/runs/{GAPS}/levers_intarr_time.png")[0], 200)
        self.assertEqual(
            self._get("/runs/20260101-000000-nope/levers_intarr_time.png")[0], 404)

    def test_page_has_the_cut_over_time_picture(self):
        text = self._get(f"/runs/{GAPS}/levers?intarr_us=3")[1].decode()
        self.assertIn("levers_intarr_time.png?intarr_us=3&amp;dark=1", text)
        self.assertIn('<img src="/runs/' + GAPS + '/levers_intarr_time.png?intarr_us=3"', text)
        self.assertIn("worth a look", text)

    def test_unknown_run_is_404(self):
        self.assertEqual(self._get("/runs/20260101-000000-nope/levers")[0], 404)
        self.assertEqual(self._get("/runs/20260101-000000-nope/levers.png")[0], 404)

    def test_stamp_without_reject_settings_is_a_404_page_with_words(self):
        status, body = self._get(f"/runs/{NOREJ}/levers")
        self.assertEqual(status, 404)
        self.assertIn("does not record its reject settings", body.decode())
        self.assertEqual(self._get(f"/runs/{NOREJ}/levers.png")[0], 404)

    def test_changed_particles_section_with_images(self):
        status, body = self._get(f"/runs/{DRAWN}/levers?{MOVED}")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertIn("Particles that change", text)
        self.assertIn("Newly accepted:", text)
        self.assertIn("&rarr;", text)
        self.assertIn("elongation", text)
        srcs = re.findall(r'src="(/runs/[^"]+/particle/\d+\.png)"', text)
        self.assertTrue(srcs)
        status, png = self._get(srcs[0])
        self.assertEqual(status, 200)
        self.assertTrue(png.startswith(PNG))
        self.assertEqual(self._get(f"/runs/{DRAWN}/particle/9999.png")[0], 404)
        self.assertEqual(self._get(f"/runs/{GOOD}/particle/0.png")[0], 404)

    def test_changed_particles_listed_without_pictures_when_no_decode(self):
        text = self._get(f"/runs/{GOOD}/levers?{MOVED}")[1].decode()
        self.assertIn("Particles that change", text)
        self.assertNotIn("/particle/", text)
        self.assertIn("without pictures", text)

    def test_no_changed_particles_section_when_nothing_flips(self):
        text = self._get(f"/runs/{DRAWN}/levers")[1].decode()
        self.assertNotIn("Particles that change", text)

    def test_pick_evenly_is_deterministic_and_capped(self):
        import numpy as np

        from arrayprobe import levers_page
        idx = np.arange(100, 300)
        a = levers_page.pick_evenly(idx)
        self.assertEqual(a.size, 24)
        self.assertEqual(a[0], 100)
        self.assertEqual(a[-1], 299)
        self.assertTrue(np.array_equal(a, levers_page.pick_evenly(idx)))
        self.assertTrue(np.array_equal(levers_page.pick_evenly(idx[:5]), idx[:5]))

    def test_stock_button_carries_the_engine_defaults(self):
        from arrayprobe import levers_page
        from arrayprobe_uiops.reject_core import RejectConfig
        stock = RejectConfig()
        status, body = self._get(f"/runs/{GOOD}/levers")
        self.assertEqual(status, 200)
        m = re.search(r'id="stock-settings" href="([^"]*)"', body.decode())
        self.assertIsNotNone(m)
        href = m.group(1).replace("&amp;", "&")
        self.assertEqual(href, f"/runs/{GOOD}/levers?" + levers_page.stock_query(
            levers_page.stock_values()))
        q = {k: v[0] for k, v in urllib.parse.parse_qs(
            href.split("?", 1)[1]).items()}
        for key, _, kind, _ in levers_page.CONTROLS:
            if kind == "switch":
                self.assertEqual(q.get(key) == "on", bool(getattr(stock, key)))
            else:
                self.assertEqual(float(q[key]), float(getattr(stock, key)))
        self.assertIn("Stock UIOOPS settings", body.decode())

    def test_stock_link_page_says_nothing_differs(self):
        from arrayprobe import levers_page
        status, body = self._get(
            f"/runs/{GOOD}/levers?" + levers_page.stock_query(levers_page.stock_values()))
        self.assertEqual(status, 200)
        self.assertIn("Differs from stock UIOOPS: nothing", body.decode())

    def test_differs_line_names_each_moved_setting_with_both_values(self):
        from arrayprobe import levers_page
        stock = levers_page.stock_values()
        moved = stock["max_comp_img_ar"] + 2
        status, body = self._get(f"/runs/{GOOD}/levers?submitted=1&max_comp_img_ar={moved:g}")
        self.assertEqual(status, 200)
        text = re.search(r'id="differs-from-stock">(.*?)</p>', body.decode(), re.S).group(1)
        self.assertIn("Most elongated a particle may be: " f"{moved:g} (stock "
                      f"{float(stock['max_comp_img_ar']):g})", text)

    def test_out_of_range_slider_is_clamped(self):
        status, body = self._get(f"/runs/{GOOD}/levers?submitted=1&max_comp_img_ar=999"
                                 "&shadowed_area=-5&rej_zero_area=on")
        self.assertEqual(status, 200)
        text = body.decode()
        self.assertIn('name="max_comp_img_ar" min="1.5" max="10.0" step="0.5" value="10"', text)
        self.assertIn('name="shadowed_area" min="0.0" max="60.0" step="1.0" value="0"', text)
        self.assertEqual(self._get(f"/runs/{GOOD}/levers.png?max_comp_img_ar=999")[0], 200)

    def test_options_section_has_a_row_per_eligible_item(self):
        from arrayprobe import levers_page
        eligible = [i for i in levers_page.option_catalogue()]
        self.assertGreaterEqual(len(eligible), 10)
        status, body = self._get(f"/runs/{GOOD}/levers")
        self.assertEqual(status, 200)
        text = body.decode()
        self.assertIn("Corrections and options", text)
        self.assertIn("Command for a new run with these choices", text)
        for item in eligible:
            self.assertIn(f'data-option="{item["key"]}"', text)
        self.assertEqual(text.count("data-option="), len(eligible))
        self.assertNotIn("3.1.4", text.split("Corrections and options")[1])

    def test_held_back_and_slider_items_are_absent(self):
        _s, body = self._get(f"/runs/{GOOD}/levers")
        text = body.decode()
        for key in ("area_ratio_z_x", "rej_hollow", "rej_zero_area"):
            self.assertNotIn(f'data-option="{key}"', text)

    def test_changed_checkbox_appears_in_the_command_as_its_flag(self):
        _s, body = self._get(f"/runs/{GOOD}/levers?opt_submitted=1&opt_rej_split=1"
                             "&opt_tas_ratio=1&opt_stray_pixel_fix=1&opt_ncar_2dc_timing_fix=1&opt_default_int_arr_thresh=7e-6")
        text = body.decode()
        m = re.search(r'id="option-command">(.*?)</pre>', text, re.S)
        self.assertTrue(m)
        cmd = m.group(1)
        self.assertIn("--tas-ratio on", cmd)
        self.assertIn("--default-int-arr-thresh 7e-6", cmd)
        self.assertNotIn("--stray-pixel", cmd)
        self.assertIn("rej_split", text)

    def test_unchanged_options_leave_the_command_bare(self):
        from arrayprobe import levers_page
        rows = levers_page.option_rows("tas_ratio=off", {})
        self.assertEqual(levers_page.option_flags(rows), ([], []))
        rows = levers_page.option_rows("tas_ratio=off", {"opt_submitted": ["1"],
                                                         "opt_tas_ratio": ["1"]})
        self.assertEqual(levers_page.option_flags(rows)[0][-2:], ["--tas-ratio", "on"])


if __name__ == "__main__":
    unittest.main()
