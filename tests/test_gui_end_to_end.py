# SPDX-License-Identifier: BSD-3-Clause
"""The Run page end to end on the demo flight (slow-gated): form, dry run, launch, poll, results.

Processes a real flight in a detached child, so it runs only with ``ARRAYPROBE_SLOW=1``.
"""

import http.client
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from tests._slow import slow
from tests.test_quicklook import PNG

from arrayprobe import run_page
from arrayprobe.tools import make_demo_flight
from arrayprobe.triage_server import TriageServer

TIMEOUT_S = 300
FINAL = ("finished", "failed", "ended without an exit line")


def _end_pid(pid: int) -> None:
    """End one process tree by its own pid; never matches by name."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


@slow
class TestGuiEndToEnd(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.out = self.root / "out"
        self.out.mkdir()
        self.raw = make_demo_flight.build_demo_flight(
            self.root / "base160101000000.2DS", n_seconds=5)
        self.aircraft = make_demo_flight.write_demo_aircraft(self.raw, n_seconds=5)
        self._saved = TriageServer.run_root
        # The working folder, as `arrayprobe gui` sets it, holding the output folder: the two
        # differ, as they do for a user who types an output folder (Launch opened a 404 page
        # when they did, 2026-12-12).
        TriageServer.run_root = self.root
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.pid = None
        # Registered last, so it runs first: the child is ended before the folder is removed.
        self.addCleanup(self._stop)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()
        TriageServer.run_root = self._saved
        if self.pid is not None and run_page._pid_alive(int(self.pid)):
            _end_pid(int(self.pid))

    def _request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.putrequest(method, path, skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}")
        conn.putheader("Origin", f"http://127.0.0.1:{self.port}")
        data = b""
        if body is not None:
            data = json.dumps(body).encode()
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(len(data)))
        conn.endheaders(data)
        resp = conn.getresponse()
        out = resp.status, resp.getheader("Content-Type"), resp.read()
        conn.close()
        return out

    def _form(self, **kw):
        form = {"engine": "3.5", "preset": "DEMO_2DS_H", "profile": "stock-v3.5",
                "raw": str(self.raw), "out": str(self.out), "name": "demo",
                "stages": "234", "tas_file": str(self.aircraft)}
        form.update(kw)
        return form

    def test_demo_flight_through_the_run_page(self):
        status, _, body = self._request("POST", "/run", self._form(dry_run=True))
        reply = json.loads(body)
        self.assertEqual(status, 200, reply)
        self.assertTrue(reply["ok"], reply)
        self.assertIsNone(reply["run_id"])

        status, _, body = self._request("POST", "/run", self._form())
        reply = json.loads(body)
        self.assertEqual(status, 200, reply)
        run_id = reply["run_id"]
        self.assertTrue(run_id, reply)

        deadline = time.monotonic() + TIMEOUT_S
        state = {}
        while time.monotonic() < deadline:
            status, _, body = self._request("GET", f"/runs/{run_id}/status.json")
            self.assertEqual(status, 200)
            state = json.loads(body)
            self.pid = state.get("pid")
            if state["state"] in FINAL:
                break
            time.sleep(2)
        else:
            self.fail(f"run not final after {TIMEOUT_S} s; log tail:\n"
                      + "\n".join(state.get("tail", [])))
        self.assertEqual(state["state"], "finished",
                         "log tail:\n" + "\n".join(state.get("tail", [])))

        status, _, body = self._request("GET", f"/runs/{run_id}/results")
        page = body.decode()
        self.assertEqual(status, 200)
        links = re.findall(r'src="(/runs/[^"]+\.png\?[^"]+)"', page)
        self.assertTrue(links, "results page links no PNG:\n" + page[-1500:])
        self.assertTrue(any("/psd.png" in u for u in links))
        self.assertTrue(any("/timeseries.png" in u for u in links))
        for url in links:
            status, ctype, png = self._request("GET", url)
            self.assertEqual(status, 200, url)
            self.assertEqual(ctype, "image/png", url)
            self.assertEqual(png[:8], PNG, url)


if __name__ == "__main__":
    unittest.main()
