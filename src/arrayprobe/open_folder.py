# SPDX-License-Identifier: BSD-3-Clause
"""Open a run's output folder in the system file browser, for the results page's Show folder
button. Only a folder inside the GUI's runs root is opened."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def inside_root(folder: Path | str, root: Path | str | None) -> Path | None:
    """The resolved folder when it is an existing directory at or below ``root``, else None."""
    if root is None or not str(folder):
        return None
    try:
        path = Path(folder).resolve()
        base = Path(root).resolve()
    except (OSError, ValueError):
        return None
    if not path.is_dir() or not (path == base or base in path.parents):
        return None
    return path


def open_folder(folder: Path | str, root: Path | str | None) -> tuple[int, dict[str, Any]]:
    """``(http status, {"ok", "message"})``; 403 for anything outside the runs root."""
    path = inside_root(folder, root)
    if path is None:
        return 403, {"ok": False, "message": "that folder is outside the runs folder"}
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])  # noqa: S603, S607
        else:
            subprocess.Popen(["xdg-open", str(path)])  # noqa: S603, S607
    except (OSError, ValueError) as exc:
        return 500, {"ok": False, "message": f"could not open the folder: {exc}"}
    return 200, {"ok": True, "message": "opened in your file browser"}
