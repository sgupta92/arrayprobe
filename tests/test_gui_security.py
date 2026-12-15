# SPDX-License-Identifier: BSD-3-Clause
"""GUI security: Host check, same-origin on every POST route, no file content leaks.

Drives the real ``TriageServer`` handler on an ephemeral 127.0.0.1 port.
"""

import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from arrayprobe import triage_server
from arrayprobe.triage_server import TriageServer

POST_ROUTES = ["/run", "/state-file", "/second-verdict", "/verdict", "/verdict_bulk",
               "/phase", "/comment", "/parts"]
SECRET = "SECRET-LINE-do-not-leak"


class TestGuiSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        cls._saved = {k: getattr(TriageServer, k, None)
                      for k in ("decoded_dir", "run_root", "browse_root")}
        TriageServer.decoded_dir = cls.root
        TriageServer.run_root = cls.root
        TriageServer.browse_root = cls.root
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        for k, v in cls._saved.items():
            setattr(TriageServer, k, v)
        cls._tmp.cleanup()

    def _req(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        hdrs = {"Host": f"127.0.0.1:{self.port}"}
        hdrs.update(headers or {})
        data = None if body is None else json.dumps(body).encode()
        conn.putrequest(method, path, skip_host=True)
        for k, v in hdrs.items():
            conn.putheader(k, v)
        if data is not None:
            conn.putheader("Content-Length", str(len(data)))
        conn.endheaders(data)
        resp = conn.getresponse()
        out = resp.status, resp.read().decode(errors="replace")
        conn.close()
        return out

    def test_wrong_host_get_is_403(self):
        for path in ("/", "/run", "/runs", "/browse?dir="):
            status, _ = self._req("GET", path, {"Host": f"evil.example:{self.port}"})
            self.assertEqual(status, 403, path)

    def test_wrong_host_post_is_403(self):
        for path in POST_ROUTES:
            status, _ = self._req("POST", path, {"Host": f"evil.example:{self.port}"}, {})
            self.assertEqual(status, 403, path)

    def test_localhost_host_is_accepted(self):
        status, _ = self._req("GET", "/run", {"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)

    def test_cross_origin_post_is_403_on_every_route(self):
        for path in POST_ROUTES:
            status, text = self._req("POST", path, {"Origin": "http://evil.example"}, {})
            self.assertEqual(status, 403, path)
            self.assertIn("cross-origin", text)

    def test_same_origin_post_reaches_the_route(self):
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        status, _ = self._req("POST", "/verdict", origin, {"flight": "nope"})
        self.assertEqual(status, 404)

    def test_load_of_non_toml_returns_no_file_content(self):
        bad = self.root / "notes.txt"
        bad.write_text(f"first line\n{SECRET}\nthird = [\n", encoding="utf-8")
        status, text = self._req("GET", "/run?load=" + str(bad).replace("\\", "/"))
        self.assertNotIn(SECRET, text)
        self.assertNotIn("first line", text)
        self.assertIn(status, (200, 400))

    def test_browse_returns_names_kinds_sizes_only(self):
        f = self.root / "listed.txt"
        f.write_text(SECRET, encoding="utf-8")
        status, text = self._req("GET", "/browse?dir=" + str(self.root).replace("\\", "/"))
        self.assertEqual(status, 200)
        self.assertNotIn(SECRET, text)
        self.assertIn("listed.txt", text)

    def test_status_id_with_separator_is_404(self):
        for rid in ("..%2F..%2Fetc", "a%5Cb", "..", "x%2Fy"):
            status, _ = self._req("GET", f"/runs/{rid}/status.json")
            self.assertEqual(status, 404, rid)

    def test_server_binds_loopback_only(self):
        import inspect
        src = inspect.getsource(triage_server)
        self.assertIn('ThreadingHTTPServer(("127.0.0.1", port), TriageServer)', src)
        self.assertNotIn("0.0.0.0", src.replace("never ``0.0.0.0``", ""))


if __name__ == "__main__":
    unittest.main()
