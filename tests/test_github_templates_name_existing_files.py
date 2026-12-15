# SPDX-License-Identifier: BSD-3-Clause
"""Every repository path the GitHub templates name exists.

The issue templates, pull-request template and community files under ``.github/``
point readers at pages by their repository path. 0.3.0 removed
``docs/07-findings.md`` from the public tree while two issue templates still
named it; the documentation link check reads ``docs/`` only, so nothing failed.
This guard reads every text file under ``.github/`` and fails on a named path
under ``docs/``, ``examples/``, ``src/``, ``tests/`` or ``scripts/`` that the
repository does not hold. It has no allowances.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests._repo import repo_only

ROOT = Path(__file__).resolve().parents[1]
GITHUB = ROOT / ".github"

#: A repository-relative path to a file under one of the tracked top-level folders.
NAMED_PATH = re.compile(
    r"(?<![\w/.-])((?:docs|examples|src|tests|scripts)/[\w./-]*\.\w+)(?![\w/-])"
)


def named_paths(text: str) -> list[str]:
    return [p.rstrip(".") for p in NAMED_PATH.findall(text)]


def missing_paths(root: Path) -> list[str]:
    out = []
    for f in sorted((root / ".github").rglob("*")):
        if not f.is_file() or f.suffix not in {".yml", ".yaml", ".md", ""}:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for n, line in enumerate(text.splitlines(), 1):
            for p in named_paths(line):
                if not (root / p).exists():
                    out.append(f"{f.relative_to(root).as_posix()}:{n}: {p}")
    return out


class TheGuardFires(unittest.TestCase):
    def test_a_backticked_missing_page_is_found(self) -> None:
        self.assertEqual(named_paths("See `docs/07-findings.md` for the standard."),
                         ["docs/07-findings.md"])

    def test_a_path_ending_a_sentence_loses_its_full_stop(self) -> None:
        self.assertEqual(named_paths("read docs/developer/TAS.md."),
                         ["docs/developer/TAS.md"])

    def test_a_url_path_is_not_read_as_a_repository_path(self) -> None:
        self.assertEqual(named_paths("https://example.org/docs/page.html"), [])


@repo_only
class GitHubTemplatesNameExistingFiles(unittest.TestCase):
    def test_every_named_path_exists(self) -> None:
        self.assertTrue(GITHUB.is_dir(), GITHUB)
        missing = missing_paths(ROOT)
        self.assertEqual(missing, [], "named in .github/ but not in the repository:\n"
                         + "\n".join(missing))


if __name__ == "__main__":
    unittest.main()


# A repository sweep: run before every full suite by the pre-suite check
# (tests/test_presuite_covers_repo_sweeps.py keeps that true).
PRESUITE_GUARD = True
