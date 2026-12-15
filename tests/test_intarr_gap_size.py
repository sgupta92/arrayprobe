# SPDX-License-Identifier: BSD-3-Clause
"""``gap_size_figure``: size against gap, with the cut and the short-gap size distribution."""

import unittest

import numpy as np

try:
    import matplotlib

    matplotlib.use("Agg")
    _HAVE = True
except ImportError:
    _HAVE = False

if _HAVE:
    from arrayprobe_uiops.intarr_plots import _HOUSE, _size_bin_edges, gap_size_figure


def _data(seed=3):
    rng = np.random.default_rng(seed)
    gf = rng.lognormal(np.log(1e-6), 0.4, 3000)
    sf = rng.lognormal(np.log(60.0), 0.2, 3000)
    gn = rng.lognormal(np.log(3e-4), 0.6, 9000)
    sn = rng.lognormal(np.log(400.0), 0.7, 9000)
    return np.concatenate([gf, gn]), np.concatenate([sf, sn])


@unittest.skipUnless(_HAVE, "needs matplotlib")
class TestGapSize(unittest.TestCase):
    def test_cut_line_and_both_side_lines(self):
        g, s = _data()
        fig = gap_size_figure(g, s, cut_s=6e-6)
        main, side = fig.axes[0], fig.axes[1]
        self.assertEqual(main.get_xscale(), "log")
        self.assertEqual(main.get_yscale(), "log")
        self.assertEqual(main.get_xlabel(), "Time between particles (s)")
        cut = [ln for ln in main.lines if ln.get_label().startswith("cut applied in this run")]
        self.assertEqual(len(cut), 1)
        self.assertEqual(len(side.lines), 2)
        self.assertEqual(len(side.get_legend().get_texts()), 2)
        # Fragments are small: the short-gap curve peaks at a size well under 150 um.
        counts, sizes = side.lines[1].get_xdata(), side.lines[1].get_ydata()
        self.assertLess(sizes[np.nanargmax(counts)], 150.0)

    def test_drops_bad_values_and_states_count(self):
        g, s = _data()
        g = np.concatenate([g, [0.0, -1.0, np.nan]])
        s = np.concatenate([s, [10.0, 10.0, 10.0]])
        fig = gap_size_figure(g, s, cut_s=6e-6)
        texts = " ".join(t.get_text() for t in fig.axes[0].texts)
        self.assertIn("3 particles", texts)

    def test_small_sample_gives_note_not_error(self):
        fig = gap_size_figure([1e-6] * 10, [50.0] * 10, cut_s=6e-6)
        texts = " ".join(t.get_text() for t in fig.axes[0].texts)
        self.assertIn("Only 10 usable particles", texts)

    def test_light_and_dark_and_house_colours(self):
        import matplotlib.colors as mc
        import matplotlib.pyplot as plt
        house = {mc.to_hex(v).lower() for v in _HOUSE.values()}
        g, s = _data()
        for bg, fg in (("#FFFFFF", "#1A1A1A"), ("#1E1E1E", "#ECECEC")):
            with plt.rc_context({"axes.facecolor": bg, "text.color": fg}):
                fig = gap_size_figure(g, s, cut_s=6e-6)
            for ln in fig.axes[1].lines:
                self.assertIn(mc.to_hex(ln.get_color()).lower(), house)
            cut = [ln for ln in fig.axes[0].lines if ln.get_label().startswith("cut")][0]
            self.assertEqual(mc.to_hex(cut.get_color()).lower(), mc.to_hex(fg).lower())
            fig.canvas.draw()

    def test_existing_axes(self):
        import matplotlib.pyplot as plt
        _, ax = plt.subplots()
        g, s = _data()
        fig = gap_size_figure(g, s, cut_s=6e-6, ax=ax)
        self.assertIs(fig, ax.figure)
        fig.canvas.draw()


def _mesh_rows(fig):
    from matplotlib.collections import QuadMesh
    mesh = [c for c in fig.axes[0].collections if isinstance(c, QuadMesh)][0]
    ny = len(np.unique(mesh._coordinates[:, 0, 1]))
    h = np.ma.filled(mesh.get_array(), 0).reshape(ny - 1, -1)
    ys = np.unique(mesh._coordinates[:, 0, 1])
    return h, ys


@unittest.skipUnless(_HAVE, "needs matplotlib")
class TestSizeBins(unittest.TestCase):
    def _grid(self):
        rng = np.random.default_rng(5)
        s = 10.0 * np.maximum(1, np.round(rng.lognormal(np.log(6), 0.8, 20000)))
        g = rng.lognormal(np.log(3e-4), 0.8, s.size)
        return g, s

    def test_grid_sizes_leave_no_empty_row_below_100(self):
        g, s = self._grid()
        fig = gap_size_figure(g, s, cut_s=6e-6)
        h, ys = _mesh_rows(fig)
        self.assertEqual(h.shape[0], ys.size - 1)
        checked = 0
        for i in range(h.shape[0]):
            lo, hi = ys[i], ys[i + 1]
            if hi <= 100.0:
                checked += 1
                # A bin includes its lower edge.
                self.assertTrue(np.any((s >= lo) & (s < hi)), (lo, hi))
                self.assertGreater(h[i].sum(), 0, (lo, hi))
        self.assertGreaterEqual(checked, 8)

    def test_explicit_step_used(self):
        s = np.array([10.0, 20.0, 30.0, 400.0])
        e = _size_bin_edges(s, 10.0)
        self.assertTrue(np.all(np.diff(e) > 0))
        self.assertAlmostEqual(e[0], 5.0)
        self.assertAlmostEqual(e[1], 15.0)
        e2 = _size_bin_edges(s, 25.0)
        self.assertAlmostEqual(e2[1] - e2[0], 25.0)

    def test_continuous_sizes_keep_log_bins(self):
        # Dense sizes spread evenly in log fill every log bin, so nothing is merged.
        s = np.logspace(1, 3, 50000)
        e = _size_bin_edges(s)
        np.testing.assert_allclose(e, np.logspace(1, 3, 61))

    def test_discrete_sizes_merge_only_empty_bins(self):
        # Minimum-enclosing-circle sizes are discrete and off any single grid: no empty bin is
        # left, and merging never joins two bins that were both occupied.
        s = np.repeat([10.0, 20.0, 24.1, 30.0, 32.4, 38.3, 40.0, 41.6, 500.0], 100)
        e = _size_bin_edges(s)
        h, _ = np.histogram(s, e)
        self.assertEqual(int((h == 0).sum()), 0)
        # Nine sizes in eight bins: 38.3 and 40.0 um share one log bin (about 2.7 um wide there),
        # which is the log bins' own resolution, not the merge.
        self.assertEqual(h.tolist(), [100, 100, 100, 100, 100, 100, 200, 100])
        # One size: the merge leaves it a single occupied bin, never sixty empty ones.
        one, _ = np.histogram([5.0] * 3, _size_bin_edges(np.array([5.0, 5.0, 5.0])))
        self.assertEqual(int((one == 0).sum()), 0)


if __name__ == "__main__":
    unittest.main()
