# SPDX-License-Identifier: BSD-3-Clause
"""The user-facing docs' links, figures and ``arrayprobe`` commands resolve.

Three classes no other guard covers, over ``docs/*.md``, ``docs/developer/PACKAGE_README.md``,
``README.md`` and ``CONTRIBUTING.md``: a relative link or anchor to a page or heading that does
not exist (``test_markdown_links`` checks only README's links into ``docs/``); an image or
``figures/`` target that is missing; and an ``arrayprobe <sub> --flag`` command in a code fence
whose subcommand or flag the real parser (``cli.build_parser()``, walked through its nested
subparsers) lacks (``test_doc_commands_name_their_engine`` covers ``run_flight.py`` only). The
two sides come from different places: the pages are read here, the parser and the files on disk
are the other side. Ported from a repository-defects sweep. """

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

from tests._hygiene import hygiene
from tests._repo import REPO_PRESENT, repo_only

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
BUILD = DOCS / "_build" / "build.py"

LINK = re.compile(r"(!?)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SRC = re.compile(r'(?:src|href)="([^"]+)"')
#: ``arrayprobe ...`` and ``python -m arrayprobe[.cli] ...`` both reach build_parser().
COMMAND = re.compile(r"(?:^|\s|\$ )(?:python\S*\s+-m\s+arrayprobe(?:\.cli)?|arrayprobe)\s+(.*)$")


def _load_build():
    if not REPO_PRESENT or not BUILD.is_file():
        return None
    spec = importlib.util.spec_from_file_location("docs_build_cmdlinks", BUILD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(spec.name, module)
    spec.loader.exec_module(module)
    return module


def doc_files() -> list[Path]:
    return (sorted(DOCS.glob("*.md")) + [DOCS / "developer" / "PACKAGE_README.md"]
            + [ROOT / "README.md", ROOT / "CONTRIBUTING.md"])


def anchors(path: Path, build) -> set[str]:
    """Every anchor a page offers: both slug forms, GitHub's -1/-2 duplicate suffixes, ids."""
    found: set[str] = set()
    seen: dict[str, int] = {}
    infence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("```"):
            infence = not infence
            continue
        if infence:
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            gh = build.github_slug(m.group(2))
            n = seen.get(gh, 0)
            seen[gh] = n + 1
            found.add(gh if n == 0 else f"{gh}-{n}")
            found.add(build._slug(m.group(2)))  # noqa: SLF001
        found.update(re.findall(r'id="([^"]+)"', line))
    return found


def parser_tree(parser: argparse.ArgumentParser) -> dict[tuple, tuple[set, set]]:
    tree: dict[tuple, tuple[set, set]] = {}

    def walk(p, path):
        opts, subs = set(), {}
        for a in p._actions:  # noqa: SLF001
            opts.update(a.option_strings)
            if isinstance(a, argparse._SubParsersAction):  # noqa: SLF001
                subs.update(a.choices)
        tree[path] = (opts, set(subs))
        for name, sp in subs.items():
            walk(sp, path + (name,))

    walk(parser, ())
    return tree


def check_command(toks: list[str], tree) -> list[str]:
    out, path = [], ()
    for t in toks:
        if re.match(r"^--?[A-Za-z]", t):
            flag = t.split("=")[0]
            if flag not in tree[path][0]:
                out.append(f"flag {flag} not on 'arrayprobe {' '.join(path)}'")
            continue
        if t in tree[path][1]:
            path = path + (t,)
            continue
        if not path or tree[path][1]:
            if tree[path][1] and re.match(r"^[a-z][a-z0-9-]*$", t):
                out.append(f"subcommand '{t}' not under 'arrayprobe {' '.join(path)}'")
            break
    return out


def sweep(files: list[Path], build, tree) -> dict[str, list[str]]:
    """Findings per class: 'link', 'figure', 'command'."""
    findings: dict[str, list[str]] = {"link": [], "figure": [], "command": []}
    cache: dict[Path, set[str]] = {}
    for f in files:
        infence, lang = False, ""
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            where = f"{f.name}:{n}"
            if line.lstrip().startswith("```"):
                infence = not infence
                lang = line.strip()[3:].strip().lower()
                continue
            if infence:
                if lang in ("python", "py", "pycon") or line.lstrip().startswith("#"):
                    continue
                m = COMMAND.search(line)
                if m:
                    bad = check_command(m.group(1).split(), tree)
                    findings["command"] += [f"{where}: {x}" for x in bad]
                continue
            targets = [(m.group(1) == "!", m.group(2)) for m in LINK.finditer(line)]
            targets += [(True, t) for t in SRC.findall(line)]
            for is_img, t in targets:
                if re.match(r"^[a-z]+:", t) or t.startswith("//"):
                    continue
                target, _, anc = t.partition("#")
                dest = f if not target else (f.parent / target)
                if target and not dest.exists():
                    cls = "figure" if ("figures/" in target or is_img) else "link"
                    findings[cls].append(f"{where}: missing target {t}")
                    continue
                if anc and dest.suffix == ".md":
                    key = dest.resolve()
                    if key not in cache:
                        cache[key] = anchors(key, build)
                    if anc not in cache[key]:
                        findings["link"].append(f"{where}: missing anchor {t}")
    return findings


@hygiene
@repo_only
@unittest.skipUnless(REPO_PRESENT and BUILD.is_file(), "docs/_build/build.py absent")
class TestDocsCommandsAndLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from arrayprobe import cli

        cls.build = _load_build()
        assert cls.build is not None
        cls.tree = parser_tree(cli.build_parser())

    def _sweep(self, files):
        return sweep(files, self.build, self.tree)

    def test_the_docs_have_no_broken_link_figure_or_command(self):
        found = self._sweep(doc_files())
        for cls in ("link", "figure", "command"):
            with self.subTest(cls=cls):
                self.assertEqual(found[cls], [], "\n".join(found[cls]))

    def _planted(self, text: str) -> dict[str, list[str]]:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "page.md"
            p.write_text(text, encoding="utf-8")
            (Path(d) / "other.md").write_text("# Same\n\n# Same\n", encoding="utf-8")
            return self._sweep([p])

    def test_the_root_readme_and_contributing_are_swept(self):
        names = {p.relative_to(ROOT).as_posix() for p in doc_files()}
        self.assertLessEqual({"README.md", "CONTRIBUTING.md"}, names)
        with tempfile.TemporaryDirectory() as d:
            readme = Path(d) / "README.md"
            readme.write_text("See [the guide](docs/absent.md).\n", encoding="utf-8")
            self.assertTrue(self._sweep([readme])["link"])

    def test_a_missing_page_is_caught(self):
        self.assertTrue(self._planted("See [x](nowhere.md).\n")["link"])

    def test_a_missing_anchor_is_caught(self):
        self.assertTrue(self._planted("See [x](other.md#absent).\n")["link"])

    def test_a_duplicate_heading_suffix_is_accepted_and_its_overrun_caught(self):
        self.assertEqual(self._planted("[x](other.md#same-1)\n")["link"], [])
        self.assertTrue(self._planted("[x](other.md#same-2)\n")["link"])

    def test_a_missing_figure_is_caught(self):
        self.assertTrue(self._planted("![fig](figures/absent.svg)\n")["figure"])

    def test_an_unknown_subcommand_is_caught(self):
        sub = sorted(self.tree[()][1])[0]
        self.assertTrue(self._planted("```bash\narrayprobe no-such-verb --x\n```\n")["command"])
        bad_flag = f"```bash\narrayprobe {sub} --no-such-flag\n```\n"
        self.assertTrue(self._planted(bad_flag)["command"])

    def test_the_module_form_is_checked_too(self):
        for form in ("python -m arrayprobe.cli", "python -m arrayprobe"):
            text = f"```bash\n{form} no-such-verb\n```\n"
            self.assertTrue(self._planted(text)["command"], form)

    def test_a_real_command_passes(self):
        sub = sorted(self.tree[()][1])[0]
        good = f"```bash\narrayprobe {sub} --help\n```\n"
        self.assertEqual(self._planted(good)["command"], [])


if __name__ == "__main__":
    unittest.main()
