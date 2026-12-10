# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe --help`` and ``import arrayprobe`` start without the heavy modules.

The CLI and the package load netCDF4, the triage server and the combine stage on first use, not at
start-up, so a first-time reader's ``arrayprobe --help`` answers in well under a second. These tests
hold the three things that change could break: the heavy modules stay off the start-up path, every
public name is still the very object its module defines, and what the parser no longer reads
from those modules (the triage reviewer variable, validate's default product folder) still
matches them.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
import unittest
from unittest import mock

import arrayprobe
from arrayprobe import cli

#: Not listed: arrayprobe.render, which the gallery subcommand reads for its --classes choices
#: while the parser is built. It adds about 15 ms once numpy is loaded (numpy comes with the
#: engine's reject settings, which the parser needs), and copying its PARTICLE_CLASSES here
#: would be a hand-kept duplicate.
HEAVY = ("netCDF4", "arrayprobe.triage_server", "arrayprobe.combine", "arrayprobe.compare",
         "arrayprobe.validate_by_condition")

#: Runs `arrayprobe --help` in a fresh interpreter and prints the heavy modules it loaded.
PROBE = textwrap.dedent("""
    import contextlib, io, runpy, sys
    {inject}
    sys.argv = ["arrayprobe", "--help"]
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            runpy.run_module("arrayprobe", run_name="__main__")
        except SystemExit:
            pass
    print(",".join(m for m in {heavy!r} if m in sys.modules))
""")


def loaded_by_help(inject: str = "") -> list[str]:
    out = subprocess.run([sys.executable, "-c", PROBE.format(inject=inject, heavy=HEAVY)],
                         capture_output=True, text=True, timeout=120, check=True).stdout
    return [m for m in out.strip().split(",") if m]


class HelpLoadsNoHeavyModule(unittest.TestCase):

    def test_help_loads_none_of_the_heavy_modules(self):
        self.assertEqual(loaded_by_help(), [])

    def test_the_check_fires_when_a_heavy_module_is_loaded(self):
        self.assertEqual(loaded_by_help("import netCDF4"), ["netCDF4"])


class PublicNamesAreTheSameObjects(unittest.TestCase):

    def test_every_lazy_name_is_its_modules_object(self):
        import importlib
        for name, (modname, attr) in arrayprobe._LAZY_NAMES.items():
            with self.subTest(name=name):
                module = importlib.import_module(modname, "arrayprobe")
                self.assertIs(getattr(arrayprobe, name), getattr(module, attr))

    def test_every_lazy_name_is_public(self):
        self.assertLessEqual(set(arrayprobe._LAZY_NAMES), set(arrayprobe.__all__))
        self.assertLessEqual(set(arrayprobe._LAZY_NAMES), set(dir(arrayprobe)))

    def test_the_cli_stand_ins_are_the_real_modules(self):
        import arrayprobe.combine as real
        self.assertIs(cli.combine_module.combine_sizedist, real.combine_sizedist)

    def test_patching_a_stand_in_patches_the_real_module(self):
        import arrayprobe.compare as real
        sentinel = object()
        with mock.patch.object(cli.compare_module, "format_report", sentinel):
            self.assertIs(real.format_report, sentinel)
        self.assertIsNot(real.format_report, sentinel)


class MirroredConstantsMatch(unittest.TestCase):

    def test_reviewer_env_matches_the_triage_server(self):
        from arrayprobe import triage_server
        self.assertEqual(cli._REVIEWER_ENV, triage_server.REVIEWER_ENV)

    def test_validate_without_product_dir_passes_the_modules_default(self):
        # The parser no longer reads validate_by_condition.DEFAULT_PRODUCTS; the handler does,
        # so the value find_product receives when --product-dir is absent is unchanged.
        from arrayprobe import validate_by_condition
        args = cli.build_parser().parse_args(["validate", "by-condition", "combined.cdf"])
        self.assertIsNone(args.product_dir)
        with mock.patch.object(validate_by_condition, "find_product",
                               side_effect=ValueError("stop")) as find:
            cli._validate_by_condition(args)
        find.assert_called_once_with("combined.cdf", validate_by_condition.DEFAULT_PRODUCTS)


if __name__ == "__main__":
    unittest.main()
