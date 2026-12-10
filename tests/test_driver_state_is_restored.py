# SPDX-License-Identifier: BSD-3-Clause
"""A class that changes the shared driver in ``setUpClass`` restores it through a class cleanup.

``unittest`` skips ``tearDownClass`` when ``setUpClass`` raises, so a restore written there is
lost exactly when it matters. On CI on 2026-12-08 ``test_diagnostic_views``'s dense-flight
``setUpClass`` silenced the driver's ``log``, failed, and left it silenced for every later
module (``tests/_driver_state.py`` has the whole chain). This sweeps every test module: any
``setUpClass`` that assigns an attribute of the driver (``log``, ``TAS_FILE`` and the other
upper-case globals) must register ``addClassCleanup`` or ``keep_driver_state_for_class``
before the first such assignment. The second half checks the helper itself restores.
"""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tests import _driver_state

TESTS = Path(__file__).resolve().parent
RESTORERS = {"addClassCleanup", "keep_driver_state_for_class"}


def _driver_assignment(node: ast.AST) -> bool:
    if not isinstance(node, ast.Assign):
        return False
    for target in node.targets:
        if isinstance(target, ast.Attribute) and (target.attr == "log" or target.attr.isupper()):
            base = target.value
            # A bare name only: ``cls.rf`` is, in this suite, a private copy loaded under its
            # own module name (test_sizedist_provenance_attribute), which no other test shares.
            name = base.id if isinstance(base, ast.Name) else ""
            if name in ("rf", "run_flight", "drv", "driver") or (
                    isinstance(base, ast.Call) and getattr(base.func, "id", "") == "_run_flight"):
                return True
    return False


def offenders() -> list[str]:
    found = []
    for path in sorted(TESTS.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        for fn in ast.walk(tree):
            if not (isinstance(fn, ast.FunctionDef) and fn.name == "setUpClass"):
                continue
            first_assign = min((n.lineno for n in ast.walk(fn) if _driver_assignment(n)),
                               default=None)
            if first_assign is None:
                continue
            restorer = min((n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call)
                            and getattr(n.func, "attr", getattr(n.func, "id", "")) in RESTORERS),
                           default=None)
            if restorer is None or restorer > first_assign:
                found.append(f"{path.name}:{first_assign}")
    return found


class EverySetUpClassRestoresTheDriver(unittest.TestCase):
    def test_no_setupclass_changes_the_driver_without_a_class_cleanup_first(self):
        self.assertEqual(offenders(), [])

    def test_the_sweep_finds_the_2026_12_08_shape(self):
        src = ("class T:\n    @classmethod\n    def setUpClass(cls):\n"
               "        rf = _run_flight()\n        rf.log = lambda *a: None\n")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef))
        self.assertTrue(any(_driver_assignment(n) for n in ast.walk(fn)))


class TheHelperRestores(unittest.TestCase):
    def test_a_changed_and_an_added_global_are_undone(self):
        saved = _driver_state.snapshot()
        mod = saved[1][0][0]
        real_tas = mod.TAS_FILE
        mod.TAS_FILE = object()  # any value that is not the real one; no path, so no audit row
        mod._ADDED_BY_THIS_TEST = 1
        _driver_state.restore(saved)
        self.assertIs(mod.TAS_FILE, real_tas)
        self.assertFalse(hasattr(mod, "_ADDED_BY_THIS_TEST"))


if __name__ == "__main__":
    unittest.main()
