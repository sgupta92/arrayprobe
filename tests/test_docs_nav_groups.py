# SPDX-License-Identifier: BSD-3-Clause
"""The docs site's side panel is grouped, with one short "Get started" group open.

A first-time reader met a flat list of 56 links, reference pages among the starting points
(0.2.0 review, 2026-12-07). ``docs/_build/build.py`` now places every page in one of the
groups in ``NAV_GROUPS``; these tests build the site and check what a reader sees, and make
the check fire on a page left out of every group.
"""
from __future__ import annotations

import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

from tests._repo import repo_only

ROOT = Path(__file__).resolve().parents[1]
GROUP = re.compile(r"<details( open)?><summary>([^<]+)</summary>")


def _load_builder():
    build_py = ROOT / "docs" / "_build" / "build.py"
    spec = importlib.util.spec_from_file_location("docs_build_nav", build_py)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["docs_build_nav"] = module
    spec.loader.exec_module(module)
    return module


@repo_only
class TheSidePanelIsGrouped(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.build = _load_builder()
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls._tmp.name) / "site"
        cls.build.build(cls.out)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def groups(self, page: str) -> list[tuple[bool, str]]:
        html = (self.out / page).read_text(encoding="utf-8")
        return [(bool(m.group(1)), m.group(2)) for m in GROUP.finditer(html)]

    def test_the_home_page_opens_only_get_started(self):
        groups = self.groups("index.html")
        self.assertEqual(groups[0], (True, "Get started"))
        self.assertEqual([name for is_open, name in groups if is_open], ["Get started"])
        self.assertEqual(len(groups), len(self.build.NAV_GROUPS))

    def test_get_started_is_short_and_starts_at_install(self):
        members = dict(self.build.NAV_GROUPS)["Get started"]
        self.assertLessEqual(len(members), 6)
        self.assertEqual(members[:3], ["index", "installation", "start-here"])

    def test_a_page_opens_its_own_group_too(self):
        opened = [name for is_open, name in self.groups("probe-cip.html") if is_open]
        self.assertEqual(opened, ["Get started", "Probes"])

    def test_every_page_is_in_exactly_one_group(self):
        slugs = sorted(p["slug"] for p in self.build.read_pages())
        placed = sorted(s for _, members in self.build.NAV_GROUPS for s in members)
        self.assertEqual(placed, slugs)

    def test_a_page_in_no_group_stops_the_build(self):
        pages = self.build.read_pages() + [{"slug": "orphan-page"}]
        with self.assertRaisesRegex(ValueError, "orphan-page"):
            self.build._nav_group_of(pages)


if __name__ == "__main__":
    unittest.main()
