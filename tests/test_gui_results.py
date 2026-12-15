# SPDX-License-Identifier: BSD-3-Clause
"""Results page and quick-look PNG routes, driven through the real ``TriageServer`` handler."""

import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import numpy as np
from tests.test_quicklook import PNG, write_sd

from arrayprobe import run_page
from arrayprobe.triage_server import TriageServer

RUN_ID = "20260101-120000-demo"


def write_proc(path, codes):
    """A minimal processed-particle file: ``image_auto_reject`` holding one character code
    per particle."""
    import netCDF4
    with netCDF4.Dataset(path, "w", format="NETCDF3_CLASSIC") as ds:
        ds.createDimension("pos", len(codes))
        var = ds.createVariable("image_auto_reject", "i2", ("pos",))
        var[:] = np.array([ord(c) for c in codes], dtype=np.int16)


class TestGuiResults(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._tmp.name) / "out"
        cls.out.mkdir()
        write_sd(cls.out / "flight.sd.nc", np.arange(1, 13, dtype=float).reshape(3, 4))
        (cls.out / "flight.sd.nc.call").write_text("engine=3.5 STAMP-TEXT-XYZ", encoding="utf-8")
        write_sd(cls.out.parent / "elsewhere.nc", np.ones((2, 3)))
        write_proc(cls.out / "flight.proc.nc", "h" * 6 + "0" * 4)
        log = cls.out / "run.log"
        log.write_text(f"=== {RUN_ID} exited 0 2026-01-01T12:00:09 ===\n", encoding="utf-8")
        run_page.write_record(cls.out, {
            "run_id": RUN_ID, "pid": 1, "argv": [], "toml": "", "log": str(log),
            "out": str(cls.out), "engine": "3.5", "started": "2020-01-01T00:00:00+00:00"})
        cls._saved = getattr(TriageServer, "run_root", None)
        TriageServer.run_root = cls.out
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
        out = resp.status, resp.getheader("Content-Type"), resp.read()
        conn.close()
        return out

    def _get_headers(self, path, headers=()):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.putrequest("GET", path, skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}")
        for k, v in headers:
            conn.putheader(k, v)
        conn.endheaders()
        resp = conn.getresponse()
        out = resp.status, dict(resp.getheaders()), resp.read()
        conn.close()
        return out

    def test_png_etag_revalidates_with_304(self):
        url = f"/runs/{RUN_ID}/psd.png?file=flight.sd.nc"
        status, hdrs, body = self._get_headers(url)
        self.assertEqual(status, 200)
        etag = hdrs.get("ETag")
        self.assertTrue(etag and etag.startswith('"') and not etag.startswith('W/'))
        self.assertEqual(hdrs.get("Cache-Control"), "no-cache")
        self.assertTrue(body.startswith(PNG))
        with mock.patch.object(run_page, "cached_quicklook_png",
                                        side_effect=AssertionError("rendered")):
            status, hdrs2, body2 = self._get_headers(url, [("If-None-Match", etag)])
        self.assertEqual(status, 304)
        self.assertEqual(body2, b"")
        self.assertEqual(hdrs2.get("ETag"), etag)
        self.assertEqual(hdrs2.get("Cache-Control"), "no-cache")
        # The dark variant and a stale tag both get the full image.
        status, hdrs3, _ = self._get_headers(url + "&dark=1", [("If-None-Match", etag)])
        self.assertEqual(status, 200)
        self.assertNotEqual(hdrs3.get("ETag"), etag)
        status, _, body4 = self._get_headers(url, [("If-None-Match", '"stale"')])
        self.assertEqual(status, 200)
        self.assertEqual(body4, body)
        # A refused file never gets an ETag, whatever the request says.
        status, hdrs5, _ = self._get_headers(f"/runs/{RUN_ID}/psd.png?file=flight.H.nc",
                                             [("If-None-Match", "*")])
        self.assertEqual(status, 404)
        self.assertNotIn("ETag", hdrs5)

    def test_png_etag_follows_the_file(self):
        p = self.out / "flight.sd.nc"
        before = run_page.quicklook_etag(p, "psd", dark=False)
        self.assertEqual(before, run_page.quicklook_etag(p, "psd", dark=False))
        import os
        st = p.stat()
        try:
            os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
            self.assertNotEqual(before, run_page.quicklook_etag(p, "psd", dark=False))
        finally:
            os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))

    def test_results_page_lists_outputs_and_stamp(self):
        status, _, body = self._get(f"/runs/{RUN_ID}/results")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertIn("flight.sd.nc", text)
        self.assertIn("STAMP-TEXT-XYZ", text)
        self.assertIn(f"/runs/{RUN_ID}/psd.png?file=flight.sd.nc", text)

    def test_png_routes_return_png(self):
        for name in ("psd.png", "timeseries.png"):
            status, ctype, body = self._get(f"/runs/{RUN_ID}/{name}?file=flight.sd.nc")
            self.assertEqual(status, 200, name)
            self.assertEqual(ctype, "image/png")
            self.assertEqual(body[:8], PNG)

    def test_figures_have_a_dark_source(self):
        text = self._get(f"/runs/{RUN_ID}/results")[2].decode()
        self.assertIn("<picture>", text)
        self.assertIn('<source media="(prefers-color-scheme: dark)" '
                      f'srcset="/runs/{RUN_ID}/psd.png?file=flight.sd.nc&amp;dark=1"', text)
        self.assertIn("navigator.clipboard", text)
        # No placeholder buttons for features that do not exist yet; the technical-names
        # switch is on the page instead.
        self.assertNotIn("(coming)</button>", text)
        self.assertIn('id="showtech"', text)

    def test_dark_route_returns_a_different_png(self):
        _, ctype, light = self._get(f"/runs/{RUN_ID}/psd.png?file=flight.sd.nc")
        status, ctype, dark = self._get(f"/runs/{RUN_ID}/psd.png?file=flight.sd.nc&dark=1")
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "image/png")
        self.assertEqual(dark[:8], PNG)
        self.assertNotEqual(dark, light)

    def test_hollow_note_on_the_page_above_ten_percent(self):
        text = self._get(f"/runs/{RUN_ID}/results")[2].decode()
        self.assertIn(f"/runs/{RUN_ID}/rejects.png?file=flight.proc.nc", text)
        self.assertIn("About 60 % of particles are coded &#x27;h&#x27;", text)

    def test_hollow_note_threshold(self):
        self.assertIn("About 11 %", run_page.hollow_note([("h", 11, ""), ("0", 89, "")]))
        self.assertEqual(run_page.hollow_note([("h", 9, ""), ("0", 91, "")]), "")
        self.assertEqual(run_page.hollow_note([("h", 10, ""), ("0", 90, "")]), "")
        self.assertEqual(run_page.hollow_note([]), "")

    def test_hollow_note_says_how_to_turn_the_correction_on(self):
        note = run_page.hollow_note([("h", 60, ""), ("0", 40, "")])
        from arrayprobe.driver import run_flight
        self.assertFalse(run_flight.HOLLOW_WINDOW_FIX_DEFAULT)
        self.assertIn("off by default", note)
        self.assertIn("--hollow-window on", note)
        self.assertIn("hollow_window_fix = true", note)
        self.assertIn("[enhancements]", note)
        from tests._driver import driver_source
        self.assertIn('"--hollow-window"',
                      driver_source("run_flight.py").read_text(encoding="utf-8"))

    def test_figure_cards_take_the_figure_background_in_each_theme(self):
        # The card and image background match the PNG's own face colour, so a dark figure
        # does not sit inside a light frame (and the reverse).
        import re

        from arrayprobe import quicklook
        css = run_page.CSS if hasattr(run_page, "CSS") else ""
        page = self._get(f"/runs/{RUN_ID}/results")[2].decode()
        text = css + page
        light, dark = (re.search(r"--fig-bg:(#[0-9A-Fa-f]{6})", b).group(1)
                       for b in re.findall(r":root\{([^}]*)\}", run_page._CSS))
        self.assertEqual(light.upper(), quicklook._THEME[False]["bg"].upper())
        self.assertEqual(dark.upper(), quicklook._THEME[True]["bg"].upper())
        self.assertIn(".plots figure{margin:0;background:var(--fig-bg)", text)
        self.assertIn("background:var(--fig-bg)", text)
        self.assertRegex(text, r"\.plots img\{[^}]*background:var\(--fig-bg\)")

    def test_path_not_in_record_is_404(self):
        for rel in ("..%2Felsewhere.nc", "missing.nc", "%2Fetc%2Fpasswd", "flight.sd.nc.call", ""):
            status, ctype, body = self._get(f"/runs/{RUN_ID}/psd.png?file={rel}")
            self.assertEqual(status, 404, rel)
            self.assertNotEqual(ctype, "image/png")
            self.assertNotIn(b"engine=", body)

    def test_bad_id_is_404(self):
        for rid in ("..", "nope", "20260101-120000-other"):
            for tail in ("results", "psd.png?file=flight.sd.nc"):
                status, _, _ = self._get(f"/runs/{rid}/{tail}")
                self.assertEqual(status, 404, (rid, tail))

    def test_foreign_host_is_refused(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.putrequest("GET", f"/runs/{RUN_ID}/results", skip_host=True)
        conn.putheader("Host", f"evil.example:{self.port}")
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 403)
        conn.close()


class TestOlderRecordsAndFailures(unittest.TestCase):
    """Records saved before the rejects list existed, and quick-look failures that are not
    ``QuicklookError``."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.out = self.root / "out"
        self.out.mkdir()
        write_proc(self.out / "flight.proc.nc", "h" * 6 + "0" * 4)
        self.record = {"run_id": RUN_ID, "pid": 0, "log": str(self.root / "run.log"),
                       "out": str(self.out), "engine": "3.5",
                       "started": "2026-01-01T12:00:00",
                       "outputs": ["flight.proc.nc"], "plots": []}
        run_page.write_record(self.root, self.record)

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_record_with_outputs_but_no_rejects_gains_them(self):
        rec = run_page.freeze_outputs(self.root, self.record, {"state": "finished"})
        self.assertEqual(rec["rejects"], ["flight.proc.nc"])
        self.assertEqual(rec["outputs"], ["flight.proc.nc"])
        self.assertEqual(run_page.read_record(self.root, RUN_ID)["rejects"], ["flight.proc.nc"])

    def test_any_quicklook_exception_is_a_404_not_an_html_page(self):
        from unittest import mock

        from arrayprobe import quicklook
        with mock.patch.object(quicklook, "rejects_png", side_effect=TypeError("broken")), \
                self.assertLogs("arrayprobe.run_page", level="ERROR"):
            status, body = run_page.get_run_png(self.root, RUN_ID, "rejects", "flight.proc.nc")
        self.assertEqual((status, body), (404, b"not found"))

    def test_has_rejects_without_netcdf4_is_false(self):
        import builtins
        from unittest import mock
        real = builtins.__import__

        def no_netcdf(name, *args, **kwargs):
            if name == "netCDF4":
                raise ImportError("no netCDF4")
            return real(name, *args, **kwargs)
        with mock.patch.object(builtins, "__import__", no_netcdf):
            self.assertFalse(run_page._has_rejects(self.out / "flight.proc.nc"))



class TestFigureExplainPanels(unittest.TestCase):
    def test_every_figure_kind_has_a_panel_with_its_text(self):
        for kind in ("psd", "timeseries", "rejects"):
            card = run_page._figure_card("r", kind, "a.nc", "alt", "cap")
            self.assertIn('<details class="explain"><summary>What am I looking at?</summary>',
                          card, kind)
            self.assertTrue(card.endswith("</details></figure>"), kind)
            for sentence in run_page.FIGURE_EXPLAIN[kind]:
                self.assertIn(run_page._esc(sentence), card, kind)

    def test_every_explain_key_is_used_and_texts_are_plain(self):
        self.assertEqual(set(run_page.FIGURE_EXPLAIN), {"psd", "timeseries", "rejects"})
        for kind, sents in run_page.FIGURE_EXPLAIN.items():
            self.assertTrue(3 <= len(sents) <= 5, kind)
            text = " ".join(sents)
            self.assertNotIn("3.1.4", text)
            self.assertNotRegex(text, r"\b[A-Z]-\d+\b")

    def test_the_results_page_carries_the_panels(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_sd(out / "a.sd.nc", np.ones((2, 3)))
            write_proc(out / "a.proc.nc", "h0h0")
            rec = {"run_id": "20260101-000000-a", "pid": 0, "out": str(out),
                   "log": str(out / "none.log"), "started": "2026-01-01T00:00:00",
                   "outputs": ["a.sd.nc", "a.proc.nc"], "plots": ["a.sd.nc"],
                   "rejects": ["a.proc.nc"]}
            run_page.write_record(out, rec)
            _, page = run_page.get_run_results(out, rec["run_id"])
        page = page.decode() if isinstance(page, bytes) else page
        self.assertEqual(page.count('class="explain"'), 3)


class TestFigureFailureMessage(unittest.TestCase):
    def test_a_figure_that_fails_shows_words_not_a_broken_image(self):
        card = run_page._figure_card("r", "psd", "a.nc", "alt", "cap")
        self.assertIn("onerror=", card)
        self.assertIn(run_page._esc(run_page.FIGURE_FAILED), card)
        self.assertIn('class="note fig-error" role="alert" hidden', card)

    def test_a_failed_render_is_404_never_500(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "a.sd.nc").write_bytes(b"x")
            rec = {"run_id": "20260101-000000-a", "pid": 0, "out": str(out),
                   "log": str(out / "none.log"), "started": "2026-01-01T00:00:00",
                   "outputs": ["a.sd.nc"], "plots": ["a.sd.nc"], "rejects": []}
            run_page.write_record(out, rec)
            with mock.patch("arrayprobe.quicklook.psd_png", side_effect=RuntimeError("boom")), \
                 mock.patch.object(run_page, "quicklook_etag", return_value="e"), \
                 mock.patch.object(run_page, "cached_quicklook_png",
                                   side_effect=RuntimeError("boom")):
                status, body = run_page.get_run_png(out, rec["run_id"], "psd", "a.sd.nc")
        self.assertEqual(status, 404)
        self.assertNotIn(b"boom", body)

    def test_a_legacy_record_without_rejects_opens(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rec = {"run_id": "20260101-000000-a", "pid": 0, "out": str(out),
                   "log": str(out / "none.log"), "started": "2026-01-01T00:00:00",
                   "outputs": [], "plots": []}
            run_page.write_record(out, rec)
            status, _ = run_page.get_run_results(out, rec["run_id"])
            self.assertEqual(status, 200)
            self.assertEqual(run_page.read_record(out, rec["run_id"])["rejects"], [])


if __name__ == "__main__":
    unittest.main()
