# SPDX-License-Identifier: BSD-3-Clause
"""Every place the current version is written is either bumped by
``scripts/release.py`` (its ``VERSION_SITES`` table) or on the reasoned
allowlist below, and the bump moves every site.

Two sides from different places: the occurrences come from scanning the tree's
text files for the version ``pyproject.toml`` declares; the table comes from
``release.py``. A new site that names the version fails here until it joins
one side or the other. The 0.3.0 tag check found seven sites the script left
at the old version (``CITATION.cff``'s top-level line was bumped, the
sub-packages' ``__version__`` and the docs' status lines were not).
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests._repo import PKG_ROOT, release_prep_only

RELEASE_PY = PKG_ROOT / "scripts" / "release.py"

#: Files (or directory prefixes) where the current version may appear and must
#: NOT be bumped, each with its reason.
ALLOWED: dict[str, str] = {
    "docs/developer/HISTORY.md": "release headings and summaries are history; "
                                 "only the 'current release' sentence is a site",
    "CITATION.cff": "'description: arrayprobe X' labels that version's Zenodo DOI "
                    "(the --set-doi step owns it)",
    "enhancements_uiops/CITATION.cff": "byte-identical copy of CITATION.cff",
    "enhancements_soda2/CITATION.cff": "byte-identical copy of CITATION.cff",
    ".github/CONTRIBUTING.md": "illustrates the version scheme with an example",
    "CONTRIBUTING.md": "illustrates the version scheme with an example",
    "examples/": "notebook outputs record the run that produced them",
    "docs/search-index.js": "built by docs_site/build.py from the pages",
    "scripts/": "comments naming the release a change came in (history)",
    "src/": "comments naming the release a change came in (history)",
    "tests/": "tests name the release a guard came in (history)",
    "archive/": "history",
    "project/": "history",
    "release/": "release records are history",
    "developer/": "release records and plans are history",
}
#: Built pages are regenerated from their Markdown source, which is a site.
_BUILT = re.compile(r"^docs/[^/]+\.html$")
_SKIP_DIRS = {"UIOPS-v3.1.4", "UIOPS-v3.5", "SODA2", "LICENSES", ".git", "__pycache__"}
_EXTS = {".py", ".md", ".toml", ".cff", ".txt", ".ipynb", ".js", ".html", ".yml",
         ".yaml", ".sh", ".cfg", ".rst", ".in"}


def _release_module():
    spec = importlib.util.spec_from_file_location("_release_under_test", RELEASE_PY)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _current_version() -> str:
    return tomllib.loads((PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"]["version"]


def _allowed(rel: str) -> bool:
    if _BUILT.match(rel):
        return True
    return any(rel == k or (k.endswith("/") and rel.startswith(k)) for k in ALLOWED)


@release_prep_only
def _shipped_files():
    """Tracked files whose path matches a glob in scripts/release_manifest.tsv, the
    list of what the release ships; build output and unshipped folders are skipped."""
    import fnmatch
    import subprocess
    rows = (PKG_ROOT / "scripts" / "release_manifest.tsv").read_text(
        encoding="utf-8").splitlines()[1:]
    globs = [r.split("\t", 1)[0].strip() for r in rows if r.strip()]
    out = subprocess.run(["git", "-C", str(PKG_ROOT), "ls-files", "-z"],
                         capture_output=True, check=True).stdout.decode("utf-8")
    for rel in filter(None, out.split("\0")):
        if any(fnmatch.fnmatchcase(rel, g) or fnmatch.fnmatchcase(rel, g.replace("**/", ""))
               for g in globs):
            yield PKG_ROOT / rel


@release_prep_only
class EveryVersionSiteIsKnown(unittest.TestCase):

    def test_each_table_site_holds_the_current_version_the_expected_number_of_times(self):
        mod = _release_module()
        v = _current_version()
        for rel, pattern, count in mod.VERSION_SITES:
            with self.subTest(site=rel):
                text = (PKG_ROOT / rel).read_text(encoding="utf-8")
                found = [m.group("v") for m in re.finditer(pattern, text, re.M)]
                self.assertEqual(len(found), count)
                self.assertEqual(set(found), {v})

    def test_no_occurrence_of_the_version_is_outside_the_table_and_the_allowlist(self):
        mod = _release_module()
        v = _current_version()
        needle = re.compile(r"(?<![\d.])" + re.escape(v) + r"(?![\d])")
        table = {}
        for rel, pattern, _ in mod.VERSION_SITES:
            table.setdefault(rel, []).append(pattern)
        stray = []
        for path in _shipped_files():
            if not path.is_file() or path.suffix not in _EXTS:
                continue
            rel_parts = path.relative_to(PKG_ROOT).parts
            if _SKIP_DIRS.intersection(rel_parts) or ".venv" in rel_parts:
                continue
            rel = "/".join(rel_parts)
            if _allowed(rel) and rel not in table:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            covered = set()
            for pattern in table.get(rel, ()):
                covered.update(m.start("v") for m in re.finditer(pattern, text, re.M))
            for m in needle.finditer(text):
                if m.start() in covered or _allowed(rel):
                    continue
                line = text.count("\n", 0, m.start()) + 1
                stray.append(f"{rel}:{line}")
        self.assertEqual(stray, [], "version written outside scripts/release.py's "
                         "VERSION_SITES and this test's ALLOWED: " + ", ".join(stray))


@release_prep_only
class TheBumpMovesEverySite(unittest.TestCase):

    def test_bump_sites_on_a_copy_moves_every_site_and_keeps_line_endings(self):
        mod = _release_module()
        new = "9.8.7"
        with tempfile.TemporaryDirectory() as tds:
            td = Path(tds)
            for rel, _, _ in mod.VERSION_SITES:
                (td / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(PKG_ROOT / rel, td / rel)
            mod.bump_sites(td, new)
            for rel, pattern, count in mod.VERSION_SITES:
                with self.subTest(site=rel):
                    before = (PKG_ROOT / rel).read_bytes()
                    after = (td / rel).read_bytes()
                    found = [m.group("v") for m in
                             re.finditer(pattern, after.decode("utf-8"), re.M)]
                    self.assertEqual(found, [new] * count)
                    self.assertEqual(before.count(b"\r\n"), after.count(b"\r\n"))
                    self.assertEqual(len(before.splitlines()), len(after.splitlines()))

    def test_a_wrong_count_refuses_and_writes_nothing(self):
        mod = _release_module()
        with self.assertRaises(SystemExit):
            mod.bump_text('version = "1.0.0"\nversion = "1.0.0"\n',
                          r'^version = "(?P<v>[^"]+)"', 1, "2.0.0", "x")
        self.assertEqual(
            mod.bump_text('a\nversion = "1.0.0"\n', r'^version = "(?P<v>[^"]+)"', 1,
                          "2.0.0", "x"), 'a\nversion = "2.0.0"\n')


if __name__ == "__main__":
    unittest.main()


PRESUITE_GUARD = True
