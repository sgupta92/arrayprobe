# SPDX-License-Identifier: BSD-3-Clause
"""``measure_record(..., hollow_window_fix=)``: the opt-in +1 on the experimental
hollow window (imgProc_sm.m:1218-1236). Off is the stock path."""
import unittest

import numpy as np

from arrayprobe_uiops.measure import (
    STOCK_V35_REJECT_CONFIG,
    RecordGeometry,
    measure_record,
)

GEOM = RecordGeometry(diodesize=0.01, diodenum=128, tas_ratio=1.0, i_new_habit=0,
                      probename="2DS")


def _solid(rows, cols, pad=2):
    img = np.zeros((rows + 2 * pad, 128), dtype=bool)
    img[pad:pad + rows, 40:40 + cols] = True
    return img


def _measure(img, fix, geom=GEOM):
    return measure_record([img], geom, STOCK_V35_REJECT_CONFIG,
                          hollow_window_fix=fix).particles[0]


class TestHollowWindowFix(unittest.TestCase):
    def test_small_solid_particles_hollow_off_solid_on(self):
        for rows, cols in ((2, 2), (3, 2)):
            with self.subTest(shape=(rows, cols)):
                img = _solid(rows, cols)
                self.assertEqual(_measure(img, False).is_hollow, 1)
                self.assertEqual(_measure(img, True).is_hollow, 0)

    def test_five_by_five_unchanged(self):
        img = _solid(5, 5)
        off, on = _measure(img, False), _measure(img, True)
        self.assertEqual(off.is_hollow, on.is_hollow)
        self.assertEqual(off.holroyd_habit, on.holroyd_habit)

    def test_annulus_with_empty_centre_stays_hollow_when_on(self):
        img = np.zeros((7, 128), dtype=bool)
        img[1:6, 40:45] = True
        img[3, 42] = False
        p = _measure(img, True)
        self.assertEqual(p.is_hollow, 1)

    def test_habit_kept_when_on(self):
        img = _solid(2, 2)
        self.assertEqual(_measure(img, False).holroyd_habit, "s")
        self.assertNotEqual(_measure(img, True).holroyd_habit, "s")

    def test_default_is_off(self):
        img = _solid(3, 2)
        a = measure_record([img], GEOM, STOCK_V35_REJECT_CONFIG).particles[0]
        b = _measure(img, False)
        self.assertEqual(a.is_hollow, b.is_hollow)
        self.assertEqual(a.holroyd_habit, b.holroyd_habit)
        self.assertTrue(np.array_equal(np.asarray(a.minR), np.asarray(b.minR)))

    def test_tas_ratio_combination_refused(self):
        geom = RecordGeometry(diodesize=0.01, diodenum=128, tas_ratio=1.3, i_new_habit=0,
                              probename="2DS")
        with self.assertRaises(ValueError):
            _measure(_solid(3, 3), True, geom)


if __name__ == "__main__":
    unittest.main()
