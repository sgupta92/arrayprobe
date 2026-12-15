# SPDX-License-Identifier: BSD-3-Clause
"""Atomic partial-then-rename, retried briefly while a file is locked.

Every writer that stages a file as ``<name>.partial`` and renames it into
place calls :func:`replace_with_retry` for the rename, so a transient lock
on Windows does not abort a run. The module imports only the standard
library, so the engines and the driver can all use it without a cycle.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

REPLACE_ATTEMPTS = 5
REPLACE_BACKOFF_S = 0.2


def replace_with_retry(src: str | Path, dst: str | Path) -> None:
    """``os.replace(src, dst)``, retried briefly on ``PermissionError``.

    On Windows a rename fails with ``[WinError 5] Access is denied`` while
    another program (a virus scanner, an indexer, a viewer or a second run)
    holds either file open; the lock usually clears within a second. The
    rename is tried up to :data:`REPLACE_ATTEMPTS` times with a doubling
    sleep from :data:`REPLACE_BACKOFF_S`, then the last error is re-raised
    with a message naming both files and the likely cause. Nothing else is
    caught, and a rename that succeeds first time behaves exactly as a bare
    ``os.replace``: no byte written changes.
    """
    delay = REPLACE_BACKOFF_S
    for attempt in range(1, REPLACE_ATTEMPTS + 1):
        try:
            os.replace(src, dst)
            return
        except PermissionError as exc:
            if attempt == REPLACE_ATTEMPTS:
                raise PermissionError(
                    exc.errno,
                    f"could not rename {src} to {dst} after {attempt} "
                    f"attempts ({exc.strerror}); another program probably "
                    f"holds one of the files open -- close it and re-run",
                ) from exc
            time.sleep(delay)
            delay *= 2
