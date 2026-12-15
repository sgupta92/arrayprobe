# SPDX-License-Identifier: BSD-3-Clause
"""The "Compare runs" page: two finished runs side by side, their differing settings, their
particle counts and one figure overlaying their mean size distributions."""

from __future__ import annotations

import tomllib
import warnings
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np

from arrayprobe import quicklook, run_page

__all__ = ["get_compare_png", "render_compare", "differing_settings"]

_ACCEPTED = "0"  # image_auto_reject code 48: the particle was accepted


def _flatten(data: Mapping[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        name = f"{prefix}{key}"
        if isinstance(value, Mapping):
            out.update(_flatten(value, name + "."))
        else:
            out[name] = value
    return out


def _settings(record: Mapping[str, Any]) -> dict[str, Any] | None:
    """The run's settings flattened to ``section.key`` -> value, or None when unreadable."""
    try:
        text = Path(str(record.get("toml"))).read_text(encoding="utf-8")
        return _flatten(tomllib.loads(text))
    except (OSError, ValueError, TypeError):
        return None


def _label(key: str) -> str:
    return key.replace(".", " / ").replace("_", " ").capitalize()


def differing_settings(a: Mapping[str, Any], b: Mapping[str, Any]) -> list[tuple[str, Any, Any]]:
    """``(key, value in a, value in b)`` for every key whose value differs; a key one run
    lacks has the value ``None``."""
    return [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]


def _load(run_root: Any, run_id: str) -> dict[str, Any] | None:
    if run_root is None or run_id not in run_page.list_runs(run_root):
        return None
    record = run_page.read_record(run_root, run_id)
    if record is None:
        return None
    try:
        return run_page.freeze_outputs(run_root, record, run_page.run_status(record))
    except Exception:  # noqa: BLE001 - a run with missing files still gets a page
        return record


def _counts(record: Mapping[str, Any]) -> tuple[int, int] | None:
    """``(accepted, total)`` over the run's particle files, or None when it has none."""
    out = Path(str(record.get("out")))
    accepted = total = 0
    found = False
    for rel in record.get("rejects") or []:
        try:
            rows = quicklook.reject_counts(out / rel)
        except Exception:  # noqa: BLE001
            continue
        found = True
        for code, n, _words in rows:
            total += n
            if code == _ACCEPTED:
                accepted += n
    return (accepted, total) if found else None


def _sd_path(record: Mapping[str, Any]) -> Path | None:
    out = Path(str(record.get("out")))
    for rel in record.get("plots") or []:
        if rel in (record.get("outputs") or []) and (out / rel).is_file():
            return out / rel
    return None


def compare_export_metadata(run_root: Any, a: str, b: str) -> dict[str, Any]:
    """Export metadata for ``/compare.png?download=1`` of runs ``a`` and ``b``."""
    from arrayprobe import figure_export

    ra = run_page.lookup_run(run_root, a) or {"run_id": a}
    rb = run_page.lookup_run(run_root, b) or {"run_id": b}
    return figure_export.compare_metadata(ra, rb, _sd_path(ra) if "out" in ra else None,
                                          _sd_path(rb) if "out" in rb else None)


def _mean_psd(path: Path) -> tuple[np.ndarray, np.ndarray, str, str]:
    with quicklook._open(path) as ds:
        conc = quicklook._grid(ds, "conc_minR")
        mid_var = quicklook._need(ds, "bin_mid")
        mid = quicklook._floats(mid_var)
        size_units = quicklook._units(mid_var)
        conc_units = quicklook._units(ds.variables["conc_minR"])
    factor = quicklook._TO_UM.get(size_units.strip().lower())
    if factor is not None:
        mid = mid * factor
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean(conc, axis=0)
    return mid, mean, size_units if factor is None else "um", conc_units


def compare_png(path_a: Path, path_b: Path, id_a: str, id_b: str, *, dark: bool = False) -> bytes:
    """PNG overlaying the mean size distributions of two files on log-log axes."""
    quicklook._mpl()
    plt = quicklook.plt
    t = quicklook._THEME[bool(dark)]
    fig, ax = quicklook._figure(f"A: {id_a}  |  B: {id_b}", dark)
    colours = [t["line"], quicklook._OKABE_ITO["vermillion"]]
    units = ""
    plotted = 0
    with plt.rc_context(quicklook._rc(dark)):
        for path, colour, style in ((path_a, colours[0], "-"),
                                         (path_b, colours[1], "--")):
            mid, mean, size_units, units = _mean_psd(path)
            keep = np.isfinite(mean) & (mean > 0) & np.isfinite(mid) & (mid > 0)
            if keep.any():
                ax.plot(mid[keep], mean[keep], style, color=colour, marker="o", ms=3.5,
                        label=("A" if colour == colours[0] else "B"))
                plotted += 1
        if plotted:
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.grid(False, axis="x")
            ax.legend(frameon=False)
        ax.set_xlabel("Particle diameter, D (µm)")
        pretty = f" ({quicklook._pretty_units(units)})" if units else ""
        ax.set_ylabel(f"dN/dD{pretty}")
        ax.set_title("Mean size distribution, A and B")
    if not plotted:
        quicklook._note(ax, "Neither run has a size bin that held particles.")
    return quicklook._png(fig)


def get_compare_png(run_root: Any, a: str, b: str, *, dark: bool = False) -> tuple[int, bytes]:
    """``(status, PNG)`` for ``GET /compare.png``; anything unknown or unplottable is 404."""
    miss = (404, b"not found")
    ra, rb = _load(run_root, a), _load(run_root, b)
    if ra is None or rb is None:
        return miss
    pa, pb = _sd_path(ra), _sd_path(rb)
    if pa is None or pb is None:
        return miss
    try:
        return 200, compare_png(pa, pb, a, b, dark=dark)
    except Exception:  # noqa: BLE001 - an image request never gets an HTML error page
        return miss


def _form(ids: list[str], a: str = "", b: str = "") -> str:
    def select(name: str, chosen: str) -> str:
        return (f'<select name="{name}" id="cmp-{name}">'
                + run_page._options(ids, chosen) + "</select>")
    return ('<section class="card"><h2>Pick two runs</h2>'
            '<form method="get" action="/compare">'
            f'<label for="cmp-a">Run A</label> {select("a", a)} '
            f'<label for="cmp-b">Run B</label> {select("b", b)} '
            '<button type="submit">Compare</button></form></section>')


def _value(v: Any) -> str:
    return "not set" if v is None else run_page._esc(str(v))


def _counts_cell(c: tuple[int, int] | None) -> str:
    if c is None:
        return "no particle file"
    acc, tot = c
    pct = f" ({100 * acc / tot:.2f} %)" if tot else ""
    return f"{acc:,} accepted of {tot:,}{pct}"


def render_compare(run_root: Any, a: str = "", b: str = "") -> tuple[int, str]:
    """``(status, HTML)`` for ``GET /compare`` with optional ``a`` and ``b`` run ids."""
    nav = run_page._nav("/compare")
    ids = run_page.list_runs(run_root) if run_root is not None else []
    if not a and not b:
        body = _form(ids) if ids else (
            '<section class="card"><p>No runs recorded yet. Start one on the New run page.'
            "</p></section>")
        return 200, run_page._page("Compare runs", nav, body)
    form = _form(ids, a, b)
    ra, rb = _load(run_root, a), _load(run_root, b)
    if ra is None or rb is None:
        bad = run_page._esc(a if ra is None else b)
        body = form + (f'<section class="card"><p>There is no recorded run called {bad}. '
                       "Pick runs from the lists above.</p></section>")
        return 404, run_page._page("Compare runs", nav, body)
    if a == b:
        body = form + ('<section class="card"><p>Both lists name the same run, so there is '
                       "nothing to compare. Pick two different runs.</p></section>")
        return 200, run_page._page("Compare runs", nav, body)
    ea, eb = run_page._esc(a), run_page._esc(b)
    sa, sb = _settings(ra), _settings(rb)
    if sa is None or sb is None:
        rows = "<tr><td colspan=3>The settings of one run could not be read.</td></tr>"
    else:
        diff = differing_settings(sa, sb)
        rows = "".join(
            f'<tr><td>{run_page._esc(_label(k))} <span class="tech">{run_page._esc(k)}</span>'
            f"</td><td>{_value(x)}</td><td>{_value(y)}</td></tr>" for k, x, y in diff
        ) or "<tr><td colspan=3>The two runs used the same settings.</td></tr>"
    settings = ('<section class="card"><h2>Settings that differ</h2><table class="ftable">'
                f"<thead><tr><th>Setting</th><th>Run A</th><th>Run B</th></tr></thead>"
                f"<tbody>{rows}</tbody></table></section>")
    counts = ('<section class="card"><h2>Particle counts</h2><table class="ftable"><thead><tr>'
              "<th>Run</th><th>Particles</th></tr></thead><tbody>"
              f"<tr><td>A: {ea}</td><td>{_counts_cell(_counts(ra))}</td></tr>"
              f"<tr><td>B: {eb}</td><td>{_counts_cell(_counts(rb))}</td></tr>"
              "</tbody></table></section>")
    if _sd_path(ra) and _sd_path(rb):
        import urllib.parse
        q = f"a={urllib.parse.quote(a)}&amp;b={urllib.parse.quote(b)}"
        fig = ('<div class="plots"><figure><picture><source media="(prefers-color-scheme: dark)"'
               f' srcset="/compare.png?{q}&amp;dark=1"><img alt="Mean size distributions of '
               f'run A and run B" src="/compare.png?{q}"></picture>'
               f'<p class="note"><a href="/compare.png?{q}&amp;download=1" '
               'title="PNG with its settings">Download</a></p>'
               "<figcaption>Mean size distribution of each run</figcaption></figure></div>")
    else:
        fig = "<p>One of the runs has no size-distribution file, so there is no figure.</p>"
    figure = f'<section class="card"><h2>Size distributions</h2>{fig}</section>'
    body = form + settings + counts + figure
    return 200, run_page._page("Compare runs", nav, body)
