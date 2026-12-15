# SPDX-License-Identifier: BSD-3-Clause
"""The GUI's acceptance-settings page for a finished run (``/runs/<id>/levers``).

Each setting the image step's accept/reject chain uses is a control with a plain name; moving
one re-judges every particle (:mod:`arrayprobe.levers`) and the page shows how many particles
each reason now rejects, how many flip between accepted and rejected, and the size distribution
of the accepted particles before and after. The run's own settings come from its processing
stamp. Nothing here changes a run's files.
"""
from __future__ import annotations

import html
import re
import shlex
import urllib.parse
from collections.abc import Mapping
from dataclasses import fields
from pathlib import Path
from typing import Any

import numpy as np

from arrayprobe import levers, provenance

#: The controls, in the order the chain applies them: setting, plain label, kind, range.
CONTROLS: tuple[tuple[str, str, str, tuple[float, float, float] | None], ...] = (
    ("rej_hollow", "Reject particles the hollow test flags", "switch", None),
    ("max_comp_img_ar", "Most elongated a particle may be", "slider", (1.5, 10.0, 0.5)),
    ("max_edge_img_ar", "Most elongated a particle touching the edge may be", "slider",
     (1.5, 10.0, 0.5)),
    ("shadowed_area", "Least share of its box a particle must shadow (%)", "slider",
     (0.0, 60.0, 1.0)),
    ("rej_zero_area", "Reject images with no shadowed area", "switch", None),
)
#: Pixel size by probe, micrometres, for the probes this page knows.
DIODE_UM = {"2DS": 10.0, "HVPS": 150.0, "CIP": 25.0, "PIP": 100.0, "2DC": 25.0, "2DP": 200.0}


def _esc(v: Any) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def run_reject_config(stamp_text: str) -> Any:
    """The reject settings a run used, read from its processing stamp's ``reject=(...)``."""
    from arrayprobe_uiops.reject_core import RejectConfig

    m = re.search(r"reject=\(([^)]*)\)", stamp_text)
    if not m:
        raise ValueError("the run's stamp does not record its reject settings")
    values: dict[str, Any] = {}
    kinds = {f.name: f.type for f in fields(RejectConfig)}
    for part in m.group(1).split(","):
        key, _, raw = part.partition("=")
        key = key.strip()
        if key not in kinds:
            continue
        values[key] = raw.strip() == "True" if raw.strip() in ("True", "False") else float(raw)
    return RejectConfig(**values)


def _proc_and_stamp(record: Mapping[str, Any]) -> tuple[Path, str]:
    out = Path(str(record["out"]))
    for rel in record.get("rejects") or []:
        proc = out / rel
        stamp = provenance.call_path(proc)
        if proc.is_file() and stamp.is_file():
            return proc, stamp.read_text(encoding="utf-8", errors="replace")
    raise FileNotFoundError("this run has no particle file with a processing stamp")


def _diode_um(stamp_text: str) -> float:
    m = re.search(r"probe=(\w+)", stamp_text)
    probe = (m.group(1) if m else "2DS").upper()
    for key, um in DIODE_UM.items():
        if probe.startswith(key):
            return um
    return DIODE_UM["2DS"]


def settings_from_query(base: Any, query: Mapping[str, list[str]]) -> Any:
    """The run's settings with the controls the query moved."""
    changes: dict[str, Any] = {}
    for key, _, kind, rng in CONTROLS:
        if kind == "switch":
            if "submitted" in query:
                changes[key] = query.get(key, [""])[0] == "on"
        elif key in query:
            lo, hi, _ = rng or (0.0, 1e9, 1.0)
            try:
                changes[key] = min(max(float(query[key][0]), lo), hi)
            except ValueError:
                pass
    return levers.with_changes(base, **changes)


def evaluate(record: Mapping[str, Any], query: Mapping[str, list[str]]) -> dict[str, Any]:
    """Re-judge a run's particles under the settings in ``query``.

    Returns the particles, the run's and the chosen settings, the reject codes before and
    after, how many verdicts are approximate, the particles that change, and a refusal
    message (empty when the settings were accepted; the run's settings are used instead
    when they were refused).
    """
    proc, stamp = _proc_and_stamp(record)
    run_cfg = run_reject_config(stamp)
    cfg = settings_from_query(run_cfg, query)
    p = levers.load(proc, _diode_um(stamp))
    try:
        after = levers.rejudge(p, cfg, run_cfg)
        refused = ""
    except ValueError as exc:
        after, refused, cfg = p.code.copy(), str(exc), run_cfg
    return {"particles": p, "run": run_cfg, "cfg": cfg, "before": p.code, "after": after,
            "proc": proc, "approx": 0 if refused else levers.approximate(p, cfg, run_cfg),
            "refused": refused, "flips": levers.flips(p.code, after)}


def _run_edges_um(record: Mapping[str, Any]) -> np.ndarray | None:
    """The run's own size-bin edges in micrometres, read from its first size-distribution
    file the way the results page reads them; None when the run has no such file."""
    from arrayprobe import quicklook

    out = Path(str(record["out"]))
    for rel in record.get("plots") or []:
        path = out / rel
        if not path.is_file():
            continue
        try:
            with quicklook._open(path) as ds:
                mid_var = quicklook._need(ds, "bin_mid")
                mid = quicklook._floats(mid_var)
                factor = quicklook._TO_UM.get(quicklook._units(mid_var).strip().lower())
                edges = quicklook._bin_edges(ds, mid)
        except (OSError, KeyError, ValueError):
            continue
        if factor and edges.size > 1 and np.all(np.isfinite(edges)):
            return edges * factor
    return None


def _edges(p: levers.Particles) -> np.ndarray:
    d = p.diameter_um[p.diameter_um > 0]
    lo = max(float(d.min()) if d.size else 10.0, 1.0)
    hi = max(float(d.max()) if d.size else 1000.0, lo * 2)
    return np.geomspace(lo, hi * 1.0001, 30)


def levers_png(record: Mapping[str, Any], query: Mapping[str, list[str]], dark: bool) -> bytes:
    """Accepted particles per size bin, the run's own verdicts against the changed ones."""
    from arrayprobe import quicklook

    ev = evaluate(record, query)
    p = ev["particles"]
    run_edges = _run_edges_um(record)
    edges = run_edges if run_edges is not None else _edges(p)
    before = levers.accepted_size_counts(p, ev["before"], edges)
    after = levers.accepted_size_counts(p, ev["after"], edges)
    fig, ax = quicklook._figure("accepted particles per size bin; synthetic or real as the run "
                                "is", dark=dark)
    theme = quicklook._THEME[bool(dark)]
    ax.stairs(after, edges, label="these settings", color=theme["line"], linewidth=2.0)
    ax.stairs(before, edges, label="the run's settings", color=theme["muted"], linewidth=1.6,
              linestyle=(0, (4, 3)), zorder=3)
    ax.set_xscale("log")
    ax.set_xlabel("Particle diameter (µm)")
    ax.set_ylabel("Accepted particles")
    ax.legend(frameon=False)
    return quicklook._png(fig)


def stock_values() -> dict[str, Any]:
    """The stock UIOPS value of every control, read from the engine's own defaults."""
    from arrayprobe_uiops.reject_core import RejectConfig

    stock = RejectConfig()
    return {key: getattr(stock, key) for key, _, _, _ in CONTROLS}


def _shown(kind: str, value: Any) -> str:
    return ("on" if value else "off") if kind == "switch" else f"{float(value):g}"


def stock_query(stock: Mapping[str, Any]) -> str:
    """Query string that loads the stock values (a switch is sent only when on)."""
    pairs = [("submitted", "1")]
    for key, _, kind, _ in CONTROLS:
        if kind == "switch":
            if stock[key]:
                pairs.append((key, "on"))
        else:
            pairs.append((key, _shown(kind, stock[key])))
    return urllib.parse.urlencode(pairs)


def differs_from_stock(cfg: Any, stock: Mapping[str, Any]) -> list[str]:
    """One plain phrase per current setting that differs from stock, with both values."""
    out = []
    for key, label, kind, _ in CONTROLS:
        if getattr(cfg, key) != stock[key]:
            out.append(f"{label}: {_shown(kind, getattr(cfg, key))} "
                       f"(stock {_shown(kind, stock[key])})")
    return out


def _control(key: str, label: str, kind: str, rng: Any, cfg: Any, run: Any) -> str:
    value = getattr(cfg, key)
    tech = f'<span class="tech mono"> {_esc(key)}</span>'
    changed = " changed" if value != getattr(run, key) else ""
    if kind == "switch":
        return (f'<label class="lever switch{changed}"><input type="checkbox" name="{key}"'
                f'{" checked" if value else ""}> {_esc(label)}{tech}</label>')
    lo, hi, step = rng
    return (f'<label class="lever{changed}"><span>{_esc(label)}{tech}</span>'
            f'<input type="range" name="{key}" min="{lo}" max="{hi}" step="{step}" '
            f'value="{float(value):g}"><output>{float(value):g}</output></label>')


#: Most gaps drawn in the time-between-particles histogram.
INTARR_MAX_GAPS = 500_000
INTARR_DEFAULT_US = 6.0
INTARR_RANGE_US = (0.1, 1000.0)
_INTARR_GAPS: dict[tuple[str, int], np.ndarray] = {}
_INTARR_PNG: dict[tuple[str, int, float, bool], bytes] = {}
_INTARR_TIME_PNG: dict[tuple, bytes] = {}
_INTARR_SECONDS: dict[tuple[str, int], np.ndarray] = {}


def run_intarr_us(stamp_text: str) -> float:
    """The shattering cut the run's stamp records, in microseconds; 6 when it records none."""
    m = re.search(r"default_int_arr_thresh=([0-9.eE+-]+)", stamp_text)
    if m:
        try:
            v = float(m.group(1)) * 1e6
            if v > 0:
                return v
        except ValueError:
            pass
    return INTARR_DEFAULT_US


def intarr_us_from_query(stamp_text: str, query: Mapping[str, list[str]]) -> float:
    """The cut to show, in microseconds: the query's, clamped, else the run's own."""
    lo, hi = INTARR_RANGE_US
    try:
        v = float(query["intarr_us"][0])
        if np.isfinite(v):
            return min(max(v, lo), hi)
    except (KeyError, ValueError, IndexError):
        pass
    return min(max(run_intarr_us(stamp_text), lo), hi)


def _intarr_gaps(proc: Path) -> np.ndarray:
    """Every ``inter_arrival`` value of the particle file (seconds), read once per file
    version and under the shared reader lock."""
    import netCDF4

    from arrayprobe import run_page

    key = (str(proc), proc.stat().st_mtime_ns)
    hit = _INTARR_GAPS.get(key)
    if hit is not None:
        return hit
    with run_page._quicklook_lock:
        with netCDF4.Dataset(str(proc)) as ds:
            if "inter_arrival" not in ds.variables:
                raise FileNotFoundError("this run's particle file has no time-between-particles "
                                        "values")
            ds.set_auto_mask(False)
            gaps = np.asarray(ds["inter_arrival"][:], dtype=float).ravel()
    _INTARR_GAPS.clear()
    _INTARR_GAPS[key] = gaps
    return gaps


def _intarr_seconds(proc: Path) -> np.ndarray:
    """Every particle's ``Time`` (HHMMSS integers) as seconds of the day, read once per file
    version and under the shared reader lock."""
    import netCDF4

    from arrayprobe import run_page

    key = (str(proc), proc.stat().st_mtime_ns)
    hit = _INTARR_SECONDS.get(key)
    if hit is not None:
        return hit
    with run_page._quicklook_lock:
        with netCDF4.Dataset(str(proc)) as ds:
            if "Time" not in ds.variables:
                raise FileNotFoundError("this run's particle file has no particle times")
            ds.set_auto_mask(False)
            t = np.asarray(ds["Time"][:], dtype=float).ravel()
    sec = (t // 10000) * 3600.0 + ((t // 100) % 100) * 60.0 + (t % 100)
    _INTARR_SECONDS.clear()
    _INTARR_SECONDS[key] = sec
    return sec


def intarr_count(gaps: np.ndarray, cut_us: float) -> tuple[int, int]:
    """(particles whose gap from the previous one is under the cut, particles with a gap),
    counting only finite gaps above zero."""
    g = gaps[np.isfinite(gaps) & (gaps > 0)]
    return int(np.count_nonzero(g < cut_us * 1e-6)), int(g.size)


def intarr_png(record: Mapping[str, Any], cut_us: float, dark: bool = False) -> bytes:
    """The gap histogram with its two-mode fit and the chosen cut drawn; at most
    ``INTARR_MAX_GAPS`` gaps, evenly spaced through the file, are binned."""
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from arrayprobe_uiops.intarr_plots import fit_and_cut_figure

    proc, _ = _proc_and_stamp(record)
    key = (str(proc), proc.stat().st_mtime_ns, round(cut_us, 6), bool(dark))
    hit = _INTARR_PNG.get(key)
    if hit is not None:
        return hit
    gaps = _intarr_gaps(proc)
    shown = gaps
    if gaps.size > INTARR_MAX_GAPS:
        shown = gaps[np.linspace(0, gaps.size - 1, INTARR_MAX_GAPS).round().astype(np.int64)]
    from arrayprobe import quicklook

    with plt.rc_context(quicklook._rc(dark)):
        fig = fit_and_cut_figure(shown, threshold_s=cut_us * 1e-6)
        if shown.size < gaps.size:
            fig.axes[0].text(0.01, 0.02, f"Drawn from {shown.size:,} of {gaps.size:,} gaps, "
                             "evenly spaced through the file",
                             transform=fig.axes[0].transAxes, fontsize=8)
    buf = io.BytesIO()
    # The legend sits outside the axes; "tight" keeps it inside the saved image.
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight",
                facecolor=quicklook._THEME[bool(dark)]["bg"])
    plt.close(fig)
    out = buf.getvalue()
    if len(_INTARR_PNG) > 32:
        _INTARR_PNG.clear()
    _INTARR_PNG[key] = out
    return out


def intarr_time_png(record: Mapping[str, Any], cut_us: float, dark: bool = False) -> bytes:
    """The chosen cut against time through the flight: particles per second and the share of
    short gaps, drawn from every particle of the file."""
    import io

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from arrayprobe_uiops.intarr_plots import cut_over_time_figure

    proc, _ = _proc_and_stamp(record)
    key = (str(proc), proc.stat().st_mtime_ns, round(cut_us, 6), bool(dark))
    hit = _INTARR_TIME_PNG.get(key)
    if hit is not None:
        return hit
    gaps = _intarr_gaps(proc)
    sec = _intarr_seconds(proc)
    if sec.size != gaps.size:
        raise ValueError("the particle times and the gaps differ in length")
    from arrayprobe import quicklook

    with plt.rc_context(quicklook._rc(dark)):
        fig = cut_over_time_figure(gaps, sec, cut_s=cut_us * 1e-6)
    buf = io.BytesIO()
    # The legend sits outside the axes; "tight" keeps it inside the saved image.
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight",
                facecolor=quicklook._THEME[bool(dark)]["bg"])
    plt.close(fig)
    out = buf.getvalue()
    if len(_INTARR_TIME_PNG) > 32:
        _INTARR_TIME_PNG.clear()
    _INTARR_TIME_PNG[key] = out
    return out


def _hidden_pairs(query: Mapping[str, list[str]]) -> str:
    """The query's other settings, carried through the cut form so submitting it keeps them."""
    return "".join(f'<input type="hidden" name="{_esc(k)}" value="{_esc(v[0])}">'
                   for k, v in query.items() if k != "intarr_us" and v)


def _intarr_section(rid: str, record: Mapping[str, Any], query: Mapping[str, list[str]]) -> str:
    """The "Time between particles" card: the cut input, its figure and the count line."""
    try:
        proc, stamp = _proc_and_stamp(record)
        cut = intarr_us_from_query(stamp, query)
        n, m = intarr_count(_intarr_gaps(proc), cut)
    except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
        return (f'<section class="card"><h2>Time between particles</h2><p>{_esc(exc)}</p>'
                "</section>")
    lo, hi = INTARR_RANGE_US
    pct = 100.0 * n / m if m else 0.0
    return (
        '<section class="card" id="intarr"><h2>Time between particles</h2>'
        "<p>Particles that follow the previous one very closely form the short-gap mode. In "
        "cloud it is often fragments of one shattered particle; where few particles arrive "
        "it can also come from the probe, such as a stuck or streaking diode. The cut below "
        "is drawn on the histogram of gaps. Changing it does not change the run's files.</p>"
        '<form id="intarr-form" method="get"><label class="lever"><span>Shattering cut '
        '(µs)<span class="tech mono"> intarr_us</span></span><input type="number" '
        f'name="intarr_us" min="{lo:g}" max="{hi:g}" step="any" value="{cut:g}"></label>'
        f'{_hidden_pairs(query)}</form>'
        f'<p id="intarr-count">With this cut, {n:,} of {m:,} particles ({pct:.2f} %) arrive '
        "sooner after the previous one than the cut. This is a plain count of gaps, before "
        "re-acceptance by size; it is not the number the size distribution would reject.</p>"
        f'<picture><source media="(prefers-color-scheme: dark)" '
        f'srcset="/runs/{rid}/levers_intarr.png?intarr_us={cut:g}&amp;dark=1">'
        f'<img src="/runs/{rid}/levers_intarr.png?intarr_us={cut:g}" alt="Histogram of the '
        'time between particles with the cut marked" width="720"></picture>'
        '<p id="intarr-time-note">The top strip shows particles per second through the flight, '
        "all of them and those left after the cut; the bottom strip shows the share of "
        "particles closer together than the cut, per 10 seconds with at least 50 particles. A "
        "high share where few particles arrive is worth a look, because chance alone gives "
        "almost no gaps that short there.</p>"
        f'<picture><source media="(prefers-color-scheme: dark)" '
        f'srcset="/runs/{rid}/levers_intarr_time.png?intarr_us={cut:g}&amp;dark=1">'
        f'<img src="/runs/{rid}/levers_intarr_time.png?intarr_us={cut:g}" alt="Particles per '
        'second and share of short gaps through the flight for this cut" width="720">'
        '</picture></section>')


def _every_reason_section(ev: Mapping[str, Any]) -> str:
    """Every reason particles fail, from the run's decision record; a pointer when it has
    none."""
    path = levers.decision_record_path(ev["proc"])
    if not path.is_file():
        return ('<section class="card"><h2>Every reason a particle fails</h2><p>This run '
                "has no decision record, so only the first reason is known. Run with the "
                "decision record on to see every test each particle fails."
                '<span class="tech mono"> --decision-record</span></p></section>')
    dec = levers.load_decisions(path)
    if not dec or len(dec["code"]) != len(ev["before"]):
        return ('<section class="card"><h2>Every reason a particle fails</h2><p>The '
                "decision record does not match this particle file, so it is not used."
                "</p></section>")
    rows = "".join(f"<tr><td>{_esc(name)}</td><td>{every:,}</td><td>{first:,}</td></tr>"
                   for name, every, first in levers.every_reason(dec, ev["cfg"]))
    return ('<section class="card"><h2>Every reason a particle fails</h2><p>Each test '
            "judged on its own, with these settings. A particle can fail several; the "
            "engine records only the first.</p><table class=\"ftable\"><thead><tr>"
            "<th>Test</th><th>Particles failing it</th><th>Rejected by it first</th></tr>"
            f"</thead><tbody>{rows}</tbody></table></section>")

#: Most particles shown for each direction of change.
FLIP_SHOWN = 24


def _kept_codes() -> str:
    """The codes the size distribution keeps (the engine's own list), so a kept particle is
    never listed as rejected."""
    from arrayprobe_uiops.sizedist_core import GOOD_REJECT_CODES
    return GOOD_REJECT_CODES


def pick_evenly(indices: np.ndarray, n: int = FLIP_SHOWN) -> np.ndarray:
    """Up to ``n`` of ``indices``, evenly spaced through them, always the same ones."""
    if indices.size <= n:
        return indices
    return indices[np.linspace(0, indices.size - 1, n).round().astype(int)]


def decode_for(proc: Path) -> tuple[Path, str] | None:
    """The decoded raw file beside a run's particle file and the probe it is drawn as; None when
    the file is not there or its name does not say which probe."""
    from arrayprobe import triage_server
    from arrayprobe_uiops.decode_naming import decode_path

    try:
        image = decode_path(proc, assume_engine="3.1.4")
    except ValueError:
        return None
    channel = re.match(r"^proc\..+?\.([^.]+)(?:\.diodecorrected)?\.nc$", proc.name)
    probe = triage_server._CHANNEL_PROBE.get(channel.group(1)) if channel else None
    return (image, probe) if probe and image.is_file() else None


def particle_png(record: Mapping[str, Any], index: int) -> bytes:
    """One particle of the run, cropped to its shadow and enlarged so single pixels show, drawn
    by the same reconstruction the review pages use."""
    import netCDF4

    from arrayprobe import render, triage_server

    proc, _ = _proc_and_stamp(record)
    found = decode_for(proc)
    if found is None:
        raise FileNotFoundError("this run's decoded raw file is not beside its particle file")
    image, probe = found
    with triage_server._NC_LOCK, netCDF4.Dataset(image) as img_ds, netCDF4.Dataset(proc) as pds:
        if not 0 <= index < pds.variables["parent_rec_num"].shape[0]:
            raise ValueError("no such particle")
        c = render.crop_to_content(render.reconstruct_particle_image(img_ds, pds, index,
                                                                      probe=probe))
    return render._png_bytes(c, scale=int(max(1, min(24, 200 // max(c.shape)))))


def _flip_card(rid: str, i: int, ev: Mapping[str, Any], with_image: bool) -> str:
    p = ev["particles"]
    old, new = (levers.REASONS.get(chr(int(ev[k][i])), chr(int(ev[k][i])))
                for k in ("before", "after"))
    length, width = float(p.length[i]), float(p.width[i])
    elong = f"{length / width:.2f}" if width > 0 else "n/a"
    share = (f"{100.0 * float(p.area_px[i]) / (length * width):.0f}%"
             if length * width > 0 else "n/a")
    img = (f'<img src="/runs/{rid}/particle/{i}.png" alt="Particle {i}" loading="lazy">'
           if with_image else "")
    return (f'<figure class="flipcard">{img}<figcaption><strong>{float(p.diameter_um[i]):.0f} '
            f"µm</strong>, elongation {elong}, {share} of its box shadowed<br>"
            f"{_esc(old)} &rarr; {_esc(new)}</figcaption></figure>")


def _flips_section(rid: str, ev: Mapping[str, Any]) -> str:
    """Particles the moved settings newly reject and newly accept, each drawn; nothing when
    no particle changes."""
    fl = ev["flips"]
    if not fl["newly_rejected"].size and not fl["newly_accepted"].size:
        return ""
    with_image = decode_for(ev["proc"]) is not None
    groups = ""
    for key, title in (("newly_rejected", "Newly rejected"), ("newly_accepted", "Newly accepted")):
        idx = fl[key]
        if not idx.size:
            continue
        shown = pick_evenly(idx)
        cards = "".join(_flip_card(rid, int(i), ev, with_image) for i in shown)
        groups += (f"<h3>{title}: {shown.size:,} of {idx.size:,}</h3>"
                   f'<div class="flipgrid">{cards}</div>')
    note = ("" if with_image else "<p>The run's decoded raw file is not beside its particle "
            "file, so the particles are listed without pictures.</p>")
    style = ("<style>.flipgrid{display:grid;grid-template-columns:repeat(auto-fill,"
             "minmax(220px,1fr));gap:12px}.flipcard{margin:0;padding:8px;border:1px solid "
             "var(--line);border-radius:6px}.flipcard img{width:100%;height:200px;"
             "object-fit:contain;image-rendering:pixelated;background:#fff}"
             ".flipcard figcaption{font-size:14px;margin-top:6px}</style>")
    return (f'<section class="card"><h2>Particles that change</h2><p>Evenly spaced through '
            f"those that change, up to {FLIP_SHOWN} each way. Elongation is length over width; "
            f"shadowed share is the shadow's part of the particle's box.</p>{note}{style}"
            f"{groups}</section>")

#: Most particles on one rejected-particles page.
REJECTED_SHOWN = 48
_CODES_CACHE: dict[tuple[str, int, int], np.ndarray] = {}


def _reject_codes(proc: Path) -> np.ndarray:
    """The run's reject code of every particle (the one variable read), kept per (path,
    mtime, size) since a finished run's file does not change."""
    import netCDF4

    from arrayprobe import run_page

    st = proc.stat()
    key = (str(proc), st.st_mtime_ns, st.st_size)
    with run_page._quicklook_lock:
        hit = _CODES_CACHE.get(key)
        if hit is None:
            with netCDF4.Dataset(str(proc)) as ds:
                ds.set_auto_mask(False)
                hit = np.asarray(ds["image_auto_reject"][:]).astype(np.int64).ravel()
            if len(_CODES_CACHE) >= 4:
                _CODES_CACHE.pop(next(iter(_CODES_CACHE)))
            _CODES_CACHE[key] = hit
        return hit


def rejected_links_html(rid: str, rows: list[tuple[str, int, str]]) -> str:
    """One link per rejected reason in ``quicklook.reject_counts`` rows; nothing when the run
    rejected no particle."""
    items = "".join(
        f'<li><a href="/runs/{rid}/rejected/{urllib.parse.quote(code, safe="")}">See particles '
        f"rejected as {_esc(levers.REASONS.get(code, words))}</a> ({n:,})</li>"
        for code, n, words in rows if code not in _kept_codes())
    return f'<ul class="note rejlinks">{items}</ul>' if items else ""


def _rejected_empty(title: str, nav: str, text: str) -> tuple[int, str]:
    from arrayprobe import run_page

    return 404, run_page._page(title, nav, f'<section class="card"><h2>Rejected particles'
                                           f"</h2><p>{text}</p></section>")


def render_rejected(record: Mapping[str, Any], code: str) -> tuple[int, str]:
    """The page of up to ``REJECTED_SHOWN`` particles a run coded ``code``, evenly spaced through
    the file; 404 for a code the run does not hold."""
    import netCDF4

    from arrayprobe import run_page

    rid = _esc(record.get("run_id"))
    nav = run_page._nav(f"/runs/{rid}/results", rid)
    title = f"Rejected particles {rid}"
    try:
        proc, stamp = _proc_and_stamp(record)
        codes = _reject_codes(proc)
    except (FileNotFoundError, ValueError, OSError, KeyError):
        return _rejected_empty(title, nav, "This run has no particle file.")
    idx = (np.flatnonzero(codes == ord(code)) if len(code) == 1 and code not in _kept_codes()
           else np.empty(0, dtype=int))
    if not idx.size:
        return _rejected_empty(title, nav, "This run holds no particles of that kind.")
    reason = levers.REASONS.get(code, f"code {code}")
    shown = pick_evenly(idx, REJECTED_SHOWN)
    with_image = decode_for(proc) is not None
    diode_mm = _diode_um(stamp) / 1000.0
    with run_page._quicklook_lock, netCDF4.Dataset(str(proc)) as ds:
        ds.set_auto_mask(False)
        get = lambda name: np.asarray(ds[name][shown]).astype(float)  # noqa: E731
        length, width, area = get("image_length"), get("image_width"), get("image_area")
    cards = ""
    for k, i in enumerate(shown.tolist()):
        length_k, width_k = float(length[k]), float(width[k])
        elong = f"{length_k / width_k:.2f}" if width_k > 0 else "n/a"
        px = float(np.rint(area[k] / diode_mm ** 2))
        share = f"{100.0 * px / (length_k * width_k):.0f}%" if length_k * width_k > 0 else "n/a"
        img = (f'<img src="/runs/{rid}/particle/{i}.png" alt="Particle {i}" loading="lazy">'
               if with_image else "")
        cards += (f'<figure class="flipcard">{img}<figcaption><strong>{length_k:.0f} px long'
                  f"</strong>, elongation {elong}, {share} of its box shadowed</figcaption>"
                  "</figure>")
    note = ("" if with_image else "<p>The run's decoded raw file is not beside its particle "
            "file, so only the count is shown, with no pictures.</p>")
    style = ("<style>.flipgrid{display:grid;grid-template-columns:repeat(auto-fill,"
             "minmax(220px,1fr));gap:12px}.flipcard{margin:0;padding:8px;border:1px solid "
             "var(--line);border-radius:6px}.flipcard img{width:100%;height:200px;"
             "object-fit:contain;image-rendering:pixelated;background:#fff}"
             ".flipcard figcaption{font-size:14px;margin-top:6px}</style>")
    grid = f'<div class="flipgrid">{cards}</div>' if with_image else ""
    body = (f'<section class="card"><h2>Rejected as {_esc(reason)}</h2><p>{idx.size:,} '
            f"particles of {codes.size:,}. Showing {shown.size:,}, evenly spaced through the "
            "file. Elongation is length over width; shadowed share is the shadow's part of "
            f"the particle's box.</p>{note}{style}{grid}"
            f'<p><a href="/runs/{rid}/results">Back to the results</a></p></section>')
    return 200, run_page._page(title, nav, body)


#: Widest window the particle page opens, in seconds.
WINDOW_MAX_S = 3600
_TIMES_CACHE: dict[tuple[str, int, int], np.ndarray] = {}


def _particle_seconds(proc: Path) -> np.ndarray:
    """Seconds of the day (running past 86,400 after midnight) of every particle, from the
    file's ``Time`` (HHMMSS, one-second resolution: the second each particle's record
    belongs to, the variable triage places particles by; ``particle_time`` is written as
    zeros by the 2D-S reader); cached like the codes."""
    import netCDF4

    from arrayprobe import quicklook, run_page

    st = proc.stat()
    key = (str(proc), st.st_mtime_ns, st.st_size)
    with run_page._quicklook_lock:
        hit = _TIMES_CACHE.get(key)
        if hit is None:
            with netCDF4.Dataset(str(proc)) as ds:
                ds.set_auto_mask(False)
                raw = np.asarray(ds["Time"][:]).astype(np.int64).ravel()
            secs = quicklook._seconds(raw).astype(np.float64)
            if secs.size:
                secs = secs + 86400 * np.concatenate(([0], np.cumsum(np.diff(secs) < -43200)))
            hit = secs
            if len(_TIMES_CACHE) >= 4:
                _TIMES_CACHE.pop(next(iter(_TIMES_CACHE)))
            _TIMES_CACHE[key] = hit
        return hit


def _clock(s: float) -> str:
    s = int(s) % 86400
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _window_message(status: int, title: str, nav: str, rid: str, text: str) -> tuple[int, str]:
    from arrayprobe import run_page

    return status, run_page._page(
        title, nav, f'<section class="card"><h2>Particles in a time window</h2><p>{text}</p>'
                    f'<p><a href="/runs/{rid}/results">Back to the results</a></p></section>')


WINDOW_MIN_PX = 4


def render_window(record: Mapping[str, Any], start: str, end: str) -> tuple[int, str]:
    """The page of up to ``REJECTED_SHOWN`` particles recorded between two seconds of the day,
    evenly spaced, with the count and the kept/rejected split."""
    import netCDF4

    from arrayprobe import run_page

    rid = _esc(record.get("run_id"))
    nav = run_page._nav(f"/runs/{rid}/results", rid)
    title = f"Particles in a time window {rid}"
    try:
        lo, hi = float(start), float(end)
    except ValueError:
        return _window_message(400, title, nav, rid, "Pick a window on the time series first.")
    if not (np.isfinite(lo) and np.isfinite(hi)) or hi < lo:
        return _window_message(400, title, nav, rid, "That window is not valid; pick it again.")
    if hi - lo > WINDOW_MAX_S:
        return _window_message(200, title, nav, rid,
                               "That window is too long: pick a window of an hour or less.")
    try:
        proc, stamp = _proc_and_stamp(record)
        secs = _particle_seconds(proc)
        codes = _reject_codes(proc)
    except (FileNotFoundError, ValueError, OSError, KeyError, IndexError):
        return _window_message(404, title, nav, rid, "This run has no particle times to search.")
    idx = np.flatnonzero((secs >= lo) & (secs <= hi))
    span = f"{_clock(lo)} to {_clock(hi)}"
    if not idx.size:
        return _window_message(200, title, nav, rid,
                               f"No particles were recorded from {span}.")
    kept = int(np.isin(codes[idx], [ord(c) for c in _kept_codes()]).sum())
    with_image = decode_for(proc) is not None
    diode_mm = _diode_um(stamp) / 1000.0
    with run_page._quicklook_lock, netCDF4.Dataset(str(proc)) as ds:
        ds.set_auto_mask(False)
        # Most particles in a busy window are one or two pixels, too small to show a shape:
        # pick from the larger ones when there are enough of them, and say so.
        lengths = np.asarray(ds["image_length"][idx]).astype(float)
        large = idx[lengths >= WINDOW_MIN_PX]
        pool = large if large.size >= REJECTED_SHOWN else idx
        shown = pick_evenly(pool, REJECTED_SHOWN)
        get = lambda name: np.asarray(ds[name][shown]).astype(float)  # noqa: E731
        length, width, area = get("image_length"), get("image_width"), get("image_area")
    cards = ""
    for k, i in enumerate(shown.tolist()):
        length_k, width_k = float(length[k]), float(width[k])
        elong = f"{length_k / width_k:.2f}" if width_k > 0 else "n/a"
        px = float(np.rint(area[k] / diode_mm ** 2))
        share = f"{100.0 * px / (length_k * width_k):.0f}%" if length_k * width_k > 0 else "n/a"
        code = chr(int(codes[i]))
        reason = levers.REASONS.get(code, f"code {code}")
        img = (f'<img src="/runs/{rid}/particle/{i}.png" alt="Particle {i}" loading="lazy">'
               if with_image else "")
        cards += (f'<figure class="flipcard">{img}<figcaption><strong>{length_k:.0f} px long'
                  f"</strong>, elongation {elong}, {share} of its box shadowed<br>"
                  f"{_esc(_clock(secs[i]))}: {_esc(reason)}</figcaption></figure>")
    note = ("" if with_image else "<p>The run's decoded raw file is not beside its particle "
            "file, so only the count is shown, with no pictures.</p>")
    style = ("<style>.flipgrid{display:grid;grid-template-columns:repeat(auto-fill,"
             "minmax(220px,1fr));gap:12px}.flipcard{margin:0;padding:8px;border:1px solid "
             "var(--line);border-radius:6px}.flipcard img{width:100%;height:200px;"
             "object-fit:contain;image-rendering:pixelated;background:#fff}"
             ".flipcard figcaption{font-size:14px;margin-top:6px}</style>")
    grid = f'<div class="flipgrid">{cards}</div>' if with_image else ""
    body = (f'<section class="card"><h2>Particles from {span}</h2><p>{idx.size:,} particles: '
            f"{kept:,} kept, {idx.size - kept:,} rejected. Showing {shown.size:,}, evenly spaced "
            "through the window" + (f", from the {pool.size:,} at least {WINDOW_MIN_PX} pixels "
                                    "long (smaller ones are too small to show a shape)"
                                    if pool is large and large.size < idx.size else "")
            + ". Elongation is length over width; shadowed share is the "
            f"shadow's part of the particle's box.</p>{note}{style}{grid}"
            f'<p><a href="/runs/{rid}/results">Back to the results</a></p></section>')
    return 200, run_page._page(title, nav, body)


STEP_ORDER = (("decode", "Decoding the raw file"), ("image", "Image processing"),
              ("size distribution", "Size distribution"), ("output", "Output files"))
RERUN_NOTE = {
    "b": "re-runs the size distribution from the particle file (about a minute)",
    "c": "re-runs image processing",
    "d": "needs a full re-run",
}


def option_catalogue() -> list[dict[str, Any]]:
    """The yes/no and number options that need a re-run, from the JSON shipped in the package."""
    import json
    from importlib import resources

    text = (resources.files("arrayprobe") / "data" / "settings_catalogue.json").read_text(
        encoding="utf-8")
    return list(json.loads(text))


def _stamp_value(stamp_text: str, key: str) -> str | None:
    names = {key, key.rsplit(".", 1)[-1], key.removesuffix("_fix")}
    for name in names:
        m = re.search(r"(?<![\w.])" + re.escape(name) + r"=([^\s,)]+)", stamp_text)
        if m:
            return m.group(1).split(":")[0]
    return None


def _as_switch(raw: str | None) -> bool | None:
    if raw is None:
        return None
    low = raw.strip().lower()
    if low in ("on", "true", "1"):
        return True
    if low in ("off", "false", "0"):
        return False
    return None


def _default_switch(text: str) -> bool | None:
    low = text.strip().lower()
    return True if low.startswith("on") else False if low.startswith("off") else None


def _default_number(text: str) -> str:
    m = re.match(r"\s*(-?\d+(?:\.\d+)?(?:e-?\d+)?)", text)
    return m.group(1) if m else ""


def option_rows(stamp_text: str, query: Mapping[str, list[str]]) -> list[dict[str, Any]]:
    """Each option with the run's value, the value asked for and whether that changes it."""
    submitted = bool(query.get("opt_submitted"))
    rows = []
    for item in option_catalogue():
        key = item["key"]
        qn = "opt_" + key.replace(".", "_")
        raw = _stamp_value(stamp_text, key)
        is_switch = item["type"].startswith("switch")
        cur: bool | str | None  # a switch's bool, or a number's text
        want: bool | str
        if is_switch:
            cur = _as_switch(raw)
            from_stamp = cur is not None
            if cur is None:
                cur = _default_switch(item["default"])
            want = (qn in query) if submitted else bool(cur)
            changed = submitted and want != bool(cur)
        else:
            from_stamp = raw is not None
            cur = raw if raw is not None else _default_number(item["default"])
            want = (query.get(qn) or [""])[0].strip() if submitted else cur
            changed = submitted and want != "" and want != cur
        rows.append({**item, "qn": qn, "current": cur, "from_stamp": from_stamp,
                     "want": want, "changed": bool(changed), "is_switch": is_switch})
    return rows


def option_flags(rows: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """The command-line words for the changed options, and the changed ones with no flag."""
    words: list[str] = []
    noflag: list[str] = []
    for r in rows:
        if not r["changed"]:
            continue
        if not r["flag"]:
            noflag.append(r["label"])
        elif not r["is_switch"]:
            words += [r["flag"], str(r["want"])]
        elif r["onoff"]:
            words += [r["flag"], "on" if r["want"] else "off"]
        elif r["want"]:
            words.append(r["flag"])
        else:
            noflag.append(r["label"])
    return words, noflag


def run_command(record: Mapping[str, Any]) -> list[str]:
    """The run's own command, as the run record stores it, without the Python interpreter."""
    argv = [str(a) for a in record.get("argv") or []]
    if "-m" in argv and argv.index("-m") + 1 < len(argv) and (
            argv[argv.index("-m") + 1] == "arrayprobe"):
        return ["arrayprobe", *argv[argv.index("-m") + 2:]]
    return argv or ["arrayprobe", "run", str(record.get("toml") or "run.toml")]


def _option_row_html(r: Mapping[str, Any]) -> str:
    note = RERUN_NOTE[r["rerun"]]
    mark = "" if r["from_stamp"] else ' <span class="hint">default</span>'
    if r["is_switch"]:
        box = (f'<input type="checkbox" name="{_esc(r["qn"])}" value="1"'
               f'{" checked" if r["want"] else ""}>')
        cur = {True: "on", False: "off", None: "not set"}[r["current"]]
    else:
        box = (f'<input type="number" step="any" name="{_esc(r["qn"])}" '
               f'value="{_esc(r["want"])}" placeholder="not set">')
        cur = r["current"] or "not set"
    return (f'<tr data-option="{_esc(r["key"])}"><td>{_esc(r["label"])}<br>'
            f'<span class="hint">{_esc(r["description"])}</span></td>'
            f"<td>{_esc(cur)}{mark}</td><td>{box}</td>"
            f"<td>Changing it {_esc(note)}.</td></tr>")


def _options_section(rid: str, record: Mapping[str, Any], stamp_text: str,
                     query: Mapping[str, list[str]]) -> str:
    rows = option_rows(stamp_text, query)
    groups = ""
    for step, title in STEP_ORDER:
        mine = [r for r in rows if r["step"] == step]
        if not mine:
            continue
        groups += (f'<h3>{_esc(title)}</h3><table class="ftable"><thead><tr><th>Option</th>'
                   f"<th>This run</th><th>New run</th><th>What changing it needs</th></tr>"
                   f"</thead><tbody>{''.join(_option_row_html(r) for r in mine)}</tbody></table>")
    words, noflag = option_flags(rows)
    cmd = " ".join(shlex.quote(w) if re.search(r"\s", w) else w
                   for w in [*run_command(record), *words])
    extra = (f'<p class="hint">No command-line flag exists for: {_esc(", ".join(noflag))}. '
             "Set these in the run's configuration file.</p>" if noflag else "")
    return (f'<section class="card" id="options"><h2>Corrections and options</h2>'
            f"<p>Choose options for a new run. Nothing here starts a run or changes this "
            f"run's files; it only builds the command.</p>"
            f'<form method="get" action="/runs/{rid}/levers#options">'
            f'<input type="hidden" name="opt_submitted" value="1">{groups}'
            f'<p><button type="submit" class="button">Build the command</button></p></form>'
            f'<h3>Command for a new run with these choices</h3>'
            f'<pre class="mono" id="option-command">{_esc(cmd)}</pre>{extra}</section>')


def render_levers(record: Mapping[str, Any], query: Mapping[str, list[str]]) -> tuple[int, str]:
    """The acceptance-settings page for one run: an HTTP status and the page's HTML (404 when
    the run has no particle file to re-judge)."""
    from arrayprobe import run_page

    rid = _esc(record.get("run_id"))
    nav = run_page._nav(f"/runs/{rid}/levers", rid)
    try:
        ev = evaluate(record, query)
    except (FileNotFoundError, ValueError, OSError, KeyError) as exc:
        body = (f'<section class="card"><h2>Acceptance settings</h2><p>{_esc(exc)}</p>'
                f"</section>")
        return 404, run_page._page(f"Settings {rid}", nav, body)
    before, after = ev["before"], ev["after"]
    nb, na = levers.counts(before), levers.counts(after)
    reasons = sorted(set(nb) | set(na), key=lambda c: (c != "0", c))
    rows = "".join(
        f'<tr><td title="code {_esc(c)}">{_esc(levers.REASONS.get(c, c))}'
        f'<span class="tech mono"> {_esc(c)}</span></td>'
        f"<td>{nb.get(c, 0):,}</td><td>{na.get(c, 0):,}</td></tr>" for c in reasons)
    total = int(before.size)
    acc_b, acc_a = nb.get("0", 0), na.get("0", 0)
    fl = ev["flips"]
    controls = "".join(_control(k, lab, kind, rng, ev["cfg"], ev["run"])
                       for k, lab, kind, rng in CONTROLS)
    q = urllib.parse.urlencode({k: v[0] for k, v in query.items()})
    stock = stock_values()
    diffs = differs_from_stock(ev["cfg"], stock)
    differs = ('<p class="hint" id="differs-from-stock">Differs from stock UIOOPS: '
               + (_esc("; ".join(diffs)) if diffs else "nothing, these are the stock settings")
               + "</p>")
    intarr_hidden = (f'<input type="hidden" name="intarr_us" '
                     f'value="{_esc(query["intarr_us"][0])}">'
                     if query.get("intarr_us") else "")
    refused = (f'<p class="verdict" data-kind="fail">{_esc(ev["refused"])}</p>'
               if ev["refused"] else "")
    if ev["approx"] and not levers.decision_record_path(ev["proc"]).is_file():
        refused += (f'<p class="hint">{ev["approx"]:,} of these verdicts are approximate: '
                    "those particles touch the edge of the array, and the particle file keeps "
                    "an edge-corrected area rather than the shadowed count the test used. A run "
                    "with the decision record on makes them exact.</p>")
    body = (
        f'<section class="card"><h2>Acceptance settings</h2>'
        f"<p>Move a setting to see which particles it keeps or rejects. The run's own files "
        f"do not change.</p>{refused}"
        f'<form id="levers" method="get" class="levers"><input type="hidden" name="submitted" '
        f'value="1">{controls}{intarr_hidden}'
        f'<a class="button" href="/runs/{rid}/levers">Reset to the run\'s '
        f'settings</a> <a class="button" id="stock-settings" href="/runs/{rid}/levers?'
        f'{_esc(stock_query(stock))}">Stock UIOOPS settings</a></form>{differs}</section>'
        f'<section class="tiles"><div class="tile">Accepted <strong>{acc_a:,} of {total:,}'
        f'</strong></div><div class="tile">Newly rejected <strong>'
        f'{fl["newly_rejected"].size:,}</strong></div><div class="tile">Newly accepted <strong>'
        f'{fl["newly_accepted"].size:,}</strong></div><div class="tile">Run\'s settings accepted'
        f" <strong>{acc_b:,}</strong></div></section>"
        f'<section class="card"><h2>Size distribution of accepted particles</h2><picture>'
        f'<source media="(prefers-color-scheme: dark)" srcset="/runs/{rid}/levers.png?{q}'
        f'&amp;dark=1"><img src="/runs/{rid}/levers.png?{q}" alt="Accepted particles per size '
        f'bin, the run\'s settings against these settings" width="720"></picture>'
        f'<p class="note"><a href="/runs/{rid}/levers.png?{q}&amp;download=1" '
        f'title="PNG with its settings">Download</a></p></section>'
        f'<section class="card"><h2>Particles by reason</h2>'
        f'<div style="overflow-x:auto"><table class="ftable" style="overflow-wrap:anywhere">'
        f"<thead><tr><th>Reason</th><th>Run's settings</th><th>These settings</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div></section>")
    body += _intarr_section(rid, record, query)
    body += _flips_section(rid, ev)
    body += _every_reason_section(ev)
    try:
        stamp_text = _proc_and_stamp(record)[1]
    except (FileNotFoundError, OSError):
        stamp_text = ""
    body += _options_section(rid, record, stamp_text, query)
    script = ("document.querySelectorAll('#levers input').forEach(function (i) {"
              "  i.addEventListener('input', function () {"
              "    var o = i.parentElement.querySelector('output'); if (o) o.value = i.value; });"
              "  i.addEventListener('change', function () { i.form.submit(); }); });")
    return 200, run_page._page(f"Settings {rid}", nav, body, script)
