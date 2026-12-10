# SPDX-License-Identifier: BSD-3-Clause
"""The top-level ``arrayprobe --help`` lists every subcommand in exactly one group."""
from __future__ import annotations

import argparse
import unittest

from arrayprobe import cli


def _subcommands() -> list[str]:
    parser = cli.build_parser()
    action = next(a for a in parser._actions  # noqa: SLF001
                  if isinstance(a, argparse._SubParsersAction))  # noqa: SLF001
    return list(action.choices)


class TestHelpGroups(unittest.TestCase):
    def test_table_keys_equal_the_subcommands(self):
        self.assertEqual(set(cli._COMMAND_GROUPS), set(_subcommands()))

    def test_every_group_is_named_in_the_order(self):
        self.assertEqual(set(cli._COMMAND_GROUPS.values()), set(cli._COMMAND_GROUP_ORDER))

    def test_help_lists_each_subcommand_once_under_its_group(self):
        text = cli.build_parser().format_help()
        lines = text.splitlines()
        for name in _subcommands():
            rows = [ln for ln in lines if ln.startswith("    " + name + " ")]
            self.assertEqual(len(rows), 1, name)
        heads = [ln.strip(" :") for ln in lines if ln.startswith("  ")
                 and ln.rstrip().endswith(":") and not ln.startswith("   ")]
        self.assertEqual([h for h in heads if h in cli._COMMAND_GROUP_ORDER],
                         list(cli._COMMAND_GROUP_ORDER))

    def test_demo_is_listed_first(self):
        text = cli.build_parser().format_help()
        lines = text[text.index("\ncommands:"):].splitlines()
        first = next(ln for ln in lines if ln.startswith("    ") and ln.strip())
        self.assertTrue(first.strip().startswith("demo "))

    def test_ungrouped_subcommand_is_still_listed(self):
        saved = cli._COMMAND_GROUPS.pop("tune")
        try:
            text = cli.build_parser().format_help()
        finally:
            cli._COMMAND_GROUPS["tune"] = saved
        self.assertIn("Other commands:", text)
        self.assertIn("    tune ", text)


if __name__ == "__main__":
    unittest.main()
