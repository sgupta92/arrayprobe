# SPDX-License-Identifier: BSD-3-Clause
"""The Run page's own scripts must parse in a browser.

On 2026-12-12 the form's script failed with "Uncaught SyntaxError: Invalid or unexpected token":
a ``'\\n'`` in the Python f-string reached the page as a real newline inside a JavaScript string,
so Check and Launch did nothing. Every server test posted to /run directly and never ran the
page's script. Two checks: a JavaScript string literal never spans a line (always runs), and
``node --check`` on each script where Node.js is installed.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from arrayprobe import run_page

_SCRIPT = re.compile(r"<script[^>]*>(.*?)</script>", re.S)
RUN_ID = "20260101-120000-demo"


def _pages() -> dict[str, str]:
    record = {"run_id": RUN_ID, "pid": 1, "argv": [], "toml": "", "log": "", "out": ".",
              "engine": "3.5", "started": "2020-01-01T00:00:00+00:00"}
    status = {"run_id": RUN_ID, "state": "running", "alive": True, "exit_code": None,
              "log_tail": [], "verdict_lines": [], "call_files": [],
              "newest_output_mtime": None}
    return {"form": run_page.render_form(),
            "run": run_page.render_run(record, status),
            "results": run_page.render_results(dict(record, outputs=[], plots=[]), status)}


def _scripts() -> list[tuple[str, str]]:
    found = [(name, s) for name, page in _pages().items() for s in _SCRIPT.findall(page)]
    return found


def _strip_comment(line: str) -> str:
    return line.split("//", 1)[0] if "//" in line and "'//" not in line else line


class TestPageScriptsParse(unittest.TestCase):
    def test_pages_carry_scripts(self):
        names = {name for name, _ in _scripts()}
        self.assertIn("form", names)

    def test_no_string_literal_spans_a_line(self):
        for name, script in _scripts():
            for n, line in enumerate(script.splitlines(), 1):
                body = re.sub(r"\\.", "", _strip_comment(line))
                for quote in ("'", '"'):
                    self.assertEqual(body.count(quote) % 2, 0,
                                     f"{name} script line {n}: unbalanced {quote}: {line!r}")

    def test_every_element_a_script_updates_is_on_its_page(self):
        for name, page in _pages().items():
            for script in _SCRIPT.findall(page):
                for el in re.findall(r"getElementById\('([^']+)'\)", script):
                    self.assertIn(f'id="{el}"', page, f"{name} script names #{el}")

    def test_run_page_refresh_updates_state_exit_stamps_and_tail(self):
        # 2026-12-12: a run that finished while its page was open still showed "exit: None"
        # and no stamps, because the refresh updated only the state and the tail.
        script = "".join(_SCRIPT.findall(_pages()["run"]))
        for el in ("state", "exit", "calls", "tail"):
            self.assertIn(f"getElementById('{el}')", script, el)

    def test_node_check_passes_where_node_is_installed(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("Node.js is not installed; the line check above still ran")
        with tempfile.TemporaryDirectory() as d:
            for i, (name, script) in enumerate(_scripts()):
                path = Path(d) / f"{name}_{i}.js"
                path.write_text(script, encoding="utf-8")
                proc = subprocess.run([node, "--check", str(path)], capture_output=True,
                                      text=True, timeout=120)
                self.assertEqual(proc.returncode, 0, f"{name}: {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
