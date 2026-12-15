# SPDX-License-Identifier: BSD-3-Clause
"""The stray-pixel fast paths (pixel-count and bounding-box exits before scipy, group sizes
by one ``np.bincount``) return exactly what the implementation before them returned.

``_reference_remove_stray_pixels`` is a frozen copy of ``remove_stray_pixels`` and
``_groups`` as they stood before the change; every returned value is compared, including
whether ``cleaned`` is the input object itself.
"""
from __future__ import annotations

import unittest
from typing import Any

import numpy as np

from arrayprobe_uiops import stray_pixel as sp


def _reference_groups(c: np.ndarray, gap: int) -> list[np.ndarray]:
    from scipy import ndimage

    eight = np.ones((3, 3), dtype=int)
    if gap <= 0:
        labels, count = ndimage.label(c, structure=eight)
    else:
        pad = gap + 1
        grown = ndimage.binary_dilation(np.pad(c, pad),
                                        structure=np.ones((gap + 1, gap + 1), dtype=bool))
        labels, count = ndimage.label(grown, structure=eight)
        labels = labels[pad:-pad, pad:-pad] * c
    return [m for m in (labels == lab for lab in range(1, count + 1)) if m.any()]


def _reference_remove_stray_pixels(c: Any, gap: int = 8, n_stray: int = 2,
                                   min_main: int = 9) -> tuple[Any, dict[str, Any]]:
    arr = np.asarray(c)
    none: dict[str, Any] = {"removed": 0, "pieces": 0, "positions": []}
    shadow = arr != 0
    if arr.size == 0 or not shadow.any():
        return c, none
    groups = _reference_groups(shadow, gap)
    if len(groups) < 2:
        return c, none
    sizes = [int(g.sum()) for g in groups]
    big = [i for i, s in enumerate(sizes) if s > n_stray]
    if len(big) != 1 or sizes[big[0]] < min_main:
        return c, none
    stray = np.zeros_like(shadow)
    for i, g in enumerate(groups):
        if i != big[0]:
            stray |= g
    cleaned = arr.copy()
    cleaned[stray] = 0
    rr, cc = np.nonzero(stray)
    return cleaned, {"removed": int(rr.size), "pieces": len(groups) - 1,
                     "positions": list(zip(rr.tolist(), cc.tolist(), strict=True))}


def _hand_cases() -> list[np.ndarray]:
    gap = sp.STRAY_GAP_DIODES
    cases = [np.zeros((0, 0), np.uint8), np.zeros((5, 7), np.uint8),
             np.ones((1, 1), np.uint8), np.zeros((1, 1), np.uint8)]
    one = np.zeros((20, 40), np.uint8)
    one[3, 3] = 1
    cases.append(one)
    for d in (gap, gap + 1, gap + 2, gap + 3):
        for axis in (0, 1):
            shape = (d + 6, 12) if axis == 0 else (12, d + 6)
            two = np.zeros(shape, np.uint8)
            two[0, 0] = 1
            two[(d, 0) if axis == 0 else (0, d)] = 1
            cases.append(two)
            # A 3 x 3 main piece plus one stray d away from its edge.
            big = np.zeros((d + 10, d + 10), np.uint8)
            big[0:3, 0:3] = 1
            big[(2 + d, 1) if axis == 0 else (1, 2 + d)] = 1
            cases.append(big)
            # Same, with the main piece's bounding box near gap + 1 in both axes.
            sq = np.zeros((d + 10, d + 10), np.uint8)
            sq[0:3, 0:3] = 1
            sq[d, d] = 1
            cases.append(sq)
    edge = np.zeros((10, 64), np.uint8)
    edge[:, 0:4] = 1
    edge[9, 63] = 1
    edge[0, 63] = 1
    cases.append(edge)
    full = np.ones((64, 200), np.uint8)
    cases.append(full)
    return cases


class TestFastPathEqualsReference(unittest.TestCase):

    def _check(self, img: np.ndarray, **kw: int) -> None:
        got_c, got_r = sp.remove_stray_pixels(img, **kw)
        ref_c, ref_r = _reference_remove_stray_pixels(img, **kw)
        self.assertEqual(got_c is img, ref_c is img)
        self.assertEqual(np.asarray(got_c).dtype, np.asarray(ref_c).dtype)
        np.testing.assert_array_equal(np.asarray(got_c), np.asarray(ref_c))
        self.assertEqual(got_r, ref_r)
        self.assertEqual(type(got_r["removed"]), type(ref_r["removed"]))
        self.assertEqual(type(got_r["pieces"]), type(ref_r["pieces"]))

    def test_hand_cases(self) -> None:
        for img in _hand_cases():
            with self.subTest(shape=img.shape, n=int(img.sum())):
                self._check(img)

    def test_random_images(self) -> None:
        rng = np.random.default_rng(20261212)
        n_corrected = 0
        for k in range(3200):
            h = int(rng.integers(1, 65))
            w = int(rng.integers(1, 201))
            p = float(rng.uniform(0.01, 0.6))
            if k % 3 == 0:
                # Sparse images: a compact blob plus a few far pixels, so corrections occur.
                img = np.zeros((h, w), np.uint8)
                r0, c0 = int(rng.integers(0, h)), int(rng.integers(0, w))
                img[r0:r0 + 4, c0:c0 + 4] = 1
                for _ in range(int(rng.integers(0, 4))):
                    img[int(rng.integers(0, h)), int(rng.integers(0, w))] = 1
            else:
                img = (rng.random((h, w)) < p).astype(np.uint8)
            with self.subTest(k=k):
                self._check(img)
            n_corrected += sp.remove_stray_pixels(img)[1]["removed"] > 0
        self.assertGreater(n_corrected, 50)

    def test_other_parameters(self) -> None:
        rng = np.random.default_rng(7)
        for k in range(300):
            h, w = int(rng.integers(1, 30)), int(rng.integers(1, 60))
            img = (rng.random((h, w)) < rng.uniform(0.01, 0.2)).astype(np.uint8)
            kw = {"gap": int(rng.integers(0, 6)), "n_stray": int(rng.integers(0, 4)),
                  "min_main": int(rng.integers(0, 12))}
            with self.subTest(k=k, **kw):
                self._check(img, **kw)


if __name__ == "__main__":
    unittest.main()
