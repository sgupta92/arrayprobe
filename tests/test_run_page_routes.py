# SPDX-License-Identifier: BSD-3-Clause
"""Run page HTTP surface (slice 3): form, same-origin guard, dry run, launch, run pages.

The launcher and the dry run are stubbed; no test starts a processing run.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arrayprobe import run_page

PORT = 8765
LOCAL = {"Host": f"127.0.0.1:{PORT}", "Origin": f"http://127.0.0.1:{PORT}"}


class TestRunPageRoutes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.raw = self.root / "base.2DS"
        self.raw.write_bytes(b"\0")
        self.out = self.root / "out"
        self.out.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _form(self, **kw):
        form = {"engine": "3.5", "preset": run_page.preset_choices()[0], "raw": str(self.raw),
                "out": str(self.out), "name": "demo",
                "profile": run_page.profile_choices()[0]}
        form.update(kw)
        return form

    def test_get_run_form_lists_engines_presets_probes(self):
        page = run_page.render_form()
        for value in run_page.ENGINES + run_page.preset_choices()[:1]:
            self.assertIn(f'value="{value}"', page)

    def test_post_run_with_bad_preset_returns_errors_json(self):
        status, reply = run_page.handle_post(self._form(preset="no-such"), LOCAL, PORT)
        self.assertEqual(status, 400)
        self.assertFalse(reply["ok"])
        self.assertTrue(reply["errors"])

    def test_post_run_dry_run_shows_driver_text(self):
        with mock.patch.object(run_page, "dry_run", return_value=(0, "preflight OK")) as dr, \
             mock.patch.object(run_page, "launch_detached",
                               side_effect=AssertionError("no launch on a dry run")):
            status, reply = run_page.handle_post(self._form(dry_run=True), LOCAL, PORT)
        self.assertEqual(status, 200, reply)
        self.assertEqual(reply["dry_run_text"], "preflight OK")
        self.assertIn("--dry-run", dr.call_args.args[0])

    def test_post_run_launch_writes_toml_and_redirects(self):
        with mock.patch.object(run_page, "launch_detached", return_value=4242):
            status, reply = run_page.handle_post(self._form(), LOCAL, PORT)
        self.assertEqual(status, 200, reply)
        run_id = reply["run_id"]
        self.assertIn(run_id, run_page.list_runs(self.out))
        record = run_page.read_record(self.out, run_id)
        self.assertEqual(record["pid"], 4242)
        self.assertTrue(Path(record["toml"]).is_file())

    def test_get_runs_unknown_id_is_404_without_touching_disk(self):
        with mock.patch.object(run_page, "read_record",
                               side_effect=AssertionError("read before whitelist")):
            status, page = run_page.get_run_page(self.out, "..%2F..%2Fetc")
        self.assertEqual(status, 404)
        self.assertIn("unknown run", page)

    def _launched(self):
        with mock.patch.object(run_page, "launch_detached", return_value=4242):
            _, reply = run_page.handle_post(self._form(), LOCAL, PORT)
        return reply["run_id"]

    def test_status_json_has_state_tail_pid(self):
        run_id = self._launched()
        status, body = run_page.get_run_status_json(self.out, run_id)
        self.assertEqual(status, 200)
        for key in ("state", "tail", "pid"):
            self.assertIn(key, body)
        self.assertEqual(body["pid"], 4242)

    def test_status_json_unknown_or_unplain_id_is_404(self):
        self._launched()
        for bad in ("20260101-000000-nope", "..", "../x", "a/b", "a" + chr(92) + "b", ""):
            with mock.patch.object(run_page, "read_record",
                                   side_effect=AssertionError("read before whitelist")):
                status, _ = run_page.get_run_status_json(self.out, bad)
            self.assertEqual(status, 404, bad)
        self.assertEqual(run_page.get_run_status_json(None, "x")[0], 404)

    def test_run_page_polls_status_json(self):
        page = run_page.render_run({"run_id": "r"}, {"log_tail": [], "state": "running"})
        self.assertIn("status.json", page)
        self.assertIn("setTimeout(poll", page)

    def test_launch_disabled_until_clean_dry_run(self):
        page = run_page.render_form()
        self.assertIn('id="launch" disabled', page)
        self.assertIn("JSON.stringify(collect()) === snapshot", page)
        self.assertIn("addEventListener('input'", page)

    def test_triage_server_serves_status_json(self):
        src = (Path(run_page.__file__).parent / "triage_server.py").read_text(encoding="utf-8")
        self.assertIn("run_page.get_run_status_json(self.run_root, parts[1])", src)

    def test_log_tail_is_html_escaped(self):
        page = run_page.render_run({"run_id": "r"}, {"log_tail": ["<script>x</script>"],
                                                     "call_files": [], "state": "running"})
        self.assertNotIn("<script>x", page)
        self.assertIn("&lt;script&gt;x", page)

    def test_post_run_rejects_foreign_origin(self):
        foreign = {"Host": f"127.0.0.1:{PORT}", "Origin": "http://evil.example"}
        with mock.patch.object(run_page, "launch_detached",
                               side_effect=AssertionError("launched cross-origin")):
            status, reply = run_page.handle_post(self._form(), foreign, PORT)
        self.assertEqual(status, 403)
        self.assertFalse(reply["ok"])

    def test_post_run_accepts_the_bound_non_loopback_host(self):
        bound = {"Host": f"10.0.0.5:{PORT}", "Origin": f"http://10.0.0.5:{PORT}"}
        with mock.patch.object(run_page, "launch_detached", return_value=4242):
            status, reply = run_page.handle_post(self._form(), bound, PORT,
                                                 bound_host="10.0.0.5")
        self.assertEqual(status, 200, reply)
        foreign = {"Host": f"10.0.0.6:{PORT}"}
        with mock.patch.object(run_page, "launch_detached",
                               side_effect=AssertionError("launched for a foreign host")):
            status, _ = run_page.handle_post(self._form(), foreign, PORT,
                                             bound_host="10.0.0.5")
        self.assertEqual(status, 403)

    def test_save_settings_accepts_the_bound_non_loopback_host(self):
        bound = {"Host": f"10.0.0.5:{PORT}"}
        status, reply = run_page.save_settings(self._form(), bound, PORT, self.root,
                                               bound_host="10.0.0.5")
        self.assertEqual(status, 200, reply)
        status, _ = run_page.save_settings(self._form(), bound, PORT, self.root)
        self.assertEqual(status, 403)

    def test_double_click_launch_is_409_not_500(self):
        import datetime as _dt
        fixed = _dt.datetime(2026, 1, 2, 3, 4, 5)
        real = run_page.start_run

        def same_second(form, **kw):
            return real(form, now=fixed, **kw)

        with mock.patch.object(run_page, "launch_detached", return_value=4242), \
             mock.patch.object(run_page, "start_run", side_effect=same_second):
            first, _ = run_page.handle_post(self._form(), LOCAL, PORT)
            second, reply = run_page.handle_post(self._form(), LOCAL, PORT)
        self.assertEqual(first, 200)
        self.assertEqual(second, 409)
        self.assertEqual(reply["errors"], [run_page.RUN_ALREADY_STARTING])
        self.assertEqual(len(run_page.list_runs(self.out)), 1)

    def test_launch_failure_leaves_a_marked_record_not_a_half_written_folder(self):
        with mock.patch.object(run_page, "launch_detached",
                               side_effect=OSError("no such interpreter")):
            status, reply = run_page.handle_post(self._form(), LOCAL, PORT)
        self.assertEqual(status, 500)
        self.assertIn("could not start", reply["errors"][0])
        run_id = reply["run_id"]
        self.assertIn(run_id, run_page.list_runs(self.out))
        record = run_page.read_record(self.out, run_id)
        self.assertEqual(record["state"], "failed to start")
        self.assertIn("no such interpreter", record["error"])
        self.assertEqual(run_page.run_status(record)["state"], "failed to start")
        status, page = run_page.get_run_page(self.out, run_id)
        self.assertEqual(status, 200)
        self.assertIn("could not start", page)

    def test_triage_server_routes_reach_run_page(self):
        src = (Path(run_page.__file__).parent / "triage_server.py").read_text(encoding="utf-8")
        self.assertIn('parsed.path == "/run"', src)
        self.assertIn("run_page.get_run_page(run_root, parts[1])", src)



class TestRunRoot(unittest.TestCase):
    """``--run-root`` reaches the server from both entry points, the banner names ``/run``, and
    a server started without it lists the first launched run's output folder."""

    def setUp(self):
        from arrayprobe import triage_server
        self.ts = triage_server
        saved = triage_server.TriageServer.run_root
        self.addCleanup(setattr, triage_server.TriageServer, "run_root", saved)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_module_main_forwards_run_root_resolved_and_defaults_to_none(self):
        with mock.patch.object(self.ts, "run") as run:
            # --decoded-dir is required since 2026-10-10 (triage requires its folder)
            self.ts.main(["--decoded-dir", str(self.root), "--run-root", str(self.root)])
            self.ts.main(["--decoded-dir", str(self.root)])
        self.assertEqual(run.call_args_list[0].kwargs["run_root"], self.root.resolve())
        self.assertIsNone(run.call_args_list[1].kwargs["run_root"])

    def test_cli_triage_forwards_run_root(self):
        from arrayprobe import cli
        with mock.patch.object(cli.triage_module, "run") as run:
            cli.main(["triage", "--decoded-dir", str(self.root), "--run-root", str(self.root)])
            cli.main(["triage", "--decoded-dir", str(self.root)])
        self.assertEqual(run.call_args_list[0].kwargs["run_root"], self.root.resolve())
        self.assertIsNone(run.call_args_list[1].kwargs["run_root"])

    def _banner(self, **kw) -> str:
        import contextlib
        import io
        server = mock.MagicMock()
        server.serve_forever.side_effect = KeyboardInterrupt
        buf = io.StringIO()
        with mock.patch.object(self.ts, "ThreadingHTTPServer", return_value=server), \
                contextlib.redirect_stdout(buf):
            self.ts.run(self.root, PORT, **kw)
        return buf.getvalue()

    def test_banner_names_the_run_page_and_sets_the_root(self):
        text = self._banner(run_root=self.root)
        self.assertIn(f"http://127.0.0.1:{PORT}/run", text)
        self.assertIn(str(self.root), text)
        self.assertEqual(self.ts.TriageServer.run_root, self.root)
        self.assertIn("--run-root", self._banner())
        self.assertIsNone(self.ts.TriageServer.run_root)

    def _post(self, form):
        import io
        import json
        body = json.dumps(form).encode()
        sent = []
        stub = mock.Mock()
        stub.path = "/run"
        stub._refuse_foreign.return_value = False
        stub.headers = {**LOCAL, "Content-Length": str(len(body))}
        stub.rfile = io.BytesIO(body)
        stub.server.server_address = ("127.0.0.1", PORT)
        stub._send.side_effect = lambda b, *a, **k: sent.append((b, a, k))
        self.ts.TriageServer.do_POST(stub)
        return json.loads(sent[0][0])

    def test_first_launch_without_run_root_lists_its_output_folder(self):
        out = self.root / "out"
        out.mkdir()
        raw = self.root / "base.2DS"
        raw.write_bytes(b"\0")
        form = {"engine": "3.5", "preset": run_page.preset_choices()[0], "raw": str(raw),
                "out": str(out), "name": "demo", "profile": run_page.profile_choices()[0]}
        self.ts.TriageServer.run_root = None
        with mock.patch.object(run_page, "launch_detached", return_value=4242):
            reply = self._post(form)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(self.ts.TriageServer.run_root, out.resolve())
        self.assertIn(reply["run_id"], run_page.render_runs(self.ts.TriageServer.run_root))

    def test_run_page_with_a_listed_but_malformed_id_is_404(self):
        with mock.patch.object(run_page, "list_runs", return_value=["../x"]), \
                mock.patch.object(run_page, "read_record",
                                  side_effect=AssertionError("read before id shape check")):
            status, _ = run_page.get_run_page(Path(tempfile.gettempdir()), "../x")
        self.assertEqual(status, 404)

    def test_host_check_and_same_origin_share_one_allowed_list(self):
        h = {"Host": f"10.0.0.5:{PORT}"}
        self.assertFalse(run_page.host_ok(h, PORT))
        self.assertTrue(run_page.host_ok(h, PORT, "10.0.0.5"))
        self.assertTrue(run_page.same_origin(h, PORT, "10.0.0.5"))
        self.assertEqual(run_page.allowed_hosts(PORT, "10.0.0.5") - {"10.0.0.5:8765"},
                         run_page.allowed_hosts(PORT))

    def test_missing_origin_passes_but_foreign_origin_does_not(self):
        self.assertTrue(run_page.same_origin({"Host": LOCAL["Host"]}, PORT))
        self.assertFalse(run_page.same_origin({**LOCAL, "Origin": "http://evil.example"}, PORT))


if __name__ == "__main__":
    unittest.main()
