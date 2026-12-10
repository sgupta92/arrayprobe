# SPDX-License-Identifier: BSD-3-Clause
"""Snapshot and restore the batch driver's module state around tests that run it in-process.

The driver keeps its run configuration in module globals (``TAS_FILE``, ``ENGINE``, ``PROFILE``,
``log`` and the rest), and every test in one ``unittest`` process shares them. CI on 2026-12-08
(e3b68eb) failed through exactly this: ``test_cli_demo`` ran ``arrayprobe demo`` in-process,
which left ``TAS_FILE`` naming an aircraft file in a deleted temporary folder; the dense-flight
``setUpClass`` of ``test_diagnostic_views`` then failed on that file after silencing ``log``,
and its ``tearDownClass`` (skipped when ``setUpClass`` raises) never restored it, so
``test_engine_flag_parity`` read an empty log. It reached only runs with ``ARRAYPROBE_SLOW=1``,
because the demo tests are slow-gated.

``snapshot()`` records every module-level name of each loaded copy of the driver (the package
module and the ``tools/run_flight.py`` shim's own copy, which is a separate module object),
importing the package module first so a later in-process import cannot escape the snapshot.
``restore()`` puts each name back and removes names added since. A name list kept by hand is
what the older per-file helpers used, and each one missed whatever was added after it.
"""
from __future__ import annotations

import importlib
import sys

_KEYS = ("arrayprobe.driver.run_flight", "run_flight")


def _modules():
    importlib.import_module("arrayprobe.driver.run_flight")
    seen = []
    for key in _KEYS:
        mod = sys.modules.get(key)
        if mod is not None and all(mod is not m for m in seen):
            seen.append(mod)
    return seen


def snapshot():
    """Every loaded driver module with a shallow copy of its namespace, and which module object
    each ``sys.modules`` key held (a test that installs its own copy there is undone too)."""
    entries = {key: sys.modules.get(key) for key in _KEYS}
    return entries, [(mod, dict(vars(mod))) for mod in _modules()]


def restore(saved) -> None:
    entries, spaces = saved
    for key, mod in entries.items():
        if mod is None:
            sys.modules.pop(key, None)
        else:
            sys.modules[key] = mod
    for mod, names in spaces:
        space = vars(mod)
        for name in [n for n in space if n not in names]:
            del space[name]
        for name, value in names.items():
            if space.get(name, object()) is not value:
                setattr(mod, name, value)


def keep_driver_state(case) -> None:
    """Call first in ``setUp``: the driver's state is restored after the test, pass or fail."""
    case.addCleanup(restore, snapshot())


def keep_driver_state_for_class(cls) -> None:
    """Call first in ``setUpClass``: a class cleanup runs even when ``setUpClass`` raises."""
    cls.addClassCleanup(restore, snapshot())
