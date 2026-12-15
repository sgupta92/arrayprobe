# SPDX-License-Identifier: BSD-3-Clause
"""The particle levers re-judge a finished run without changing a file.

The one property everything rests on: at the run's own settings, re-judging gives back the
reject code the engine wrote for every particle. It is checked on the tracked demo-flight
particle files (both engines' runs), not on numbers typed here.
"""
from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from arrayprobe import levers
from arrayprobe_uiops.reject_core import DEFAULT_REJECT_CONFIG, RejectConfig

DATA = Path(__file__).resolve().parent / "data"
#: The demo flight is a 2D-S: 10 micrometre pixels.
DIODE_UM = 10.0


def _particles(**kw) -> levers.Particles:
    n = len(kw["code"])
    base = dict(length=np.full(n, 4.0), width=np.full(n, 4.0), area_px=np.full(n, 12.0),
                touching=np.zeros(n, bool), diameter_um=np.full(n, 40.0))
    base.update(kw)
    base["code"] = np.array([ord(c) for c in base["code"]], dtype=np.int64)
    return levers.Particles(**{k: np.asarray(v) for k, v in base.items()})


class AtTheRunsOwnSettings(unittest.TestCase):
    def test_every_stored_code_is_reproduced(self):
        path = DATA / "demo_flight_v35_proc.nc"
        p = levers.load(path, DIODE_UM)
        self.assertGreater(p.code.size, 0)
        out = levers.rejudge(p, DEFAULT_REJECT_CONFIG, DEFAULT_REJECT_CONFIG)
        bad = np.flatnonzero(out != p.code)
        self.assertEqual(bad.size, 0, f"{bad.size} of {p.code.size} particles differ")


class EachLever(unittest.TestCase):
    def test_a_lower_aspect_ratio_ceiling_rejects_the_elongated(self):
        p = _particles(code="00", length=[12.0, 4.0], width=[3.0, 4.0], area_px=[30.0, 12.0])
        cfg = levers.with_changes(DEFAULT_REJECT_CONFIG, max_comp_img_ar=3.0)
        out = levers.rejudge(p, cfg, DEFAULT_REJECT_CONFIG)
        self.assertEqual([chr(c) for c in out], ["a", "0"])

    def test_the_edge_ceiling_applies_only_to_particles_touching_the_edge(self):
        p = _particles(code="00", length=[10.0, 10.0], width=[2.5, 2.5], area_px=[20.0, 20.0],
                       touching=[True, False])
        cfg = levers.with_changes(DEFAULT_REJECT_CONFIG, max_edge_img_ar=3.0)
        out = levers.rejudge(p, cfg, DEFAULT_REJECT_CONFIG)
        self.assertEqual([chr(c) for c in out], ["t", "0"])

    def test_a_higher_shadow_threshold_rejects_sparse_particles(self):
        p = _particles(code="00", area_px=[4.0, 14.0])        # 25 % and 87.5 % of a 4 x 4 box
        cfg = levers.with_changes(DEFAULT_REJECT_CONFIG, shadowed_area=50.0)
        out = levers.rejudge(p, cfg, DEFAULT_REJECT_CONFIG)
        self.assertEqual([chr(c) for c in out], ["p", "0"])

    def test_turning_the_hollow_test_off_accepts_what_it_rejected(self):
        p = _particles(code="hH0")
        off = levers.with_changes(DEFAULT_REJECT_CONFIG, rej_hollow=False)
        out = levers.rejudge(p, off, DEFAULT_REJECT_CONFIG)
        self.assertEqual([chr(c) for c in out], ["0", "0", "0"])
        self.assertEqual(levers.flips(p.code, out)["newly_accepted"].tolist(), [0, 1])

    def test_codes_set_before_any_lever_are_kept(self):
        p = _particles(code="As", length=[40.0, 4.0], width=[2.0, 4.0])
        cfg = levers.with_changes(DEFAULT_REJECT_CONFIG, max_comp_img_ar=2.0, rej_hollow=False)
        out = levers.rejudge(p, cfg, DEFAULT_REJECT_CONFIG)
        self.assertEqual([chr(c) for c in out], ["A", "s"])


class EdgeCorrectedAreas(unittest.TestCase):
    """Found on a real flight: the file keeps an edge-corrected area for a particle touching
    the array edge with its centre inside, not the count the shadowed test used."""

    def _edge(self, code, area_px):
        return _particles(code=code, area_px=area_px, touching=[True] * len(code),
                          area_exact=[False] * len(code))

    def test_the_runs_own_verdict_is_kept_while_the_threshold_is_unchanged(self):
        # written areas say 'p' for the first and pass for the second; the run said otherwise
        p = self._edge("0p", [1.0, 15.0])
        out = levers.rejudge(p, DEFAULT_REJECT_CONFIG, DEFAULT_REJECT_CONFIG)
        self.assertEqual([chr(c) for c in out], ["0", "p"])
        self.assertEqual(levers.approximate(p, DEFAULT_REJECT_CONFIG, DEFAULT_REJECT_CONFIG), 0)

    def test_a_moved_threshold_makes_them_approximate(self):
        p = self._edge("0p", [1.0, 15.0])
        cfg = levers.with_changes(DEFAULT_REJECT_CONFIG, shadowed_area=10.0)
        self.assertEqual(levers.approximate(p, cfg, DEFAULT_REJECT_CONFIG), 2)

    def test_zero_area_is_judged_from_length(self):
        # an edge-corrected area can be written as 0 for a particle with shadowed pixels
        p = self._edge("0", [0.0])
        out = levers.rejudge(p, DEFAULT_REJECT_CONFIG, DEFAULT_REJECT_CONFIG)
        self.assertEqual(chr(out[0]), "0")


class WhatCannotBeAnsweredIsRefused(unittest.TestCase):
    def test_the_hollow_test_cannot_be_turned_on_without_images(self):
        p = _particles(code="0")
        run = RejectConfig(rej_hollow=False)
        with self.assertRaises(ValueError):
            levers.rejudge(p, DEFAULT_REJECT_CONFIG, run)

    def test_an_unknown_setting_is_refused(self):
        with self.assertRaises(ValueError):
            levers.with_changes(DEFAULT_REJECT_CONFIG, no_such_setting=1)


class SizeCounts(unittest.TestCase):
    def test_accepted_particles_fall_in_their_bins(self):
        p = _particles(code="00a", diameter_um=[15.0, 55.0, 55.0])
        hist = levers.accepted_size_counts(p, p.code, np.array([10.0, 20.0, 50.0, 100.0]))
        self.assertEqual(hist.tolist(), [1, 0, 1])


if __name__ == "__main__":
    unittest.main()
