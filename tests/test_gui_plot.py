# SPDX-License-Identifier: BSD-3-Clause
"""The interactive figures: their plot data, its routes, and the results page that uses them."""

import concurrent.futures
import http.client
import json
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
from tests.test_gui_compare import A, make_run

from arrayprobe import gui_plot
from arrayprobe.triage_server import TriageServer


class TestReduce(unittest.TestCase):
    def test_a_short_series_is_sent_whole(self):
        t = np.arange(10.0)
        rt, rv = gui_plot._reduce(t, t * 2, 100)
        np.testing.assert_array_equal(rt, t)
        np.testing.assert_array_equal(rv, t * 2)

    def test_a_long_series_keeps_its_spike_and_stays_in_order(self):
        t = np.arange(100_000.0)
        v = np.zeros_like(t)
        v[54_321] = 999.0
        v[77_777] = -5.0
        rt, rv = gui_plot._reduce(t, v, 1000)
        self.assertLessEqual(rt.size, 1000)
        self.assertIn(999.0, rv)
        self.assertIn(-5.0, rv)
        self.assertTrue(np.all(np.diff(rt) > 0))

    def test_an_all_missing_bucket_keeps_one_point(self):
        t = np.arange(1000.0)
        v = np.full_like(t, np.nan)
        rt, _ = gui_plot._reduce(t, v, 100)
        self.assertEqual(rt.size, 50)


class TestPlainUnits(unittest.TestCase):
    def test_exponents_become_superscripts(self):
        self.assertEqual(gui_plot.plain_units("cm-4"), "cm⁻⁴")
        self.assertEqual(gui_plot.plain_units("cm^-3"), "cm⁻³")


class TestRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        make_run(root, A, "[run]\nthreshold = 4\n", "0" * 8 + "h" * 2)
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
        conn.request("GET", path)
        resp = conn.getresponse()
        out = resp.status, resp.getheader("Content-Type"), resp.read()
        conn.close()
        return out

    def test_psd_data_has_one_value_per_bin(self):
        status, ctype, body = self._get(f"/runs/{A}/psd.json?file=f.sd.nc")
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "application/json")
        d = json.loads(body)
        self.assertEqual(d["kind"], "step")
        self.assertEqual(len(d["edges"]), len(d["series"][0]["y"]) + 1)
        self.assertEqual(d["x"]["units"], "µm")
        self.assertNotIn("$", d["y"]["units"])

    def test_timeseries_data_has_matching_lengths(self):
        status, _, body = self._get(f"/runs/{A}/timeseries.json?file=f.sd.nc")
        self.assertEqual(status, 200)
        d = json.loads(body)
        self.assertEqual(len(d["x_values"]), len(d["series"][0]["y"]))
        self.assertTrue(d["x"]["time"])

    def test_anything_but_a_listed_output_is_404(self):
        for path in (f"/runs/{A}/psd.json?file=../secret.nc",
                     f"/runs/{A}/psd.json?file=missing.nc",
                     f"/runs/{A}/rejects.json?file=f.sd.nc",
                     "/runs/nope/psd.json?file=f.sd.nc"):
            with self.subTest(path=path):
                self.assertEqual(self._get(path)[0], 404)

    def test_simultaneous_requests_all_succeed(self):
        # The page asks for each figure's image and data together; the file reader is not
        # safe across threads, so every request must still be answered.
        paths = [f"/runs/{A}/psd.json?file=f.sd.nc", f"/runs/{A}/psd.png?file=f.sd.nc",
                 f"/runs/{A}/timeseries.json?file=f.sd.nc",
                 f"/runs/{A}/timeseries.png?file=f.sd.nc"] * 4
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            statuses = [s for s, _, _ in pool.map(self._get, paths)]
        self.assertEqual(statuses, [200] * len(paths))

    def test_results_page_offers_the_interactive_figures(self):
        status, _, body = self._get(f"/runs/{A}/results")
        self.assertEqual(status, 200)
        page = body.decode()
        plots = re.findall(r'data-plot="([^"]+)"', page)
        self.assertEqual(sorted(p.split("?")[0].rsplit("/", 1)[1] for p in plots),
                         ["psd.json", "timeseries.json"])
        self.assertIn("figure[data-plot]", page)
        self.assertIn("<img", page)  # the PNG stays for a browser with scripts off


if __name__ == "__main__":
    unittest.main()
