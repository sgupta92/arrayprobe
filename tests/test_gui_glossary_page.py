# SPDX-License-Identifier: BSD-3-Clause
"""The /glossary page: every entry with an anchor, the rail link, tooltip links and the
figure cards' pointer to it."""
from __future__ import annotations

import re
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from arrayprobe import gui_glossary as g
from arrayprobe import run_page as rp
from arrayprobe import triage_server as ts


def _fetch_glossary() -> str:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), ts.TriageServer)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/glossary"
        with urllib.request.urlopen(url, timeout=120) as r:
            assert r.status == 200
            return r.read().decode()
    finally:
        srv.shutdown()
        srv.server_close()


class TestGlossaryPage(unittest.TestCase):
    def test_route_serves_every_entry_alphabetically_with_anchors(self):
        page = _fetch_glossary()
        ids = re.findall(r'<dt id="([^"]+)">', page)
        self.assertEqual(ids, [g.slug(w) for w in sorted(g.GLOSSARY, key=str.lower)])
        for word, text in g.GLOSSARY.items():
            self.assertIn(f'<dt id="{g.slug(word)}">', page)
            self.assertIn(rp._esc(text), page)

    def test_nav_carries_the_link(self):
        self.assertIn('<a href="/glossary">Glossary</a>', rp._rail(None))
        self.assertIn('href="/glossary"', _fetch_glossary())

    def test_every_term_link_resolves_to_an_anchor(self):
        ids = set(re.findall(r'<dt id="([^"]+)">', _fetch_glossary()))
        for word in g.GLOSSARY:
            out = g.term(word)
            m = re.search(r'<a href="/glossary#([^"]+)">', out)
            self.assertIsNotNone(m, word)
            self.assertIn(m.group(1), ids)
            self.assertIn("title=", out)
            self.assertIn('class="term"', out)

    def test_unknown_term_stays_plain(self):
        self.assertEqual(g.term("no such word"), "no such word")

    def test_every_explain_panel_links_to_the_glossary(self):
        for kind in rp.FIGURE_EXPLAIN:
            panel = rp._explain_panel(kind)
            self.assertIn("Words used here: see the", panel)
            self.assertIn('<a href="/glossary">glossary</a>.</p></details>', panel)


if __name__ == "__main__":
    unittest.main()
