# SPDX-License-Identifier: BSD-3-Clause
"""Re-judge the particles of a finished run under changed acceptance settings.

The engine's image step gives each particle a reject code from an ordered chain of tests
(``arrayprobe_uiops.reject.calculate_reject_unified``): zero area, aspect ratio, aspect ratio
for a particle touching the array edge, shadowed fraction of the bounding box, the hollow test.
Every value those tests read is in the particle file, except two: the chain's shadowed fraction
(the file's ``percent_shadow_area`` is overwritten with another ratio when written, so it is
recomputed here from the area in pixels), and the hollow analysis, which needs the image. So:

* tests 3-6 are re-run from the stored values, for any setting;
* the hollow switch can be turned off (a particle the hollow test rejected is then accepted, as
  the chain would accept it after test 6) and back on to the run's own verdicts; turning it on
  for a run made without it needs the images and is refused here;
* codes the chain sets before test 3 (the whole image shadowed, a split image) are kept.

At the run's own settings, :func:`rejudge` returns the stored codes exactly; the test suite holds
it to that on the demo flight. Nothing here changes a file.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

import numpy as np

ACCEPTED = ord("0")
#: Codes the chain sets before any setting the levers move; re-judging keeps them.
FIXED_CODES = {ord("A"), ord("s")}
#: Codes the hollow branch writes.
HOLLOW_CODES = {ord("h"), ord("H")}
#: The written edge flag is ``touching_edge - '0'``: 't' (116) - 48.
TOUCHING = ord("t") - ord("0")

#: Plain names for the reject codes, for a reader new to the method.
REASONS = {
    "0": "accepted",
    "a": "too elongated",
    "t": "touches the array edge and is elongated",
    "p": "too little of its box is shadowed",
    "z": "no shadowed area",
    "h": "hollow, no measurable hole",
    "H": "hollow, with a hole (size corrected)",
    "A": "nearly the whole image is shadowed",
    "s": "split image (dark, light, dark again)",
}


@dataclass(frozen=True)
class Particles:
    """The stored values the chain read, one entry per particle."""

    code: np.ndarray          # image_auto_reject (character codes)
    length: np.ndarray        # image_length, pixels
    width: np.ndarray         # image_width, pixels
    area_px: np.ndarray       # shadowed pixels
    touching: np.ndarray      # True where the particle touches the array edge
    diameter_um: np.ndarray   # image_diam_minR, micrometres
    #: True where image_area is the raw shadowed count the chain judged; False where the
    #: image step wrote an edge-corrected area (touching, centre inside: imgProc_sm.m:1265-1269)
    area_exact: np.ndarray | None = None


def load(proc_path: str | Path, diode_um: float) -> Particles:
    """Read a particle file (``proc.*.nc``). ``diode_um`` is the probe's pixel size."""
    import netCDF4

    with netCDF4.Dataset(str(proc_path)) as ds:
        ds.set_auto_mask(False)
        get = lambda name: np.asarray(ds[name][:])  # noqa: E731
        area_mm2 = get("image_area").astype(float)
        diam = get("image_diam_minR").astype(float)
        units = getattr(ds["image_diam_minR"], "units", getattr(ds["image_diam_minR"], "Units", ""))
        scale = 1000.0 if str(units).strip().lower() == "mm" else 1.0
        touching = get("image_touching_edge").astype(int) == TOUCHING
        if "image_center_in" in ds.variables:
            center_in = get("image_center_in").astype(int) == 1
        else:
            center_in = np.ones(touching.shape, dtype=bool)
        return Particles(
            code=get("image_auto_reject").astype(np.int64),
            length=get("image_length").astype(float),
            width=get("image_width").astype(float),
            area_px=np.rint(area_mm2 / (diode_um / 1000.0) ** 2),
            touching=touching,
            diameter_um=diam * scale,
            area_exact=~(touching & center_in),
        )


def settings_fields(config: Any) -> list[str]:
    """The names of a reject configuration's fields, in declaration order."""
    return [f.name for f in fields(config)]


def rejudge(p: Particles, config: Any, run_config: Any) -> np.ndarray:
    """The reject code of every particle under ``config``, given the ``run_config`` that made
    the stored codes. Raises ValueError for a change the stored values cannot answer."""
    if config.rej_hollow and not run_config.rej_hollow:
        raise ValueError("the hollow test needs the particle images: it cannot be turned on "
                         "for a run made without it")
    if config.rej_split != run_config.rej_split:
        raise ValueError("the split test needs the particle images")
    out = p.code.copy()
    free = ~np.isin(p.code, list(FIXED_CODES))
    # The chain sets the length to 0 exactly when the shadowed area is 0, and the length is
    # written unchanged, where the area of an edge particle is not.
    has_area = p.length > 0
    box = p.length * p.width
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = np.where(has_area & (p.width > 0), p.length / p.width, 0.0)
        shadow_pct = np.where(has_area & (box > 0), p.area_px / box * 100.0, 0.0)
    decided = ~free
    result = np.full(p.code.shape, ACCEPTED, dtype=np.int64)

    def take(mask: np.ndarray, code: int) -> None:
        nonlocal decided
        m = mask & ~decided
        result[m] = code
        decided = decided | m

    zero = free & ~has_area
    take(zero, ord("z") if config.rej_zero_area else ACCEPTED)
    take(free & ((ratio > config.max_comp_img_ar) | (ratio < 1.0 / config.max_comp_img_ar)),
         ord("a"))
    take(free & p.touching & (ratio > config.max_edge_img_ar), ord("t"))
    exact = p.area_exact if p.area_exact is not None else np.ones(p.code.shape, dtype=bool)
    fails_p = shadow_pct < config.shadowed_area
    if config.shadowed_area == run_config.shadowed_area:
        # an edge-corrected particle keeps the run's own verdict on this test
        fails_p = np.where(exact, fails_p, p.code == ord("p"))
    take(free & fails_p, ord("p"))
    # What reached the hollow branch: the run's own verdict there if the test is still on.
    rest = free & ~decided
    if config.rej_hollow:
        result[rest] = np.where(np.isin(p.code[rest], list(HOLLOW_CODES)), p.code[rest], ACCEPTED)
    out[free] = result[free]
    return out


def approximate(p: Particles, config: Any, run_config: Any) -> int:
    """How many particles' verdicts under ``config`` rest on an edge-corrected area, so are
    approximate: edge-corrected particles that reach the shadowed-share test with a changed
    threshold, or that the run rejected before that test and the new settings let reach it."""
    if p.area_exact is None:
        return 0
    inexact = ~p.area_exact & ~np.isin(p.code, list(FIXED_CODES)) & (p.length > 0)
    if config.shadowed_area != run_config.shadowed_area:
        return int(inexact.sum())
    earlier = np.isin(p.code, [ord("a"), ord("t")])
    after = rejudge(p, config, run_config)
    reached = ~np.isin(after, [ord("a"), ord("t"), ord("z")])
    return int((inexact & earlier & reached).sum())


def counts(codes: np.ndarray) -> dict[str, int]:
    """Particles per reject code, as characters."""
    keys, n = np.unique(codes, return_counts=True)
    return {chr(int(k)): int(c) for k, c in zip(keys, n, strict=True)}


def flips(before: np.ndarray, after: np.ndarray) -> dict[str, np.ndarray]:
    """Indices of particles that change from accepted to rejected and back."""
    was, now = before == ACCEPTED, after == ACCEPTED
    return {"newly_rejected": np.flatnonzero(was & ~now),
            "newly_accepted": np.flatnonzero(~was & now)}


def accepted_size_counts(p: Particles, codes: np.ndarray, edges_um: np.ndarray) -> np.ndarray:
    """How many accepted particles fall in each size bin."""
    keep = codes == ACCEPTED
    hist, _ = np.histogram(p.diameter_um[keep], bins=edges_um)
    return hist


def with_changes(config: Any, **changes: Any) -> Any:
    """``config`` with some settings changed (unknown names refused)."""
    known = set(settings_fields(config))
    bad = sorted(set(changes) - known)
    if bad:
        raise ValueError(f"unknown settings: {', '.join(bad)}")
    return replace(config, **changes)


#: Suffix of the opt-in per-particle decision record written beside a particle file.
DECISION_SUFFIX = ".decisions.csv"

#: The record's tests, in chain order: (column, plain name).
DECISION_TESTS = (
    ("fails_area", "Image fills most of the frame"),
    ("fails_split", "Image is split in two"),
    ("fails_zero_area", "No shadowed area"),
    ("fails_aspect", "Too elongated"),
    ("fails_edge_aspect", "Touches the edge and too elongated"),
    ("fails_shadowed", "Too little of its box shadowed"),
)


def decision_record_path(proc_path: str | Path) -> Path:
    """Where a particle file's decision record lives: the particle file's path with
    ``DECISION_SUFFIX`` appended."""
    return Path(str(proc_path) + DECISION_SUFFIX)


def load_decisions(path: str | Path) -> dict[str, np.ndarray]:
    """The decision record's columns as arrays (booleans for the pass/fail columns)."""
    import csv

    with open(path, encoding="utf-8", newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        return {}
    out: dict[str, np.ndarray] = {}
    for key in rows[0]:
        vals = [r[key] for r in rows]
        if key == "code":
            out[key] = np.array(vals)
        elif vals[0] in ("True", "False"):
            out[key] = np.array([v == "True" for v in vals])
        else:
            out[key] = np.array([float(v) for v in vals])
    return out


def every_reason(dec: dict[str, np.ndarray], config: Any) -> list[tuple[str, int, int]]:
    """(plain name, particles failing this test, particles it alone rejects first) under
    ``config``, each test judged on its own from the record's stored values: every reason a
    particle fails, not only the first."""
    ar, pct = dec["aspect_ratio"], dec["shadowed_pct"]
    with np.errstate(divide="ignore"):
        fails = {
            "fails_area": dec["fails_area"],
            "fails_split": dec["fails_split"],
            "fails_zero_area": dec["zero_area"] & bool(config.rej_zero_area),
            "fails_aspect": (ar > config.max_comp_img_ar) | (ar < 1 / config.max_comp_img_ar),
            "fails_edge_aspect": dec["touching"] & (ar > config.max_edge_img_ar),
            "fails_shadowed": pct < config.shadowed_area,
        }
    earlier = np.zeros(ar.shape, dtype=bool)
    rows = []
    for key, name in DECISION_TESTS:
        f = fails[key]
        if key == "fails_aspect":
            # a zero-area particle stops the chain at the zero-area step either way
            f = f & ~dec["zero_area"]
        if key in ("fails_edge_aspect", "fails_shadowed"):
            f = f & ~dec["zero_area"]
        rows.append((name, int(f.sum()), int((f & ~earlier).sum())))
        earlier |= f
        if key == "fails_zero_area":
            earlier |= dec["zero_area"]
    return rows
