# SPDX-License-Identifier: BSD-3-Clause
"""The Start page's demo card (``POST /start/demo``, ``arrayprobe.run_page.start_demo``).

No test here starts a processing run: the launcher is a fake that records its argv."""

import datetime as dt
import re
import tempfile
import unittest
from pathlib import Path

from arrayprobe import run_page

PORT = 8765
SAME = {"Host": f"127.0.0.1:{PORT}", "Origin": f"http://127.0.0.1:{PORT}"}
FOREIGN = {"Host": f"127.0.0.1:{PORT}", "Origin": "http://evil.example"}


class _FakePopen:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))

        class _P:
            pid = 4242
        return _P()


class TheDemoCard(unittest.TestCase):
    def test_card_is_a_post_form_labelled_synthetic(self):
        html = run_page.render_start()
        form = re.search(r'<form class="card task" method="post" action="([^"]+)"'
                         r'([^>]*)>(.*?)</form>', html, re.S)
        self.assertIsNotNone(form)
        self.assertEqual(form.group(1), "/start/demo")
        # A second click while the first is posting would start a second demo run.
        self.assertIn("onsubmit=", form.group(2))
        self.assertIn(".disabled = true", form.group(2))
        form = re.search(r'<form class="card task"([^>]*)>(.*?)</form>', html, re.S)
        self.assertIn("Try the demo flight", form.group(2))
        self.assertIn("synthetic", form.group(2))
        self.assertIn("not a measurement", form.group(2))
        self.assertIn('type="submit"', form.group(2))


class StartDemo(unittest.TestCase):
    def test_cross_origin_post_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = _FakePopen()
            status, _ = run_page.start_demo(FOREIGN, PORT, tmp, popen=fake)
            self.assertEqual(status, 403)
            self.assertEqual(fake.calls, [])
            self.assertFalse((Path(tmp) / run_page.RUNS_DIR).exists())

    def test_same_origin_post_builds_launches_and_redirects(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = _FakePopen()
            now = dt.datetime(2026, 12, 12, 22, 0, 0)
            status, where = run_page.start_demo(SAME, PORT, tmp, popen=fake, now=now,
                                                seconds=5)
            rid = "20261212-220000-demo-synthetic"
            self.assertEqual((status, where), (303, f"/runs/{rid}"))
            flight = Path(tmp) / run_page.RUNS_DIR / rid / "flight"
            raw = flight / f"{run_page.DEMO_STEM}.2DS"
            self.assertGreater(raw.stat().st_size, 0)
            self.assertTrue((flight / f"{run_page.DEMO_STEM}.aircraft.cdf").is_file())
            toml = (flight / "run.toml").read_text(encoding="utf-8")
            self.assertIn('preset = "DEMO_2DS_H"', toml)
            self.assertIn(f'tas_file = "{run_page.DEMO_STEM}.aircraft.cdf"', toml)
            self.assertEqual(len(fake.calls), 1)
            argv = fake.calls[0][0]
            self.assertEqual(argv[-4:], ["run", str((flight / "run.toml").resolve()),
                                         str(raw.resolve()), "--yes"])
            record = run_page.read_record(tmp, rid)
            self.assertTrue(record["synthetic"])
            self.assertEqual(record["out"], str(flight.resolve()))
            self.assertIn(rid, run_page.list_runs(tmp))

    def test_run_and_results_pages_say_synthetic(self):
        record = {"run_id": "20261212-220000-demo-synthetic", "out": ".", "log": "x",
                  "engine": "3.5", "synthetic": True, "outputs": []}
        status = {"state": "finished", "exit_code": 0, "call_files": [], "log_tail": []}
        for html in (run_page.render_run(record, status),
                     run_page.render_results(record, status)):
            self.assertIn("SYNTHETIC", html)
            self.assertIn("not a measurement", html)
        plain = dict(record, synthetic=False)
        self.assertNotIn("SYNTHETIC", run_page.render_results(plain, status))


class DemoRunFolders(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 12, 22, 0, 0)
    RID = "20261212-220000-demo-synthetic"

    def test_two_clicks_in_one_second_get_two_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = _FakePopen()
            first = run_page.start_demo(SAME, PORT, tmp, popen=fake, now=self.NOW, seconds=5)
            second = run_page.start_demo(SAME, PORT, tmp, popen=fake, now=self.NOW, seconds=5)
            self.assertEqual(first, (303, f"/runs/{self.RID}"))
            self.assertEqual(second, (303, f"/runs/{self.RID}-2"))
            self.assertEqual(len(fake.calls), 2)
            self.assertEqual(run_page.read_record(tmp, f"{self.RID}-2")["run_id"],
                             f"{self.RID}-2")

    def test_an_existing_run_folder_is_never_entered(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / run_page.RUNS_DIR / self.RID
            other.mkdir(parents=True)
            (other / "run.json").write_text('{"run_id": "theirs"}', encoding="utf-8")
            status, where = run_page.start_demo(SAME, PORT, tmp, popen=_FakePopen(),
                                                now=self.NOW, seconds=5)
            self.assertEqual((status, where), (303, f"/runs/{self.RID}-2"))
            self.assertEqual((other / "run.json").read_text(encoding="utf-8"),
                             '{"run_id": "theirs"}')
            self.assertFalse((other / "flight").exists())


class DemoFailures(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 12, 22, 0, 0)
    RID = "20261212-220000-demo-synthetic"

    def _check_failed(self, tmp, words):
        record = run_page.read_record(tmp, self.RID)
        self.assertEqual(record["state"], "failed to start")
        self.assertIn(words, record["error"])
        self.assertIsNone(record["pid"])
        status = run_page.run_status(record, alive=lambda pid: False)
        self.assertEqual(status["state"], "failed to start")
        html = run_page.render_run(record, status)
        self.assertIn("could not start", html)
        self.assertIn(words, html)
        self.assertTrue((Path(tmp) / run_page.RUNS_DIR / self.RID / "flight").is_dir())

    def test_a_failing_launch_is_recorded_and_shown(self):
        def boom(argv, **kwargs):
            raise OSError("no such interpreter")
        with tempfile.TemporaryDirectory() as tmp:
            status, where = run_page.start_demo(SAME, PORT, tmp, popen=boom, now=self.NOW,
                                                seconds=5)
            self.assertEqual((status, where), (303, f"/runs/{self.RID}"))
            self._check_failed(tmp, "no such interpreter")

    def test_a_failing_build_is_recorded_and_shown(self):
        from unittest import mock

        from arrayprobe.tools import make_realistic_demo_flight as mk
        fake = _FakePopen()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(mk, "build_realistic_demo_flight",
                                  side_effect=ValueError("bad flight")):
            status, where = run_page.start_demo(SAME, PORT, tmp, popen=fake, now=self.NOW,
                                                seconds=5)
            self.assertEqual((status, where), (303, f"/runs/{self.RID}"))
            self.assertEqual(fake.calls, [])
            self._check_failed(tmp, "bad flight")

    def test_the_record_exists_before_the_launch(self):
        seen = {}

        def look(argv, **kwargs):
            seen["record"] = run_page.read_record(self._tmp, self.RID)

            class _P:
                pid = 77
            return _P()
        with tempfile.TemporaryDirectory() as tmp:
            self._tmp = tmp
            run_page.start_demo(SAME, PORT, tmp, popen=look, now=self.NOW, seconds=5)
            self.assertEqual(seen["record"]["state"], "preparing")
            self.assertIsNone(seen["record"]["pid"])
            final = run_page.read_record(tmp, self.RID)
            self.assertEqual((final["state"], final["pid"]), ("launched", 77))


class DemoBoundHost(unittest.TestCase):
    def test_bound_host_is_accepted_when_passed(self):
        headers = {"Host": f"192.0.2.7:{PORT}", "Origin": f"http://192.0.2.7:{PORT}"}
        with tempfile.TemporaryDirectory() as tmp:
            refused, _ = run_page.start_demo(headers, PORT, tmp, popen=_FakePopen(),
                                             seconds=5)
            self.assertEqual(refused, 403)
            status, _ = run_page.start_demo(headers, PORT, tmp, popen=_FakePopen(),
                                            seconds=5, bound_host="192.0.2.7")
            self.assertEqual(status, 303)


class TheServerRoute(unittest.TestCase):
    def test_no_run_root_is_a_plain_400_and_sets_nothing(self):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer

        from arrayprobe import triage_server as ts
        srv = ThreadingHTTPServer(("127.0.0.1", 0), ts.TriageServer)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        old_root = ts.TriageServer.run_root
        ts.TriageServer.run_root = None
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
            conn.request("POST", "/start/demo", body=b"",
                         headers={"Origin": f"http://127.0.0.1:{port}",
                                  "Content-Length": "0"})
            resp = conn.getresponse()
            text = resp.read().decode()
            self.assertEqual(resp.status, 400)
            self.assertIn("--run-root", text)
            self.assertTrue(resp.getheader("Content-Type").startswith("text/plain"))
            self.assertIsNone(ts.TriageServer.run_root)
            conn.close()
        finally:
            ts.TriageServer.run_root = old_root
            srv.shutdown()
            srv.server_close()

    def test_route_redirects_to_the_run_page(self):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        from unittest import mock

        from arrayprobe import triage_server as ts
        with tempfile.TemporaryDirectory() as tmp:
            srv = ThreadingHTTPServer(("127.0.0.1", 0), ts.TriageServer)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            fake = _FakePopen()
            real = run_page.start_demo
            old_root = ts.TriageServer.run_root
            ts.TriageServer.run_root = Path(tmp)
            try:
                with mock.patch.object(run_page, "start_demo",
                                       lambda h, p, r, **kw: real(h, p, r, popen=fake,
                                                                  seconds=5, **kw)):
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
                    conn.request("POST", "/start/demo", body=b"",
                                 headers={"Origin": f"http://127.0.0.1:{port}",
                                          "Content-Length": "0"})
                    resp = conn.getresponse()
                    resp.read()
                    self.assertEqual(resp.status, 303)
                    self.assertRegex(resp.getheader("Location"),
                                     r"^/runs/\d{8}-\d{6}-demo-synthetic$")
                    self.assertEqual(len(fake.calls), 1)
                    conn.request("POST", "/start/demo", body=b"",
                                 headers={"Origin": "http://evil.example",
                                          "Content-Length": "0"})
                    resp = conn.getresponse()
                    resp.read()
                    self.assertEqual(resp.status, 403)
                    self.assertEqual(len(fake.calls), 1)
                    conn.close()
            finally:
                ts.TriageServer.run_root = old_root
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
