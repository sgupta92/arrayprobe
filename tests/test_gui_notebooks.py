# SPDX-License-Identifier: BSD-3-Clause
"""Notebooks pages, driven through the real ``TriageServer`` handler."""

import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from arrayprobe import notebook_pages, run_page
from arrayprobe.triage_server import TriageServer


def _nb(title, para, extra=""):
    return json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": [
        {"cell_type": "markdown", "metadata": {}, "source": f"# {title}\n\n{para}"},
        {"cell_type": "markdown", "metadata": {}, "source": extra},
        {"cell_type": "code", "metadata": {}, "execution_count": 1, "source": "print(1)",
         "outputs": [{"output_type": "stream", "name": "stdout", "text": "1\n"}]}]})


class TestGuiNotebooks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name) / "examples"
        (root / "b").mkdir(parents=True)
        (root / "a").mkdir()
        (root / "a" / "one.ipynb").write_text(
            _nb("First Notebook Title", "Opening paragraph here.", "<script>alert(1)</script>"),
            encoding="utf-8")
        (root / "b" / "two.ipynb").write_text(_nb("Second Notebook Title", "More."),
                                              encoding="utf-8")
        (root / "ORDER.toml").write_text(
            '[[notebook]]\nnumber = 0\nname = "b/two.ipynb"\ngroup = "A Start here"\n\n'
            '[[notebook]]\nnumber = 1\nname = "a/one.ipynb"\ngroup = "B Later"\n',
            encoding="utf-8")
        (Path(cls._tmp.name) / "secret.ipynb").write_text(_nb("Secret", "x"), encoding="utf-8")
        cls.root = root
        cls._patch = mock.patch.object(notebook_pages, "_DEFAULT_ROOT", root)
        cls._patch.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls._patch.stop()
        cls._tmp.cleanup()

    def _get(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=120)
        conn.putrequest("GET", path, skip_host=True)
        conn.putheader("Host", f"127.0.0.1:{self.port}")
        conn.endheaders()
        resp = conn.getresponse()
        out = resp.status, resp.read().decode("utf-8", "replace")
        conn.close()
        return out

    def test_rail_entry_links_to_notebooks(self):
        self.assertIn(("/notebooks", "Notebooks", "Notebooks"), run_page.SECTIONS)
        status, page = self._get("/notebooks")
        self.assertEqual(status, 200)
        self.assertIn('href="/notebooks"', page)
        self.assertNotIn("coming", page.lower())

    def test_list_in_order_with_titles(self):
        _, page = self._get("/notebooks")
        a, b = page.find("Second Notebook Title"), page.find("First Notebook Title")
        self.assertTrue(0 < a < b)
        self.assertIn("Opening paragraph here.", page)
        self.assertIn("Start here", page)

    def test_notebook_page_renders_and_escapes(self):
        status, page = self._get("/notebooks/a/one.ipynb")
        self.assertEqual(status, 200)
        self.assertIn("First Notebook Title", page)
        self.assertNotIn("<script>alert(1)", page)
        self.assertIn("jupyter lab", page)
        self.assertIn("Copy the command to open it in Jupyter", page)

    def test_fallback_renderer_escapes(self):
        nb = json.loads(_nb("T", "p", "<script>alert(1)</script>"))
        out = notebook_pages._render_fallback(nb)
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)

    def test_unknown_is_404_with_words(self):
        status, page = self._get("/notebooks/nope.ipynb")
        self.assertEqual(status, 404)
        self.assertIn("Notebook not found", page)

    def test_path_traversal_refused(self):
        for p in ("/notebooks/../secret.ipynb", "/notebooks/%2e%2e/secret.ipynb",
                  "/notebooks/a/../../secret.ipynb"):
            status, page = self._get(p)
            self.assertEqual(status, 404, p)
            self.assertNotIn("Secret", page.replace("Notebook not found", ""))


if __name__ == "__main__":
    unittest.main()
