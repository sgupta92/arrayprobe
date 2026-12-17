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

_DEMO_ENH = ("# Empty on purpose: no optional corrections. "
             "The run is the plain UIOPS v3.5 processing.\n")

_ENH_EXAMPLE = """# One example, off until you remove the "#": name one and set it to true.
# After a run, confirm it took effect in the <name>.call sidecar and, for
# `arrayprobe run --enhancements`, in the <name>.enhancements.json beside the output.
#hollow_window_fix = true
"""

_REPLACEMENTS = (
    (_DEMO_HEADER, _USER_HEADER),
    (_DEMO_PRESET, _USER_PRESET),
    (_DEMO_OUT, _USER_OUT),
    (_DEMO_TAS, _USER_TAS),
)


#: The preset the template names when no probe is given.
_DEFAULT_PRESET = "DEMO_2DS_H"

#: The commented ``probe`` line in ``[run]``, set by ``--probe``.
_PROBE_LINE = '#probe = "2DS"'

#: The keys the config loader accepts that the settings above leave out, written commented
#: out (``#key = value``, no space) so each can be switched on by deleting the ``#``. A value
#: is the code's own default where the code has one; a key the code leaves unset when absent
#: carries an example value and says so. ``tests/test_config_template_matches_schema.py``
#: keeps this block equal to the loader's key sets.
_OPTIONAL_KEYS = """
# ---- Every other setting the file accepts. Remove the "#" to use one. ----
# A setting marked "unset by default" does nothing until you give it; its value here is
# only an example.

"""

_OPTIONAL_RUN = """\
# The raw files to process: a list of paths or globs, relative to this file. Unset by default.
#raw = ["raw/*.2DS"]
# Which probe the run follows; it must agree with the preset. Unset by default.
#probe = "2DS"
# Airspeed files another probe on the same aircraft wrote, for a probe whose own decode
# writes none. Unset by default.
#tas_from_probe = ["other_probe.tas.csv"]
# A TOML file of [[campaign]] tables registered before the preset is read. Unset by default.
#presets = "presets.toml"
# The registered probe case that fixes the bin table (engine 3.5). Unset by default.
#probe_case = "case_name"
# The module whose import registers that probe case (engine 3.5). Unset by default.
#probe_case_module = "my_probe_cases"
"""

_OPTIONAL_FIDELITY = """\
# A Python module imported before the profile is resolved, so a fork's register_profile() call is
# seen by every process. Unset by default.
#profile_module = "my_profiles"
# Your own cited reject thresholds over a base profile (an authordefaults-<hash>.toml file),
# used instead of profile: name exactly one of the two. Unset by default.
#authordefaults = "authordefaults-e3b0c44298fc1c14.toml"
"""

_OPTIONAL_REST = """
#[shattering]
# The file of per-probe interarrival thresholds used to flag shattered particles.
# Unset by default.
#threshold_file = "2DS_intArrThreshold.cdf"
# 2 is the only value the file takes (engine 3.5's per-second default threshold).
# Unset by default: the
# driver then uses 1 with a threshold file and 0 without.
#ia_thresh_type = 2

#[masking]
# Diodes to mask, by probe channel. Unset by default.
#diodes = {}

#[export]
# The netCDF format. No writer reads it: engine 3.5 writes NETCDF4 and engine 3.1.4
# NETCDF3_CLASSIC, and a value that differs from the engine's is refused at load time.
#format = "NETCDF4"

#[thresholds]
# Which named threshold regime to use. Unset by default.
#regime = "ice"
# The area-ratio threshold. Unset by default.
#area_ratio_z = 0.5
# The default interarrival threshold, in seconds. Unset by default.
#default_int_arr_thresh = 6e-6
# The probe's airspeed ceiling in m/s, for a probe case that assigns none (the 2DP). Unset by
# default.
#tas_max = 250.0
# A CSV of spirals (columns start_s, end_s, intar_threshold_s) for PECAN CIP/PIP runs,
# relative to this file. Unset by default.
#pecan_params = "pecan.csv"

#[v35]
# Whether the image quality-control step runs (0 or 1). Unset by default.
#iQC = 0
# Which habit scheme: Holroyd (0) or Schima et al. 2024 (1). Unset by default.
#iNewHabit = 0

#[arm]
# The ARM identifiers for the export; the first three are required together. Unset by default.
#site_id = "site"
#platform_id = "platform"
#facility_id = "facility"
# The ARM data level; it needs the three identifiers above. The export's own default is "c1".
#data_level = "c1"

#[tas]
# Which airspeed source chain: "auto", or one pinned tier. Unset by default.
#source = "auto"
# Directories the chain searches, relative to this file. Unset by default.
#search = ["aircraft_data"]
# The airspeed cutoff in m/s used by the chain's policy; at least default_mps. Unset by default.
#cutoff_mps = 300.0
# The airspeed used where none is recorded, in m/s. Unset by default.
#default_mps = 100.0

#[time_offset]
# A whole-second offset of the probe clock (engine 3.5), not 0. Set seconds, evidence and
# tas_clock together: all three keys or none.
#seconds = 1
#evidence = "why the offset is right"
# tas_clock is "probe" or "aircraft": whose clock the timehhmmss/tas rows share.
#tas_clock = "probe"

#[outputs]
# Write the faithful attributed output. Unset by default.
#faithful_attributed = false
# Write the enhanced attributed output. Unset by default.
#enhanced_attributed = false
# An ARM-format copy of the faithful output ("faithful" or false; needs [arm]). Unset by default.
#arm = false
# Write the analysis-ready output chunked and compressed.
#analysis_ready = true
# Also write a Zarr copy of each attributed file.
#zarr = false
# Also write a Parquet copy of each attributed file.
#parquet = false
"""


def probe_presets() -> dict[str, str]:
    """Each probe a shipped preset processes, mapped to the preset ``--probe`` writes for it.

    Read from the driver's own preset table, so a probe is offered only when a shipped preset
    processes it. Where several presets share a probe, the template's default preset is chosen
    if it is one of them, otherwise the first in the table's order.
    """
    from arrayprobe.driver.run_flight import PRESETS

    chosen: dict[str, str] = {}
    for preset in PRESETS.values():
        if preset.probe not in chosen or preset.name == _DEFAULT_PRESET:
            chosen[preset.probe] = preset.name
    return chosen


def real_presets(probe: str) -> list[str]:
    """The shipped presets for ``probe`` that are not the synthetic demo's (``DEMO_*``)."""
    from arrayprobe.driver.run_flight import PRESETS

    return [p.name for p in PRESETS.values()
            if p.probe == probe and not p.name.startswith("DEMO_")]


def _preset_block(probe: str) -> str:
    """The ``preset`` lines a ``--probe`` file carries: none set, the real presets listed."""
    names = real_presets(probe)
    listed = ", ".join(names) if names else "none shipped for this probe"
    example = names[0] if names else "YOUR_PRESET"
    return (f"# Which probe and aircraft settings -- set this to your campaign's preset.\n"
            f"# Shipped presets for {probe}: {listed}. The demo preset is left out on purpose:\n"
            "# it is synthetic and not validated science. To register your own campaign see\n"
            "# docs/44-add-a-campaign.md; docs/45-your-first-real-flight.md walks a first run.\n"
            f'#preset = "{example}"\n')


def _probe_key(name: str) -> str:
    return name.replace("-", "").replace("_", "").upper()


def resolve_probe(name: str) -> str:
    """The shipped probe name ``name`` means (``2D-S`` and ``2ds`` both mean ``2DS``).

    Raises ``ValueError`` naming the known probes when no shipped preset processes it.
    """
    known = probe_presets()
    for probe in known:
        if _probe_key(probe) == _probe_key(name):
            return probe
    raise ValueError(f"no shipped preset processes the probe {name!r}; "
                     f"known probes: {', '.join(sorted(known))}")


def run_toml_template(probe: str | None = None) -> str:
    """The commented engine-3.5 ``run.toml`` that ``arrayprobe config init`` writes.

    With ``probe``, the preset line names that probe's shipped preset (:func:`probe_presets`)
    and ``probe`` is set in ``[run]``, so the two agree from the start.
    """
    if probe is not None:
        probe = resolve_probe(probe)
        text = run_toml_template()
        # The preset is left unset (a real user's file must not name the synthetic demo
        # preset); the probe line is set and the real presets are listed in a comment.
        for old, new in (
            (_USER_PRESET, _preset_block(probe)),
            (_PROBE_LINE + "\n", f'probe = "{probe}"\n'),
        ):
            # Fail closed, as below: a moved anchor stops the command.
            assert text.count(old) == 1, f"config init anchor not found once: {old!r}"
            text = text.replace(old, new)
        return text
    text = DEMO_RUN_TOML
    for old, new in _REPLACEMENTS:
        # Fail closed: an anchor that moved must stop the command, not write the demo's text.
        assert text.count(old) == 1, f"config init template anchor not found once: {old!r}"
        text = text.replace(old, new)
    assert "{" not in text, "config init template still holds a format placeholder"
    # The [enhancements] table is empty in the demo; a user's file gets one commented example.
    assert text.endswith(_DEMO_ENH), "config init [enhancements] anchor not at the end"
    text = text + _ENH_EXAMPLE
    # The optional [run] and [fidelity] keys go inside those tables, which already exist.
    for anchor, piece in (("\n[combine]\n", _OPTIONAL_RUN), ("\n[run]\n", _OPTIONAL_FIDELITY)):
        assert text.count(anchor) == 1, f"config init anchor not found once: {anchor!r}"
        text = text.replace(anchor, "\n" + piece + anchor)
    return text.rstrip("\n") + "\n" + _OPTIONAL_KEYS + _OPTIONAL_REST


def write_run_toml(path, force: bool = False, probe: str | None = None) -> Path:
    """Write :func:`run_toml_template` to ``path``; refuse an existing file unless ``force``."""
    text = run_toml_template(probe)
    target = Path(path)
    if target.exists() and not force:
        raise FileExistsError(target)
    if target.parent != Path(""):
        target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return target
