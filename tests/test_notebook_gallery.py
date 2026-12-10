# SPDX-License-Identifier: BSD-3-Clause
"""The notebook gallery page is generated from examples/ORDER.toml and each notebook's title.

``docs/_build/notebookdoc.py`` writes ``docs/46-notebook-gallery.md``; these tests hold the page
to the repository and make the generator's two refusals fire: a listed notebook that is missing,
and a notebook with no heading to list.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests._repo import repo_only

REPO = Path(__file__).resolve().parents[1]
GEN = REPO / "docs" / "_build" / "notebookdoc.py"


def load(root: Path | None = None):
    """The generator module, pointed at ``root``'s examples/ and docs/ when given."""
    spec = importlib.util.spec_from_file_location("notebookdoc_under_test", GEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if root is not None:
        mod.EXAMPLES = root / "examples"
        mod.ORDER = mod.EXAMPLES / "ORDER.toml"
        mod.PAGE = root / "docs" / "46-notebook-gallery.md"
    return mod


def notebook(path: Path, heading: str | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    source = [f"# {heading}\n", "\n", "Body.\n"] if heading else ["No heading here.\n"]
    path.write_text(json.dumps({"cells": [{"cell_type": "markdown", "source": source}],
                                "metadata": {}, "nbformat": 4, "nbformat_minor": 5}),
                    encoding="utf-8")


ORDER_TWO = """
[[notebook]]
number = 1
name = "2_later/01_b.ipynb"
group = "B Later"

[[notebook]]
number = 0
name = "1_first/01_a.ipynb"
group = "A First"
"""


@repo_only
class ThePageMatchesTheRepository(unittest.TestCase):

    def test_the_tracked_page_is_current(self):
        mod = load()
        self.assertEqual(mod.PAGE.read_text(encoding="utf-8"), mod.render(),
                         "run docs/_build/notebookdoc.py to regenerate the gallery page")

    def test_every_listed_notebook_is_on_the_page(self):
        mod = load()
        rows = tomllib.loads(mod.ORDER.read_text(encoding="utf-8"))["notebook"]
        listed = {r["name"] for r in rows}
        self.assertEqual({name for _, name, _ in mod.entries()}, listed)


@repo_only
class TheGenerator(unittest.TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "examples").mkdir()
        (self.root / "docs").mkdir()
        (self.root / "examples" / "ORDER.toml").write_text(ORDER_TWO, encoding="utf-8")
        notebook(self.root / "examples" / "1_first" / "01_a.ipynb", "First notebook")
        notebook(self.root / "examples" / "2_later" / "01_b.ipynb", "Second notebook")

    def test_groups_come_in_letter_order_without_the_letter(self):
        page = load(self.root).render()
        self.assertLess(page.index("## First"), page.index("## Later"))
        self.assertNotIn("## A ", page)
        self.assertIn("[First notebook](", page)

    def test_an_unlisted_notebook_is_not_shown(self):
        notebook(self.root / "examples" / "2_later" / "02_held_back.ipynb", "Held back")
        self.assertNotIn("Held back", load(self.root).render())

    def test_a_listed_notebook_that_is_missing_refuses(self):
        (self.root / "examples" / "2_later" / "01_b.ipynb").unlink()
        mod = load(self.root)
        with self.assertRaisesRegex(mod.GalleryError, "01_b.ipynb"):
            mod.render()

    def test_a_notebook_without_a_heading_refuses(self):
        notebook(self.root / "examples" / "2_later" / "01_b.ipynb", None)
        mod = load(self.root)
        with self.assertRaisesRegex(mod.GalleryError, "01_b.ipynb"):
            mod.render()

    def test_check_fails_on_a_stale_page_and_passes_after_writing(self):
        mod = load(self.root)
        self.assertEqual(mod.main(["--check"]), 1)
        self.assertEqual(mod.main([]), 0)
        self.assertEqual(mod.main(["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
