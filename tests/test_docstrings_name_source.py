# SPDX-License-Identifier: BSD-3-Clause
"""Every public function in the ported UIOPS modules names its source.

WHAT THIS PROTECTS. A function whose docstring carries no ``<file>.m:<line>``
citation, ``.pro:<line>`` citation or DOI cannot be checked against what it
ports. The test reads each module with ``ast`` (no import, no optional
dependency) and requires one of those three in every public function's
docstring. Functions that fail today are listed in
``tests/data/docstring_source_allowlist.txt`` as ``module.function``; the list
only shrinks: a listed name that now passes also fails, so it is removed.
"""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

from tests._repo import needs_source

REPO = Path(__file__).resolve().parents[1]
PKG = REPO / "src" / "arrayprobe_uiops"
ALLOWLIST = REPO / "tests" / "data" / "docstring_source_allowlist.txt"
MODULES = (
    "reject", "measure", "sizedist", "habit", "sample_area", "intarr",
    "combine", "combine_fork", "diode_mask", "hollow_size_rule", "imgproc",
    "intarr_analysis", "intarr_plots", "lwc", "min_circle", "min_rectangle",
    "ncar_2dc_timing", "particle_perimeter", "particle_physics", "pecan_params",
    "qc", "rect_ellipse", "sizedist_tables", "spec", "tas", "time_convert",
)

_CITATION = re.compile(
    r"\w+\.m:\d+|\w+\.pro:\d+|\b10\.\d{4,9}/\S+", re.IGNORECASE
)


def public_functions(path: Path) -> dict[str, str]:
    """Return ``{name: docstring}`` for module-level public functions."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        n.name: ast.get_docstring(n) or ""
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not n.name.startswith("_")
    }


def failing() -> set[str]:
    out: set[str] = set()
    for mod in MODULES:
        path = PKG / f"{mod}.py"
        if not path.is_file():
            continue
        for name, doc in public_functions(path).items():
            if not _CITATION.search(doc):
                out.add(f"{mod}.{name}")
    return out


def allowed() -> set[str]:
    lines = ALLOWLIST.read_text(encoding="utf-8").splitlines()
    return {ln.strip() for ln in lines if ln.strip()}


class DocstringsNameSource(unittest.TestCase):
    def test_every_public_function_cites_a_source(self) -> None:
        new = sorted(failing() - allowed())
        self.assertEqual(new, [], "docstring names no .m:line, .pro:line or DOI")

    @needs_source
    def test_allowlist_only_shrinks(self) -> None:
        stale = sorted(allowed() - failing())
        self.assertEqual(stale, [], "now passes or gone: remove from the list")

    @needs_source
    def test_every_allowlist_name_is_a_real_function(self) -> None:
        missing = []
        for entry in sorted(allowed()):
            mod, _, name = entry.partition(".")
            path = PKG / f"{mod}.py"
            if not path.is_file() or name not in public_functions(path):
                missing.append(entry)
        self.assertEqual(missing, [], "allowlist names no such function")

    def test_allowlist_is_sorted(self) -> None:
        names = ALLOWLIST.read_text(encoding="utf-8").split()
        self.assertEqual(names, sorted(set(names)))


if __name__ == "__main__":
    unittest.main()
