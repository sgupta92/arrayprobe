# SPDX-License-Identifier: BSD-3-Clause
"""``cut_over_time_figure``: particles per second and the short-gap share against time."""

import unittest

import numpy as np

try:
    import matplotlib

    matplotlib.use("Agg")
    _HAVE = True
except ImportError:
    _HAVE = False

if _HAVE:
    from arrayprobe_uiops.intarr_plots import cut_over_time_figure

CUT = 6e-6


def _flight(seed=3, seconds=60, per_sec=200, burst_sec=30):
    """Long gaps everywhere except one second made of short gaps."""
    rng = np.random.default_rng(seed)
    gaps, tod = [], []
    for s in range(seconds):
        g = rng.uniform(1e-4, 1e-3, per_sec)
        if s == burst_sec:
            g = rng.uniform(1e-7, 4e-6, per_sec)
        gaps.append(g)
        tod.append(36000 + s + np.linspace(0, 0.99, per_sec))
    return np.concatenate(gaps), np.concatenate(tod)


def _line(ax, label_start):
    return next(ln for ln in ax.lines if ln.get_label().startswith(label_start))


@unittest.skipUnless(_HAVE, "needs matplotlib")
class TestCutOverTime(unittest.TestCase):
    def test_burst_second_has_higher_share(self):
        gaps, tod = _flight()
        fig = cut_over_time_figure(gaps, tod, cut_s=CUT)
        # The share is per 10-second block: the burst second (30) is block 3, one second of
        # short gaps in ten.
        pct = _line(fig.axes[1], "each 10 s").get_ydata()
        self.assertEqual(int(np.nanargmax(pct)), 3)
        self.assertAlmostEqual(pct[3], 10.0)
        self.assertAlmostEqual(pct[1], 0.0)

    def test_sparse_block_is_not_drawn(self):
        gaps, tod = _flight(per_sec=4)  # 40 particles a block, under the 50 needed
        fig = cut_over_time_figure(gaps, tod, cut_s=CUT)
        self.assertTrue(np.all(np.isnan(_line(fig.axes[1], "each 10 s").get_ydata())))

    def test_flight_wide_share_equals_fraction(self):
        gaps, tod = _flight()
        fig = cut_over_time_figure(gaps, tod, cut_s=CUT)
        ref = next(ln for ln in fig.axes[1].lines if ln.get_label().startswith("flight-wide"))
        expect = 100.0 * np.mean(gaps < CUT)
        self.assertAlmostEqual(float(ref.get_ydata()[0]), expect)
        self.assertIn(f"{expect:.1f} %", ref.get_label())
        self.assertEqual(ref.get_linestyle(), "--")

    def test_top_strip_counts_all_and_kept(self):
        gaps, tod = _flight()
        ax = cut_over_time_figure(gaps, tod, cut_s=CUT).axes[0]
        n_all = _line(ax, "all particles").get_ydata()
        n_kept = _line(ax, "after the cut").get_ydata()
        self.assertEqual(float(np.nansum(n_all)), gaps.size)
        self.assertEqual(float(n_kept[30]), 0.0)
        self.assertEqual(float(n_kept[10]), float(n_all[10]))

    def test_empty_seconds_are_gaps_not_zeros(self):
        gaps, tod = _flight()
        keep = (tod < 36020) | (tod >= 36030)
        fig = cut_over_time_figure(gaps[keep], tod[keep], cut_s=CUT)
        y = _line(fig.axes[0], "all particles").get_ydata()
        self.assertTrue(np.isnan(y[25]))
        self.assertTrue(np.isnan(_line(fig.axes[1], "each 10 s").get_ydata()[2]))

    def test_midnight_crossing_keeps_order(self):
        gaps, tod = _flight(seconds=60)
        tod = (tod - 36000 + 86400 - 30) % 86400  # runs 23:59:30 to 00:00:30
        self.assertGreater(tod[0], 86000)
        self.assertLess(tod[-1], 100)
        fig = cut_over_time_figure(gaps, tod, cut_s=CUT)
        t = _line(fig.axes[0], "all particles").get_xdata()
        self.assertTrue(np.all(np.diff(t) == 1))
        self.assertGreater(t[-1], 86400)
        self.assertEqual(len(t), 60)

    def test_bad_gaps_dropped_and_noted(self):
        gaps, tod = _flight()
        gaps = gaps.copy()
        gaps[:3] = [np.nan, -1.0, np.inf]
        fig = cut_over_time_figure(gaps, tod, cut_s=CUT)
        texts = [t.get_text() for t in fig.axes[0].texts]
        self.assertTrue(any("3 gaps" in s for s in texts))

    def test_small_sample_gives_note(self):
        fig = cut_over_time_figure(np.full(50, 1e-4), 36000 + np.arange(50) / 10, cut_s=CUT)
        texts = " ".join(t.get_text() for t in fig.axes[0].texts)
        self.assertIn("Only 50 particles", texts)
        self.assertEqual(len(fig.axes[0].lines), 0)

    def test_light_and_dark_render(self):
        import matplotlib.colors as mc
        import matplotlib.pyplot as plt

        from arrayprobe_uiops.intarr_plots import _HOUSE
        house = {mc.to_hex(v).lower() for v in _HOUSE.values()}
        gaps, tod = _flight()
        for bg, fg in (("#FFFFFF", "#1A1A1A"), ("#1E1E1E", "#ECECEC")):
            with plt.rc_context({"axes.facecolor": bg, "text.color": fg}):
                fig = cut_over_time_figure(gaps, tod, cut_s=CUT)
                fig.canvas.draw()
            for ax in fig.axes:
                for ln in ax.lines:
                    if not ln.get_label().startswith("flight-wide"):
                        self.assertIn(mc.to_hex(ln.get_color()).lower(), house)
            self.assertEqual(fig.axes[1].get_xlabel(), "Time (UTC, HH:MM)")
            labels = [t.get_text() for t in fig.axes[1].get_xticklabels()]
            self.assertTrue(all(len(s) == 5 and s[2] == ":" for s in labels if s))

    def test_package_does_not_import_arrayprobe(self):
        import inspect

        from arrayprobe_uiops import intarr_plots
        src = inspect.getsource(intarr_plots)
        self.assertNotIn("\nimport arrayprobe\n", src)
        self.assertNotIn("\nfrom arrayprobe ", src)


if __name__ == "__main__":
    unittest.main()
