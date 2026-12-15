# SPDX-License-Identifier: BSD-3-Clause
"""The file picker's folder listing: names only, folders first, confined to its root."""
from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from arrayprobe import run_page
from arrayprobe.triage_server import TriageServer


class TestListDir(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        (self.root / "zeta").mkdir()
        (self.root / "Alpha").mkdir()
        (self.root / "b.txt").write_text("secret contents")
        (self.root / "a.txt").write_text("x")

    def test_lists_a_folder_folders_before_files_sorted(self):
        status, body = run_page.list_dir(str(self.root), self.root)
        self.assertEqual(status, 200)
        self.assertEqual([f["name"] for f in body["folders"]], ["Alpha", "zeta"])
        self.assertEqual([f["name"] for f in body["files"]], ["a.txt", "b.txt"])
        self.assertEqual(body["files"][1]["size"], len("secret contents"))
        self.assertNotIn("secret contents", json.dumps(body))

    def test_no_dir_returns_the_root(self):
        status, body = run_page.list_dir("", self.root)
        self.assertEqual((status, body["dir"]), (200, str(self.root)))
        self.assertIsNone(body["parent"])

    def test_missing_folder_is_404(self):
        status, body = run_page.list_dir(str(self.root / "nope"), self.root)
        self.assertEqual(status, 404)
        self.assertFalse(body["ok"])

    def test_dotdot_escape_is_refused(self):
        sub = self.root / "zeta"
        status, _ = run_page.list_dir(str(sub / ".." / ".."), sub.parent)
        self.assertEqual(status, 403)
        status, _ = run_page.list_dir(str(self.root / "zeta" / ".."), self.root / "zeta")
        self.assertEqual(status, 403)

    def test_sibling_prefix_is_not_inside(self):
        other = self.root.parent / (self.root.name + "_other")
        other.mkdir()
        self.addCleanup(other.rmdir)
        status, _ = run_page.list_dir(str(other), self.root)
        self.assertEqual(status, 403)

    def test_link_out_of_the_root_is_refused_and_hidden(self):
        with tempfile.TemporaryDirectory() as outside:
            link = self.root / "out"
            try:
                os.symlink(outside, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks not permitted here")
            status, body = run_page.list_dir(str(link), self.root)
            self.assertEqual(status, 403)
            _, listing = run_page.list_dir(str(self.root), self.root)
            self.assertNotIn("out", [f["name"] for f in listing["folders"]])

    def test_unconfined_top_level_on_windows_lists_drives(self):
        with mock.patch.object(run_page.os, "name", "nt"), \
                mock.patch.object(run_page, "_windows_drives", return_value=["C:\\", "D:\\"]):
            status, body = run_page.list_dir("")
        self.assertEqual(status, 200)
        self.assertEqual([f["name"] for f in body["folders"]], ["C:\\", "D:\\"])


class TestBrowseRoute(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name).resolve()
        (root / "sub").mkdir()
        self.root = root
        from http.server import ThreadingHTTPServer
        self.old_root = TriageServer.browse_root
        TriageServer.browse_root = root
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self._stop)

    def _stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        TriageServer.browse_root = self.old_root

    def _get(self, query, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/browse{query}",
                                     headers=headers or {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_route_lists_the_root(self):
        status, body = self._get("")
        self.assertEqual(status, 200)
        self.assertEqual([f["name"] for f in body["folders"]], ["sub"])

    def test_route_refuses_a_path_outside_the_root(self):
        status, _ = self._get("?dir=" + urllib.request.quote(str(self.root.parent)))
        self.assertEqual(status, 403)

    def test_route_refuses_a_foreign_origin(self):
        status, _ = self._get("", {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, _ = self._get("", {"Host": "evil.example"})
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
