# SPDX-License-Identifier: BSD-3-Clause
"""The production-variant ``IntArrAnalysis_time.m:220-291``: the contoured inter-arrival figure.

Opt-in and decoupled from the core port: importing :mod:`arrayprobe.intarr_analysis`, or
any other module in this package, never requires matplotlib. This module is the one place that
does, and it is imported lazily inside :func:`plot_intarr_contour` itself, not at module load.

**Reproduces the source figure's data, axes and contour levels** -- the 69-bin contour
(:data:`arrayprobe.intarr_analysis.CONTOUR_BINS`, ``:220``), the fill levels
(:data:`arrayprobe.intarr_analysis.CONTOUR_LEVELS`, ``0.005:0.005:0.1`` at ``:272``), the three
threshold overlay lines (``:278-280``), the log y-axis over ``[1e-7, 1]`` (``:282``) and an
``HH:MM`` time x-axis (``datetick('x','HH:MM')``, also ``:282``).

**``fix_b8=False`` (default, matching every real run of the source) reproduces the NaN
pre-10:00 timestamps** on the three overlay lines' own time axis: :func:`arrayprobe.intarr_analysis.
overlay_time_axis` returns NaN for every particle before 10:00:00 in a file that also has one at
or after it, and matplotlib -- like MATLAB's own ``plot`` -- renders a NaN x-value as a gap in
the line, not a crash and not a zero. The filled contour itself is drawn against
:func:`arrayprobe.intarr_analysis.contour_time_axis`, the source's *other*, width-aware time
formula (``:258-269``), which is not B8-affected, so the contour fill is identical either way --
only the three overlay lines can show the gap. A separate, also opt-in ``fix_b8=True`` gives the
corrected overlay axis instead.

Axis *values* are pinned directly, against a real Octave run of the source's own
``num2str``/``str2double``/``datenum`` logic, in ``tests/test_intarr_analysis.py`` --
deliberately not by image comparison, which cannot check a NaN gap's position, only tests here
check that this module's plotting *call* does not crash and places the right data on the right
axes.
"""

from __future__ import annotations

import datetime as _dt
import math

import numpy as np

from .intarr_analysis import (
    CONTOUR_BINS,
    CONTOUR_LEVELS,
    contour_data,
    contour_time_axis,
    overlay_time_axis,
)

__all__ = ["plot_intarr_contour", "fit_and_cut_figure", "gap_size_figure", "cut_over_time_figure",
           "poisson_check_figure"]

#: MATLAB day 1 is 0000-01-01; Python's ``date.fromordinal(1)`` is 0001-01-01 -- the same
#: constant :mod:`arrayprobe.matlab_compat` uses (``_DATENUM_OFFSET``), restated here rather than
#: imported across a private name so this module's only coupling to matlab_compat stays the
#: public :func:`arrayprobe.matlab_compat.datenum` that ``intarr_analysis`` itself already uses.
_DATENUM_TO_ORDINAL_OFFSET = 366


def _datenum_to_mpl_num(value, mdates):
    """One MATLAB serial datenum -> matplotlib's numeric date-axis value; NaN stays NaN (a gap)."""
    if not np.isfinite(value):
        return float("nan")
    whole = math.floor(value)
    frac = value - whole
    day = _dt.date.fromordinal(int(whole) - _DATENUM_TO_ORDINAL_OFFSET)
    when = _dt.datetime.combine(day, _dt.time()) + _dt.timedelta(seconds=frac * 86400.0)
    return mdates.date2num(when)


def plot_intarr_contour(int_arr, timehhmmss, date, threshold, threshold_ww, threshold_ak,
                        *, population_size, date_string="", fix_b8=False):
    """``:220-291`` -- draw the contoured inter-arrival-time figure with matplotlib.

    Source: ``IntArrAnalysis_time.m:220-291`` (production variant).

    ``int_arr``, ``timehhmmss``, ``date`` are the same per-particle arrays
    :func:`arrayprobe.intarr_analysis.analyse` and :func:`arrayprobe.intarr_analysis.
    contour_data` take. ``threshold``, ``threshold_ww``, ``threshold_ak`` are ``analyse``'s own
    per-particle outputs (all three are always returned; see that module's docstring).
    ``population_size`` must be the same block size used for the fit (``analyse``'s
    ``out["population_size"]``), since the contour loop (``:225``) reuses it rather than
    re-deriving it.

    Returns ``(fig, ax)``. Never called at import time; matplotlib is imported here, lazily.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    hist, new_time, new_date = contour_data(int_arr, timehhmmss, date, population_size)
    row_sums = hist.sum(axis=1, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (hist / row_sums).T                                    # :240-241,271

    x_datenum = contour_time_axis(new_time, new_date)               # :258-269, not B8-affected
    overlay_datenum = overlay_time_axis(timehhmmss, date, fix_b8=fix_b8)  # :243-250, B8

    x_num = np.asarray([_datenum_to_mpl_num(v, mdates) for v in x_datenum])
    overlay_num = np.asarray([_datenum_to_mpl_num(v, mdates) for v in overlay_datenum])

    bin_centres = CONTOUR_BINS[:-1] + np.diff(CONTOUR_BINS) / 2      # :221,229

    fig, ax = plt.subplots()
    fig.patch.set_facecolor("w")                                    # :257 set(gcf,'color','w')
    cs = ax.contourf(x_num, bin_centres, z, levels=CONTOUR_LEVELS, cmap="jet")  # :271-272,276
    fig.colorbar(cs, ax=ax)
    (line_thr,) = ax.plot(overlay_num, threshold, "g", linewidth=2)     # :278, 2*lower peak
    (line_ww,) = ax.plot(overlay_num, threshold_ww, "b", linewidth=2)   # :279, freq. min (fit)
    (line_ak,) = ax.plot(overlay_num, threshold_ak, "r", linewidth=2)   # :280, freq. min (hist)

    ax.set_ylim(1e-7, 1)                                             # :282
    ax.set_yscale("log")
    ax.xaxis_date()
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))      # :282 datetick('x','HH:MM')
    ax.set_title(f"Inter-arrival Time Frequency for {date_string}")  # :283
    ax.set_xlabel("Time")                                            # :284
    ax.set_ylabel("Inter-arrival Time [sec]")
    # :285-286's legend has a fourth entry, 'frequency', for the contour fill itself -- omitted
    # here since a filled contourf has no single Line2D handle to attach it to without a proxy
    # artist, and this plot is not checked for pixel/legend content (see the module docstring).
    ax.legend([line_thr, line_ww, line_ak],
             ["2*lower peak", "freq. min between peaks from fit",
              "freq. min between peaks in hist"], fontsize=6, loc="upper left")  # :285-286
    return fig, ax


_MIN_SAMPLE = 200   # fewer positive gaps than this: the two-mode fit is not attempted

#: The GUI's house colours (Okabe and Ito 2008), copied from ``arrayprobe.quicklook._OKABE_ITO``
#: because this package must not import ``arrayprobe``;
#: ``tests/test_intarr_fit_and_cut.py`` asserts the values stay equal to the source.
_HOUSE = {"blue": "#0072B2", "sky": "#56B4E9", "green": "#009E73", "orange": "#E69F00",
          "vermillion": "#D55E00", "purple": "#CC79A7", "yellow": "#F0E442"}


def fit_and_cut_figure(inter_arrival_s, *, threshold_s=None, ax=None):
    """Histogram of the gaps between particles, with the two-mode fit and the cut lines.

    Positive gaps are binned on the logarithmic bins the threshold analysis itself uses
    (:data:`arrayprobe_uiops.intarr_analysis.HIST_BINS`, 34 bins, 1e-7 to 1 s). The bars are
    **frequency per logarithmic width**: each bin's count divided by the total count and by the
    bin's width in natural-log units, so bars from samples of different size are comparable and
    sit on the same scale as the fitted curve. The y axis is labelled accordingly.

    The curve is the existing two-mode fit (:func:`arrayprobe_uiops.intarr_analysis.
    block_thresholds`, which calls :func:`arrayprobe_uiops.intarr.fit_bimodal_intarr`), drawn in
    full and as its two modes. Vertical lines mark the three thresholds that analysis returns:
    twice the short-gap peak, the fit minimum between the peaks and the histogram minimum between
    the peaks; ``threshold_s``, if given, adds the cut the run applied.

    When there are too few gaps, or the fit cannot be made, the histogram (and the run's cut) is
    still drawn and a note on the axes says why the fit and its lines are absent. Nothing here
    raises for a small or one-mode sample. ``ax`` draws onto an existing axes; otherwise a new
    figure is made. Returns the matplotlib Figure. Matplotlib is imported lazily.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from .intarr import bimodal_model
    from .intarr_analysis import _WIDTH, HIST_BINS, block_thresholds

    if ax is None:
        fig, ax = plt.subplots(figsize=(9.0, 4.2), layout="constrained")
    else:
        fig = ax.figure

    # Dark figures (dark axes face) take the lighter variants, as the GUI's themes do.
    dark = sum(matplotlib.colors.to_rgb(plt.rcParams["axes.facecolor"])) < 1.5
    hist_c = _HOUSE["sky"] if dark else _HOUSE["blue"]
    fitmin_c = _HOUSE["yellow"] if dark else _HOUSE["blue"]

    gaps = np.asarray(inter_arrival_s, dtype=float).ravel()
    gaps = gaps[np.isfinite(gaps) & (gaps > 0)]
    counts, _ = np.histogram(gaps, bins=HIST_BINS)
    total = counts.sum()
    density = counts / total / _WIDTH if total > 0 else np.zeros(counts.size)

    ax.bar(HIST_BINS[:-1], density, width=np.diff(HIST_BINS), align="edge",
           color=hist_c, alpha=0.35,
           edgecolor=hist_c, linewidth=0.5, label="measured gaps")

    note = None
    tau = None
    if gaps.size < _MIN_SAMPLE:
        note = f"Only {gaps.size} gaps in range: too few for a two-mode fit."
    else:
        try:
            thr, thr_fit, thr_hist, tau = block_thresholds(counts)
        except Exception as exc:  # fit failures are data-dependent; the figure must still draw
            tau = None
            note = f"The two-mode fit failed ({type(exc).__name__})."
        else:
            if tau is None or np.isnan(tau).any():
                tau = None
                note = "The two-mode fit did not converge; no fit or thresholds drawn."
            elif max(tau[:2]) / min(tau[:2]) < 3:
                note = "The fitted modes are close together: the sample looks single-mode."
    if tau is not None:
        grid = np.logspace(-7, 0, 400)
        ax.plot(grid, bimodal_model(tau, grid), color=_HOUSE["vermillion"], linewidth=2,
                label="fit, both modes")
        # Each mode is drawn at its share of the mixture, so the two dotted curves add up to
        # the solid one; each is named by whether its gaps are the shorter or the longer.
        share = (1.0 - tau[2], tau[2])
        short = 0 if tau[0] <= tau[1] else 1
        for i, colour in ((0, _HOUSE["orange"]), (1, _HOUSE["purple"])):
            alone = (tau[0], tau[1], float(i))
            name = "short-gap mode" if i == short else "long-gap mode"
            ax.plot(grid, share[i] * bimodal_model(alone, grid), color=colour, linestyle=":",
                    linewidth=1.2, label=f"fit, {name} ({share[i]:.0%} of gaps)")
        # Three thresholds may coincide: each has its own dash pattern so none hides another.
        for value, label, colour, dash in (
                (thr, "twice the short-gap peak", _HOUSE["green"], (0, (6, 3))),
                (thr_fit, "fit minimum", fitmin_c, (0, (2, 2))),
                (thr_hist, "histogram minimum", _HOUSE["vermillion"], (3, (2, 4)))):
            ax.axvline(value, color=colour, linestyle=dash, linewidth=1.8,
                       label=f"{label} ({value:.2g} s)")
    if threshold_s is not None:
        ax.axvline(float(threshold_s), color=plt.rcParams["text.color"], linewidth=2,
                   label=f"cut applied in this run ({float(threshold_s):.2g} s)")
    if note:
        ax.text(0.5, 0.97, note, transform=ax.transAxes, ha="center", va="top", fontsize=8,
                bbox={"boxstyle": "round", "facecolor": plt.rcParams["axes.facecolor"],
                      "edgecolor": plt.rcParams["axes.edgecolor"]})

    ax.set_xscale("log")
    ax.set_xlim(1e-7, 1)
    ax.set_xlabel("Time between particles (s)")
    ax.set_ylabel("Frequency per logarithmic width (fraction per ln unit)")
    # Beside the axes, so the legend never covers the histogram.
    ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
    return fig


_MIN_GAP_SIZE = 100   # fewer usable particles than this: a note instead of the density


def _size_bin_edges(size, size_step_um=None, n_log=61):
    """Size bin edges (um): log-spaced, step-aligned where log bins are finer than the step.

    Sizes from an optical array probe come in multiples of the diode size. ``size_step_um`` is that
    step; None merges each empty log bin into its neighbour instead. With a step of at least
    1 um and two or more distinct sizes, the edges are the
    half-step midpoints between consecutive size steps up to the size where a log bin becomes
    wider than the step, then the log edges, so no bin below that size is empty by construction.
    Otherwise the plain log edges are returned.
    """
    lo, hi = float(size.min()), float(size.max())
    if hi <= lo:
        lo, hi = lo / 2.0, hi * 2.0
    log_edges = np.logspace(np.log10(lo), np.log10(hi), n_log)
    log_edges[0], log_edges[-1] = lo, hi  # logspace can land a hair inside the data's range
    step = size_step_um
    if step is None:
        # Sizes take discrete values (a 2-D S's minimum enclosing circle gives 10, 20, 24.1, 30,
        # 32.4 um and so on), so log bins finer than their spacing come out empty. Merge each
        # empty bin into its neighbour: no row of the figure is empty for the data it shows.
        counts, _ = np.histogram(size, log_edges)
        # One boundary after each occupied bin but the last: every merged bin holds exactly one
        # occupied log bin, and the empty bins join the occupied bin before them (the leading
        # ones join the first).
        occupied = np.flatnonzero(counts > 0)
        if occupied.size == 0:
            return log_edges
        inner = log_edges[occupied[:-1] + 1]
        return np.concatenate(([log_edges[0]], inner, [log_edges[-1]]))
    step = float(step)
    if not np.isfinite(step) or step < 1.0 or hi <= lo:
        return log_edges
    ratio = (hi / lo) ** (1.0 / (n_log - 1))
    cross = step / (ratio - 1.0)
    first = lo - step / 2.0
    n_step = int(np.floor((min(cross, hi) - first) / step)) + 1
    step_edges = first + step * np.arange(max(n_step, 1))
    tail = log_edges[log_edges > step_edges[-1] + step / 2.0]
    if tail.size == 0 and hi > step_edges[-1]:
        tail = np.array([hi])
    return np.concatenate([step_edges, tail])


def gap_size_figure(inter_arrival_s, size_um, *, cut_s=None, ax=None, size_step_um=None):
    """Particle size against the time between particles, with the run's cut.

    A two-dimensional histogram of every particle on logarithmic axes: x is the time since the
    previous particle (s), y the particle size (um), colour the number of particles on a
    logarithmic scale. A fragment from a shattering event is expected short-gap and small; a
    naturally arriving particle spans the sizes and has long gaps. ``cut_s``, if given, is drawn
    as a vertical line labelled "cut applied in this run". The right-hand panel gives the size
    distribution (particles per size bin, logarithmic x) of the particles whose gap is shorter
    than the cut, against all particles.

    Gaps and sizes that are not finite and positive are dropped, and the note on the figure says
    how many particles that was. With fewer than 100 usable particles the figure carries a note
    instead of the density. Nothing is subsampled. ``ax`` draws the main panel onto an existing
    axes (the side panel is then inset to its right); otherwise a new figure is made. Returns the
    matplotlib Figure. Matplotlib is imported lazily.

    Size bins are log-spaced, but where sizes come in steps (``size_step_um``; None infers the
    step as the smallest positive difference between distinct sizes, ignored below 1 um) the bins
    below the size where a log bin exceeds the step are aligned to the step, so none is empty.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LogNorm

    if ax is None:
        fig, (ax, side) = plt.subplots(
            1, 2, figsize=(10.0, 4.8), layout="constrained", sharey=True,
            gridspec_kw={"width_ratios": [3.0, 1.2]})
    else:
        fig = ax.figure
        side = ax.inset_axes([1.28, 0.0, 0.45, 1.0], sharey=ax)

    dark = sum(matplotlib.colors.to_rgb(plt.rcParams["axes.facecolor"])) < 1.5
    all_c = _HOUSE["sky"] if dark else _HOUSE["blue"]
    short_c = _HOUSE["orange"]

    gap = np.asarray(inter_arrival_s, dtype=float).ravel()
    size = np.asarray(size_um, dtype=float).ravel()
    n_in = min(gap.size, size.size)
    gap, size = gap[:n_in], size[:n_in]
    ok = np.isfinite(gap) & np.isfinite(size) & (gap > 0) & (size > 0)
    dropped = int(n_in - ok.sum())
    gap, size = gap[ok], size[ok]

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Time between particles (s)")
    ax.set_ylabel("Particle size (\u00b5m)")
    side.set_xscale("log")
    side.set_xlabel("Particles per size bin")
    plt.setp(side.get_yticklabels(), visible=False)

    note = f"{dropped} particles with a non-positive or non-finite gap or size dropped."
    ax.set_xlim(1e-7, 1)
    if gap.size < _MIN_GAP_SIZE:
        note = f"Only {gap.size} usable particles: too few for a density. " + note
    else:
        gbins = np.logspace(-7, 0, 71)
        sbins = _size_bin_edges(size, size_step_um)
        lo, hi = float(sbins[0]), float(sbins[-1])
        h, _, _ = np.histogram2d(gap, size, bins=(gbins, sbins))
        h = np.ma.masked_less(h, 1)
        mesh = ax.pcolormesh(gbins, sbins, h.T, cmap="viridis",
                             norm=LogNorm(vmin=1, vmax=max(float(h.max()), 2.0)))
        fig.colorbar(mesh, ax=ax, label="Number of particles")
        ax.set_ylim(lo, hi)
        all_n, _ = np.histogram(size, bins=sbins)
        centres = np.sqrt(sbins[:-1] * sbins[1:])
        side.plot(np.where(all_n > 0, all_n, np.nan), centres, color=all_c, linewidth=1.8,
                  label=f"all particles ({size.size})")
        if cut_s is not None:
            sel = gap < float(cut_s)
            sh_n, _ = np.histogram(size[sel], bins=sbins)
            side.plot(np.where(sh_n > 0, sh_n, np.nan), centres, color=short_c, linewidth=1.8,
                      linestyle="--", label=f"gap shorter than the cut ({int(sel.sum())})")
        side.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.02, 1.0), borderaxespad=0)
    if cut_s is not None:
        ax.axvline(float(cut_s), color=plt.rcParams["text.color"], linewidth=2,
                   label=f"cut applied in this run ({float(cut_s):.2g} s)")
        ax.legend(fontsize=7, loc="lower left")
    ax.text(0.5, 0.97, note, transform=ax.transAxes, ha="center", va="top", fontsize=8,
            bbox={"boxstyle": "round", "facecolor": plt.rcParams["axes.facecolor"],
                  "edgecolor": plt.rcParams["axes.edgecolor"]})
    return fig


def _clock_ticks(lo, hi):
    """Tick positions (seconds, minute-aligned) giving at most about eight HH:MM labels."""
    span = max(hi - lo, 1.0)
    step = next((s for s in (60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200)
                 if span / s <= 8), 86400)
    return np.arange(math.ceil(lo / step) * step, hi + 1, step)


SHARE_BLOCK_S = 10
SHARE_MIN_N = 50


def cut_over_time_figure(inter_arrival_s, seconds_of_day, *, cut_s, ax=None):
    """Particles per second and the share of short gaps, against time through the flight.

    Two strips share one time axis (HH:MM, UTC). Top: particles per second, all particles and
    those left after the cut (gap of at least ``cut_s`` seconds). Bottom: each second's share
    of particles whose gap is shorter than the cut, in per cent, with the flight-wide share as a
    dashed line labelled with its value. ``inter_arrival_s`` and ``seconds_of_day`` are
    per-particle and equally long. A time that decreases by more than 12 h is a midnight
    crossing and gets 86 400 s added from there on. Seconds with no particles are gaps in the
    lines, not zeros. Non-finite or negative gaps (and non-finite times) are dropped and their
    count noted on the figure. With fewer than 100 particles left the figure carries a note
    instead of lines. ``ax`` is the top strip of an existing figure; the bottom strip is then
    placed beneath it. Returns the matplotlib Figure. Matplotlib is imported lazily.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FixedLocator, FuncFormatter

    gaps = np.asarray(inter_arrival_s, dtype=float).ravel()
    tod = np.asarray(seconds_of_day, dtype=float).ravel()
    if gaps.size != tod.size:
        raise ValueError("inter_arrival_s and seconds_of_day must have the same length")
    good = np.isfinite(gaps) & (gaps >= 0) & np.isfinite(tod)
    dropped = int(np.count_nonzero(~good))
    gaps, tod = gaps[good], tod[good]
    if tod.size:
        tod = tod + 86400.0 * np.concatenate(([0], np.cumsum(np.diff(tod) < -43200)))

    if ax is None:
        fig, (top, bot) = plt.subplots(2, 1, figsize=(9.0, 5.2), sharex=True,
                                       layout="constrained", height_ratios=[3, 2])
    else:
        fig, top = ax.figure, ax
        bot = top.inset_axes([0.0, -1.0, 1.0, 0.85], sharex=top)
    dark = sum(matplotlib.colors.to_rgb(plt.rcParams["axes.facecolor"])) < 1.5
    all_c = _HOUSE["sky"] if dark else _HOUSE["blue"]
    cut_c = _HOUSE["orange"]
    share_c = _HOUSE["yellow"] if dark else _HOUSE["vermillion"]
    text_c = plt.rcParams["text.color"]

    top.set_ylabel("Particles per second")
    bot.set_ylabel("Short gaps (%)")
    bot.set_xlabel("Time (UTC, HH:MM)")
    bot.set_ylim(0, 100)

    notes = []
    if dropped:
        notes.append(f"{dropped} gaps not finite or negative were dropped.")
    if gaps.size < _MIN_SAMPLE:
        notes.append(f"Only {gaps.size} particles: too few to draw time series.")
    else:
        sec = np.floor(tod - tod.min()).astype(np.int64)
        n_all = np.bincount(sec).astype(float)
        short = gaps < float(cut_s)
        n_short = np.bincount(sec, weights=short.astype(float), minlength=n_all.size)
        n_kept = n_all - n_short
        empty = n_all == 0
        t = np.floor(tod.min()) + np.arange(n_all.size)
        with np.errstate(invalid="ignore", divide="ignore"):
            pct = 100.0 * n_short / n_all
        a = np.where(empty, np.nan, n_all)
        k = np.where(empty, np.nan, n_kept)
        pct = np.where(empty, np.nan, pct)
        top.plot(t, a, color=all_c, linewidth=1.2, label="all particles")
        top.plot(t, k, color=cut_c, linewidth=1.2,
                 label=f"after the cut (gap of at least {float(cut_s):.2g} s)")
        # A second with a handful of particles can only read 0, 33, 50 or 100 %: the share is
        # taken over blocks of SHARE_BLOCK_S seconds, and only where a block holds at least
        # SHARE_MIN_N particles.
        blk = sec // SHARE_BLOCK_S
        b_all = np.bincount(blk).astype(float)
        b_short = np.bincount(blk, weights=short.astype(float), minlength=b_all.size)
        with np.errstate(invalid="ignore", divide="ignore"):
            b_pct = np.where(b_all >= SHARE_MIN_N, 100.0 * b_short / b_all, np.nan)
        b_t = np.floor(tod.min()) + SHARE_BLOCK_S * (np.arange(b_all.size) + 0.5)
        bot.plot(b_t, b_pct, color=share_c, linewidth=1.2, marker=".", markersize=3,
                 label=f"each {SHARE_BLOCK_S} s with at least {SHARE_MIN_N} particles")
        flight = 100.0 * float(np.count_nonzero(short)) / gaps.size
        bot.axhline(flight, color=text_c, linestyle="--", linewidth=1.5,
                    label=f"flight-wide share ({flight:.1f} %)")
        bot.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
        top.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0), borderaxespad=0)
        ticks = _clock_ticks(float(t[0]), float(t[-1]))
        bot.xaxis.set_major_locator(FixedLocator(ticks))
        bot.xaxis.set_major_formatter(FuncFormatter(
            lambda v, _p: f"{int(v // 3600) % 24:02d}:{int(v % 3600 // 60):02d}"))
    if notes:
        top.text(0.5, 0.97, " ".join(notes), transform=top.transAxes, ha="center", va="top",
                 fontsize=8, bbox={"boxstyle": "round",
                                   "facecolor": plt.rcParams["axes.facecolor"],
                                   "edgecolor": plt.rcParams["axes.edgecolor"]})
    return fig


def poisson_check_figure(inter_arrival_s, seconds_of_day, *, cut_s=None, ax=None):
    """Do the gaps follow a Poisson (exponential) law at the local rate?

    Left: the share of gaps up to t against t (seconds, logarithmic), with the
    exponential law 1 - exp(-rate * t) at the median of the per-10-second-block rates (blocks
    of at least 50 particles; the rate is that block's particles divided by 10 s). Right: for
    each such block, the number of gaps shorter than ``cut_s`` seen against the number a
    Poisson stream at that block's own rate predicts, n * (1 - exp(-rate * cut_s)); logarithmic
    axes with a 1:1 line. Points above the line are blocks with more short gaps than chance
    allows. A block that saw none is drawn at 0.5. ``cut_s`` defaults to the shortest cut the
    figure can be asked about, 6e-6 s. Non-finite or negative gaps (and non-finite times) are
    dropped and their count noted; a midnight crossing gets 86 400 s added from there on. With
    fewer than 100 usable particles the figure carries a note instead of curves. ``ax`` is the
    left panel of an existing figure; the right panel is then placed beside it. Returns the
    matplotlib Figure. Matplotlib is imported lazily.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cut = 6e-6 if cut_s is None else float(cut_s)
    gaps = np.asarray(inter_arrival_s, dtype=float).ravel()
    tod = np.asarray(seconds_of_day, dtype=float).ravel()
    if gaps.size != tod.size:
        raise ValueError("inter_arrival_s and seconds_of_day must have the same length")
    good = np.isfinite(gaps) & (gaps >= 0) & np.isfinite(tod)
    dropped = int(np.count_nonzero(~good))
    gaps, tod = gaps[good], tod[good]
    if tod.size:
        tod = tod + 86400.0 * np.concatenate(([0], np.cumsum(np.diff(tod) < -43200)))

    if ax is None:
        fig, (left, right) = plt.subplots(1, 2, figsize=(10.0, 4.2), layout="constrained")
    else:
        fig, left = ax.figure, ax
        right = left.inset_axes([1.25, 0.0, 1.0, 1.0])
    dark = sum(matplotlib.colors.to_rgb(plt.rcParams["axes.facecolor"])) < 1.5
    obs_c = _HOUSE["sky"] if dark else _HOUSE["blue"]
    law_c = _HOUSE["orange"] if dark else _HOUSE["vermillion"]
    text_c = plt.rcParams["text.color"]

    left.set_xscale("log")
    left.set_xlabel("Time between particles (s)")
    left.set_ylabel("Share of gaps up to this length")
    right.set_xscale("log")
    right.set_yscale("log")
    right.set_xlabel(f"Expected short gaps per {SHARE_BLOCK_S} s (Poisson)")
    right.set_ylabel(f"Observed short gaps per {SHARE_BLOCK_S} s (under {cut:.2g} s)")

    notes = []
    if dropped:
        notes.append(f"{dropped} gaps not finite or negative were dropped.")
    if gaps.size < _MIN_GAP_SIZE:
        notes.append(f"Only {gaps.size} particles: too few for the Poisson check.")
    else:
        sec = np.floor(tod - tod.min()).astype(np.int64)
        blk = sec // SHARE_BLOCK_S
        b_all = np.bincount(blk).astype(float)
        b_short = np.bincount(blk, weights=(gaps < cut).astype(float), minlength=b_all.size)
        use = b_all >= SHARE_MIN_N
        if not use.any():
            notes.append(f"No {SHARE_BLOCK_S} s block holds {SHARE_MIN_N} particles.")
        else:
            rate = b_all[use] / SHARE_BLOCK_S
            med = float(np.median(rate))
            pos = np.sort(gaps[gaps > 0])
            lo, hi = max(pos[0], 1e-9), max(pos[-1], 1e-8)
            grid = np.logspace(np.log10(lo), np.log10(hi), 300)
            srt = np.sort(gaps)
            ecdf = np.searchsorted(srt, grid, side="right") / srt.size
            left.plot(grid, ecdf, color=obs_c, linewidth=2, label="measured gaps")
            left.plot(grid, 1.0 - np.exp(-med * grid), color=law_c, linewidth=1.6,
                      linestyle="--", label=f"Poisson at the median rate, {med:.0f} per second")
            left.axvline(cut, color=text_c, linewidth=1.2, linestyle=":",
                         label=f"cut ({cut:.2g} s)")
            expected = b_all[use] * (1.0 - np.exp(-rate * cut))
            observed = np.maximum(b_short[use], 0.5)
            top = float(max(expected.max(), observed.max())) * 2.0
            bottom = 0.3
            right.plot([bottom, top], [bottom, top], color=text_c, linestyle="--",
                       linewidth=1.2, label="1:1 (Poisson)")
            right.scatter(np.maximum(expected, bottom), observed, s=14, color=obs_c,
                          label=f"{SHARE_BLOCK_S} s blocks with at least {SHARE_MIN_N} particles")
            right.set_xlim(bottom, top)
            right.set_ylim(bottom, top)
            left.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.18))
            right.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    if notes:
        left.text(0.5, 0.97, " ".join(notes), transform=left.transAxes, ha="center",
                  va="top", fontsize=8,
                  bbox={"boxstyle": "round", "facecolor": plt.rcParams["axes.facecolor"],
                        "edgecolor": plt.rcParams["axes.edgecolor"]})
    return fig
