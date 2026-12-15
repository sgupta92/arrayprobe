# SPDX-License-Identifier: BSD-3-Clause
"""The Compare runs page and its figure, driven through the real ``TriageServer`` handler."""

import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
from tests.test_gui_results import write_proc
from tests.test_quicklook import PNG, write_sd

from arrayprobe import run_page
from arrayprobe.triage_server import TriageServer

A = "20260101-120000-alpha"
B = "20260101-130000-beta"
C = "20260101-140000-bare"


def make_run(root, rid, toml_text, codes=None, with_sd=True):
    out = root / rid
    out.mkdir()
    toml = out / "run.toml"
    toml.write_text(toml_text, encoding="utf-8")
    log = out / "run.log"
    log.write_text(f"=== {rid} exited 0 2026-01-01T12:00:09 ===\n", encoding="utf-8")
    if with_sd:
        write_sd(out / "f.sd.nc", np.arange(1, 13, dtype=float).reshape(3, 4))
    if codes:
        write_proc(out / "f.proc.nc", codes)
    run_page.write_record(root, {
        "run_id": rid, "pid": 1, "argv": [], "toml": str(toml), "log": str(log),
        "out": str(out), "engine": "3.5", "started": "2020-01-01T00:00:00+00:00"})


class TestGuiCompare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        make_run(root, A, "[run]\nsame_key = 1\nthreshold = 4\n", "0" * 8 + "h" * 2)
        make_run(root, B, "[run]\nsame_key = 1\nthreshold = 6\n", "0" * 3 + "h" * 7)
        make_run(root, C, "[run]\nsame_key = 1\n", None, with_sd=False)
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

    def test_list_page_shows_runs(self):
        status, body = self._get("/compare")
        text = body.decode()
        self.assertEqual(status, 200)
        for rid in (A, B):
            self.assertIn(rid, text)
        self.assertIn("Compare</button>", text)

    def test_differing_setting_shown_identical_hidden(self):
        status, body = self._get(f"/compare?a={A}&b={B}")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertIn('<span class="tech">run.threshold</span>', text)
        self.assertNotIn("run.same_key", text)

    def test_counts(self):
        _, body = self._get(f"/compare?a={A}&b={B}")
        text = body.decode()
        self.assertIn("8 accepted of 10", text)
        self.assertIn("3 accepted of 10", text)

    def test_png(self):
        for dark in ("", "&dark=1"):
            status, body = self._get(f"/compare.png?a={A}&b={B}{dark}")
            self.assertEqual(status, 200)
            self.assertTrue(body.startswith(PNG))

    def test_unknown_id_404(self):
        status, body = self._get(f"/compare?a={A}&b=20260101-000000-nope")
        self.assertEqual(status, 404)
        self.assertIn("no recorded run", body.decode())
        self.assertEqual(self._get(f"/compare.png?a={A}&b=nope")[0], 404)

    def test_same_run_twice_is_a_message(self):
        status, body = self._get(f"/compare?a={A}&b={A}")
        self.assertEqual(status, 200)
        self.assertIn("same run", body.decode())

    def test_run_missing_files_is_not_a_500(self):
        status, body = self._get(f"/compare?a={A}&b={C}")
        self.assertEqual(status, 200)
        self.assertIn("no particle file", body.decode())
        self.assertIn("no size-distribution file", body.decode())
        self.assertEqual(self._get(f"/compare.png?a={A}&b={C}")[0], 404)


if __name__ == "__main__":
    unittest.main()
