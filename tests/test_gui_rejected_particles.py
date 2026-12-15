# SPDX-License-Identifier: BSD-3-Clause
"""The rejected-particles links on the results page and the page each opens."""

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

from arrayprobe import levers, quicklook, run_page
from arrayprobe.triage_server import TriageServer
from arrayprobe_uiops.sizedist_core import GOOD_REJECT_CODES


class TestGuiRejectedParticles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        stamp = PROC.with_suffix(".call").read_text(encoding="utf-8")
        make_run(root, GOOD, stamp)
        make_drawn_run(root, DRAWN, stamp)
        rec = run_page.lookup_run(root, DRAWN)
        rec["outputs"] = ["proc.f.H.nc", "f.sd.nc"]
        run_page.write_record(root, rec)
        # The fixture's particles are all kept ('0' or hollow 'h'); mark two as too elongated
        # so the run has a code the size distribution rejects.
        for proc in (root / GOOD / "f.proc.nc", root / DRAWN / "proc.f.H.nc"):
            with netCDF4.Dataset(proc, "r+") as ds:
                var = ds.variables["image_auto_reject"]
                codes = var[:]
                codes[:2] = ord("a")
                var[:] = codes
        cls.rows = [r for r in quicklook.reject_counts(root / GOOD / "f.proc.nc")
                    if r[0] not in GOOD_REJECT_CODES]
        assert cls.rows, "the fixture has no rejected code"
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

    def test_one_link_per_rejected_code(self):
        self.assertTrue(self.rows)
        status, body = self._get(f"/runs/{DRAWN}/results")
        text = body.decode()
        self.assertEqual(status, 200)
        links = re.findall(rf'href="/runs/{DRAWN}/rejected/([^"]+)"', text)
        self.assertEqual(sorted(links), sorted(c for c, _, _ in self.rows))
        self.assertIn("See particles rejected as", text)
        code, n, words = self.rows[0]
        self.assertIn(f"{levers.REASONS.get(code, words)}</a> ({n:,})", text)

    def test_page_with_images(self):
        code, n, _ = self.rows[0]
        status, body = self._get(f"/runs/{DRAWN}/rejected/{code}")
        text = body.decode()
        self.assertEqual(status, 200)
        srcs = re.findall(r'src="(/runs/[^"]+/particle/\d+\.png)"', text)
        self.assertEqual(len(srcs), min(48, n))
        self.assertIn("elongation", text)
        self.assertIn(f"{n:,}", text)
        status, png = self._get(srcs[0])
        self.assertEqual(status, 200)
        self.assertTrue(png.startswith(PNG))

    def test_page_without_decoded_file_lists_counts_only(self):
        code, n, _ = self.rows[0]
        status, body = self._get(f"/runs/{GOOD}/rejected/{code}")
        text = body.decode()
        self.assertEqual(status, 200)
        self.assertNotIn("/particle/", text)
        self.assertIn("only the count is shown", text)
        self.assertIn(f"{n:,}", text)

    def test_unknown_code_and_run_are_404(self):
        self.assertEqual(self._get(f"/runs/{DRAWN}/rejected/%7E")[0], 404)
        self.assertEqual(self._get(f"/runs/{DRAWN}/rejected/0")[0], 404)
        self.assertEqual(self._get(f"/runs/{DRAWN}/rejected/ab")[0], 404)
        self.assertEqual(self._get(f"/runs/nosuchrun/rejected/{self.rows[0][0]}")[0], 404)


if __name__ == "__main__":
    unittest.main()
