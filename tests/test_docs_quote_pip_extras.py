# SPDX-License-Identifier: BSD-3-Clause
"""No public page writes ``pip install name[extra]`` without quotes.

WHY. In zsh (the default shell on macOS) an unquoted ``[...]`` is a glob, so
``pip install arrayprobe[extra]`` fails with ``no matches found``. The 0.3.1
review found the install page doing it twice; the fix quotes the requirement
(``pip install "arrayprobe[extra]"``). This test keeps a new page from
shipping the unquoted form.

SCOPE. The same outward surfaces as ``test_docs_give_both_venv_forms``:
``README.md``, ``examples/README.md``, the two enhancement packages' READMEs and
every ``docs/*.md``. ``docs/developer/`` (design records) is not in scope.
"""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from tests._hygiene import hygiene
from tests._repo import repo_only

ROOT = Path(__file__).resolve().parents[1]

# A word of requirement text carrying ``[extras]`` that does not start with a quote.
_UNQUOTED = re.compile(r"""pip install\b[^\n`]*?\s(?![\"'])[^\s"'`]*\[[^\]\s]*\]""")


def public_pages(root: Path = ROOT) -> list[Path]:
    pages = [root / "README.md", root / "examples" / "README.md",
             root / "enhancements_uiops" / "README.md", root / "enhancements_soda2" / "README.md"]
    pages += sorted((root / "docs").glob("*.md"))
    return [p for p in pages if p.is_file()]


def unquoted_extras(text: str) -> list[str]:
    """The ``pip install`` lines in ``text`` whose ``[extra]`` requirement is unquoted."""
    return [ln.strip() for ln in text.splitlines() if _UNQUOTED.search(ln)]


def offenders(root: Path = ROOT) -> list[str]:
    out = []
    for page in public_pages(root):
        for ln in unquoted_extras(page.read_text(encoding="utf-8")):
            out.append(f"{page.relative_to(root).as_posix()}: {ln}")
    return out


@repo_only
@hygiene
class PipExtrasAreQuoted(unittest.TestCase):
    def test_the_page_list_is_not_empty(self):
        self.assertIn(ROOT / "docs" / "01-installation.md", public_pages())

    def test_no_public_page_has_an_unquoted_pip_extra(self):
        self.assertEqual(
            [], offenders(),
            "quote the requirement so zsh does not glob it: pip install \"arrayprobe[extra]\"")

    def test_the_matcher_separates_good_from_bad(self):
        self.assertTrue(unquoted_extras("pip install arrayprobe[extra]"))
        self.assertTrue(unquoted_extras("`--jit` needs `pip install arrayprobe[jit]` (or"))
        self.assertTrue(unquoted_extras("python -m pip install -U arrayprobe[extra,zarr] jupyter"))
        self.assertFalse(unquoted_extras('pip install "arrayprobe[extra]"'))
        self.assertFalse(unquoted_extras("pip install 'arrayprobe[extra]'"))
        self.assertFalse(unquoted_extras('pip install -e ".[pinned]"'))
        self.assertFalse(unquoted_extras("pip install arrayprobe"))

    def test_the_check_fires_on_a_planted_copy(self):
        """Mutation: unquote the install page in a temp copy and it must be named."""
        text = (ROOT / "docs" / "01-installation.md").read_text(encoding="utf-8")
        self.assertIn('pip install "arrayprobe[extra]"', text, "precondition: page is quoted")
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs"
            docs.mkdir()
            (docs / "01-installation.md").write_text(
                text.replace('"arrayprobe[extra]"', "arrayprobe[extra]"), encoding="utf-8")
            found = offenders(Path(tmp))
            self.assertTrue(found)
            self.assertTrue(all(f.startswith("docs/01-installation.md:") for f in found))


if __name__ == "__main__":
    unittest.main()
