# SPDX-License-Identifier: BSD-3-Clause
"""``poisson_check_figure``: the gap law against a Poisson stream, whole and per block."""

import unittest

import numpy as np

try:
    import matplotlib

    matplotlib.use("Agg")
    _HAVE = True
except ImportError:
    _HAVE = False

if _HAVE:
    from arrayprobe_uiops.intarr_plots import poisson_check_figure

CUT = 1e-3
RATE = 200.0


def _stream(seed=5, seconds=60, burst_block=None):
    """Exponential gaps at RATE per second; optionally block ``burst_block`` (10 s) is bursty."""
    rng = np.random.default_rng(seed)
    gaps = rng.exponential(1.0 / RATE, int(RATE * seconds * 1.05))
    tod = 36000 + np.cumsum(gaps)
    keep = tod < 36000 + seconds
    gaps, tod = gaps[keep], tod[keep]
    if burst_block is not None:
        sel = (tod >= 36000 + 10 * burst_block) & (tod < 36000 + 10 * burst_block + 10)
        idx = np.flatnonzero(sel)[::2]
        gaps = gaps.copy()
        gaps[idx] = 1e-5  # half the block's gaps are short
    return gaps, tod


def _line(ax, start):
    return next(ln for ln in ax.lines if ln.get_label().startswith(start))


@unittest.skipUnless(_HAVE, "needs matplotlib")
class TestPoissonCheck(unittest.TestCase):
    def test_poisson_stream_sits_on_the_one_to_one_line(self):
        gaps, tod = _stream()
        fig = poisson_check_figure(gaps, tod, cut_s=CUT)
        pts = fig.axes[1].collections[0].get_offsets()
        self.assertEqual(len(pts), 6)
        ratio = pts[:, 1] / pts[:, 0]
        self.assertTrue(0.8 <= float(np.median(ratio)) <= 1.25)

    def test_poisson_stream_curves_are_close(self):
        gaps, tod = _stream()
        ax = poisson_check_figure(gaps, tod, cut_s=CUT).axes[0]
        obs = _line(ax, "measured").get_ydata()
        law = _line(ax, "Poisson at the median rate").get_ydata()
        self.assertLess(float(np.max(np.abs(obs - law))), 0.05)
        self.assertIn("per second", _line(ax, "Poisson").get_label())

    def test_burst_block_is_far_above_the_line(self):
        gaps, tod = _stream(burst_block=3)
        fig = poisson_check_figure(gaps, tod, cut_s=CUT)
        pts = fig.axes[1].collections[0].get_offsets()
        ratio = pts[:, 1] / pts[:, 0]
        self.assertEqual(int(np.argmax(ratio)), 3)
        self.assertGreater(ratio[3], 1.5)
        self.assertLess(float(np.median(np.delete(ratio, 3))), 1.25)

    def test_sparse_blocks_are_not_drawn(self):
        gaps, tod = _stream()
        tod = 36000 + (tod - 36000) * 60  # under 50 particles in every 10 s block
        fig = poisson_check_figure(gaps, tod, cut_s=CUT)
        self.assertEqual(len(fig.axes[1].collections), 0)
        self.assertIn("No 10 s block", " ".join(t.get_text() for t in fig.axes[0].texts))

    def test_small_sample_gives_note(self):
        fig = poisson_check_figure(np.full(50, 1e-3), 36000 + np.arange(50) / 10, cut_s=CUT)
        texts = " ".join(t.get_text() for t in fig.axes[0].texts)
        self.assertIn("Only 50 particles", texts)
        self.assertEqual(len(fig.axes[0].lines), 0)

    def test_bad_gaps_dropped_and_noted(self):
        gaps, tod = _stream()
        gaps = gaps.copy()
        gaps[:3] = [np.nan, -1.0, np.inf]
        fig = poisson_check_figure(gaps, tod, cut_s=CUT)
        self.assertTrue(any("3 gaps" in t.get_text() for t in fig.axes[0].texts))

    def test_light_and_dark_render(self):
        import matplotlib.colors as mc
        import matplotlib.pyplot as plt

        from arrayprobe_uiops.intarr_plots import _HOUSE
        house = {mc.to_hex(v).lower() for v in _HOUSE.values()}
        gaps, tod = _stream()
        for bg, fg in (("#FFFFFF", "#1A1A1A"), ("#1E1E1E", "#ECECEC")):
            with plt.rc_context({"axes.facecolor": bg, "text.color": fg}):
                fig = poisson_check_figure(gaps, tod, cut_s=CUT)
                fig.canvas.draw()
            for ax in fig.axes:
                for ln in ax.lines:
                    if ln.get_label().startswith(("measured", "Poisson")):
                        self.assertIn(mc.to_hex(ln.get_color()).lower(), house)
            self.assertEqual(fig.axes[0].get_xlabel(), "Time between particles (s)")


if __name__ == "__main__":
    unittest.main()
