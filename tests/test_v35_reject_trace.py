# SPDX-License-Identifier: BSD-3-Clause
"""The opt-in decision trace of v3.5's ``calculate_reject_unified``.

Two properties, over the hand-built particle bank (the one ``test_v35_reject.py`` checks
against a real Octave v3.5 run) and a seeded set of random particles, under the stock
settings and the ORACLES production settings:

1. Asking for a trace changes nothing the function returns (exact ``==``).
2. The trace explains the code: the first test it records as failing, in the chain's own
   order, is the code returned; and a particle that fails none of them is accepted or
   went to the hollow test.
"""
from __future__ import annotations

import unittest

import numpy as np

try:  # the hand-built particle bank ships only in the development tree
    from tests.test_v35_reject import _load_particles
except ImportError:  # pragma: no cover - release tree
    def _load_particles() -> dict:
        return {}

from arrayprobe_uiops.reject import TRACE_FIELDS, calculate_reject_unified
from arrayprobe_uiops.reject_core import RejectConfig

CONFIGS = {
    "stock": RejectConfig(),
    "oracles": RejectConfig(rej_hollow=False, max_edge_img_ar=4, max_comp_img_ar=4),
    "loose": RejectConfig(rej_zero_area=False, rej_split=False, shadowed_area=0,
                          max_edge_img_ar=50, max_comp_img_ar=50),
}
#: The chain's tests in the order it applies them, with the code each returns.
ORDER = (("fails_area", "A"), ("fails_split", "s"), ("fails_zero_area", "z"),
         ("fails_aspect", "a"), ("fails_edge_aspect", "t"), ("fails_shadowed", "p"))


def _particles():
    bank = {k: v for k, v in _load_particles().items() if v.shape[0]}
    rng = np.random.default_rng(20261213)
    for i in range(150):
        n, d = int(rng.integers(1, 30)), int(rng.choice((32, 64, 128)))
        shadow = np.zeros((n, d), dtype=bool)
        r0, c0 = int(rng.integers(0, n)), int(rng.integers(0, d))
        h, w = int(rng.integers(1, n - r0 + 1)), int(rng.integers(1, min(40, d - c0) + 1))
        shadow[r0:r0 + h, c0:c0 + w] = rng.random((h, w)) < rng.uniform(0.2, 1.0)
        bank[f"random{i}"] = shadow
    return bank


class TheTraceChangesNothing(unittest.TestCase):
    def test_every_result_is_identical_with_and_without_a_trace(self):
        bad = []
        for name, shadow in _particles().items():
            for cname, cfg in CONFIGS.items():
                for ihollow in (0, 1):
                    plain = calculate_reject_unified(shadow, "s", ihollow, cfg)
                    traced = calculate_reject_unified(shadow, "s", ihollow, cfg, trace={})
                    if plain != traced:
                        bad.append(f"{name}/{cname}/{ihollow}")
        self.assertEqual(bad, [])


class TheTraceExplainsTheCode(unittest.TestCase):
    def test_the_first_failing_test_is_the_code_returned(self):
        bad, seen = [], set()
        for name, shadow in _particles().items():
            for cname, cfg in CONFIGS.items():
                for ihollow in (0, 1):
                    trace: dict = {}
                    code = calculate_reject_unified(shadow, "s", ihollow, cfg,
                                                    trace=trace).reject_status
                    self.assertEqual(set(trace), set(TRACE_FIELDS), name)
                    first = None
                    for key, c in ORDER:
                        if key == "fails_aspect" and trace["zero_area"]:
                            first = "0"      # zero area with its test off: accepted here
                            break
                        if trace[key]:
                            first = c
                            break
                    seen.add(code)
                    if first is not None:
                        ok = code == first
                    elif trace["hollow_tested"]:
                        ok = code in ("0", "h", "H", "u")
                    else:
                        ok = code == "0"
                    if not ok:
                        bad.append(f"{name}/{cname}/ihollow={ihollow}: {code} vs {first}")
        self.assertEqual(bad, [])
        # the set really exercises the chain, not only its accepting end
        self.assertLessEqual({"0", "a", "p", "h"}, seen)

    def test_values_are_the_ones_the_chain_judges(self):
        shadow = np.zeros((12, 32), dtype=bool)
        shadow[:, 10:13] = True                          # 12 long, 3 wide, fully shadowed
        trace: dict = {}
        calculate_reject_unified(shadow, "s", 0, CONFIGS["oracles"], trace=trace)
        self.assertEqual(trace["aspect_ratio"], 4.0)
        self.assertEqual(trace["shadowed_pct"], 100.0)
        self.assertFalse(trace["fails_aspect"])          # 4 is not above the limit of 4


if __name__ == "__main__":
    unittest.main()
