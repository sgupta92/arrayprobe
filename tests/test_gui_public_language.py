# SPDX-License-Identifier: BSD-3-Clause
"""No GUI page spells the software's name as the repository's ("UIOPS").

UIOOPS is the software's name; its repository is spelled UIOPS (see ``test_public_language``).
The docs pages are scanned there; this renders the GUI pages the fixtures of the other GUI tests
can build and scans their visible text, plus the title, alt, aria-label, placeholder and
tooltip attribute values. Upstream tree names and the sentence "spelled UIOPS" are kept.
"""

import html
import http.client
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import netCDF4
from tests.test_gui_levers_page import DRAWN, GOOD, PROC, make_drawn_run, make_run
from tests.test_public_language import _UIOPS, _uiops_is_an_identifier

from arrayprobe import gui_glossary, quicklook, run_page
from arrayprobe.triage_server import TriageServer
from arrayprobe_uiops.sizedist_core import GOOD_REJECT_CODES

_ATTR = re.compile(r'\b(?:title|alt|aria-label|placeholder|data-tip|data-help)="([^"]*)"')
_SCRIPT = re.compile(r"<(script|style)\b.*?</(script|style)>", re.S | re.I)
_SCRIPT_ONLY = re.compile(r"<script\b[^>]*>(.*?)</script>", re.S | re.I)
_GLOSSARY_LINK = re.compile(r'href="/glossary#([^"]+)"')
T0 = 12 * 3600  # the time-window fixture stamps its particles 12:00:00 onward


def visible_and_attribute_text(page: str) -> list[str]:
    attrs = [html.unescape(m) for m in _ATTR.findall(page)]
    body = _SCRIPT.sub(" ", page)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    body = html.unescape(re.sub(r"<[^>]*>", "\n", body))
    return attrs + body.splitlines()


class TestGuiPublicLanguage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        stamp = PROC.with_suffix(".call").read_text(encoding="utf-8")
        make_run(root, GOOD, stamp)
        make_drawn_run(root, DRAWN, stamp)
        rec = run_page.lookup_run(root, DRAWN)
        rec["outputs"] = ["proc.f.H.nc", "f.sd.nc"]
        run_page.write_record(root, rec)
        for proc in (root / GOOD / "f.proc.nc", root / DRAWN / "proc.f.H.nc"):
            with netCDF4.Dataset(proc, "r+") as ds:
                n = ds.variables["Time"].shape[0]
                ds.variables["Time"][:] = [120000 + k for k in range(n)]
                codes = ds.variables["image_auto_reject"][:]
                codes[:2] = ord("a")
                ds.variables["image_auto_reject"][:] = codes
        cls.code = next(r[0] for r in quicklook.reject_counts(root / GOOD / "f.proc.nc")
                        if r[0] not in GOOD_REJECT_CODES)
        cls._saved = getattr(TriageServer, "run_root", None)
        TriageServer.run_root = root
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), TriageServer)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        TriageServer.run_root = cls._saved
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

    def _pages(self):
        paths = ["/", "/start", "/run", "/runs", f"/runs/{GOOD}", f"/runs/{GOOD}/levers",
                 f"/runs/{GOOD}/levers?submitted=1&max_comp_img_ar=5",
                 f"/runs/{DRAWN}/levers", f"/compare?a={GOOD}&b={DRAWN}", "/notebooks",
                 f"/runs/{DRAWN}/rejected/{self.code}", f"/runs/{GOOD}/rejected/{self.code}",
                 f"/runs/{DRAWN}/window?from={T0}&to={T0 + 100}",
                 f"/runs/{DRAWN}/results", f"/runs/{GOOD}/results", "/glossary"]
        out = []
        for path in paths:
            status, page = self._get(path)
            if status == 200:
                out.append((path, page))
        return out

    def test_the_added_pages_render(self):
        rendered = [p for p, _ in self._pages()]
        for needle in ("/rejected/", "/window?", "/glossary"):
            self.assertTrue(any(needle in p for p in rendered), needle)

    def test_every_glossary_link_resolves_to_an_entry(self):
        known = set(re.findall(r'<dt id="([^"]+)"', self._get("/glossary")[1]))
        self.assertEqual(len(known), len(gui_glossary.GLOSSARY))
        seen = 0
        for path, page in self._pages():
            for target in _GLOSSARY_LINK.findall(page):
                seen += 1
                self.assertIn(target, known, f"{path} links /glossary#{target}")
        self.assertGreater(seen, 0, "no page links a glossary term any more")

    def test_script_text_does_not_spell_the_software_as_the_repository(self):
        found = []
        for path, page in self._pages():
            for block in _SCRIPT_ONLY.findall(page):
                for line in block.splitlines():
                    if _UIOPS.search(line) and not _uiops_is_an_identifier(line):
                        found.append(f"{path}: {line.strip()[:120]}")
        self.assertEqual(found, [], "\n".join(found))

    def test_no_gui_page_names_the_software_as_the_repository(self):
        found = []
        rendered = 0
        for path, page in self._pages():
            rendered += 1
            for line in visible_and_attribute_text(page):
                if _UIOPS.search(line) and not _uiops_is_an_identifier(line):
                    found.append(f"{path}: {line.strip()[:120]}")
        self.assertGreaterEqual(rendered, 10, "the fixtures stopped rendering the GUI pages")
        self.assertEqual(found, [], "\n".join(found))


if __name__ == "__main__":
    unittest.main()
