# SPDX-License-Identifier: BSD-3-Clause
"""A module held back from the public distribution is never presented as shipped.

The release allow-list (``scripts/release_allowlist.txt``) carves some modules out of the
public tree with ``!`` rows: the enhancements that need the v3.1.4 validation engine, and a
few ``arrayprobe_uiops`` modules held back by ruling. A shipped document that names one of
them must say, in the same paragraph (a table row is its own paragraph), that it is held back,
not in this release, or does not ship. The carved set is read from the allow-list, never typed
here, so a new carve-out is covered the day it lands.

A second table holds behaviour claims about a carved module (the HVPS warning), which must
carry the same marker.
"""

from __future__ import annotations

import ast
import re
import sys
import tempfile
import unittest
from pathlib import Path

from tests._hygiene import hygiene

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "scripts" / "release_allowlist.txt"

#: Directories whose carved ``.py`` files count as held-back modules. The v3.1.4 engine's
#: own modules under ``src/arrayprobe/`` are a separate class (the engine itself does not
#: ship) and carry common words (``reject``, ``spec``) that a name scan cannot tell apart.
CARVED_PREFIXES = (
    "enhancements_uiops/src/arrayprobe_enhancements/",
    "src/arrayprobe_uiops/",
)

#: Carved stems that are also English words; a name scan cannot tell them apart.
EXEMPT = {
    "populations": "an English word; the glossary and docs use it of particle populations",
}

MARKER = re.compile(r"held back|not in this release|does not ship", re.IGNORECASE)

#: Behaviour claims about a carved module: each hit needs the marker in its paragraph.
BEHAVIOUR_CLAIMS = {
    "hvps_caveat": re.compile(
        r"warn\w*\s+(?:whenever|when|every time)\s+it\s+writes\s+HVPS", re.IGNORECASE),
}

#: The six enhancements that need the v3.1.4 engine; the allow-list must carve all six.
V314_ENHANCEMENTS = frozenset({
    "conc_arear_fix", "last_record_fix", "pressure_units_fix",
    "reaccept_every_event_fix", "wide_hollow_fix", "zero_image_recovery",
})


def carved_names(text: str) -> set[str]:
    """Stems of the ``.py`` files the allow-list's ``!`` rows carve out of the listed dirs."""
    names = set()
    for raw in text.splitlines():
        line = raw.rstrip("\r")
        if not line.startswith("!"):
            continue
        glob = line[1:].partition("\t")[0].strip()
        if not glob.endswith(".py") or "*" in glob:
            continue
        if any(glob.startswith(p) for p in CARVED_PREFIXES):
            stem = Path(glob).stem
            if len(stem) >= 8 and stem not in EXEMPT:
                names.add(stem)
    return names


def _paragraphs(lines: list[str]):
    """Yield (first_lineno, [(lineno, line), ...]) per paragraph; a table row stands alone."""
    block: list[tuple[int, str]] = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            if block:
                yield block
                block = []
            continue
        if line.lstrip().startswith("|"):
            if block:
                yield block
                block = []
            yield [(n, line)]
            continue
        block.append((n, line))
    if block:
        yield block


def scan_text(label: str, text: str, names: set[str]) -> list[str]:
    found = []
    pats = {n: re.compile(r"(?<![\w/.-])(" + re.escape(n) + r")(\.py)?(?![\w-])")
            for n in sorted(names)}
    for para in _paragraphs(text.splitlines()):
        joined = " ".join(line for _, line in para)
        if MARKER.search(joined):
            continue
        for lineno, line in para:
            for name, rx in pats.items():
                if rx.search(line):
                    found.append(f"{label}:{lineno}: {name} named without a held-back marker")
        for name, rx in BEHAVIOUR_CLAIMS.items():
            if name in names and rx.search(joined):
                found.append(f"{label}:{para[0][0]}: {name} behaviour claimed without a "
                             "held-back marker")
    return found


def scan(paths, names: set[str], read=None) -> list[str]:
    read = read or (lambda p: Path(p).read_text(encoding="utf-8", errors="replace"))
    found = []
    for p in paths:
        found.extend(scan_text(str(p), read(p), names))
    return found


def _shipped_surfaces() -> list[tuple[str, str]]:
    """(relative path, text) of every shipped document and src module docstring."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import build_release_tree as brt
    finally:
        sys.path.pop(0)
    rules = brt.parse_allowlist(ALLOWLIST.read_text(encoding="utf-8"))
    cands = [p for p in (ROOT / "docs").rglob("*.md") if "_build" not in p.parts]
    cands += [ROOT / "README.md", ROOT / "enhancements_uiops" / "README.md"]
    cands += sorted((ROOT / "enhancements_uiops" / "docs").glob("*.md"))
    out = []
    for p in cands:
        rel = p.relative_to(ROOT).as_posix()
        if p.is_file() and brt.allowed(rel, rules) is not None:
            out.append((rel, p.read_text(encoding="utf-8", errors="replace")))
    for p in sorted((ROOT / "src").rglob("*.py")):
        rel = p.relative_to(ROOT).as_posix()
        if brt.allowed(rel, rules) is None:
            continue
        try:
            doc = ast.get_docstring(ast.parse(p.read_text(encoding="utf-8")))
        except SyntaxError:
            continue
        if doc:
            out.append((rel, doc))
    return out


@hygiene
class TestHeldBackModulesMarked(unittest.TestCase):
    def test_carved_set_holds_the_six_v314_enhancements(self):
        names = carved_names(ALLOWLIST.read_text(encoding="utf-8"))
        self.assertLessEqual(V314_ENHANCEMENTS, names)

    def test_registry_v314_specs_are_carved(self):
        try:
            from arrayprobe_enhancements import registry
        except ImportError:
            self.skipTest("arrayprobe_enhancements not importable")
        names = carved_names(ALLOWLIST.read_text(encoding="utf-8"))
        want = set(getattr(registry, "OMITTED", {}) or {})
        want |= {n for n, s in registry.REGISTRY.items()
                 if getattr(s, "requires_v314", False)}
        self.assertLessEqual(want, names, sorted(want - names))

    def test_shipped_surfaces_mark_every_held_back_module(self):
        names = carved_names(ALLOWLIST.read_text(encoding="utf-8"))
        found = []
        for rel, text in _shipped_surfaces():
            found.extend(scan_text(rel, text, names))
        self.assertEqual(found, [], "\n".join(found))


@hygiene
class TestFires(unittest.TestCase):
    def test_unmarked_name_and_claim_fire_and_marked_do_not(self):
        names = {"wide_hollow_fix", "hvps_caveat"}
        with tempfile.TemporaryDirectory() as d:
            bad = Path(d) / "bad.md"
            good = Path(d) / "good.md"
            claim = Path(d) / "claim.md"
            bad.write_text("`wide_hollow_fix` is opt-in.\n", encoding="utf-8")
            good.write_text("`wide_hollow_fix` is opt-in (held back from this release).\n",
                            encoding="utf-8")
            claim.write_text("Note: the package warns whenever it writes HVPS output.\n",
                             encoding="utf-8")
            found = scan([bad, good, claim], names)
        self.assertEqual(found, [
            f"{bad}:1: wide_hollow_fix named without a held-back marker",
            f"{claim}:1: hvps_caveat behaviour claimed without a held-back marker",
        ])


if __name__ == "__main__":
    unittest.main()
