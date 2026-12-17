# SPDX-License-Identifier: BSD-3-Clause
"""Cut a release: rewrite every version site in VERSION_SITES, roll the changelog heading.

PEP 440
governs the shape (``tests/test_version.py``'s ``PEP440`` pattern, duplicated
here rather than imported -- this script runs from a checkout that may not
have the package installed). The first release is ``0.1.0``; while MAJOR is
``0`` the interface may still change. PATCH is a fidelity correction or a tooling fix, MINOR a new
reader/probe/preset/subcommand, MAJOR an API or profile-semantics break.

**The version sites.** Every place a person would otherwise edit the version
by hand is a row of ``VERSION_SITES`` below: the three packages'
``__version__``, the ``pyproject.toml`` and ``CITATION.cff`` files (root and
both enhancement suites; ``CITATION.cff`` is the file GitHub reads for the
"Cite this repository" button and the one Zenodo populates a DOI record
from), and the version quoted in the README and the docs. The *installed*
metadata, which ``tests/test_version.py`` checks against the module, is
derived at install time and not touched here.

**The changelog must already carry the release summary.** Before anything is
written, ``docs/developer/HISTORY.md``'s ``## [Unreleased]`` section must hold
a ``### Release summary — **X.Y.Z**`` heading for the new version
(``tests/test_one_version_everywhere.py`` reads the first such heading as the
changelog's version). Without it the script refuses and writes no file.

**What this does NOT do, deliberately.** Run the suite, commit, tag or push.
Cutting a release is an author action (the tag triggers the full CI matrix,
`.github/workflows/tests.yml`), and `enhancements_uiops/pyproject.toml`'s own
version is independent after the one-time 2026-09 flip this plan describes --
a fork with its own release cadence should not have this script touch a
package it does not own.

Usage, from the repository root::

    .venv/Scripts/python.exe scripts/release.py --version 0.1.0
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "src" / "arrayprobe" / "__init__.py"
PYPROJECT = ROOT / "pyproject.toml"
CITATION = ROOT / "CITATION.cff"
CHANGES = ROOT / "docs/developer/HISTORY.md"

#: Duplicated from tests/test_version.py's PEP440 on purpose -- see this
#: module's docstring for why importing the package is not an option here.
PEP440 = re.compile(r"^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?$")


def _rewrite(path: Path, pattern: re.Pattern[str], replacement: str, label: str) -> None:
    if not path.is_file():
        raise SystemExit(f"{path} does not exist -- run this from a full checkout")
    # Bytes in, bytes out, so LF stays LF and CRLF stays CRLF. Text mode wrote
    # CRLF on Windows: a whole-file diff on CITATION.cff, which is ``-text`` in
    # .gitattributes and byte-identical to its copies (tests/test_license_copies.py).
    text = path.read_bytes().decode("utf-8")
    new_text, n = pattern.subn(replacement, text, count=1)
    if n != 1:
        raise SystemExit(
            f"could not find exactly one {label} in {path} ({n} matches) -- "
            "the file's shape has changed since this script was written")
    path.write_bytes(new_text.encode("utf-8"))
    print(f"  {path.relative_to(ROOT)}: {label} -> {replacement.strip()!r}")


#: One version, in the shape PEP440 accepts (plus .devN), as a regex fragment.
_V = r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?(?:\.dev\d+)?"

#: Every place the package version is written: (path, a regex anchored on that
#: site's own text with the version as the named group ``v``, the number of
#: matches the file must hold). ``bump_sites`` rewrites them all and fails
#: closed on any other count. ``tests/test_release_version_sites.py`` fails
#: when the current version appears in a tree file that is neither here nor on
#: its reasoned allowlist (history, changelog headings, built pages), so a new
#: site cannot be missed. The enhancement suites are here because their
#: ``pyproject.toml`` says they are "held equal to the core version" and
#: released together; their ``CITATION.cff`` files are byte-identical copies of
#: the root one. ``CITATION.cff``'s ``description: arrayprobe X`` line is NOT
#: here: it labels the version-specific Zenodo DOI beside it, which the separate
#: DOI step owns.
VERSION_SITES: tuple[tuple[str, str, int], ...] = (
    ("src/arrayprobe/__init__.py", r'^__version__ = "(?P<v>' + _V + r')"', 1),
    # One row per file: bump_sites rewrites each row from the file's original text, so
    # a second row on the same file would overwrite the first row's change. Each
    # pyproject row therefore matches its `version = "X"` line AND its dependency
    # floors (0.3.1, P5: each enhancement package requires the core at its own
    # version, and the core's `enhancements` extra requires both packages at the
    # core's version). The conditional `(?(1),|")` keeps each alternative's own
    # closing character: `"` after `version = "X`, `,` after a `>=X` floor.
    ("pyproject.toml",
     r'(?:^version = "|(-enhancements>=))(?P<v>' + _V + r')(?(1),|")', 3),
    ("CITATION.cff", r"^version: (?P<v>" + _V + r")[ \t]*\r?$", 1),
    ("src/arrayprobe_uiops/__init__.py", r'^__version__ = "(?P<v>' + _V + r')"', 1),
    ("src/arrayprobe_soda2/__init__.py", r'^__version__ = "(?P<v>' + _V + r')"', 1),
    ("enhancements_uiops/pyproject.toml",
     r'(?:^version = "|("arrayprobe>=))(?P<v>' + _V + r')(?(1),|")', 2),
    ("enhancements_soda2/pyproject.toml",
     r'(?:^version = "|("arrayprobe>=))(?P<v>' + _V + r')(?(1),|")', 2),
    ("enhancements_uiops/CITATION.cff", r"^version: (?P<v>" + _V + r")[ \t]*\r?$", 1),
    ("enhancements_soda2/CITATION.cff", r"^version: (?P<v>" + _V + r")[ \t]*\r?$", 1),
    ("docs/developer/HISTORY.md", r"^The current release is (?P<v>" + _V + r");", 1),
    ("docs/48-at-a-glance.md", r"^> \*\*Beta \((?P<v>" + _V + r")\)\.\*\*", 1),
    ("README.md", r"^> \*\*Status: release `(?P<v>" + _V + r")`;", 1),
    ("docs/02a-tutorial.md", r"^arrayprobe (?P<v>" + _V + r") \(engines:", 1),
    ("docs/01-installation.md",
     r"(?:\[|releases/tag/)v(?P<v>" + _V + r")(?= GitHub Release\]|\))", 2),
    # 9, was 11: the author's README change (P19) moved the test and contributing sections
    # off the landing page, removing two CONTRIBUTING.md links; the closing pointer to
    # CONTRIBUTING.md under "Documentation" stays.
    ("docs/developer/PACKAGE_README.md",
     r"sgupta92/arrayprobe/(?:blob/)?v(?P<v>" + _V + r")/", 9),
)


def bump_text(text: str, pattern: str, count: int, new: str, label: str) -> str:
    """Return *text* with the ``v`` group of every *pattern* match set to
    *new*; refuse unless exactly *count* matches exist."""
    found = list(re.compile(pattern, re.M).finditer(text))
    if len(found) != count:
        raise SystemExit(
            f"{label}: expected {count} version site(s), found {len(found)} -- "
            "the file's shape has changed; update VERSION_SITES")
    out, last = [], 0
    for m in found:
        out.append(text[last:m.start("v")])
        out.append(new)
        last = m.end("v")
    out.append(text[last:])
    return "".join(out)


def bump_sites(root: Path, new: str) -> None:
    """Rewrite every VERSION_SITES entry under *root*. Every file is checked
    before any is written, so a refusal leaves the tree untouched."""
    staged = []
    for rel, pattern, count in VERSION_SITES:
        path = root / rel
        if not path.is_file():
            raise SystemExit(f"{path} does not exist -- run this from a full checkout")
        # Bytes in, bytes out, so LF stays LF and CRLF stays CRLF.
        text = path.read_bytes().decode("utf-8")
        staged.append((path, rel, bump_text(text, pattern, count, new, rel), count))
    for path, rel, text, count in staged:
        path.write_bytes(text.encode("utf-8"))
        print(f"  {rel}: {count} site(s) -> {new!r}")


def check_changelog(new: str) -> None:
    """Refuse unless the changelog has an ``## [Unreleased]`` heading whose
    section holds a ``### Release summary ... **<new>**`` heading -- the shape
    ``tests/test_one_version_everywhere.py`` reads. Called before any file is
    written, so a refusal leaves the tree untouched."""
    if not CHANGES.is_file():
        raise SystemExit(f"{CHANGES} does not exist")
    text = CHANGES.read_bytes().decode("utf-8")
    head = re.search(r"^## \[Unreleased\][ \t]*\r?$", text, re.M)
    if head is None:
        raise SystemExit(
            f"{CHANGES} has no '## [Unreleased]' heading to roll -- "
            "a release has already been cut since the last edit, or the "
            "file's shape has changed")
    nxt = re.compile(r"^## ", re.M).search(text, head.end())
    section = text[head.end():nxt.start() if nxt else len(text)]
    summary = re.compile(
        r"^### Release summary .*?\*\*" + re.escape(new) + r"\*\*", re.M)
    if not summary.search(section):
        raise SystemExit(
            f"{CHANGES}: the '## [Unreleased]' section has no "
            f"'### Release summary -- **{new}**' heading (any separator) -- add the release "
            "summary for this version there first; no file was written")


def _roll_changelog(new: str, today: str) -> None:
    if not CHANGES.is_file():
        raise SystemExit(f"{CHANGES} does not exist")
    text = CHANGES.read_bytes().decode("utf-8")  # bytes-faithful, as in _rewrite
    eol = "\r\n" if "\r\n" in text else "\n"  # the file's own line ending
    marker = f"## [Unreleased]{eol}"
    if marker not in text:
        raise SystemExit(
            f"{CHANGES} has no '## [Unreleased]' heading to roll -- "
            "a release has already been cut since the last edit, or the "
            "file's shape has changed")
    text = text.replace(marker, f"{marker}{eol}## [{new}] - {today}{eol}", 1)
    CHANGES.write_bytes(text.encode("utf-8"))
    print(f"  {CHANGES.relative_to(ROOT)}: [Unreleased] content -> [{new}] - {today}, "
          "fresh empty [Unreleased] above it")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                      formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", required=True,
                         help="the new version, PEP 440 shape (e.g. 1.0.0, 1.1.0rc1)")
    args = parser.parse_args(argv)
    new = args.version
    if not PEP440.match(new):
        raise SystemExit(
            f"{new!r} is not a version shape this project uses -- see this "
            "module's PEP440 pattern")

    check_changelog(new)

    print(f"Rewriting every version site in VERSION_SITES to {new!r}:")
    bump_sites(ROOT, new)

    today = dt.date.today().isoformat()
    print()
    print("Rolling the changelog heading:")
    _roll_changelog(new, today)

    print()
    print("Not done here, and deliberately -- the suite, the commit, the tag and the push.")
    print("One command per line, each safe to paste into PowerShell 5.1 or Git Bash:")
    print(
        '  .venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"'
        "   # from the repository root"
    )
    print("  git add -A")
    print(f"  git commit -m \"Release {new}\"")
    print(f"  git tag -a v{new} -m \"arrayprobe {new}\"")
    print("  git push")
    print(f"  git push origin v{new}")


if __name__ == "__main__":
    main()
