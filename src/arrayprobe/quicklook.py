# SPDX-License-Identifier: BSD-3-Clause
"""Quick-look plots and a summary of a size-distribution (sd) netCDF file.

The sd file holds ``time`` (HHMMSS, one value per second), the bin edges ``bin_min``,
``bin_mid``, ``bin_max`` and ``bin_dD`` (each with a ``units`` attribute), ``count`` and
``conc_minR`` with dimensions (time, bin), and ``n`` (total concentration per second).

Every figure carries a footer naming the file, the engine and the package version, read
from the file's attributes and ``arrayprobe.__version__``. When the data cannot make a
meaningful plot (no values, one point, a constant series) the figure says so in a note
rather than showing an empty or misleadingly zoomed frame.

All three figures share one style, applied per figure through ``matplotlib.rc_context``
and never globally: 6.4 x 4.2 in at 200 dpi (1280 x 840 px, crisp at twice the density of
a 330-px card), sans-serif text, a left-aligned title, a light horizontal grid, no top or
right spines and the Okabe-Ito colour-blind-safe palette. ``dark=True`` draws the same
figure on a dark background for a dark page theme.

Every function opens the file, reads it and closes it; none touches a server. A caller
that shares one netCDF library between threads holds its own lock around the call.
"""
from __future__ import annotations

import datetime as _dt
import io
import textwrap
import warnings
from pathlib import Path
from typing import Any

import netCDF4
import numpy as np

# matplotlib is an optional extra: it is imported on first use, by _mpl(), never at import.
plt: Any = None
mdates: Any = None
FuncFormatter: Any = None


def _mpl() -> None:
    """Import matplotlib (Agg backend) on first use and bind ``plt``, ``mdates`` and
    ``FuncFormatter`` for the module."""
    global plt, mdates, FuncFormatter
    if plt is not None:
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as _mdates
    import matplotlib.pyplot as _plt
    from matplotlib.ticker import FuncFormatter as _ff
    plt, mdates, FuncFormatter = _plt, _mdates, _ff

__all__ = ["QuicklookError", "psd_png", "reject_counts", "rejects_png", "summary",
           "timeseries_png"]

#: Figure size (inches) and resolution: 1280 x 840 px, sharp at 2x on a 330-px card.
_SIZE = (6.4, 4.2)
_DPI = 200

#: Okabe-Ito colours (Okabe and Ito 2008), safe for the common colour-vision deficiencies.
_OKABE_ITO = {"blue": "#0072B2", "sky": "#56B4E9", "green": "#009E73", "orange": "#E69F00",
              "vermillion": "#D55E00", "purple": "#CC79A7", "yellow": "#F0E442"}

#: Colours per theme: page, ink (text), muted (footer, axes), grid, and the data colours.
_THEME = {
    False: {"bg": "#FFFFFF", "ink": "#1A1A1A", "muted": "#6B6B6B", "grid": "#E3E3E3",
            "line": _OKABE_ITO["blue"], "fill_alpha": 0.18, "kept": _OKABE_ITO["green"],
            "rejected": _OKABE_ITO["orange"], "note_ink": "#8A3B00",
            "note_bg": "#FFF6E5", "note_edge": _OKABE_ITO["orange"]},
    True: {"bg": "#1E1E1E", "ink": "#ECECEC", "muted": "#A0A0A0", "grid": "#3A3A3A",
           "line": _OKABE_ITO["sky"], "fill_alpha": 0.25, "kept": "#2FC293",
           "rejected": _OKABE_ITO["orange"], "note_ink": "#FFD08A",
           "note_bg": "#3A2E1C", "note_edge": _OKABE_ITO["orange"]},
}

_MM = ("mm", "millimeter", "millimeters", "millimetre", "millimetres")
_UM = ("um", "micrometer", "micrometers", "micrometre", "micrometres", "micron", "microns")

#: Length units the file may state, and the factor that converts each to micrometres.
_TO_UM = {**dict.fromkeys(_MM, 1e3), **dict.fromkeys(_UM, 1.0), "cm": 1e4, "m": 1e6}

#: Plain quantity names for the per-second variables a user is likely to plot.
_QUANTITY = {"n": "Total number concentration", "total_area": "Total projected area",
             "mass": "Total mass", "count": "Particles counted"}

#: The engine attribute names a file may carry, in the order they are tried.
_ENGINE_ATTRS = ("arrayprobe_engine", "engine", "Software")

#: Fewer finite points than this and a line gets markers, so each value stays visible.
_SPARSE = 30


class QuicklookError(ValueError):
    """The file lacks a variable the quick look needs, or it has the wrong shape."""


def _rc(dark: bool) -> dict:
    """The rc settings every quick-look figure is drawn under."""
    _mpl()
    t = _THEME[bool(dark)]
    return {
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica", "Liberation Sans"],
        "font.size": 11.5, "axes.titlesize": 13.5, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.titlepad": 10, "axes.labelsize": 12,
        "xtick.labelsize": 11, "ytick.labelsize": 11,
        "figure.facecolor": t["bg"], "axes.facecolor": t["bg"], "savefig.facecolor": t["bg"],
        "text.color": t["ink"], "axes.labelcolor": t["ink"], "axes.titlecolor": t["ink"],
        "axes.edgecolor": t["muted"], "xtick.color": t["muted"], "ytick.color": t["muted"],
        "xtick.labelcolor": t["ink"], "ytick.labelcolor": t["ink"],
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.9,
        "axes.grid": True, "axes.grid.axis": "y", "axes.grid.which": "major",
        "grid.color": t["grid"], "grid.linewidth": 0.8, "axes.axisbelow": True,
        "lines.linewidth": 2.0, "lines.markersize": 5.5,
        "axes.prop_cycle": plt.cycler(color=list(_OKABE_ITO.values())),
        "figure.constrained_layout.use": True,
        "figure.constrained_layout.h_pad": 0.06, "figure.constrained_layout.w_pad": 0.06,
    }


def _units(var) -> str:
    return str(getattr(var, "units", "") or "")


def _pretty_units(units: str) -> str:
    """``cm-3`` -> ``cm$^{-3}$``; ``micrometers`` -> ``µm``; ``millimeter`` -> ``mm``."""
    out = []
    for token in units.split():
        base = token.rstrip("-0123456789")
        power = token[len(base):]
        if base.lower() in _UM:
            base = "µm"
        elif base.lower() in _MM:
            base = "mm"
        out.append(f"{base}$^{{{power}}}$" if power else base)
    return " ".join(out)


def _open(sd_path):
    try:
        return netCDF4.Dataset(str(Path(sd_path)), "r")
    except OSError as exc:
        raise QuicklookError(f"cannot open size-distribution file {sd_path}: {exc}") from exc


def _need(ds, name):
    if name not in ds.variables:
        have = ", ".join(sorted(ds.variables))
        raise QuicklookError(f"variable {name!r} is not in the size-distribution file; "
                             f"it has: {have}")
    return ds.variables[name]


def _floats(var) -> np.ndarray:
    return np.ma.filled(np.ma.asarray(var[:]).astype(float), np.nan)


def _grid(ds, name) -> np.ndarray:
    """A (time, bin) variable as a float array, refusing any other shape."""
    arr = _floats(_need(ds, name))
    if arr.ndim != 2:
        raise QuicklookError(f"variable {name!r} has {arr.ndim} dimension(s); expected (time, bin)")
    return arr


def _provenance(ds, path) -> str:
    """``file: <name> | engine: <engine> | arrayprobe <version>``, from the file itself."""
    from arrayprobe import __version__
    engine = "not recorded"
    for attr in _ENGINE_ATTRS:
        if attr in ds.ncattrs():
            engine = str(ds.getncattr(attr)).strip() or engine
            break
    return f"file: {Path(path).name}  |  engine: {engine}  |  arrayprobe {__version__}"


def _figure(footer: str, dark: bool = False, size: tuple[float, float] = _SIZE):
    """A styled figure and axes, with the provenance footer along the bottom."""
    _mpl()
    with plt.rc_context(_rc(dark)):
        fig, ax = plt.subplots(figsize=size, dpi=_DPI)
        fig.get_layout_engine().set(rect=(0, 0.045, 1, 0.955))
    fig.text(0.012, 0.012, footer, fontsize=9, color=_THEME[bool(dark)]["muted"],
             ha="left", va="bottom")
    fig._quicklook_dark = bool(dark)
    return fig, ax


def _dark_of(ax) -> bool:
    return bool(getattr(ax.figure, "_quicklook_dark", False))


def _note(ax, text: str) -> None:
    t = _THEME[_dark_of(ax)]
    ax.text(0.5, 0.5, text, transform=ax.transAxes, ha="center", va="center",
            fontsize=12, color=t["note_ink"], linespacing=1.4,
            bbox={"boxstyle": "round,pad=0.6", "facecolor": t["note_bg"],
                  "edgecolor": t["note_edge"], "linewidth": 1.2})


def _png(fig) -> bytes:
    _mpl()
    dark = bool(getattr(fig, "_quicklook_dark", False))
    buf = io.BytesIO()
    with plt.rc_context(_rc(dark)):
        fig.savefig(buf, format="png", dpi=_DPI)
    plt.close(fig)
    return buf.getvalue()


def _seconds(hhmmss: np.ndarray) -> np.ndarray:
    hh, rest = np.divmod(hhmmss, 10000)
    mm, ss = np.divmod(rest, 100)
    return hh * 3600 + mm * 60 + ss


def _plain_number(value: float, _pos=None) -> str:
    """Tick label without scientific notation where the number is short enough."""
    if value == 0:
        return "0"
    if 1e-3 <= abs(value) < 1e5:
        return f"{value:,.4g}"
    exp = int(np.floor(np.log10(abs(value))))
    mant = value / 10 ** exp
    if abs(mant - 1) < 1e-9:
        return f"$10^{{{exp}}}$"
    return f"${mant:.3g}" + r"\times" + f"10^{{{exp}}}$"


def _minor_label(value: float, _pos=None) -> str:
    """Label the 2x and 5x minor ticks of a log axis, leave the rest blank."""
    if value <= 0:
        return ""
    lead = round(value / 10 ** np.floor(np.log10(value)))
    return _plain_number(value) if lead in (2, 5) else ""


def _bin_edges(ds, mid: np.ndarray) -> np.ndarray:
    """``n+1`` bin edges in the file's own size units: ``bin_min``/``bin_max`` when they
    describe real, ordered bins, else geometric midpoints between the ``bin_mid`` values."""
    if "bin_min" in ds.variables and "bin_max" in ds.variables:
        lo = _floats(ds.variables["bin_min"])
        hi = _floats(ds.variables["bin_max"])
        if (lo.shape == mid.shape == hi.shape and lo.size and np.all(np.isfinite(lo))
                and np.all(np.isfinite(hi)) and np.all(hi > lo)
                and np.all(np.diff(lo) > 0)):
            return np.concatenate((lo, hi[-1:]))
    m = np.where(mid > 0, mid, np.nan)
    if m.size < 2 or not np.all(np.isfinite(m)):
        width = m * 0.1
        return np.concatenate((m - width, m[-1:] + width[-1:])) if m.size else m
    inner = np.sqrt(m[:-1] * m[1:])
    return np.concatenate(([m[0] ** 2 / inner[0]], inner, [m[-1] ** 2 / inner[-1]]))


def summary(sd_path) -> dict:
    """``{"seconds", "bins", "total_count"}``: rows of ``count``, its bins, and its sum."""
    with _open(sd_path) as ds:
        count = _grid(ds, "count")
    return {"seconds": int(count.shape[0]), "bins": int(count.shape[1]),
            "total_count": int(round(float(np.nansum(count))))}


def psd_png(sd_path, *, dark: bool = False) -> bytes:
    """PNG of the size distribution averaged over the file: a step per size bin (its edges
    from ``bin_min``/``bin_max``) on log-log axes, sizes in µm. ``dark=True`` draws it on
    a dark background."""
    _mpl()
    with _open(sd_path) as ds:
        conc = _grid(ds, "conc_minR")
        conc_units = _units(ds.variables["conc_minR"])
        mid_var = _need(ds, "bin_mid")
        mid = _floats(mid_var)
        size_units = _units(mid_var)
        edges = _bin_edges(ds, mid)
        footer = _provenance(ds, sd_path)
    factor = _TO_UM.get(size_units.strip().lower())
    if factor is not None:
        mid = mid * factor
        edges = edges * factor
        size_label = "Particle diameter, D (µm)"
    else:
        size_label = f"Particle diameter, D ({_pretty_units(size_units) or 'units not stated'})"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean(conc, axis=0)
    keep = np.isfinite(mean) & (mean > 0) & np.isfinite(mid) & (mid > 0)
    n_keep = int(keep.sum())
    t = _THEME[bool(dark)]
    fig, ax = _figure(footer, dark)
    with plt.rc_context(_rc(dark)):
        if n_keep and np.all(np.isfinite(edges)) and np.all(np.diff(edges) > 0):
            # An empty bin breaks the step rather than dropping it to an invisible floor.
            y = np.where(keep, mean, np.nan)
            lo, hi = float(np.nanmin(y)), float(np.nanmax(y))
            ax.stairs(y, edges, color=t["line"], linewidth=2.0, baseline=None)
            ax.stairs(y, edges, color=t["line"], alpha=t["fill_alpha"], fill=True,
                      baseline=lo / 3)
            if n_keep < _SPARSE:
                ax.plot(mid[keep], mean[keep], "o", color=t["line"], ms=5,
                        mec=t["bg"], mew=0.8, zorder=3)
        elif n_keep:
            lo, hi = float(np.min(mean[keep])), float(np.max(mean[keep]))
            ax.plot(mid[keep], mean[keep], "o-", color=t["line"])
        if n_keep:
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.grid(True, axis="y", which="major")
            ax.grid(False, axis="x")
            ax.xaxis.set_major_formatter(FuncFormatter(_plain_number))
            ax.xaxis.set_minor_formatter(FuncFormatter(_minor_label))
            ax.set_ylim(lo / 3 if n_keep > 1 else lo / 10, hi * 3)
        units = f" ({_pretty_units(conc_units)})" if conc_units else ""
        ax.set_xlabel(size_label)
        ax.set_ylabel(f"dN/dD{units}")
        ax.set_title(f"Particle size distribution, mean of {conc.shape[0]:,} s")
    if n_keep == 0:
        _note(ax, "No size bin held particles: nothing to plot.")
    elif n_keep == 1:
        _note(ax, f"Only one of {mid.size} size bins held particles;\n"
                  "the distribution is a single point.")
    return _png(fig)


def reject_counts(proc_path) -> list[tuple[str, int, str]]:
    """``[(code, count, words), ...]`` from a processed-particle (proc) file's
    ``image_auto_reject``, most frequent first; ``words`` is the code's meaning from the
    engine's own table (``REJECT_CODE_WORDS``), or ``"code <n>"`` for a value it lacks."""
    from arrayprobe_uiops.matlab_compat import REJECT_CODE_WORDS
    with _open(proc_path) as ds:
        codes = np.ma.filled(np.ma.asarray(_need(ds, "image_auto_reject")[:]), -1).ravel()
    values, counts = np.unique(codes[codes >= 0].astype(int), return_counts=True)
    rows = []
    for value, count in zip(values.tolist(), counts.tolist(), strict=True):
        code = chr(value) if 32 < value < 127 else str(value)
        rows.append((code, int(count), REJECT_CODE_WORDS.get(code, f"code {value}")))
    return sorted(rows, key=lambda r: (-r[1], r[0]))


def rejects_png(proc_path, *, dark: bool = False) -> bytes:
    """PNG of how many particles each reject code holds, as horizontal bars sorted by
    count and labelled in words, each bar carrying its count and share; the codes the size
    distribution counts (``GOOD_REJECT_CODES``, ``"0HhuR"``: the accepted and the hollow
    ones it corrects or keeps) are green and marked "kept". A file with no particles gives
    a figure carrying a note instead of bars. ``dark=True`` draws it on a dark background."""
    _mpl()
    from arrayprobe_uiops.sizedist_core import GOOD_REJECT_CODES
    rows = reject_counts(proc_path)
    with _open(proc_path) as ds:
        footer = _provenance(ds, proc_path)
    t = _THEME[bool(dark)]
    height = max(_SIZE[1], 0.62 * len(rows) + 1.6)
    fig, ax = _figure(footer, dark, size=(_SIZE[0], height))
    if not rows:
        with plt.rc_context(_rc(dark)):
            ax.set_axis_off()
            ax.set_title("Particles by reject code")
        _note(ax, "image_auto_reject holds no particles: nothing to plot.")
        return _png(fig)
    kept = [code in GOOD_REJECT_CODES for code, _, _ in rows]
    labels = [textwrap.fill(f"{code}  {words}" + ("  (kept)" if k else ""), 30)
              for (code, _, words), k in zip(rows, kept, strict=True)][::-1]
    counts = [count for _, count, _ in rows][::-1]
    colours = [t["kept"] if k else t["rejected"] for k in kept][::-1]
    total = sum(counts)
    n_kept = sum(c for (_, c, _), k in zip(rows, kept, strict=True) if k)
    with plt.rc_context(_rc(dark)):
        ypos = np.arange(len(rows))
        ax.barh(ypos, counts, color=colours, height=0.68)
        ax.set_yticks(ypos, labels)
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.grid(False, axis="y")
        ax.grid(True, axis="x")
        top = max(counts)
        for y, c in zip(ypos, counts, strict=True):
            ax.text(c * 1.12, y, f"{c:,}  ({100.0 * c / total:.1f} %)",
                    va="center", ha="left", fontsize=10.5, color=t["ink"])
        ax.tick_params(axis="y", labelsize=10.5)
        ax.set_xscale("log")
        ax.set_xlim(0.7, top * 12)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"{v:,.0f}"))
        ax.set_xlabel("Particles (count, log scale)")
        ax.set_ylim(-0.6, max(len(rows), 4) - 0.4)
        fig.suptitle(f"Particles by reject code: {n_kept:,} of {total:,} kept "
                     f"({100.0 * n_kept / total:.1f} %)", x=0.012, ha="left",
                     fontsize=13.5, fontweight="bold")
    return _png(fig)


def _time_axis(ax, span_s: float) -> None:
    """UTC ticks as HH:MM, spaced to suit the span; seconds show only under two minutes."""
    _mpl()
    if span_s <= 120:
        # About six labelled ticks: HH:MM:SS labels are wide, so a two-minute span
        # labelled every 10 s runs them into each other.
        step = 20 if span_s > 60 else 10 if span_s > 30 else 5 if span_s > 10 else 2
        ax.xaxis.set_major_locator(mdates.SecondLocator(bysecond=range(0, 60, step)))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        return
    minutes = span_s / 60.0
    step = 360
    for candidate in (1, 2, 5, 10, 15, 30, 60, 120, 180, 360):
        if minutes / candidate <= 6:
            step = candidate
            break
    if step < 60:
        ax.xaxis.set_major_locator(mdates.MinuteLocator(byminute=range(0, 60, step)))
    else:
        ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, step // 60)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))


def timeseries_png(sd_path, variable: str = "n", *, dark: bool = False) -> bytes:
    """PNG of a per-second variable, ``(time,)`` such as ``n``, against UTC.

    A ``(time, bin)`` variable is summed over its bins. An unknown name raises
    :class:`QuicklookError`. A constant series is drawn with its y axis from zero, and a
    series with fewer than two finite values carries a note saying so. ``dark=True``
    draws it on a dark background.
    """
    _mpl()
    with _open(sd_path) as ds:
        var = _need(ds, variable)
        values = _floats(var)
        units = _units(var)
        long_name = str(getattr(var, "long_name", "") or "")
        t = _floats(_need(ds, "time"))
        footer = _provenance(ds, sd_path)
    if values.ndim == 2:
        values = np.nansum(values, axis=1)
    if values.ndim != 1 or values.shape[0] != t.shape[0]:
        raise QuicklookError(f"variable {variable!r} is not a per-second series")
    secs = np.nan_to_num(_seconds(t))
    if secs.size:
        # A midnight crossing restarts HHMMSS at zero; carry the day forward.
        secs = secs + 86400 * np.concatenate(([0], np.cumsum(np.diff(secs) < -43200)))
    day = _dt.datetime(2000, 1, 1)
    when = [day + _dt.timedelta(seconds=float(s)) for s in secs]
    quantity = _QUANTITY.get(variable, long_name or variable)
    theme = _THEME[bool(dark)]
    finite = values[np.isfinite(values)]
    fig, ax = _figure(footer, dark)
    with plt.rc_context(_rc(dark)):
        if when:
            marker = "o" if finite.size < _SPARSE else None
            ax.plot(when, values, color=theme["line"], linewidth=1.9, marker=marker,
                    ms=4.5, mec=theme["bg"], mew=0.6)
            base = min(0.0, float(np.min(finite))) if finite.size else 0.0
            ax.fill_between(when, values, base, color=theme["line"],
                            alpha=theme["fill_alpha"], linewidth=0)
            span = float(secs[-1] - secs[0]) if secs.size > 1 else 0.0
            _time_axis(ax, span)
            if span > 0:
                ax.set_xlim(when[0], when[-1])
            if finite.size >= 2 and float(np.ptp(finite)) > 0.0:
                ax.set_ylim(bottom=base)
        ax.yaxis.set_major_formatter(FuncFormatter(_plain_number))
        ax.set_xlabel("Time (UTC)")
        ax.set_ylabel(f"{quantity} ({_pretty_units(units)})" if units else quantity)
        ax.set_title(f"{quantity} over time")
    if finite.size < 2:
        _note(ax, f"{finite.size} finite value(s): too few to draw a series.")
    elif float(np.ptp(finite)) == 0.0:
        top = float(finite[0])
        ax.set_ylim(min(0.0, top) * 1.1, max(0.0, top) * 1.1 or 1.0)
        _note(ax, f"The series is constant at {top:.4g}{' ' + units if units else ''}.")
    return _png(fig)
