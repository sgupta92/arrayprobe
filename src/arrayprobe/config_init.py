# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe config init``: write a commented starting ``run.toml``.

The text is built from :data:`arrayprobe.tools.make_demo_flight.DEMO_RUN_TOML`, the one copy
of the commented engine-3.5 settings, so a pip install needs no ``examples/`` folder and there
is no second hand-kept template. Each change to that text asserts its anchor first, so an edit
to the demo template that moves an anchor fails here rather than writing a half-adapted file.
"""

from __future__ import annotations

from pathlib import Path

from arrayprobe.tools.make_demo_flight import DEMO_RUN_TOML

_DEMO_HEADER = """# The settings for the demo run, written by
# `arrayprobe make-demo-flight --with-config`.
# The same choices as the repository's examples/start_here/run.toml. Paths in it are
# relative to this folder.
"""

_USER_HEADER = """# Settings for one arrayprobe run, written by `arrayprobe config init`.
# Edit the lines marked "change this", then check the file with
#   arrayprobe run run.toml <your raw file> --dry-run
# Paths in this file are relative to the folder this file is in.
"""

_DEMO_PRESET = ("# Which probe and aircraft settings. "
                "DEMO_2DS_H is the synthetic demo file's own settings.\n"
                'preset = "DEMO_2DS_H"\n')

_USER_PRESET = """# Which probe and aircraft settings -- change this to your probe's preset.
# DEMO_2DS_H matches the demo flight from `arrayprobe make-demo-flight`;
# the configuration guide, docs/06-configuration.md, explains how to choose one.
preset = "DEMO_2DS_H"
"""

_DEMO_OUT = """# Where the results go: this folder.
out = "."
"""

_USER_OUT = """# Where the results go: a folder named "output" beside this file.
out = "output"
"""

_DEMO_TAS = ("# The aircraft's speed through the air, second by second, "
             "written beside the raw file.\n"
             'tas_file = "{aircraft}"\n')

_USER_TAS = """# The aircraft's speed through the air, second by second (change this: remove the "#"
# and name your file; `arrayprobe make-tas-file --help` shows how to write one).
# tas_file = "aircraft_tas.nc"
"""

_REPLACEMENTS = (
    (_DEMO_HEADER, _USER_HEADER),
    (_DEMO_PRESET, _USER_PRESET),
    (_DEMO_OUT, _USER_OUT),
    (_DEMO_TAS, _USER_TAS),
)


def run_toml_template() -> str:
    """The commented engine-3.5 ``run.toml`` that ``arrayprobe config init`` writes."""
    text = DEMO_RUN_TOML
    for old, new in _REPLACEMENTS:
        # Fail closed: an anchor that moved must stop the command, not write the demo's text.
        assert text.count(old) == 1, f"config init template anchor not found once: {old!r}"
        text = text.replace(old, new)
    assert "{" not in text, "config init template still holds a format placeholder"
    return text


def write_run_toml(path, force: bool = False) -> Path:
    """Write :func:`run_toml_template` to ``path``; refuse an existing file unless ``force``."""
    target = Path(path)
    if target.exists() and not force:
        raise FileExistsError(target)
    if target.parent != Path(""):
        target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(run_toml_template())
    return target
