# SPDX-License-Identifier: BSD-3-Clause
"""The Download bundle of each figure, driven through the real ``TriageServer`` handler."""

import http.client
import io
import json
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

from tests.test_gui_compare import A, B, make_run

import arrayprobe
from arrayprobe import figure_export
from arrayprobe.triage_server import TriageServer


class TestFigureExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        make_run(root, A, "[run]\nthreshold = 4\n", "0" * 8 + "h" * 2)
        make_run(root, B, "[run]\nthreshold = 6\n", "0" * 3 + "h" * 7)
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
        out = resp.status, resp.getheader("Content-Disposition"), resp.read()
        conn.close()
        return out

    def test_build_zip_holds_three_files(self):
        data = figure_export.build_zip(b"PNGDATA", {"run_id": "r"}, "psd")
        zf = zipfile.ZipFile(io.BytesIO(data))
        self.assertEqual(sorted(zf.namelist()), ["README.txt", "psd.json", "psd.png"])
        meta = json.loads(zf.read("psd.json"))
        self.assertEqual(meta["arrayprobe_version"], arrayprobe.__version__)
        self.assertIn("exported_utc", meta)

    def test_psd_download_matches_served_png(self):
        status, _, png = self._get(f"/runs/{A}/psd.png?file=f.sd.nc")
        self.assertEqual(status, 200)
        status, disp, body = self._get(f"/runs/{A}/psd.png?file=f.sd.nc&download=1")
        self.assertEqual(status, 200)
        self.assertIn("attachment", disp)
        zf = zipfile.ZipFile(io.BytesIO(body))
        self.assertEqual(sorted(zf.namelist()), ["README.txt", "psd.json", "psd.png"])
        self.assertEqual(zf.read("psd.png"), png)
        meta = json.loads(zf.read("psd.json"))
        self.assertEqual(meta["run_id"], A)
        self.assertEqual(meta["kind"], "psd")
        self.assertEqual(meta["arrayprobe_version"], arrayprobe.__version__)
        self.assertIn("engine", meta)
        self.assertTrue(meta["caption"])

    def test_compare_download_names_both_runs(self):
        status, _, png = self._get(f"/compare.png?a={A}&b={B}")
        self.assertEqual(status, 200)
        status, disp, body = self._get(f"/compare.png?a={A}&b={B}&download=1")
        self.assertEqual(status, 200)
        self.assertIn("attachment", disp)
        zf = zipfile.ZipFile(io.BytesIO(body))
        self.assertEqual(zf.read("compare.png"), png)
        self.assertEqual(json.loads(zf.read("compare.json"))["run_ids"], [A, B])

    def test_unknown_runs_are_404(self):
        self.assertEqual(self._get("/runs/nope/psd.png?file=x&download=1")[0], 404)
        self.assertEqual(self._get(f"/compare.png?a={A}&b=nope&download=1")[0], 404)
        self.assertEqual(self._get("/runs/nope/levers.png?download=1")[0], 404)

    def test_compare_page_links_the_download(self):
        status, _, body = self._get(f"/compare?a={A}&b={B}")
        text = body.decode()
        self.assertIn("download=1", text)
        self.assertIn(">Download</a>", text)


if __name__ == "__main__":
    unittest.main()
