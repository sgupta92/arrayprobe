# SPDX-License-Identifier: BSD-3-Clause
"""Run roles: output names from a demo run map to the fixed roles, unknown names to
nothing, unsafe names are refused, and applicable() filters and reports missing roles."""
import unittest

from arrayprobe import gallery

DEMO_OUTPUTS = [
    "base160101000000.2DS",
    "base160101000000.H.nc",
    "proc.base160101000000.H.nc",
    "sd.base160101000000.H.nc",
    "base160101000000.combined.H.2DS.cdf",
    "proc.base160101000000.H.nc.call",
    "run.log",
    "notes.txt",
]


class TestRoles(unittest.TestCase):
    def test_demo_names(self):
        roles = gallery.run_roles({"outputs": DEMO_OUTPUTS})
        self.assertEqual(set(roles), set(gallery.ROLES))
        self.assertEqual(roles["proc"], ["proc.base160101000000.H.nc"])
        self.assertEqual(roles["sd"], ["sd.base160101000000.H.nc"])
        self.assertEqual(roles["combined"], ["base160101000000.combined.H.2DS.cdf"])
        self.assertEqual(roles["decoded"], ["base160101000000.H.nc"])
        self.assertEqual(roles["call"], ["proc.base160101000000.H.nc.call"])
        self.assertEqual(roles["log"], ["run.log"])
        everything = {n for names in roles.values() for n in names}
        self.assertNotIn("base160101000000.2DS", everything)
        self.assertNotIn("notes.txt", everything)

    def test_unsafe_names_refused(self):
        for bad in ["../x.nc", "a/../proc.x.nc", "/etc/proc.x.nc", "C:/proc.x.nc",
                    "C:\\proc.x.nc", "..\\sd.x.nc"]:
            with self.assertRaises(ValueError, msg=bad):
                gallery.run_roles({"outputs": [bad]})

    def test_applicable_reports_missing(self):
        got = gallery.applicable({"engine": "3.5", "outputs": ["proc.base1.H.nc"]})
        ts = [m for e, m in got if e["id"] == "time_stream"]
        self.assertEqual(ts, [["sd"]])
        got = gallery.applicable({"engine": "3.5", "outputs": DEMO_OUTPUTS})
        ts = [m for e, m in got if e["id"] == "time_stream"]
        self.assertEqual(ts, [[]])

    def test_applicable_filters_engines(self):
        got = gallery.applicable({"engine": "no-such-engine", "outputs": DEMO_OUTPUTS})
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()
