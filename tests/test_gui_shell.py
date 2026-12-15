# SPDX-License-Identifier: BSD-3-Clause
"""The GUI shell: wordmark, favicon and section rail on every page, no external URLs."""
from __future__ import annotations

import re
import unittest
from importlib import resources

from arrayprobe import run_page as rp


def _pages() -> dict[str, str]:
    return {
        "/run": rp._page("New run", rp._nav("/run"), "<p>x</p>"),
        "/runs": rp._page("Runs", rp._nav("/runs"), "<p>x</p>"),
        "/": rp._page("Particle triage", rp._nav("/"), "<p>x</p>"),
        "/runs/r1": rp._page("Run", rp._nav("/runs/r1", "r1"), "<p>x</p>"),
    }


class TestShell(unittest.TestCase):
    def test_assets_load_from_package_data(self):
        folder = resources.files("arrayprobe") / "gui_assets"
        for name in ("logo_c4d_L2_light.svg", "logo_c4d_L2_dark.svg", "mark_c2_favicon.svg",
                     "loader_morph.svg"):
            self.assertTrue(folder.joinpath(name).read_text(encoding="utf-8")
                            .lstrip().startswith("<svg"), name)
        self.assertEqual(rp.LOGO_SVG,
                         folder.joinpath("logo_c4d_L2_light.svg").read_text(encoding="utf-8").strip())

    def test_every_page_carries_wordmark_and_favicon(self):
        for here, html in _pages().items():
            self.assertIn(rp.LOGO_SVG, html, here)
            self.assertIn(rp.LOGO_DARK_SVG, html, here)
            self.assertIn(f'rel="icon" type="image/svg+xml" href="{rp.FAVICON_URI}"', html)
            self.assertTrue(rp.FAVICON_URI.startswith("data:image/svg+xml,"))

    def test_rail_lists_sections_in_order_with_current_marked(self):
        expected = {"/run": "/run", "/runs": "/runs", "/": "/", "/runs/r1": "/runs"}
        for here, html in _pages().items():
            rail = re.search(r'<nav class="rail".*?</nav>', html).group(0)
            labels = re.findall(r"<a[^>]*>([^<]+)", rail)
            self.assertEqual(labels, [label for _, label, _ in rp.SECTIONS], here)
            marked = re.findall(r'<a href="([^"]*)" aria-current="page"', rail)
            self.assertEqual(marked, [expected[here]], here)
            self.assertIn('<a href="/notebooks">Notebooks</a>', rail)

    def test_no_section_link_is_repeated_in_the_header(self):
        rail = {h for h, _, _ in rp.SECTIONS if h is not None}
        for here, html in _pages().items():
            header = html.split("</header>")[0]
            for href in rail:
                with self.subTest(page=here, href=href):
                    self.assertNotIn(f'href="{href}"', header.split("</a>", 1)[1])

    def test_start_is_the_first_section(self):
        self.assertEqual(rp.SECTIONS[0], ("/start", "Start", "Pipeline"))

    def test_start_page_has_three_task_cards(self):
        html = rp.render_start()
        cards = re.findall(r'<a class="card task" href="([^"]*)"><h2>([^<]+)', html)
        self.assertEqual(cards, [("/run", "Process my own data"),
                                 ("/runs", "Open earlier results")])
        self.assertIn("What the probe sees", html)
        self.assertIn('<a href="/start" aria-current="page">Start</a>', html)

    def test_start_route_serves_200(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer

        from arrayprobe import triage_server as ts
        srv = ThreadingHTTPServer(("127.0.0.1", 0), ts.TriageServer)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/start"
            with urllib.request.urlopen(url, timeout=120) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("Process my own data", r.read().decode())
        finally:
            srv.shutdown()
            srv.server_close()

    def test_run_page_shows_loader_only_while_running(self):
        rec = {"run_id": "r1"}
        stages = [{"stage": "S2", "label": "Read", "state": "done", "done": 1},
                  {"stage": "S3", "label": "Images", "state": "running", "done": 0}]
        live = rp.render_run(rec, {"state": "running", "exit_code": None, "stages": stages})
        self.assertIn(rp.LOADER_SVG, live)
        self.assertIn('id="stagesdone">1 of 2', live)
        over = rp.render_run(rec, {"state": "finished", "exit_code": 0, "stages": stages})
        self.assertNotIn(rp.LOADER_SVG, over)
        self.assertIn('<span id="elapsedlabel">Took</span> <strong', over)
        self.assertIn('<span id="elapsedlabel">Running for</span> <strong', live)

    def test_the_hidden_attribute_always_hides(self):
        # A card's own display rule must not override the hidden attribute.
        self.assertIn("[hidden]{display:none!important}", rp._CSS)

    def test_no_external_urls(self):
        for here, html in _pages().items():
            stripped = html.replace('xmlns="http://www.w3.org/2000/svg"', "")
            self.assertNotRegex(stripped, r"https?://", here)


if __name__ == "__main__":
    unittest.main()
