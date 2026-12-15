# SPDX-License-Identifier: BSD-3-Clause
"""``fit_and_cut_figure``: the gap histogram with the two-mode fit and the cut lines."""

import unittest

import numpy as np

try:
    import matplotlib

    matplotlib.use("Agg")
    import scipy  # noqa: F401

    _HAVE = True
except ImportError:
    _HAVE = False

if _HAVE:
    from arrayprobe_uiops.intarr_plots import fit_and_cut_figure


def _two_mode(seed=7, n_short=4000, n_long=12000):
    rng = np.random.default_rng(seed)
    short = rng.lognormal(np.log(1e-6), 0.4, n_short)
    long_ = rng.lognormal(np.log(3e-4), 0.5, n_long)
    return np.concatenate([short, long_])


@unittest.skipUnless(_HAVE, "needs matplotlib and scipy")
class TestHousePalette(unittest.TestCase):
    def test_house_colours_equal_the_gui_palette(self):
        from arrayprobe.quicklook import _OKABE_ITO
        from arrayprobe_uiops.intarr_plots import _HOUSE
        self.assertEqual(_HOUSE, _OKABE_ITO)

    def test_figure_uses_house_colours_light_and_dark(self):
        import matplotlib.colors as mc
        import matplotlib.pyplot as plt

        from arrayprobe_uiops.intarr_plots import _HOUSE
        house = {mc.to_hex(v).lower() for v in _HOUSE.values()}
        for bg, fg in (("#FFFFFF", "#1A1A1A"), ("#1E1E1E", "#ECECEC")):
            with plt.rc_context({"axes.facecolor": bg, "text.color": fg}):
                ax = fit_and_cut_figure(_two_mode(), threshold_s=6e-6).axes[0]
            for ln in ax.lines:
                if not ln.get_label().startswith("cut applied"):
                    self.assertIn(mc.to_hex(ln.get_color()).lower(), house)
            self.assertIn(mc.to_hex(ax.patches[0].get_facecolor()[:3]).lower(), house)


@unittest.skipUnless(_HAVE, "needs matplotlib and scipy")
class TestFitAndCut(unittest.TestCase):
    def test_two_mode_sample_draws_histogram_fit_and_lines(self):
        fig = fit_and_cut_figure(_two_mode(), threshold_s=6e-6)
        ax = fig.axes[0]
        self.assertEqual(ax.get_xlabel(), "Time between particles (s)")
        self.assertEqual(ax.get_xscale(), "log")
        self.assertEqual(len(ax.patches), 34)  # one bar per bin
        labels = [ln.get_label() for ln in ax.lines]
        self.assertEqual(sum(label.startswith("fit, ") for label in labels), 3)
        for want in ("twice the short-gap peak", "fit minimum", "histogram minimum",
                     "cut applied in this run"):
            self.assertEqual(sum(label.startswith(want) for label in labels), 1, want)
        cut = [ln for ln in ax.lines if ln.get_label().startswith("cut applied")][0]
        self.assertEqual(cut.get_xdata()[0], 6e-6)
        self.assertFalse(ax.texts)

    def test_tiny_sample_returns_figure_with_note(self):
        fig = fit_and_cut_figure([1e-6, 2e-6, 1e-4], threshold_s=6e-6)
        ax = fig.axes[0]
        self.assertTrue(ax.texts)
        self.assertIn("too few", ax.texts[0].get_text())
        self.assertTrue(ax.lines[0].get_label().startswith("cut applied"))

    def test_one_mode_sample_does_not_raise(self):
        rng = np.random.default_rng(3)
        fig = fit_and_cut_figure(rng.lognormal(np.log(3e-4), 0.5, 5000))
        self.assertTrue(fig.axes)

    def test_empty_and_nonpositive_input(self):
        fig = fit_and_cut_figure([0.0, -1.0, np.nan])
        self.assertTrue(fig.axes[0].texts)


if __name__ == "__main__":
    unittest.main()
