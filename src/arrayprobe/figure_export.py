# SPDX-License-Identifier: BSD-3-Clause
"""Download bundles for the figures the browser interface shows.

A bundle is a ZIP holding the figure's PNG, a JSON file saying which run or runs and which
settings produced it, and a short README. The bundle is built from the PNG bytes the page
already serves, so the figure in the ZIP is the figure on the screen (light version).
"""
from __future__ import annotations

import datetime as _dt
import io
import json
import re
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_README = """This ZIP holds one figure from arrayprobe and the settings behind it.

{png}   the figure, as a PNG image (light version).
{js}  a JSON file naming the run or runs, the kind of figure, the settings that produced
       it, the arrayprobe version, the engine and profile recorded for the run, and the
       time of export.
"""


def safe_name(name: str) -> str:
    """A file-name stem containing only letters, digits, dots, dashes and underscores."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(name)).strip("._") or "figure"


def zip_filename(figure: str) -> str:
    """The download name for a figure's zip of image and data: the figure's safe name plus .zip."""
    return f"{safe_name(figure)}.zip"


def build_zip(png: bytes, metadata: Mapping[str, Any], figure: str) -> bytes:
    """ZIP bytes holding ``<figure>.png``, ``<figure>.json`` and ``README.txt``.

    ``metadata`` is written as given, with the package version and the UTC export time added
    when absent.
    """
    import arrayprobe

    stem = safe_name(figure)
    meta = dict(metadata)
    meta.setdefault("figure", stem)
    meta.setdefault("arrayprobe_version", arrayprobe.__version__)
    meta.setdefault("exported_utc", _dt.datetime.now(_dt.UTC)
                    .strftime("%Y-%m-%dT%H:%M:%SZ"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{stem}.png", png)
        zf.writestr(f"{stem}.json", json.dumps(meta, indent=2, sort_keys=True, default=str))
        zf.writestr("README.txt", _README.format(png=f"{stem}.png", js=f"{stem}.json"))
    return buf.getvalue()


def stamp_of(product: Path | str | None) -> dict[str, str | None]:
    """``{"engine", "profile"}`` from the product's stamp, both ``None`` when it has none."""
    from arrayprobe import provenance

    if product is not None:
        try:
            stamp = provenance.read(product)
        except Exception:  # noqa: BLE001 - an unreadable stamp must not block the download
            stamp = None
        if stamp is not None:
            return {"engine": stamp.engine, "profile": stamp.profile}
    return {"engine": None, "profile": None}


def run_figure_metadata(record: Mapping[str, Any], kind: str, rel: str) -> dict[str, Any]:
    """Metadata for a results-page figure of ``kind`` drawn from the run's file ``rel``."""
    return {
        "run_id": record.get("run_id"),
        "kind": kind,
        "file": rel,
        "settings": {"file": rel},
        **stamp_of(Path(str(record.get("out"))) / rel),
        "caption": f"{kind} figure of {rel} from run {record.get('run_id')}",
    }


def compare_metadata(rec_a: Mapping[str, Any], rec_b: Mapping[str, Any],
                     sd_a: Path | None, sd_b: Path | None) -> dict[str, Any]:
    """Metadata for the comparison figure of two runs."""
    ra, rb = rec_a.get("run_id"), rec_b.get("run_id")
    return {
        "run_ids": [ra, rb],
        "kind": "compare",
        "settings": {"a": ra, "b": rb},
        "runs": {"a": stamp_of(sd_a), "b": stamp_of(sd_b)},
        "caption": f"Mean size distributions of run A ({ra}) and run B ({rb})",
    }


def levers_metadata(record: Mapping[str, Any], query: Mapping[str, list[str]],
                    product: Path | None) -> dict[str, Any]:
    """Metadata for the settings-page figure: the settings changed away from the run's own."""
    changed = {k: v[0] for k, v in query.items() if v and k not in ("submitted", "dark",
                                                                    "download")}
    return {
        "run_id": record.get("run_id"),
        "kind": "levers",
        "settings": changed,
        **stamp_of(product),
        "caption": f"Accepted particles per size bin for run {record.get('run_id')}, "
                   "the run's settings against the changed settings",
    }
