# SPDX-License-Identifier: BSD-3-Clause
"""Every requirement on an arrayprobe distribution admits the version being released.

The three distributions ship together at one version, and each enhancement package
requires ``arrayprobe`` within a range. 0.3.0 was built with both enhancement packages
still requiring ``arrayprobe>=0.1.0,<0.3`` (and the core's ``enhancements`` extra
requiring them ``<0.3``), so pip could not install the three together: 19 of 28 CI jobs
failed at install on the first rc-0.3.0 run. The local suite never installs the built
distributions side by side, so nothing here failed.

Two sides from different places: the version comes from the core ``pyproject.toml``'s
``[project] version``; the ranges from every ``pyproject.toml``'s dependencies and
optional dependencies.
"""
from __future__ import annotations

import re
import tomllib
import unittest

from tests._repo import PKG_ROOT, repo_only

#: The distributions released together at one version.
FAMILY = {"arrayprobe", "arrayprobe-uiops-enhancements", "arrayprobe-soda2-enhancements"}

PYPROJECTS = [
    PKG_ROOT / "pyproject.toml",
    PKG_ROOT / "enhancements_uiops" / "pyproject.toml",
    PKG_ROOT / "enhancements_soda2" / "pyproject.toml",
]

_REQ = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*(?:\[[^\]]*\])?\s*([^;]*)")


def _version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def admits(spec: str, version: str) -> bool:
    """True when every clause of ``spec`` (``>=``, ``<``, ``<=``, ``>``, ``==``, ``!=``)
    admits ``version``; a clause in any other form is refused, not guessed."""
    v = _version_tuple(version)
    for clause in filter(None, (c.strip() for c in spec.split(","))):
        m = re.fullmatch(r"(>=|<=|==|!=|<|>)\s*([0-9][0-9.]*)", clause)
        if not m:
            raise ValueError(f"unparsed version clause {clause!r}")
        op, bound = m.group(1), _version_tuple(m.group(2))
        ok = {">=": v >= bound, "<=": v <= bound, "==": v == bound,
              "!=": v != bound, "<": v < bound, ">": v > bound}[op]
        if not ok:
            return False
    return True


def floor_of(spec: str) -> tuple[int, ...] | None:
    """The ``>=`` bound of ``spec``, or None when it has no lower bound."""
    for clause in (c.strip() for c in spec.split(",")):
        m = re.fullmatch(r">=\s*([0-9][0-9.]*)", clause)
        if m:
            return _version_tuple(m.group(1))
    return None


def family_requirements() -> list[tuple[str, str, str]]:
    """(pyproject, name, specifier) for every requirement naming a FAMILY distribution."""
    out = []
    for p in PYPROJECTS:
        project = tomllib.loads(p.read_text(encoding="utf-8"))["project"]
        reqs = list(project.get("dependencies", []))
        for extra in project.get("optional-dependencies", {}).values():
            reqs.extend(extra)
        for r in reqs:
            m = _REQ.match(r)
            if m and m.group(1).lower().replace("_", "-") in FAMILY:
                out.append((p.relative_to(PKG_ROOT).as_posix(), m.group(1), m.group(2).strip()))
    return out


class TheCheckFires(unittest.TestCase):
    def test_the_0_3_0_cap_refuses_0_3_0(self) -> None:
        self.assertFalse(admits(">=0.1.0,<0.3", "0.3.0"))

    def test_a_raised_cap_admits_it(self) -> None:
        self.assertTrue(admits(">=0.1.0,<0.4", "0.3.0"))

    def test_an_unknown_clause_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            admits("~=0.3", "0.3.0")

    def test_a_stale_floor_is_refused(self) -> None:
        self.assertEqual(floor_of(">=0.1.0,<0.4"), (0, 1, 0))
        self.assertNotEqual(floor_of(">=0.1.0,<0.4")[:2], (0, 3))
        self.assertEqual(floor_of(">=0.3.1,<0.4")[:2], (0, 3))
        self.assertIsNone(floor_of("<0.4"))


@repo_only
class VersionCapsAdmitTheRelease(unittest.TestCase):
    def test_every_family_requirement_admits_the_release_version(self) -> None:
        version = tomllib.loads((PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
            "project"]["version"]
        reqs = family_requirements()
        self.assertGreaterEqual(len(reqs), 4, reqs)
        bad = [f"{p}: {n}{s}" for p, n, s in reqs if not admits(s, version)]
        self.assertEqual(bad, [], f"requirements that refuse {version}:\n" + "\n".join(bad))

    def test_every_family_floor_has_the_releases_minor(self) -> None:
        """The distributions are held at one version, so a floor below the release's
        minor admits combinations that are never tested together (0.3.0 shipped with
        ``>=0.1.0``)."""
        version = tomllib.loads((PKG_ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
            "project"]["version"]
        minor = _version_tuple(version)[:2]
        bad = [f"{p}: {n}{s}" for p, n, s in family_requirements()
               if (floor_of(s) or ())[:2] != minor]
        self.assertEqual(
            bad, [], f"floors that are not {minor[0]}.{minor[1]}.x:\n" + "\n".join(bad))


if __name__ == "__main__":
    unittest.main()
