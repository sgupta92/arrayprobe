# SPDX-License-Identifier: BSD-3-Clause
"""Show folder: the opener is confined to the runs root and never opens a real window here."""

import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from arrayprobe import open_folder
from arrayprobe.triage_server import TriageServer


class TestOpener(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "runs"
        (self.root / "a").mkdir(parents=True)
        self.outside = Path(self._tmp.name) / "other"
        self.outside.mkdir()

    def test_outside_root_is_refused_and_nothing_opens(self):
        with mock.patch("subprocess.Popen") as popen:
            status, reply = open_folder.open_folder(self.outside, self.root)
            self.assertEqual(status, 403)
            self.assertFalse(reply["ok"])
            sneaky = self.root / "a" / ".." / ".." / "other"
            self.assertEqual(open_folder.open_folder(sneaky, self.root)[0], 403)
            self.assertEqual(open_folder.open_folder(self.root, None)[0], 403)
            popen.assert_not_called()

    def test_windows_uses_startfile(self):
        with mock.patch("sys.platform", "win32"), \
                mock.patch.object(open_folder.os, "startfile", create=True) as sf:
            status, reply = open_folder.open_folder(self.root / "a", self.root)
        self.assertEqual((status, reply["ok"]), (200, True))
        sf.assert_called_once_with(str((self.root / "a").resolve()))

    def test_macos_uses_open(self):
        with mock.patch("sys.platform", "darwin"), \
                mock.patch.object(open_folder.subprocess, "Popen") as popen:
            open_folder.open_folder(self.root / "a", self.root)
        popen.assert_called_once_with(["open", str((self.root / "a").resolve())])

    def test_other_platforms_use_xdg_open(self):
        with mock.patch("sys.platform", "linux"), \
                mock.patch.object(open_folder.subprocess, "Popen") as popen:
            open_folder.open_folder(self.root, self.root)
        popen.assert_called_once_with(["xdg-open", str(self.root.resolve())])

    def test_opener_failure_is_reported(self):
        with mock.patch("sys.platform", "linux"), \
                mock.patch.object(open_folder.subprocess, "Popen", side_effect=OSError("no")):
            status, reply = open_folder.open_folder(self.root, self.root)
        self.assertEqual((status, reply["ok"]), (500, False))


class TestRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name) / "runs"
        cls.root.mkdir()
        cls._saved = getattr(TriageServer, "run_root", None)
        TriageServer.run_root = cls.root
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        TriageServer.run_root = cls._saved
        cls._tmp.cleanup()

    def _post(self, folder, origin=None):
        body = json.dumps({"folder": str(folder)}).encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.putrequest("POST", "/run/open-folder", skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}")
        if origin:
            conn.putheader("Origin", origin)
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        resp = conn.getresponse()
        out = resp.status, resp.read()
        conn.close()
        return out

    def test_foreign_origin_is_refused(self):
        with mock.patch.object(open_folder, "open_folder") as op:
            status, _ = self._post(self.root, origin="http://evil.example")
        self.assertEqual(status, 403)
        op.assert_not_called()

    def test_outside_folder_is_403(self):
        status, body = self._post(Path(self._tmp.name))
        self.assertEqual(status, 403)
        self.assertFalse(json.loads(body)["ok"])

    def test_inside_folder_opens_through_the_helper(self):
        with mock.patch("sys.platform", "linux"), \
                mock.patch.object(open_folder.subprocess, "Popen") as popen:
            status, body = self._post(self.root, origin=f"http://127.0.0.1:{self.port}")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])
        popen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
