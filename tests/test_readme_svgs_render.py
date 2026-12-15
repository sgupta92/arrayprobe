# SPDX-License-Identifier: BSD-3-Clause
"""Every SVG figure the README shows is one GitHub and PyPI can render.

The link checks confirm a figure's path resolves; nothing else confirms the file behind it
draws. GitHub serves README SVGs as images through a sanitising proxy, so a file that is not
well-formed XML, lacks the SVG namespace or any size, pulls in an external resource, carries a
script or a ``<foreignObject>``, or points at an ``#id`` it does not define shows as a broken
image or a blank box. This test reads every image reference in the README sources (Markdown
``![..](..)`` and HTML ``<img src>``), resolves a local or self-pinned ``.svg`` to its file and
checks each of those properties; a referenced raster image must exist. The README text is one
side, the figure files on disk the other. Stdlib only (``xml.etree``).
"""

from __future__ import annotations

import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from tests._hygiene import hygiene
from tests._repo import repo_only

ROOT = Path(__file__).resolve().parents[1]

#: The README sources that ship: the package README (also the PyPI description) where the
#: repository keeps it, and the root README, which is that same text in a built tree.
README_SOURCES = ("docs/developer/PACKAGE_README.md", "README.md")

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

MD_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
HTML_IMG = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.I)

#: An absolute link to this package's own repository at a release tag; the release build
#: rewrites it to a root-relative path, so it names a file in this tree.
PINNED_SELF_URL = re.compile(r"^https://(?:raw\.githubusercontent\.com/sgupta92/arrayprobe/"
                             r"|github\.com/sgupta92/arrayprobe/(?:blob|raw)/)"
                             r"v\d+\.\d+\.\d+[^/\s)]*/")

RASTER_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
EXTERNAL = re.compile(r"^\s*(?:https?:)?//", re.I)
CSS_URL = re.compile(r"url\(\s*[\"']?([^\"')]+)[\"']?\s*\)", re.I)
CSS_IMPORT = re.compile(r"@import\s+(?:url\()?\s*[\"']?\s*(?:https?:)?//", re.I)


def image_targets(text: str) -> list[str]:
    """Every image target in a Markdown/HTML page, in order."""
    return MD_IMAGE.findall(text) + HTML_IMG.findall(text)


def resolve_local(target: str, page: Path, root: Path) -> Path | None:
    """The file a target names in this tree, or None for a foreign URL or a data URI."""
    target = target.split("#", 1)[0].split("?", 1)[0]
    pinned = PINNED_SELF_URL.match(target)
    if pinned:
        return root / target[pinned.end():]
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("//"):
        return None
    if target.startswith("/"):
        return root / target.lstrip("/")
    return (page.parent / target).resolve()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def svg_problems(path: Path) -> list[str]:
    """Why this SVG would not render as a README image; empty when it would."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"cannot read as UTF-8: {exc}"]
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        return [f"not well-formed XML: {exc}"]
    problems: list[str] = []
    if root.tag != f"{{{SVG_NS}}}svg":
        problems.append(f"root element is {root.tag!r}, not <svg> in the {SVG_NS} namespace")
    if "viewBox" not in root.attrib and not ("width" in root.attrib and "height" in root.attrib):
        problems.append("root <svg> has neither a viewBox nor both width and height")
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    refs: set[str] = set()
    for el in root.iter():
        name = _local(el.tag)
        if name == "script":
            problems.append("embeds a <script>")
        if name == "foreignObject":
            problems.append("uses <foreignObject>, which GitHub does not render")
        if name == "style" and el.text:
            if CSS_IMPORT.search(el.text):
                problems.append("<style> @imports an external resource")
            for url in CSS_URL.findall(el.text):
                if EXTERNAL.match(url):
                    problems.append(f"<style> references external {url!r}")
                elif url.startswith("#"):
                    refs.add(url[1:])
        for attr, value in el.attrib.items():
            key = _local(attr)
            if key.lower().startswith("on"):
                problems.append(f"<{name}> carries an event handler {key!r}")
            if key in ("href", "src"):
                if EXTERNAL.match(value):
                    problems.append(f"<{name}> {key} references external {value!r}")
                elif value.startswith("#"):
                    refs.add(value[1:])
            for url in CSS_URL.findall(value):
                if EXTERNAL.match(url):
                    problems.append(f"<{name}> {key} references external {url!r}")
                elif url.startswith("#"):
                    refs.add(url[1:])
    problems.extend(f"references #{ref}, which no element defines"
                    for ref in sorted(refs - ids))
    return problems


def readme_figure_problems(root: Path) -> tuple[list[str], list[Path]]:
    """Every problem with a figure the README sources under ``root`` show, and the SVGs read."""
    problems: list[str] = []
    checked: list[Path] = []
    for rel in README_SOURCES:
        page = root / rel
        if not page.is_file():
            continue
        for target in image_targets(page.read_text(encoding="utf-8")):
            local = resolve_local(target, page, root)
            if local is None:
                continue
            suffix = local.suffix.lower()
            if suffix not in (".svg",) + RASTER_SUFFIXES:
                continue
            if not local.is_file():
                problems.append(f"{rel}: image {target!r} names a missing file")
                continue
            if suffix == ".svg":
                checked.append(local)
                problems.extend(f"{rel}: {target!r}: {p}" for p in svg_problems(local))
    return problems, checked


GOOD = (f'<svg xmlns="{SVG_NS}" viewBox="0 0 10 10"><defs><marker id="a"/></defs>'
        '<path d="M0 0L5 5" marker-end="url(#a)"/></svg>')


@hygiene
class TestPlantedDefectsAreReported(unittest.TestCase):
    """The checker names each defect it exists to catch, and passes a clean figure."""

    def _problems(self, body: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "f.svg"
            p.write_text(body, encoding="utf-8")
            return svg_problems(p)

    def test_a_clean_figure_passes(self) -> None:
        self.assertEqual(self._problems(GOOD), [])

    def test_each_defect_is_reported(self) -> None:
        cases = {
            "not well-formed": f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 1"><g></svg>',
            "namespace": '<svg viewBox="0 0 1 1"/>',
            "viewBox": f'<svg xmlns="{SVG_NS}" width="10"/>',
            "external 'https://x.org/a.png'":
                f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK_NS}" viewBox="0 0 1 1">'
                '<image xlink:href="https://x.org/a.png"/></svg>',
            "@imports": f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 1"><style>'
                        '@import url(https://fonts.example/f.css);</style></svg>',
            "<script>": f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 1"><script>1</script></svg>',
            "foreignObject": f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 1">'
                             '<foreignObject/></svg>',
            "#missing": f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 1">'
                        '<rect fill="url(#missing)"/></svg>',
            "#gone": f'<svg xmlns="{SVG_NS}" viewBox="0 0 1 1"><use href="#gone"/></svg>',
        }
        for needle, body in cases.items():
            with self.subTest(defect=needle):
                found = self._problems(body)
                self.assertTrue(any(needle in p for p in found), (needle, found))

    def test_readme_references_are_followed(self) -> None:
        """A README naming a broken SVG, a missing SVG and a missing raster reports all three."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "figures").mkdir(parents=True)
            (root / "docs" / "figures" / "bad.svg").write_text('<svg viewBox="0 0 1 1"/>',
                                                               encoding="utf-8")
            (root / "docs" / "figures" / "ok.svg").write_text(GOOD, encoding="utf-8")
            (root / "README.md").write_text(
                "![a](docs/figures/bad.svg)\n![b](docs/figures/none.svg)\n"
                '<img src="docs/figures/none.png">\n'
                "![c](https://raw.githubusercontent.com/sgupta92/arrayprobe/v9.9.9/"
                "docs/figures/ok.svg)\n![d](https://example.org/badge.svg)\n",
                encoding="utf-8")
            problems, checked = readme_figure_problems(root)
        joined = "\n".join(problems)
        self.assertIn("bad.svg", joined)
        self.assertIn("none.svg", joined)
        self.assertIn("none.png", joined)
        self.assertEqual(len(problems), 3, problems)
        self.assertEqual(sorted(p.name for p in checked), ["bad.svg", "ok.svg"])


@hygiene
@repo_only
class TestReadmeSvgsRender(unittest.TestCase):
    """The figures the shipped README shows pass every render check."""

    def test_every_readme_svg_renders(self) -> None:
        problems, checked = readme_figure_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertTrue(checked, "the README shows no local SVG; the check tested nothing")


if __name__ == "__main__":
    unittest.main()
