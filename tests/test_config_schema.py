# SPDX-License-Identifier: BSD-3-Clause
"""``config.schema()``: the settings a config file may carry, from the loader's key sets."""

from __future__ import annotations

import unittest

from arrayprobe import config

KINDS = {"bool", "int", "float", "str", "path", "paths"}


class TestConfigSchema(unittest.TestCase):
    def setUp(self):
        self.rows = config.schema()

    def keys(self, table):
        return {r["key"] for r in self.rows if r["table"] == table}

    def test_every_loader_key_is_present_and_none_extra(self):
        self.assertEqual(self.keys("run"), config._RUN_KEYS | config._SODA2_RUN_KEYS)
        self.assertEqual(self.keys("combine"), config._COMBINE_KEYS)
        self.assertEqual(self.keys("v35"), config._V35_KEYS)
        self.assertEqual(self.keys("tas"), config._TAS_KEYS)
        self.assertEqual(self.keys("time_offset"), set(config._TIME_OFFSET_KEYS))
        self.assertEqual(self.keys("outputs"), config._OUTPUTS_KEYS)
        for name in ("fidelity", "shattering", "export"):
            self.assertEqual(self.keys(name), config._SECTION_KEYS[name])

    def test_excluded_tables_and_forbidden_keys_are_absent(self):
        tables = {r["table"] for r in self.rows}
        self.assertTrue(tables <= config._SECTIONS)
        for name in ("thresholds", "arm", "soda2", "enhancements", "masking"):
            self.assertNotIn(name, tables)
        self.assertFalse({r["key"] for r in self.rows} & config._FORBIDDEN)

    def test_kinds_are_the_six_and_rows_are_well_formed(self):
        for r in self.rows:
            self.assertIn(r["kind"], KINDS, r)
            self.assertTrue(r["engines"] and set(r["engines"]) <= config._ENGINES, r)
        pairs = [(r["table"], r["key"]) for r in self.rows]
        self.assertEqual(len(pairs), len(set(pairs)))

    def test_no_provenance_key_is_invented(self):
        self.assertNotIn("provenance", {r["key"] for r in self.rows})

    def test_engines_follow_the_loader(self):
        by = {(r["table"], r["key"]): r["engines"] for r in self.rows}
        self.assertEqual(by[("v35", "iQC")], ["3.5"])
        self.assertEqual(by[("run", "jit")], ["soda2"])
        self.assertEqual(by[("run", "raw")], ["3.1.4", "3.5"])
        self.assertEqual(by[("outputs", "zarr")], ["3.1.4", "3.5", "soda2"])

    def test_stable_across_calls_and_not_shared(self):
        self.assertEqual(config.schema(), self.rows)
        self.rows[0]["engines"].append("x")
        self.assertNotIn("x", config.schema()[0]["engines"])

    def test_a_key_without_a_kind_is_refused(self):
        saved = config._KIND.pop(("combine", "borrowed"))
        try:
            with self.assertRaises(config.ConfigError):
                config.schema()
        finally:
            config._KIND[("combine", "borrowed")] = saved


if __name__ == "__main__":
    unittest.main()
