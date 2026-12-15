# SPDX-License-Identifier: BSD-3-Clause
"""The particles-in-a-time-window page and the link the time series offers to it."""

import http.client
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import netCDF4
from tests.test_gui_levers_page import DRAWN, GOOD, PROC, make_drawn_run, make_run
from tests.test_quicklook import PNG

from arrayprobe import gui_plot, run_page
from arrayprobe.triage_server import TriageServer

T0 = 12 * 3600  # the fixture's particles are stamped 12:00:00 to 12:00:04


class TestGuiTimeWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        stamp = PROC.with_suffix(".call").read_text(encoding="utf-8")
        make_run(root, GOOD, stamp)
        make_drawn_run(root, DRAWN, stamp)
        for proc in (root / GOOD / "f.proc.nc", root / DRAWN / "proc.f.H.nc"):
            with netCDF4.Dataset(proc, "r+") as ds:
                n = ds.variables["Time"].shape[0]
                ds.variables["Time"][:] = [120000 + k for k in range(n)]
                codes = ds.variables["image_auto_reject"][:]
                codes[:2] = ord("a")
                ds.variables["image_auto_reject"][:] = codes
        cls.n = n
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

    def test_window_with_cards(self):
        status, body = self._get(f"/runs/{DRAWN}/window?from={T0}&to={T0 + 100}")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertIn(f"{self.n:,} particles: {self.n - 2:,} kept, 2 rejected", text)
        self.assertIn("12:00:00 to 12:01:40", text)
        srcs = re.findall(r'src="(/runs/[^"]+/particle/\d+\.png)"', text)
        self.assertEqual(len(srcs), min(48, self.n))
        self.assertIn("12:00:00: ", text)
        status, png = self._get(srcs[0])
        self.assertEqual(status, 200)
        self.assertTrue(png.startswith(PNG))

    def test_window_selects_only_its_particles(self):
        status, body = self._get(f"/runs/{DRAWN}/window?from={T0 + 1}&to={T0 + 2}")
        self.assertEqual(status, 200)
        self.assertIn("2 particles", body.decode())

    def test_window_without_decoded_file_lists_counts_only(self):
        status, body = self._get(f"/runs/{GOOD}/window?from={T0}&to={T0 + 10}")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertNotIn("/particle/", text)
        self.assertIn("only the count is shown", text)

    def test_empty_window_says_so(self):
        status, body = self._get(f"/runs/{DRAWN}/window?from=100&to=200")
        self.assertEqual(status, 200)
        self.assertIn("No particles were recorded from 00:01:40 to 00:03:20", body.decode())

    def test_too_wide_window_says_so(self):
        status, body = self._get(f"/runs/{DRAWN}/window?from={T0}&to={T0 + 3601}")
        self.assertEqual(status, 200)
        self.assertIn("pick a window of an hour or less", body.decode())

    def test_bad_input_and_unknown_run(self):
        self.assertEqual(self._get(f"/runs/{DRAWN}/window?from=a&to=b")[0], 400)
        self.assertEqual(self._get(f"/runs/{DRAWN}/window?from=9&to=1")[0], 400)
        self.assertEqual(self._get(f"/runs/nosuchrun/window?from={T0}&to={T0 + 5}")[0], 404)

    def test_plot_script_holds_the_window_link(self):
        self.assertIn("/window?from=", gui_plot.PLOT_JS)
        self.assertIn("See particles from", gui_plot.PLOT_JS)
        self.assertIn("iplot-window", gui_plot.PLOT_JS)

    def test_timeseries_figure_carries_the_run(self):
        card = run_page._figure_card("r1", "timeseries", "f.sd.nc", "time series", "cap")
        self.assertIn('data-run="r1"', card)
        self.assertNotIn("data-run", run_page._figure_card("r1", "psd", "f.sd.nc", "psd", "cap"))


if __name__ == "__main__":
    unittest.main()
