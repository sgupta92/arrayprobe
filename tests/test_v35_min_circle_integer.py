# SPDX-License-Identifier: BSD-3-Clause
"""The integer minimum-enclosing-circle path equals the Fraction reference.

``arrayprobe_uiops.min_circle._min_enclosing_circle_exact_scaled`` (integer
homogeneous form) must return the same ``(cx, cy, r2)`` Fractions as
``_min_enclosing_circle_exact_scaled_fraction``, and ``cgal_min_r_v35`` must
return identical floats either way.

The default run keeps every hand case and a fixed-seed random sample
(``N_RANDOM_DEFAULT`` images, ``N_POINT_SETS_DEFAULT`` point sets, the first
ones of the full sweep); the full sweep (``N_RANDOM`` images, ``N_POINT_SETS``
point sets, about 150 s, almost all in the Fraction reference) runs only with
``ARRAYPROBE_SLOW=1``.
"""

import math
import random
import unittest
from fractions import Fraction
from unittest import mock

import numpy as np
from tests._slow import slow

from arrayprobe_uiops import min_circle as mc
from arrayprobe_uiops.geometry_core import _hull_candidates, _shadow_points

N_RANDOM = 5000
N_POINT_SETS = 500
N_RANDOM_DEFAULT = 250
N_POINT_SETS_DEFAULT = 25

AWKWARD_TAS = [1.0, 0.3, 3.0, 0.1 + 0.2, 1.0 / 3.0, 2.0 / 3.0, 0.7, 1.1,
               math.pi / 2, 1.0 + 2.0 ** -52, 1.0 - 2.0 ** -53, 0.5, 2.0,
               1.25, 0.375, 2.999999999999999, 0.30000000000000004]


def _cgal_with(fn, image, tas):
    with mock.patch.object(mc, "_min_enclosing_circle_exact_scaled", fn):
        return mc.cgal_min_r_v35(image, tas)


class _IntegerEqualsFractionChecks(unittest.TestCase):
    """Shared checks and sweeps; holds no tests of its own."""

    def _check_points(self, points, tas):
        new = mc._min_enclosing_circle_exact_scaled(points, tas)
        ref = mc._min_enclosing_circle_exact_scaled_fraction(points, tas)
        self.assertEqual(new, ref, msg=f"tas={tas!r} points={points!r}")
        if new is not None:
            for v in new:
                self.assertIsInstance(v, Fraction)

    def _check_image(self, image, tas):
        a = mc.cgal_min_r_v35(image, tas)
        b = _cgal_with(mc._min_enclosing_circle_exact_scaled_fraction, image, tas)
        for x, y in zip(a, b, strict=True):
            self.assertIs(type(x), type(y))
            if math.isnan(y):
                self.assertTrue(math.isnan(x))
            else:
                self.assertEqual(x, y, msg=f"tas={tas!r}")

    def _sweep_images(self, n):
        rng = random.Random(20261212)
        for k in range(n):
            rows = rng.randint(1, 64)
            cols = rng.randint(1, 300)
            density = rng.choice([0.02, 0.1, 0.3, 0.6, 0.95])
            img = (np.random.default_rng(k).random((rows, cols)) < density)
            img = img.astype(np.uint8)
            if k % 4 == 0:
                tas = rng.choice(AWKWARD_TAS)
            else:
                tas = rng.uniform(0.3, 3.0)
            pts = _shadow_points(img)
            if len(pts) == 0:
                self._check_image(img, tas)
                continue
            reduced = _hull_candidates(pts)
            if len(reduced) > 300:
                reduced = rng.sample(list(reduced), 300)
            self._check_points(reduced, tas)
            if k % 5 == 0:
                self._check_image(img, tas)

    def _sweep_point_sets(self, n):
        rng = random.Random(7)
        for _ in range(n):
            m = rng.randint(1, 300)
            pts = [(rng.randint(0, 63), rng.randint(0, 299)) for _ in range(m)]
            self._check_points(pts, rng.choice(AWKWARD_TAS + [rng.uniform(0.3, 3)]))


class TestIntegerEqualsFraction(_IntegerEqualsFractionChecks):
    def test_random_particle_like_images_sample(self):
        self._sweep_images(N_RANDOM_DEFAULT)

    def test_random_raw_point_sets_sample(self):
        self._sweep_point_sets(N_POINT_SETS_DEFAULT)

    def test_hand_cases(self):
        cases = [
            [(5, 7)],
            [(0, 0), (3, 4)],
            [(0, 0), (1, 1), (2, 2), (3, 3)],          # collinear diagonal
            [(0, 0), (0, 5), (0, 2), (0, 9)],          # collinear column
            [(4, 0), (4, 1), (4, 7)],                  # collinear row
            [(1, 1), (1, 1), (1, 1)],                  # duplicates
            [(2, 3), (2, 3), (8, 3), (8, 3)],          # duplicate pairs
            [(0, 5), (5, 0), (10, 5), (5, 10)],        # cocircular square
            [(0, 1), (1, 0), (2, 1), (1, 2), (1, 1)],  # cocircular + centre
            [(3, 0), (0, 4), (-3, 0), (0, -4), (4, 3), (3, 4)],
            [(0, 0), (6, 0), (3, 1)],                  # obtuse triangle
            [(0, 0), (6, 0), (3, 6)],                  # acute triangle
        ]
        for pts in cases:
            for tas in AWKWARD_TAS:
                self._check_points(pts, tas)

    def test_hand_images(self):
        imgs = [
            np.zeros((0, 0), dtype=np.uint8),
            np.zeros((4, 4), dtype=np.uint8),
            np.ones((1, 1), dtype=np.uint8),
            np.ones((1, 2), dtype=np.uint8),
            np.ones((5, 1), dtype=np.uint8),
            np.eye(6, dtype=np.uint8),
            np.ones((64, 300), dtype=np.uint8),
        ]
        for img in imgs:
            for tas in AWKWARD_TAS:
                self._check_image(img, tas)


@slow
class TestIntegerEqualsFractionFullSweep(_IntegerEqualsFractionChecks):
    """The full random sweep; its cost (the Fraction reference) is its subject."""

    def test_random_particle_like_images(self):
        self._sweep_images(N_RANDOM)

    def test_random_raw_point_sets(self):
        self._sweep_point_sets(N_POINT_SETS)


if __name__ == "__main__":
    unittest.main()
