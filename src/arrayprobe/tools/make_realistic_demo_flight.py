# SPDX-License-Identifier: BSD-3-Clause
"""Build a realistic-looking SYNTHETIC raw ``.2DS`` flight (not a measurement).

The flight is synthetic: every particle is drawn from the invented, documented
parameters below with a seeded :func:`numpy.random.default_rng`, and nothing is
taken from any campaign. It looks like a short 2D-S cloud pass -- clear air,
two cloud passes with soft edges and sub-cloud structure, a drizzle mode, a
haze floor, non-round shapes above 60 um and occasional shattering-like
bursts -- so that a new user sees a size distribution with a familiar shape.
It shows that the processing chain runs; it is not data.

The raw file uses the same SPEC record writer as :mod:`make_demo_flight`, and
:func:`write_realistic_aircraft` writes the matching synthetic aircraft file
(Time, TAS) at :func:`make_demo_flight.demo_aircraft_path`, labelled SYNTHETIC
in its global attributes.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from arrayprobe.tools.make_demo_flight import (
    N_DIODES,
    _hk_words,
    _record_header,
    _runs_from_image,
    image_packet,
    raw_file,
)
from arrayprobe_uiops import spec_core as spec

__all__ = ["build_realistic_demo_flight", "write_realistic_aircraft"]

#: Flight segments: (kind, duration_s), joined by tanh edges of width EDGE_S.
SEGMENTS = (("clear", 10), ("cloud", 42), ("clear", 12), ("cloud", 36), ("clear", 10))
#: Edge e-folding width (s) of the tanh cloud edges.
EDGE_S = 3.0
#: In-cloud mean particle rate (per second); clear-air background rate.
CLOUD_RATE, CLEAR_RATE = 220.0, 0.0
#: Haze floor everywhere: HAZE_RATE/s, D ~ gamma(HAZE_K) with mean HAZE_MEAN_UM.
HAZE_RATE, HAZE_K, HAZE_MEAN_UM = 4.0, 4.0, 22.0
#: Drizzle mode: D ~ gamma(DRZ_K, DRZ_SCALE_UM), tail slope 1/scale = 10 mm^-1;
#: rate DRZ_RATE/s x cloud weight x AR(1) multiplier^DRZ_POW x per-pass factor.
DRZ_K, DRZ_SCALE_UM, DRZ_RATE, DRZ_POW, DRZ_PASS = 1.1, 70.0, 60.0, 2.0, (0.6, 1.4)
#: AR(1) log-multiplier on the per-second rate: e-folding AR_TAU_S s, sd AR_SD.
AR_TAU_S, AR_SD = 4.0, 0.15
#: Gamma shape mu; the mean diameter (um) evolves linearly along the flight.
GAMMA_MU, MEAN_D_START, MEAN_D_END = 2.0, 17.0, 26.0
D_MIN_UM, D_MAX_UM, PIXEL_UM = 8.0, 2000.0, 10.0
#: Shape mix above 60 um (round, oblate/elliptical, column, irregular aggregate).
SHAPE_P = {"round": 0.7, "oblate": 0.2, "column": 0.03, "aggregate": 0.07}
#: Probability of a shattering-like burst per in-cloud second; burst size range.
BURST_P, BURST_N = 0.08, (4, 12)
TAS_MPS = 130.0
#: Particle clock counts per second: one count is one pixel's transit at TAS.
COUNTS_PER_S = TAS_MPS / (PIXEL_UM * 1e-6)
#: Supersampling per pixel; a pixel is shadowed when >= OCCLUSION of it is covered.
SUPER, OCCLUSION = 4, 0.5
#: Clock counts between the particles of a shattering-like burst.
GAP_BURST = 20


def _profile(n, rng):
    """In-cloud weight per second: tanh edges times sub-cloud structure."""
    t = np.arange(n, dtype=float)
    w = np.zeros(n)
    t0 = 0
    for kind, dur in SEGMENTS:
        if kind == "cloud":
            w += 0.5 * (np.tanh((t - t0) / EDGE_S) - np.tanh((t - t0 - dur) / EDGE_S))
        t0 += dur
    s = np.ones(n)
    for per in (31.0, 13.0, 7.0):
        s += 0.12 * rng.uniform(0.6, 1.4) * np.sin(2 * np.pi * t / per + rng.uniform(0, 6.3))
    walk = np.convolve(rng.normal(0, 1, n + 10), np.ones(5) / 5, mode="same")[5:n + 5]
    s *= np.exp(0.15 * walk)
    return np.clip(w, 0, 1) * np.clip(s, 0.3, 1.6)


def _shape_image(rng, d_px, kind, centre):
    """Rasterise a continuous shape with a sub-pixel centre; shadow at 50 % occlusion."""
    d = max(0.9, float(d_px))
    if kind == "round":
        a, b, ang = d / 2, d / 2, 0.0
    elif kind == "oblate":
        a, b, ang = d / 2, d / 2 * rng.uniform(0.6, 0.85), rng.uniform(0, np.pi)
    elif kind == "column":
        a, b, ang = d / 2, max(0.6, d / 2 * rng.uniform(0.15, 0.35)), rng.uniform(0, np.pi)
    else:
        a = b = d / 2
        ang = 0.0
    n_s = int(np.ceil(2 * max(a, b))) + 3
    lo = int(max(0, np.floor(centre - max(a, b) - 2)))
    hi = int(min(N_DIODES, np.ceil(centre + max(a, b) + 3)))
    off = (np.arange(SUPER) + 0.5) / SUPER - 0.5
    ys = (np.arange(n_s)[:, None] + off[None, :]).ravel()
    xs = (np.arange(lo, hi)[:, None] + off[None, :]).ravel()
    yy, xx = np.meshgrid(ys, xs, indexing="ij")
    cy = (n_s - 1) / 2 + rng.uniform(-0.5, 0.5)
    if kind == "aggregate":
        sub = np.zeros(yy.shape, bool)
        for _ in range(rng.integers(3, 7)):
            r = d / 2 * rng.uniform(0.25, 0.5)
            oy, ox = rng.uniform(-d / 4, d / 4, 2)
            sub |= (yy - cy - oy) ** 2 + (xx - centre - ox) ** 2 <= r * r
    else:
        dy, dx = yy - cy, xx - centre
        u = dx * np.cos(ang) + dy * np.sin(ang)
        v = -dx * np.sin(ang) + dy * np.cos(ang)
        if kind == "column":
            sub = (np.abs(u) <= a) & (np.abs(v) <= b)
        else:
            sub = (u / a) ** 2 + (v / b) ** 2 <= 1.0
    cov = sub.reshape(n_s, SUPER, hi - lo, SUPER).mean(axis=(1, 3))
    img = np.zeros((n_s, N_DIODES), bool)
    img[:, lo:hi] = cov >= OCCLUSION
    rows = np.flatnonzero(img.any(axis=1))
    if rows.size == 0:
        j = int(np.argmax(cov.max(axis=0)))
        i = int(np.argmax(cov[:, j]))
        img[i, lo + j] = True
        rows = np.array([i])
    return img[rows[0]:rows[-1] + 1]


def build_realistic_demo_flight(path, n_seconds: int = 110, seed: int = 20261212,
                                start_hour: int = 6, start_minute: int = 0,
                                *, return_truth: bool = False) -> tuple[Path, dict]:
    """Write a realistic-looking synthetic raw ``.2DS`` file at ``path``.

    Returns ``(path, stats)``. ``stats`` counts the particles written, the
    shattering-like bursts and the particles touching an end diode. With
    ``return_truth=True`` it also carries ``"true_d_um"``: one array per second
    of the synthetic diameters (um) drawn before rasterisation. The output is a
    pure function of the arguments (no module state).
    """
    rng = np.random.default_rng(seed)
    truth: list = []
    w = _profile(n_seconds, rng)
    rate = CLEAR_RATE + (CLOUD_RATE - CLEAR_RATE) * w
    mean_d = np.linspace(MEAN_D_START, MEAN_D_END, n_seconds)
    phi = np.exp(-1.0 / AR_TAU_S)
    x = np.zeros(n_seconds)
    x[0] = rng.normal(0, AR_SD)
    for i in range(1, n_seconds):
        x[i] = phi * x[i - 1] + np.sqrt(1 - phi * phi) * AR_SD * rng.normal()
    mult = np.exp(x - AR_SD ** 2 / 2)
    pass_f = np.zeros(n_seconds)
    t0, k = 0, 0
    for kind, dur in SEGMENTS:
        if kind == "cloud":
            pass_f[max(0, t0 - 6):t0 + dur + 6] = DRZ_PASS[k]
            k += 1
        t0 += dur
    kinds, probs = list(SHAPE_P), np.array(list(SHAPE_P.values()))
    cap = spec.RECORD_WORDS - spec.HEADER_WORDS
    records, t_clock, k_pkt = [], 0x0100_0000, 0
    stats: dict = {"particles": 0, "bursts": 0, "edge": 0}
    for sec in range(n_seconds):
        tod = start_hour * 3600 + start_minute * 60 + sec
        hdr = _record_header(tod // 3600, tod % 3600 // 60, tod % 60)
        n = rng.poisson(rate[sec] * mult[sec])
        # gamma: mean = (mu+1)/lambda, so scale = mean/(mu+1)
        d = rng.gamma(GAMMA_MU + 1, mean_d[sec] / (GAMMA_MU + 1), size=n)
        npr = rng.poisson(DRZ_RATE * min(w[sec], 1.0) * mult[sec] ** DRZ_POW * pass_f[sec])
        d = np.concatenate([d, rng.gamma(DRZ_K, DRZ_SCALE_UM, size=npr)])
        d = np.concatenate([d, rng.gamma(HAZE_K, HAZE_MEAN_UM / HAZE_K,
                                         size=rng.poisson(HAZE_RATE))])
        d = d[(d >= D_MIN_UM) & (d <= D_MAX_UM)]
        truth.append(d)
        times = np.sort(rng.uniform(0, COUNTS_PER_S * 0.98, size=d.size)).astype(np.int64)
        parts = list(zip(times, d, strict=True))
        if w[sec] > 0.5 and rng.random() < BURST_P:
            stats["bursts"] += 1
            tb = int(rng.uniform(0, COUNTS_PER_S * 0.9))
            for j in range(rng.integers(*BURST_N)):
                parts.append((tb + j * GAP_BURST, rng.uniform(20, 60)))
            parts.sort()
        payload: list = []
        base = t_clock
        for t_rel, d_um in parts:
            kind = "round" if d_um < 60 else kinds[rng.choice(len(kinds), p=probs)]
            centre = rng.uniform(-0.5, N_DIODES - 0.5)
            img = _shape_image(rng, d_um / PIXEL_UM, kind, centre)
            if img[:, 0].any() or img[:, -1].any():
                stats["edge"] += 1
            runs = _runs_from_image(img)
            pkt = image_packet(runs, img.shape[0], channel="H", pc=(7 + k_pkt) & 0xFFFF,
                               t_particle=int(base + t_rel) & 0xFFFFFFFF)
            if len(payload) + len(pkt) > cap:
                records.append((hdr, payload))
                payload = []
            if len(pkt) > cap:
                continue
            payload.extend(pkt)
            k_pkt += 1
            stats["particles"] += 1
        if payload:
            records.append((hdr, payload))
        records.append((hdr, _hk_words(TAS_MPS, tod)))
        t_clock += int(COUNTS_PER_S)
    raw_file(str(path), records)
    if return_truth:
        stats["true_d_um"] = truth
    return Path(path), stats


def write_realistic_aircraft(raw_path, n_seconds: int = 110, start_hour: int = 6,
                             start_minute: int = 0, margin_s: int = 10,
                             seed: int = 20261212) -> Path:
    """Write the synthetic aircraft file (Time, TAS) beside ``raw_path``.

    It covers the flight plus ``margin_s`` seconds either side, with TAS a slow
    random walk about :data:`TAS_MPS`, and its global attributes say it is
    synthetic.
    """
    from arrayprobe.tools.make_demo_flight import demo_aircraft_path
    from arrayprobe.tools.make_tas_file import write_tas_file
    rng = np.random.default_rng(seed + 1)
    t0 = start_hour * 3600 + start_minute * 60 - margin_s
    n = n_seconds + 2 * margin_s
    tod = [(t0 + i) % 86400 for i in range(n)]
    hhmmss = [float((s // 3600) * 10000 + (s % 3600 // 60) * 100 + s % 60) for s in tod]
    tas = list(np.round(TAS_MPS + np.cumsum(rng.normal(0, 0.05, n)) + rng.normal(0, 0.2, n), 2))
    return write_tas_file(demo_aircraft_path(raw_path), hhmmss, tas, provenance={
        "source": ("SYNTHETIC realistic demo flight written by "
                   f"arrayprobe.tools.make_realistic_demo_flight (seed={seed}); "
                   "not a measurement"),
        "synthetic": "yes",
    })
