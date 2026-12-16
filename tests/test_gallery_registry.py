# SPDX-License-Identifier: BSD-3-Clause
"""The notebook gallery's registry: ids, files, roles, engines, the parameters cell,
and package data that ships them."""
import ast
import json
import tomllib
import unittest
from pathlib import Path

from tests._repo import needs_source, release_prep_only

from arrayprobe import gallery

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "src" / "arrayprobe" / "gallery"


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.entries = gallery.load_registry()

    def test_ids_unique_and_patterned(self):
        ids = [e["id"] for e in self.entries]
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)))
        for i in ids:
            self.assertRegex(i, gallery.ID_RE)

    @needs_source
    def test_notebooks_exist_inside_gallery_notebooks(self):
        root = (GALLERY / "notebooks").resolve()
        for e in self.entries:
            p = (GALLERY / e["notebook"]).resolve()
            self.assertTrue(p.is_file(), p)
            self.assertEqual(p.parent, root)
            json.loads(gallery.notebook_text(e))

    def test_roles_and_engines_valid(self):
        for e in self.entries:
            for r in list(e.get("needs", [])) + list(e.get("optional", [])):
                self.assertIn(r, gallery.ROLES)
            engines = e.get("engines", "*")
            if engines != "*":
                for eng in engines:
                    self.assertIn(eng, gallery.ENGINES)
            for p in (e.get("params") or {}).values():
                self.assertIn(p["type"], gallery.PARAM_TYPES)

    def test_one_parameters_cell_defining_the_five_names(self):
        for e in self.entries:
            nb = json.loads(gallery.notebook_text(e))
            cells = [c for c in nb["cells"] if c["cell_type"] == "code"
                     and "parameters" in c.get("metadata", {}).get("tags", [])]
            self.assertEqual(len(cells), 1, e["id"])
            tree = ast.parse("".join(cells[0]["source"]))
            names = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets}
            self.assertEqual(names, set(gallery.PARAM_NAMES))

    @needs_source
    def test_package_data_covers_the_gallery_files(self):
        cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        globs = cfg["tool"]["setuptools"]["package-data"]["arrayprobe"]
        covered = set()
        base = ROOT / "src" / "arrayprobe"
        for g in globs:
            covered.update(p.resolve() for p in base.glob(g))
        shipped = [GALLERY / "registry.toml"] + list((GALLERY / "notebooks").glob("*"))
        for p in shipped:
            self.assertIn(p.resolve(), covered, p)

    @release_prep_only
    def test_release_manifest_lists_the_gallery_files(self):
        rows = (ROOT / "scripts" / "release_manifest.tsv").read_text(encoding="utf-8")
        globs = {line.split("\t")[0] for line in rows.splitlines()}
        self.assertIn("src/arrayprobe/gallery/registry.toml", globs)
        self.assertIn("src/arrayprobe/gallery/notebooks/*.ipynb", globs)


if __name__ == "__main__":
    unittest.main()
