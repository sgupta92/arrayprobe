# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe gui`` starts the triage server's run function and opens the run page."""
from __future__ import annotations

import contextlib
import io
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from arrayprobe import cli


class TestGuiCommand(unittest.TestCase):
    def test_help_exits_zero(self):
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as cm:
            cli.build_parser().parse_args(["gui", "--help"])
        self.assertEqual(cm.exception.code, 0)

    def test_no_browser_passes_workdir_as_both_roots_and_creates_it(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d) / "new" / "work"
            args = cli.build_parser().parse_args(
                ["gui", "--workdir", str(work), "--port", "8123", "--no-browser"])
            with mock.patch.object(cli.triage_module, "run") as run, \
                    mock.patch.object(cli.webbrowser, "open") as opener, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(args.func(args), 0)
            self.assertTrue(work.is_dir())
            run.assert_called_once()
            (decoded, port), kw = run.call_args
            self.assertEqual(decoded, work.resolve())
            self.assertEqual(kw["run_root"], work.resolve())
            self.assertEqual(port, 8123)
            opener.assert_not_called()

    def test_browser_opened_only_after_a_listener_exists(self):
        with tempfile.TemporaryDirectory() as d:
            probe = socket.socket()
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
            probe.close()
            args = cli.build_parser().parse_args(["gui", "--workdir", d, "--port", str(port)])
            opened = threading.Event()
            listener_up_at_open: list[bool] = []
            listener = socket.socket()

            def fake_open(url):
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=120).close()
                    listener_up_at_open.append(True)
                except OSError:
                    listener_up_at_open.append(False)
                opened.set()

            def fake_run(*a, **k):
                time.sleep(0.4)
                self.assertFalse(opened.is_set())
                listener.bind(("127.0.0.1", port))
                listener.listen(5)
                self.assertTrue(opened.wait(5))

            try:
                with mock.patch.object(cli.triage_module, "run", side_effect=fake_run), \
                        mock.patch.object(cli.webbrowser, "open", side_effect=fake_open) as op, \
                        contextlib.redirect_stdout(io.StringIO()):
                    args.func(args)
                op.assert_called_once_with(f"http://127.0.0.1:{port}/start")
                self.assertEqual(listener_up_at_open, [True])
            finally:
                listener.close()

    def test_url_printed_when_the_port_never_opens(self):
        out = io.StringIO()
        with mock.patch.object(cli.webbrowser, "open") as opener, \
                contextlib.redirect_stdout(out):
            t = mock.Mock()
            with mock.patch("threading.Thread", side_effect=lambda target, daemon: (
                    setattr(t, "start", target) or t)):
                cli._open_when_listening("http://127.0.0.1:1/run", 1, timeout=0.2)
            t.start()
        opener.assert_not_called()
        self.assertIn("http://127.0.0.1:1/run", out.getvalue())


if __name__ == "__main__":
    unittest.main()
