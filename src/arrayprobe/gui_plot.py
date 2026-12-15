# SPDX-License-Identifier: BSD-3-Clause
"""Interactive figures for the GUI: compact plot data from a size-distribution file, and the
small canvas plotter that draws it in the browser.

The browser receives summaries, never raw rows: the mean size distribution (one value per
bin) and a per-second series reduced to at most ``MAX_POINTS`` points by keeping each
bucket's minimum and maximum, so a spike survives the reduction. The plotter needs no
library: it draws on a canvas, shows the value under the pointer with its units, zooms on a
horizontal drag and resets on a double-click. The PNG figures stay for download, for
notebooks and for a browser with scripts off.
"""
from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any

import numpy as np

#: Largest number of points a time series sends to the browser.
MAX_POINTS = 4000


_SUPERSCRIPT = str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075"
                             "\u2076\u2077\u2078\u2079")


def plain_units(units: str) -> str:
    """Units for the browser: matplotlib's ``cm$^{-4}$`` becomes ``cm⁻⁴``."""
    import re

    from arrayprobe import quicklook

    pretty = quicklook._pretty_units(units)
    return re.sub(r"\^?\$\^\{?([-0-9]+)\}?\$", lambda m: m.group(1).translate(_SUPERSCRIPT),
                  pretty)


def _finite_list(a: np.ndarray) -> list[float | None]:
    return [float(v) if np.isfinite(v) else None for v in np.asarray(a, dtype=float)]


def psd_data(sd_path: str | Path) -> dict[str, Any]:
    """The mean size distribution as plot data: bin edges in µm and one value per bin."""
    from arrayprobe import quicklook

    with quicklook._open(sd_path) as ds:
        conc = quicklook._grid(ds, "conc_minR")
        conc_units = quicklook._units(ds.variables["conc_minR"])
        mid_var = quicklook._need(ds, "bin_mid")
        mid = quicklook._floats(mid_var)
        size_units = quicklook._units(mid_var)
        edges = quicklook._bin_edges(ds, mid)
    factor = quicklook._TO_UM.get(size_units.strip().lower())
    x_units = "µm" if factor is not None else plain_units(size_units)
    if factor is not None:
        edges = edges * factor
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean(conc, axis=0) if conc.size else np.zeros(0)
    mean = np.where(np.isfinite(mean) & (mean > 0), mean, np.nan)
    return {
        "kind": "step", "title": "Mean size distribution",
        "x": {"label": "Particle diameter", "units": x_units, "log": True},
        "y": {"label": "Number concentration per size", "log": True,
              "units": plain_units(conc_units)},
        "edges": _finite_list(edges),
        "series": [{"name": "mean over the flight", "y": _finite_list(mean)}],
        "seconds": int(conc.shape[0]) if conc.ndim == 2 else 0,
    }


def _reduce(t: np.ndarray, v: np.ndarray, limit: int) -> tuple[np.ndarray, np.ndarray]:
    """At most ``limit`` points: each bucket keeps its minimum and maximum, in time order."""
    n = t.size
    if n <= limit:
        return t, v
    buckets = max(1, limit // 2)
    edges = np.linspace(0, n, buckets + 1).astype(int)
    keep: list[int] = []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        if hi <= lo:
            continue
        seg = v[lo:hi]
        if not np.any(np.isfinite(seg)):
            keep.append(lo)
            continue
        a, b = lo + int(np.nanargmin(seg)), lo + int(np.nanargmax(seg))
        keep.extend(sorted({a, b}))
    idx = np.asarray(keep, dtype=int)
    return t[idx], v[idx]


def timeseries_data(sd_path: str | Path, variable: str = "n") -> dict[str, Any]:
    """A per-second variable against seconds of the day (UTC), reduced for the browser."""
    from arrayprobe import quicklook

    with quicklook._open(sd_path) as ds:
        var = quicklook._need(ds, variable)
        values = quicklook._floats(var)
        units = quicklook._units(var)
        long_name = str(getattr(var, "long_name", "") or "")
        t = quicklook._floats(quicklook._need(ds, "time"))
    if values.ndim == 2:
        values = np.nansum(values, axis=1)
    if values.ndim != 1 or values.shape[0] != t.shape[0]:
        raise quicklook.QuicklookError(f"variable {variable!r} is not a per-second series")
    secs = np.nan_to_num(quicklook._seconds(t))
    if secs.size:
        secs = secs + 86400 * np.concatenate(([0], np.cumsum(np.diff(secs) < -43200)))
    rt, rv = _reduce(secs, values, MAX_POINTS)
    return {
        "kind": "line", "title": quicklook._QUANTITY.get(variable, long_name or variable),
        "x": {"label": "Time", "units": "UTC", "time": True},
        "y": {"label": quicklook._QUANTITY.get(variable, long_name or variable),
              "units": plain_units(units), "log": False},
        "x_values": _finite_list(rt),
        "series": [{"name": variable, "y": _finite_list(rv)}],
        "points": int(values.size), "shown": int(rv.size),
    }


#: The browser plotter. It reads the page's own colours, so light and dark follow the theme.
PLOT_JS = r"""
(function () {
  function css(name, fallback) {
    var v = getComputedStyle(document.body).getPropertyValue(name).trim();
    return v || fallback;
  }
  function fmt(v) {
    if (v === null || !isFinite(v)) return '-';
    var a = Math.abs(v);
    if (a !== 0 && (a < 1e-3 || a >= 1e5)) return v.toExponential(2);
    return Number(v.toPrecision(4)).toString();
  }
  function hms(s) {
    s = ((s % 86400) + 86400) % 86400;
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = Math.floor(s % 60);
    return (h < 10 ? '0' : '') + h + ':' + (m < 10 ? '0' : '') + m + ':' + (x < 10 ? '0' : '') + x;
  }
  function ticks(lo, hi, log, time) {
    var out = [];
    if (log) {
      for (var e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) {
        var t = Math.pow(10, e);
        if (t >= lo * 0.999 && t <= hi * 1.001) out.push(t);
      }
      return out;
    }
    var span = hi - lo, step;
    if (time) {
      var steps = [60, 300, 600, 1800, 3600, 7200, 10800, 21600];
      step = steps.find(function (s) { return span / s <= 7; }) || 43200;
    } else {
      step = Math.pow(10, Math.floor(Math.log10(span / 5 || 1)));
      [1, 2, 5, 10].some(function (m) { if (span / (step * m) <= 7) { step *= m; return true; } });
    }
    for (var v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v);
    return out;
  }
  function draw(fig, d) {
    var box = fig.querySelector('.iplot');
    var canvas = document.createElement('canvas');
    var tip = document.createElement('div');
    tip.className = 'iplot-tip';
    tip.hidden = true;
    box.textContent = '';
    box.appendChild(canvas);
    box.appendChild(tip);
    var ratio = window.devicePixelRatio || 1;
    var W = box.clientWidth || 640, H = Math.round(W * 0.55);
    canvas.width = W * ratio; canvas.height = H * ratio;
    canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
    var ctx = canvas.getContext('2d');
    ctx.scale(ratio, ratio);
    var L = 64, R = 14, T = 12, B = 40;
    var xs = [], ys = d.series[0].y;
    if (d.kind === 'step') {
      for (var i = 0; i < ys.length; i++) xs.push(Math.sqrt(d.edges[i] * d.edges[i + 1]));
    } else { xs = d.x_values; }
    var finite = function (a) { return a.filter(function (v) { return v !== null && isFinite(v) && (!d.y.log || v > 0); }); };
    var full = d.kind === 'step' ? [d.edges[0], d.edges[d.edges.length - 1]] : [xs[0], xs[xs.length - 1]];
    var view = full.slice();
    function yRange() {
      var vis = [];
      for (var i = 0; i < ys.length; i++) {
        var lo = d.kind === 'step' ? d.edges[i] : xs[i], hi = d.kind === 'step' ? d.edges[i + 1] : xs[i];
        if (hi >= view[0] && lo <= view[1]) vis.push(ys[i]);
      }
      vis = finite(vis);
      if (!vis.length) return d.y.log ? [1, 10] : [0, 1];
      var a = Math.min.apply(null, vis), b = Math.max.apply(null, vis);
      if (d.y.log) return [a / 2, b * 2];
      var pad = (b - a) * 0.05 || Math.abs(b) * 0.1 || 1;
      return [Math.min(0, a - pad), b + pad];
    }
    var yr;
    function sx(v) {
      if (d.x.log) return L + (Math.log10(v) - Math.log10(view[0])) / (Math.log10(view[1]) - Math.log10(view[0])) * (W - L - R);
      return L + (v - view[0]) / (view[1] - view[0] || 1) * (W - L - R);
    }
    function sy(v) {
      if (d.y.log) return T + (1 - (Math.log10(v) - Math.log10(yr[0])) / (Math.log10(yr[1]) - Math.log10(yr[0]))) * (H - T - B);
      return T + (1 - (v - yr[0]) / (yr[1] - yr[0] || 1)) * (H - T - B);
    }
    function invx(px) {
      var f = (px - L) / (W - L - R);
      if (d.x.log) return Math.pow(10, Math.log10(view[0]) + f * (Math.log10(view[1]) - Math.log10(view[0])));
      return view[0] + f * (view[1] - view[0]);
    }
    var ink = css('--ink', '#1a1a1a'), muted = css('--muted', '#6b6b6b'),
        line = css('--blue', '#0072b2'), grid = css('--line', '#e3e3e3');
    function render(sel) {
      yr = yRange();
      ctx.clearRect(0, 0, W, H);
      ctx.font = '12px system-ui, sans-serif';
      ctx.strokeStyle = grid; ctx.fillStyle = muted; ctx.lineWidth = 1;
      ticks(view[0], view[1], d.x.log, d.x.time).forEach(function (t) {
        var x = sx(t); ctx.beginPath(); ctx.moveTo(x, T); ctx.lineTo(x, H - B); ctx.stroke();
        var s = d.x.time ? hms(t).slice(0, 5) : fmt(t);
        ctx.fillText(s, x - ctx.measureText(s).width / 2, H - B + 16);
      });
      ticks(yr[0], yr[1], d.y.log, false).forEach(function (t) {
        var y = sy(t); ctx.beginPath(); ctx.moveTo(L, y); ctx.lineTo(W - R, y); ctx.stroke();
        var s = fmt(t); ctx.fillText(s, L - 6 - ctx.measureText(s).width, y + 4);
      });
      ctx.fillStyle = ink;
      var xl = d.x.label + (d.x.units ? ' (' + d.x.units + ')' : '');
      ctx.fillText(xl, L + (W - L - R) / 2 - ctx.measureText(xl).width / 2, H - 6);
      ctx.save(); ctx.translate(14, T + (H - T - B) / 2); ctx.rotate(-Math.PI / 2);
      var yl = d.y.label + (d.y.units ? ' (' + d.y.units + ')' : '');
      ctx.fillText(yl, -ctx.measureText(yl).width / 2, 0); ctx.restore();
      ctx.save(); ctx.beginPath(); ctx.rect(L, T, W - L - R, H - T - B); ctx.clip();
      ctx.strokeStyle = line; ctx.lineWidth = 2; ctx.beginPath();
      var pen = false;
      for (var i = 0; i < ys.length; i++) {
        var v = ys[i];
        if (v === null || !isFinite(v) || (d.y.log && v <= 0)) { pen = false; continue; }
        if (d.kind === 'step') {
          var a = sx(d.edges[i]), b = sx(d.edges[i + 1]), y = sy(v);
          if (pen) ctx.lineTo(a, y); else ctx.moveTo(a, y);
          ctx.lineTo(b, y); pen = true;
        } else {
          var x = sx(xs[i]), y2 = sy(v);
          if (pen) ctx.lineTo(x, y2); else ctx.moveTo(x, y2);
          pen = true;
        }
      }
      ctx.stroke();
      if (sel) { ctx.fillStyle = line; ctx.globalAlpha = 0.15;
        ctx.fillRect(Math.min(sel[0], sel[1]), T, Math.abs(sel[1] - sel[0]), H - T - B); ctx.globalAlpha = 1; }
      ctx.restore();
    }
    function nearest(px) {
      var xv = invx(px), best = -1, dist = Infinity;
      for (var i = 0; i < ys.length; i++) {
        if (d.kind === 'step') {
          if (xv >= d.edges[i] && xv < d.edges[i + 1]) return i;
        } else {
          var dd = Math.abs(xs[i] - xv); if (dd < dist) { dist = dd; best = i; }
        }
      }
      return best;
    }
    var drag = null;
    // The page may draw the canvas narrower than it was laid out: pointer positions are
    // rescaled to the drawing's own coordinates.
    function pos(e) {
      var r = canvas.getBoundingClientRect();
      return (e.clientX - r.left) * (W / (r.width || W));
    }
    canvas.addEventListener('mousemove', function (e) {
      var r = canvas.getBoundingClientRect(), px = pos(e);
      if (drag !== null) { render([drag, px]); return; }
      var i = nearest(px);
      if (i < 0 || px < L || px > W - R) { tip.hidden = true; return; }
      var xt = d.kind === 'step' ? fmt(d.edges[i]) + ' to ' + fmt(d.edges[i + 1]) + ' ' + d.x.units
                                 : hms(xs[i]) + ' ' + d.x.units;
      tip.textContent = xt + ': ' + fmt(ys[i]) + (d.y.units ? ' ' + d.y.units : '');
      tip.hidden = false;
      var cx = e.clientX - r.left;
      tip.style.left = Math.min(cx + 12, r.width - 220) + 'px';
      tip.style.top = (e.clientY - r.top + 12) + 'px';
    });
    canvas.addEventListener('mouseleave', function () { tip.hidden = true; });
    canvas.addEventListener('mousedown', function (e) { drag = pos(e); });
    canvas.addEventListener('mouseup', function (e) {
      var px = pos(e);
      if (drag !== null && Math.abs(px - drag) > 6) {
        var a = invx(Math.min(drag, px)), b = invx(Math.max(drag, px));
        view = [a, b];
        windowLink(a, b);
      }
      drag = null; render();
    });
    // A time series that knows its run offers the particles of the zoomed window.
    function windowLink(a, b) {
      var run = fig.getAttribute('data-run');
      if (!run || !d.x.time) return;
      var link = fig.querySelector('.iplot-window');
      if (!link) {
        link = document.createElement('p');
        link.className = 'note iplot-window';
        fig.appendChild(link);
      }
      var from = Math.round(a), to = Math.round(b);
      link.innerHTML = '';
      var anchor = document.createElement('a');
      anchor.href = '/runs/' + run + '/window?from=' + from + '&to=' + to;
      anchor.textContent = 'See particles from ' + hms(from) + ' to ' + hms(to);
      link.appendChild(anchor);
    }
    canvas.addEventListener('dblclick', function () {
      view = full.slice(); render();
      var link = fig.querySelector('.iplot-window');
      if (link) link.remove();
    });
    render();
    fig.classList.add('iplot-on');
  }
  document.querySelectorAll('figure[data-plot]').forEach(function (fig) {
    fetch(fig.getAttribute('data-plot')).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (d) { draw(fig, d); }).catch(function () { /* keep the PNG */ });
  });
})();
"""

#: Styles for the plotter: the PNG is hidden once the interactive figure has drawn.
PLOT_CSS = (
    "figure[data-plot] .iplot{position:relative}"
    "figure.iplot-on picture{display:none}"
    ".iplot canvas{display:block;cursor:crosshair;max-width:100%;height:auto}"
    ".iplot-tip{position:absolute;pointer-events:none;background:var(--card);color:var(--ink);"
    "border:1px solid var(--line);border-radius:6px;padding:4px 8px;font-size:13px;"
    "white-space:nowrap;box-shadow:0 2px 6px rgba(0,0,0,.2)}"
    ".iplot-help{font-size:12px;color:var(--muted)}"
)
