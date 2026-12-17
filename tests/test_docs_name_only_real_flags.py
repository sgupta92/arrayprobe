# SPDX-License-Identifier: BSD-3-Clause
"""Every ``--flag`` a documentation page names is a flag some shipped command defines.

``test_user_pages_name_real_run_options`` polices ``arrayprobe run`` command lines and the
labelling of batch-driver-only options. This guard is the wider net: a flag in the README, the
package README or any ``docs/*.md`` page that no ``arrayprobe`` subcommand, no batch-driver
parser, no owning script and no listed foreign tool defines is a flag that does not exist (a
typo, a renamed option, a flag from another project).

The defined set is read from the two parsers. ``OWNED`` maps a flag to the shipped source that
defines it and is checked against that file; ``FOREIGN`` lists other tools' flags. An entry no
page uses any more fails ``test_every_foreign_entry_is_still_used``, so the lists only shrink.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests._repo import REPO_PRESENT, needs_source
from tests.test_user_pages_name_real_run_options import (
    OPTION,
    ROOT,
    _driver_options,
    _public_options,
)

# Flags of a script or module with its own parser, mapped to the shipped source defining them.
OWNED: dict[str, str] = {
    "--antishatter-tips": "src/arrayprobe_uiops/export_spif.py",
    "--arm-separation": "src/arrayprobe_uiops/export_spif.py",
    "--array-rate": "src/arrayprobe_uiops/export_spif.py",
    "--resolution": "src/arrayprobe_uiops/export_spif.py",
    "--resolution-err": "src/arrayprobe_uiops/export_spif.py",
    "--title": "src/arrayprobe_uiops/export_spif.py",
    "--wavelength": "src/arrayprobe_uiops/export_spif.py",
    "--flight-number": "src/arrayprobe_uiops/export_oap.py",
    "--platform": "src/arrayprobe_uiops/export_oap.py",
    "--project": "src/arrayprobe_uiops/export_oap.py",
    "--serial": "src/arrayprobe_uiops/export_oap.py",
    "--skip-unshaded": "src/arrayprobe_uiops/export_oap.py",
    "--timing-convention": "src/arrayprobe_uiops/export_oap.py",
    "--parquet": "src/arrayprobe/attributed_export.py",
    "--zarr": "src/arrayprobe/attributed_export.py",
    "--dest": "scripts/fetch_upstream.py",
    "--check": "docs/_build/clidoc.py",
}

# Flags of other tools that docs legitimately show; nothing of ours defines them.
FOREIGN: set[str] = {
    "--mex",                # mkoctfile --mex
    "--repo",               # gh attestation verify --repo
    "--strip-components",   # tar
    "--wildcards",          # tar
}


def _pages() -> list[Path]:
    assert ROOT is not None
    pages = [ROOT / "README.md", ROOT / "docs" / "developer" / "PACKAGE_README.md"]
    pages += sorted((ROOT / "docs").glob("*.md"))
    return [p for p in pages if p.is_file()]


def _unknown(text: str, defined: set[str]) -> list[tuple[int, str]]:
    """(line, flag) for every flag in ``text`` that ``defined`` lacks."""
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        out += [(i, opt) for opt in OPTION.findall(line) if opt not in defined]
    return out


def _flags_used() -> set[str]:
    used: set[str] = set()
    for page in _pages():
        used.update(OPTION.findall(page.read_text(encoding="utf-8")))
    return used


@unittest.skipIf(ROOT is None, "the docs tree is not beside this test")
class DocsNameOnlyRealFlags(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.defined = _public_options() | _driver_options()
        cls.ok = cls.defined | FOREIGN | set(OWNED)

    def test_the_defined_set_is_read_from_the_parsers(self) -> None:
        for opt in ("--yes", "--enhancements", "--tas-source", "--stray-pixel", "--engine"):
            self.assertIn(opt, self.defined, opt)

    def test_every_documented_flag_exists(self) -> None:
        bad = []
        for page in _pages():
            assert ROOT is not None
            rel = page.relative_to(ROOT).as_posix()
            bad += [f"{rel}:{n}: {opt}"
                    for n, opt in _unknown(page.read_text(encoding="utf-8"), self.ok)]
        self.assertEqual(bad, [], "flags in the docs that no arrayprobe command, batch-driver "
                                  "parser, OWNED source or FOREIGN entry defines")

    def test_every_foreign_entry_is_still_used(self) -> None:
        stale = sorted(f for f in FOREIGN | set(OWNED) if f not in _flags_used())
        self.assertEqual(stale, [], "FOREIGN/OWNED entries no page uses; remove them")

    @needs_source
    def test_every_owned_flag_is_in_its_source(self) -> None:
        # src/ is moved away in the installed-package run (the decorator); the
        # repository-only sources (scripts/, docs/_build/) are absent from the sdist.
        assert ROOT is not None
        bad = []
        for flag, rel in OWNED.items():
            if not rel.startswith("src/") and not REPO_PRESENT:
                continue
            src = ROOT / rel
            if not src.is_file():
                bad.append(f"{flag}: {rel} is missing")
            elif flag not in src.read_text(encoding="utf-8"):
                bad.append(f"{flag}: not in {rel}")
        self.assertEqual(bad, [], "OWNED flags their source does not define")

    def test_the_check_fires_on_a_planted_bad_flag(self) -> None:
        text = "Run `arrayprobe run x.2DS --no-such-flag 3` to go."
        self.assertEqual(_unknown(text, self.ok), [(1, "--no-such-flag")])

    def test_the_check_stays_quiet_on_real_and_owned_flags(self) -> None:
        text = "Run `arrayprobe run --yes --enhancements a` then `tar --wildcards`."
        self.assertEqual(_unknown(text, self.ok), [])

    def test_a_planted_page_in_a_temp_tree_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            page = Path(d) / "page.md"
            page.write_text("Use `--regimee` here.", encoding="utf-8")
            got = _unknown(page.read_text(encoding="utf-8"), self.ok)
        self.assertEqual(got, [(1, "--regimee")])


if __name__ == "__main__":
    unittest.main()


def setUpModule():
    from tests import _run_flight_state

    from arrayprobe.driver import run_flight
    _run_flight_state.preserve_module(run_flight)
