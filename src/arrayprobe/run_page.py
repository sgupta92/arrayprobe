# SPDX-License-Identifier: BSD-3-Clause
"""The triage server's Run page: the pure core (form -> TOML -> argv).

Design: ``RUN_PAGE_PLAN.md`` (local session notes, not shipped). The page writes the same
TOML a command-line run reads and launches the documented entry point (``arrayprobe run
<config.toml>`` for the UIOOPS engines, ``arrayprobe soda2 run <config.toml>`` for SODA-2). It
holds **no processing rule**: it validates only shape and whitelists (engine, preset, profile,
probe, paths, run name), and the driver's own ``--dry-run`` preflight is the authority on
everything else, so a refusal added to the driver reaches the page with no edit here.

Slice 2 adds the dry-run validator, the detached launch, run records and run status; the
routes and HTML are slice 3.
Every argv this module builds is a list with ``sys.executable`` as its program -- never a shell
string.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
import threading
import time
import urllib.parse
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from arrayprobe import gui_glossary as _gloss

__all__ = ["ENGINES", "PROTECTIVE_MODES", "preset_choices", "profile_choices",
           "probe_choices_v35", "probe_choices_soda2", "build_toml", "build_argv",
           "validate_form", "OPTIONAL_SECTIONS", "raw_list", "dry_run", "launch_detached",
           "new_run_id",
           "start_run", "write_record", "read_record", "list_runs", "run_status",
           "save_settings"]

#: The three engines a run may name (``config._ENGINES``); 3.5 is the default.
ENGINES = ("3.5", "soda2", "3.1.4")
PROTECTIVE_MODES = ("auto", "on", "off")
#: ``[soda2]`` fields the form may set beyond the probe row, ``fn`` and ``outdir``; anything
#: else stays in the written file for the user to edit (plan section 0, SODA-2 GUI subset).
SODA2_FORM_FIELDS = (
    "date", "starttime", "stoptime", "timeoffset",
    "rate", "fixedtas", "pth", "stretchcorrect",
    "endbins", "smethod", "water", "dofreject", "keeplargest",
    "inttime_reject", "eawmethod", "stuckbits", "apply_psc", "apply_psc_sizelimit",
    "res", "yres", "dofconst",
    "savfile", "asciipsdfile", "ncdfparticlefile", "particlefile", "filetag",
)
#: Fields written as a TOML number (the engine reads them with ``float()``).
SODA2_NUMBER_FIELDS = ("rate", "fixedtas", "apply_psc_sizelimit", "res", "yres", "dofconst")
#: Check boxes: written as 1/0, except ``eawmethod`` ('allin' / 'centerin').
SODA2_FLAG_FIELDS = ("stretchcorrect", "inttime_reject", "stuckbits", "apply_psc", "savfile",
                     "asciipsdfile", "particlefile")
#: Whole-number choices, from ``soda2.pro``'s combo boxes.
SODA2_INT_CHOICES = {"water": (0, 1, 2), "dofreject": (0, 1, 2, 3),
                     "keeplargest": (0, 1, 2, 3), "ncdfparticlefile": (0, 1, 2)}
SODA2_SMETHODS = ("fastcircle", "xsize", "ysize", "areasize", "xextent", "oned", "twod")
_STAGES_OK = re.compile(r"^[234]+$")
_NAME_OK = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_DATE_OK = re.compile(r"[0-9]{8}")
#: ``filetag`` is pasted into the particle-file name (``pbp_writer.py``), so no separators.
_FILETAG_OK = re.compile(r"[A-Za-z0-9_.-]*")
#: The driver's own sentence (``run_flight.main``), so the page and the driver say the same thing.
REFUSAL_314 = ("--engine 3.1.4 needs --port-validation: v3.1.4 is the ORACLES-validation "
               "anchor only, and its output is stamped port validation, not for quoting")


def preset_choices() -> tuple[str, ...]:
    """``run_flight.PRESETS`` keys, through the CLI's one loader of the driver."""
    from .cli import _load_run_flight
    return tuple(_load_run_flight().PRESETS)


def profile_choices() -> tuple[str, ...]:
    """Every profile name a config file may select (``config.PROFILES``)."""
    from .config import PROFILES
    return tuple(sorted(PROFILES))


#: Plain labels for the profiles this package ships, keyed by registry name. A name not listed
#: (a fork's ``register_profile``) is shown as its own name.
PROFILE_LABELS: dict[str, str] = {
    "stock-v3.1.4": "Stock UIOOPS v3.1.4",
    "oracles-2016": "ORACLES 2016 (2D-S)",
    "oracles-production": "ORACLES production (v3.1.4)",
    "stock-v3.5": "Stock UIOOPS v3.5",
    "oracles-production-v3.5": "ORACLES production (v3.5)",
}


def profile_choices_registry() -> tuple[str, ...]:
    """The registry names alone (no CONSTANT-spelling aliases), sorted."""
    from . import profiles
    return tuple(sorted(profiles.PROFILES))


def profile_options() -> tuple[tuple[str, str, str], ...]:
    """One ``(value, label, python_name)`` per profile. ``value`` is the registry name the
    command line and config files accept; ``python_name`` is its CONSTANT spelling
    (the key of ``config._ALIASES``), or the name itself when it has none."""
    from .config import _ALIASES
    py = {target: alias for alias, target in _ALIASES.items()}
    return tuple((n, PROFILE_LABELS.get(n, n), py.get(n, n)) for n in profile_choices_registry())


def probe_choices_v35() -> tuple[str, ...]:
    """``arrayprobe_uiops.imgproc.PROBES_V35`` keys -- the UIOOPS ``[run].probe`` names."""
    from arrayprobe_uiops.imgproc import PROBES_V35
    return tuple(PROBES_V35)


def probe_choices_soda2() -> tuple[str, ...]:
    """SODA-2's probe table: ``arrayprobe_soda2.probespecs.PROBE_NAMES``
    (``soda2_probespecs.pro``'s ``probename`` column)."""
    from arrayprobe_soda2.probespecs import PROBE_NAMES
    return tuple(PROBE_NAMES)


def raw_list(value: Any) -> list[str]:
    """The form's raw field -- a list, or one path per line -- as a list of non-blank strings."""
    items: Iterable[Any] = value.splitlines() if isinstance(value, str) else (value or [])
    return [str(s).strip() for s in items if str(s).strip()]


def _toml_value(value: Any) -> str:
    """A TOML literal for a str/int/float/bool or a list of them. ``json.dumps`` quoting is
    valid TOML for basic strings (backslashes and ``\\uXXXX`` escapes included)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, (int, float, str)):
        return json.dumps(value)
    raise TypeError(f"no TOML literal for {type(value).__name__}: {value!r}")


def _plain(value: Any) -> Any:
    """A probe-table value as a Python scalar/list. float32 goes through its shortest repr so
    ``5.1e-08`` is written as typed in ``soda2_probespecs.pro``, not as a widened double."""
    import numpy as np
    if isinstance(value, np.ndarray):
        return [_plain(v) for v in value.tolist()]
    if isinstance(value, np.floating):
        return float(str(value))
    if isinstance(value, np.integer):
        return int(value)
    return value


def _table(name: str, rows: Mapping[str, Any]) -> list[str]:
    return [f"[{name}]", *(f"{k} = {_toml_value(v)}" for k, v in rows.items()), ""]


#: Sections the form may fill from keys named ``section.key``; ``enhancements`` is an open table
#: of on/off switches, the rest are the loader's own tables read through ``config.schema()``.
OPTIONAL_SECTIONS = ("enhancements", "outputs", "tas", "time_offset", "v35", "combine")
_ENH_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_BOOL_WORDS = {"true": True, "on": True, "1": True, "false": False, "off": False, "0": False}
_INT_TEXT = re.compile(r"-?[0-9]+")


def _coerce(kind: str, value: Any) -> Any:
    """``value`` in the form of schema ``kind``, or raise ``ValueError`` saying what is wrong."""
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in _BOOL_WORDS:
            return _BOOL_WORDS[value.strip().lower()]
        raise ValueError("must be true or false")
    if kind == "int":
        if isinstance(value, bool):
            raise ValueError("must be a whole number")
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _INT_TEXT.fullmatch(value.strip()):
            return int(value)
        raise ValueError("must be a whole number")
    if kind == "float":
        if isinstance(value, bool):
            raise ValueError("must be a number")
        if isinstance(value, (int, float)):
            return float(value)
        try:
            return float(str(value).strip())
        except ValueError:
            raise ValueError("must be a number") from None
    if kind == "paths":
        items = raw_list(value)
        if not items:
            raise ValueError("must name at least one path")
        return [str(Path(p).resolve()) for p in items]
    if not isinstance(value, str) or not value.strip():
        raise ValueError("must be text")
    return str(Path(value.strip()).resolve()) if kind == "path" else value.strip()


def _section_fields(form: Mapping[str, Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """The ``section.key`` form entries as ``{section: {key: value}}`` plus every problem.
    A blank value counts as not given; a key the schema does not know is refused by name."""
    from .config import schema
    known = {(r["table"], r["key"]): r for r in schema()}
    engine = form.get("engine")
    got: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for name, value in form.items():
        if not isinstance(name, str) or "." not in name:
            continue
        section, key = name.split(".", 1)
        if section not in OPTIONAL_SECTIONS:
            continue
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        try:
            if section == "enhancements":
                if not _ENH_NAME.match(key):
                    raise KeyError(name)
                got.setdefault(section, {})[key] = _coerce("bool", value)
                continue
            row = known.get((section, key))
            if row is None:
                raise KeyError(name)
            if engine in ENGINES and engine not in row["engines"]:
                errors.append(f"{name} does not apply to engine {engine}")
                continue
            got.setdefault(section, {})[key] = _coerce(row["kind"], value)
        except KeyError:
            errors.append(f"unknown setting {name!r}")
        except ValueError as exc:
            errors.append(f"{name} {exc}; got {value!r}")
    return got, errors


def _section_lines(form: Mapping[str, Any]) -> list[str]:
    got, errors = _section_fields(form)
    if errors:
        raise ValueError("; ".join(errors))
    lines: list[str] = []
    for section in OPTIONAL_SECTIONS:
        if got.get(section):
            lines += _table(section, got[section])
    return lines


def _soda2_number(value: Any) -> int | float:
    """``value`` as typed: whole text stays an int, other numeric text a float (``rate = 1``
    and ``rate = 1.0`` differ in the dtype the engine gives ``activetime``)."""
    if isinstance(value, bool):
        raise ValueError("must be a number")
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    try:
        return int(text) if _INT_TEXT.fullmatch(text) else float(text)
    except ValueError:
        raise ValueError("must be a number") from None


def _soda2_value(key: str, value: Any) -> Any:
    """The TOML value for one SODA-2 form field; ``ValueError`` when it cannot be one."""
    if key in SODA2_NUMBER_FIELDS:
        return _soda2_number(value)
    if key == "endbins":
        items = value.replace(",", " ").split() if isinstance(value, str) else list(value)
        return [_soda2_number(v) for v in items]
    if key == "eawmethod":
        return "allin" if _coerce("bool", value) else "centerin"
    if key in SODA2_FLAG_FIELDS:
        return 1 if _coerce("bool", value) else 0
    if key in SODA2_INT_CHOICES:
        return int(_soda2_number(value))
    return value


def _soda2_date_ok(value: Any) -> bool:
    """``value`` is 8 digits that ``soda2_parsedate`` reads as a real calendar date. The engine
    slices it as YYYYMMDD when it starts 19 or 20, else MMDDYYYY, and puts it in file names."""
    import datetime

    from arrayprobe_soda2.timeconv import soda2_parsedate
    text = str(value)
    if not _DATE_OK.fullmatch(text):
        return False
    parsed = soda2_parsedate(text)
    try:
        datetime.date(parsed.yearnum, parsed.monthnum, parsed.daynum)
    except ValueError:
        return False
    return True


def _soda2_errors(form: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    date = form.get("date")
    if date not in (None, "") and not _soda2_date_ok(date):
        errors.append("date must be 8 digits, YYYYMMDD or MMDDYYYY")
    filetag = form.get("filetag")
    if filetag not in (None, "") and (
            not _FILETAG_OK.fullmatch(str(filetag)) or ".." in str(filetag)):
        errors.append("filetag may hold only letters, digits, '_', '.' and '-', and no '..'")
    if form.get("rate") in (None, ""):
        # process_2d.py:898 indexes op["rate"]; neither update_op nor the probe row sets it.
        errors.append("SODA-2 needs the interval `rate` in seconds (for example 1.0)")
    for key in SODA2_FORM_FIELDS:
        value = form.get(key)
        if value in (None, ""):
            continue
        try:
            if key in ("starttime", "stoptime", "timeoffset"):
                _soda2_number(value)  # the engine reads them with float()
            got = _soda2_value(key, value)
        except ValueError as exc:
            errors.append(f"{key}: {exc}")
            continue
        if key in SODA2_INT_CHOICES and got not in SODA2_INT_CHOICES[key]:
            errors.append(f"{key} must be one of {list(SODA2_INT_CHOICES[key])}; got {value!r}")
        steps = zip(got, got[1:], strict=False) if key == "endbins" else ()
        if key == "endbins" and (len(got) < 2 or any(b <= a for a, b in steps)):
            errors.append("endbins needs at least two edges, strictly increasing")
    smethod = form.get("smethod")
    if smethod not in (None, "") and smethod not in SODA2_SMETHODS:
        errors.append(f"smethod must be one of {list(SODA2_SMETHODS)}; got {smethod!r}")
    return errors


def build_toml(form: Mapping[str, Any]) -> str:
    """The configuration file a validated form describes. Pure; raw and out are written
    resolved and absolute, so the file reads the same wherever it is saved."""
    engine = str(form["engine"])
    raws = [str(Path(p).resolve()) for p in raw_list(form.get("raw"))]
    out = str(Path(str(form["out"])).resolve())
    lines = ["# Written by the triage server's Run page; edit and re-run with the same command.",
             ""]
    if engine == "soda2":
        from arrayprobe_soda2.probespecs import soda2_probespecs
        row = soda2_probespecs(name=str(form["probe"]))
        assert isinstance(row, dict), "a scalar name returns one row"
        lines += _table("run", {"engine": "soda2", "jit": bool(form.get("jit", False))})
        soda2: dict[str, Any] = {k: _plain(v) for k, v in row.items()}
        soda2["fn"] = raws[0] if len(raws) == 1 else raws
        soda2["outdir"] = out + os.sep
        for key in SODA2_FORM_FIELDS:
            if form.get(key) not in (None, ""):
                soda2[key] = _soda2_value(key, form[key])
        lines += _table("soda2", soda2)
        lines += _section_lines(form)
        return "\n".join(lines)
    lines += _table("fidelity", {"profile": str(form["profile"])})
    run: dict[str, Any] = {"engine": engine, "preset": str(form["preset"]), "raw": raws,
                           "out": out, "stages": str(form.get("stages") or "234")}
    if form.get("probe"):
        run["probe"] = str(form["probe"])
    if form.get("tas_file"):
        run["tas_file"] = str(Path(str(form["tas_file"])).resolve())
    lines += _table("run", run)
    lines += _section_lines(form)
    return "\n".join(lines)


def _int(form: Mapping[str, Any], key: str, default: int = 1) -> int:
    return int(form.get(key) or default)


def build_argv(form: Mapping[str, Any], toml_path: Path | str, *, dry_run: bool) -> list[str]:
    """The documented entry point's argv for a validated form. Always a list, program
    ``sys.executable``; run-shape flags (``--jobs`` and friends) ride on the argv, not the file,
    exactly as ``arrayprobe run`` treats them.

    SODA-2 has no ``--dry-run``; its preflight is ``arrayprobe soda2 enhancements <config>``,
    which loads and checks the file (and its enhancement table) and runs nothing.
    """
    base = [sys.executable, "-m", "arrayprobe"]
    toml_s = str(toml_path)
    engine = str(form["engine"])
    if engine == "soda2":
        protective = str(form.get("protective") or "auto")
        if dry_run:
            return [*base, "soda2", "enhancements", toml_s, "--protective", protective]
        argv = [*base, "soda2", "run", toml_s, "--out", str(Path(str(form["out"])).resolve()),
                "--jobs", str(_int(form, "jobs"))]
        if _int(form, "chunks", 0) > 1:
            argv += ["--chunks", str(_int(form, "chunks"))]
        if form.get("jit"):
            argv.append("--jit")
        return argv + ["--protective", protective]
    # --yes is mandatory: a detached run has no terminal to answer the confirmation gate.
    argv = [*base, "run", toml_s, "--yes"]
    for key in ("jobs", "s2_jobs", "chunks"):
        argv += [f"--{key.replace('_', '-')}", str(_int(form, key))]
    if form.get("jit"):
        argv.append("--jit")
    if form.get("port_validation"):
        # Forwarded as ticked, never added from the engine: the driver's refusal is the last word.
        argv.append("--port-validation")
    if form.get("provenance"):
        # Ticked only; unticked forwards nothing, so the driver's default (off) stands.
        argv += ["--provenance", "on"]
    if dry_run:
        argv.append("--dry-run")
    return argv


def validate_form(form: Mapping[str, Any], *, presets: Iterable[str] | None = None,
                  profiles: Iterable[str] | None = None,
                  probes_v35: Iterable[str] | None = None,
                  soda2_probes: Iterable[str] | None = None) -> list[str]:
    """Every whitelist and shape problem with ``form``, empty when the form may be written.
    The tables default to the discovered ones; tests inject their own."""
    errors: list[str] = []
    engine = form.get("engine")
    if engine not in ENGINES:
        return [f"engine must be one of {list(ENGINES)}; got {engine!r}"]
    name = form.get("name", "")
    if not isinstance(name, str) or not _NAME_OK.match(name):
        errors.append(f"run name must be 1-64 of letters, digits, '.', '_', '-'; got {name!r}")
    raws = raw_list(form.get("raw"))
    if not raws:
        errors.append("give at least one raw file, one path per line")
    for p in raws:
        if not Path(p).is_file():
            errors.append(f"raw file not found: {p}")
    out = form.get("out")
    if not isinstance(out, str) or not out.strip():
        errors.append("give an output folder")
    else:
        po = Path(out).resolve()
        if po.exists() and not po.is_dir():
            errors.append(f"output folder is a file: {out}")
        elif not po.exists() and not po.parent.is_dir():
            errors.append(f"output folder's parent does not exist: {po.parent}")
    for key in ("jobs", "s2_jobs", "chunks"):
        value = form.get(key, 1)
        if isinstance(value, bool) or not isinstance(value, (int, str)) \
                or not str(value).isdigit() or int(value) < 1:
            errors.append(f"{key} must be a whole number >= 1; got {value!r}")
    protective = form.get("protective") or "auto"
    if protective not in PROTECTIVE_MODES:
        errors.append(f"protective must be one of {list(PROTECTIVE_MODES)}; got {protective!r}")
    errors += _section_fields(form)[1]
    if engine == "soda2":
        table = soda2_probes if soda2_probes is not None else probe_choices_soda2()
        if form.get("probe") not in set(table):
            errors.append(f"SODA-2 probe {form.get('probe')!r} is not in soda2_probespecs")
        if form.get("port_validation"):
            errors.append("--port-validation applies to engine 3.1.4 only")
        errors += _soda2_errors(form)
        return errors
    # UIOOPS engines.
    if protective != "auto":
        # `arrayprobe run` takes no --protective; the driver applies its own default ("auto").
        errors.append("protective is set by the driver for UIOOPS runs; `arrayprobe run` has no "
                      "--protective, so only 'auto' can be honoured")
    if engine == "3.1.4" and not form.get("port_validation"):
        errors.append(REFUSAL_314)
    if engine != "3.1.4" and form.get("port_validation"):
        errors.append("--port-validation applies to engine 3.1.4 only")
    if engine != "3.5" and form.get("provenance"):
        errors.append("particle provenance is written by engine 3.5 only")
    if form.get("preset") not in set(presets if presets is not None else preset_choices()):
        errors.append(f"unknown preset {form.get('preset')!r}")
    if not form.get("profile"):
        errors.append("choose a profile: every run names one, none is assumed")
    elif form.get("profile") not in set(
            profiles if profiles is not None else profile_choices()):
        errors.append(f"unknown profile {form.get('profile')!r}")
    probe = form.get("probe")
    if probe not in (None, "") and probe not in set(
            probes_v35 if probes_v35 is not None else probe_choices_v35()):
        errors.append(f"unknown probe {probe!r}")
    stages = str(form.get("stages") or "234")
    if not _STAGES_OK.match(stages):
        errors.append(f"stages must use only 2, 3 and 4; got {stages!r}")
    tas = form.get("tas_file")
    if tas not in (None, "") and not Path(str(tas)).is_file():
        errors.append(f"tas file not found: {tas}")
    return errors


# ---------------------------------------------------------------------------------------------
# Slice 2: dry run, detached launch, run records, run status.
# ---------------------------------------------------------------------------------------------

#: The directory under the chosen output folder that holds one folder per launched run.
RUNS_DIR = "_runs"
_RUN_ID_OK = re.compile(r"^\d{8}-\d{6}-[A-Za-z0-9_.-]{1,64}$")
#: The wrapper's last line. The header
#: written at launch never contains the marker word, so a grep cannot match a run that has not
#: ended (``tests/test_launch_detached.py::TheCompletionMarkerIsNotCounterfeited``).
_EXIT_LINE = re.compile(r"^=== (?P<run_id>\S+) exited (?P<code>-?\d+) ")

#: The processing chain as the driver logs it (``driver/run_flight.py``: ``S2 start`` /
#: ``S2 done`` / ``S2 skip``, ``...S3 i/n records (p%)``, and the combine step's lines),
#: in run order.
STAGES: tuple[tuple[str, str], ...] = (
    ("S2", "Read raw"), ("S3", "Image processing"), ("S4", "Size distribution"),
    ("S4c", "Combine"))
_STAGE_LINE = re.compile(
    r"^\[(?P<t>\d\d:\d\d:\d\d)\]\s+(?P<stage>S2|S3|S4c|S4)\s+(?P<verb>start|done|skip)\b")
_S3_PROGRESS = re.compile(r"\.\.\.S3 (?P<i>\d+)/(?P<n>\d+) records \((?P<pct>[\d.]+)%\)")
_FILES_TO_DO = re.compile(r"\b(?P<n>\d+) file\(s\) to process\b")


def stage_timeline(lines: Iterable[str], ended: bool = False,
                   finished_ok: bool = False) -> list[dict[str, Any]]:
    """The run's processing chain read from its log: one entry per stage (``STAGES``) with
    ``state`` (waiting, running, done, skipped, or, once the run has ended without reaching
    it, "not needed" when the run finished with exit code 0 and "not run" otherwise), how
    many files started, finished and were skipped, the first start and last finish times
    as logged, the number of files the preflight planned, and for image
    processing the last logged percentage of the file in hand. Reads only what the driver
    printed; it computes nothing about the data."""
    return _timeline_finish(_timeline_fold(_timeline_start(), lines), ended, finished_ok)


def _timeline_start() -> dict[str, Any]:
    # stage_timeline's fold state before any line: the per-stage rows and the planned count.
    return {"info": {key: {"stage": key, "label": label, "started": 0, "done": 0,
                           "skipped": 0, "first": None, "last": None, "percent": None}
                     for key, label in STAGES},
            "planned": None}


def _timeline_fold(acc: dict[str, Any], lines: Iterable[str]) -> dict[str, Any]:
    # Folds lines into acc in place, one line at a time, so folding a log's lines in two
    # parts gives the same acc as folding them in one.
    info = acc["info"]
    planned: int | None = acc["planned"]
    for line in lines:
        m = _STAGE_LINE.match(line)
        if m:
            row = info[m.group("stage")]
            verb = m.group("verb")
            row["started" if verb == "start" else "done" if verb == "done" else "skipped"] += 1
            if verb == "start" and row["first"] is None:
                row["first"] = m.group("t")
            if verb in ("done", "skip"):
                row["last"] = m.group("t")
                if m.group("stage") == "S3" and verb == "done":
                    row["percent"] = None
            continue
        p = _S3_PROGRESS.search(line)
        if p:
            info["S3"]["percent"] = float(p.group("pct"))
            continue
        f = _FILES_TO_DO.search(line)
        if f and planned is None:
            planned = int(f.group("n"))
    acc["planned"] = planned
    return acc


def _timeline_finish(acc: Mapping[str, Any], ended: bool,
                     finished_ok: bool) -> list[dict[str, Any]]:
    # The whole-log arguments (ended, finished_ok) applied to a fold state, on copies.
    info = acc["info"]
    planned = acc["planned"]
    out = []
    for key, _ in STAGES:
        row = dict(info[key])
        if row["started"] > row["done"]:
            state = "running" if not ended else "failed"
        elif row["done"]:
            state = "done"
        elif row["skipped"]:
            state = "skipped"
        else:
            state = ("not needed" if finished_ok else "not run") if ended else "waiting"
        row["state"] = state
        row["planned"] = planned
        if state != "running":
            row["percent"] = None
        out.append(row)
    return out
_VERDICT_LINE = re.compile(r"^(OK\b|FAILED\b|Traceback\b|.*\brefus(ed|es)\b)", re.IGNORECASE)
#: Windows process-creation flags for a run that must outlive the server (``subprocess``'s
#: constants, spelled out so the module imports on POSIX).
CREATE_NEW_PROCESS_GROUP = 0x00000200
DETACHED_PROCESS = 0x00000008


def dry_run(argv: list[str], cwd: Path | str, *, timeout: float = 120,
            launcher: Any = None) -> tuple[int, str]:
    """Run the driver's preflight (``argv`` from ``build_argv(..., dry_run=True)``) in the
    foreground and return ``(returncode, combined output)`` verbatim. A timeout is reported as
    returncode -1 with what was captured. ``launcher`` defaults to ``subprocess.run``."""
    import subprocess
    run = launcher if launcher is not None else subprocess.run
    if not isinstance(argv, list):
        raise TypeError("argv must be a list; no shell string is ever run")
    try:
        done = run(argv, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                   stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout if isinstance(exc.stdout, str) else ""
        return -1, partial + f"\n[dry run did not finish within {timeout:g} s]"
    return int(done.returncode), (done.stdout or "") + (done.stderr or "")


def _wrapped(run_id: str, argv: list[str]) -> list[str]:
    """``argv`` behind this module's wrapper, which writes the exit line when the run ends."""
    return [sys.executable, "-m", "arrayprobe.run_page", "_wrap", run_id, "--", *argv]


def launch_detached(argv: list[str], log_path: Path | str, cwd: Path | str, *,
                    run_id: str, popen: Any = None) -> int:
    """Start ``argv`` so it outlives the server: its own
    session (Windows: a new process group, detached from the console), stdin from the null
    device, stdout and stderr straight to ``log_path`` (never a pipe: it can hang), and
    a wrapper that writes ``=== <run_id> exited <code> <date> ===`` as the log's last line.
    Returns the wrapper's PID; the wrapper lives exactly as long as the run.
    ``popen`` defaults to ``subprocess.Popen``."""
    import subprocess
    if not isinstance(argv, list):
        raise TypeError("argv must be a list; no shell string is ever run")
    if not _RUN_ID_OK.match(run_id):
        raise ValueError(f"run id {run_id!r} is not one new_run_id makes")
    start = popen if popen is not None else subprocess.Popen
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    kwargs: dict[str, Any] = {"cwd": str(cwd), "stdin": subprocess.DEVNULL,
                              "stderr": subprocess.STDOUT, "close_fds": True}
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS
    else:
        kwargs["start_new_session"] = True
    with open(log_path, "ab") as log:
        log.write((f"=== {run_id} launched detached {_now_iso()} ===\n"
                   f"=== command: {' '.join(argv)} ===\n").encode())
        log.flush()
        proc = start(_wrapped(run_id, argv), stdout=log, **kwargs)
    pid = int(proc.pid)
    with open(log_path, "ab") as log:
        log.write((f"=== pid: {pid} (the wrapper; its python child does the work) ===\n"
                   "=== a log that stopped growing is not a dead run: the run has ended only "
                   "once a final line here reports its exit code ===\n").encode())
    return pid


def _hold_wakelock() -> None:
    """Keep Windows from sleeping while this process lives (``_detached_wrapper.sh``'s
    ES_CONTINUOUS|ES_SYSTEM_REQUIRED); released when the process exits. No-op elsewhere."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 -- a wakelock must never be the reason a run fails
        pass


def _wrap(args: list[str]) -> int:
    """``python -m arrayprobe.run_page _wrap <run_id> -- <argv...>``: run argv with this
    process's stdout and stderr (the log), then print the exit line."""
    import subprocess
    if len(args) < 3 or args[1] != "--" or not _RUN_ID_OK.match(args[0]):
        print("usage: python -m arrayprobe.run_page _wrap <run_id> -- <command> [args...]",
              file=sys.stderr)
        return 2
    run_id, argv = args[0], args[2:]
    _hold_wakelock()
    sys.stdout.flush()
    try:
        code = subprocess.call(argv, stdin=subprocess.DEVNULL)
    except OSError as exc:
        print(f"could not start {argv[0]!r}: {exc}", flush=True)
        code = 127
    print(f"=== {run_id} exited {code} {_now_iso()} ===", flush=True)
    return code


def _now_iso() -> str:
    import datetime as _dt
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def new_run_id(name: str, now: Any = None) -> str:
    """``<YYYYMMDD-HHMMSS>-<name>``; ``name`` must satisfy the form's whitelist."""
    import datetime as _dt
    if not isinstance(name, str) or not _NAME_OK.match(name):
        raise ValueError(f"run name {name!r} is not whitelisted")
    stamp = (now or _dt.datetime.now()).strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{name}"


def _runs_root(out: Path | str) -> Path:
    return Path(out).resolve() / RUNS_DIR


def write_record(out: Path | str, record: Mapping[str, Any]) -> Path:
    """Write ``record`` as ``<out>/_runs/<run_id>/run.json``; returns the path."""
    run_id = str(record["run_id"])
    if not _RUN_ID_OK.match(run_id):
        raise ValueError(f"run id {run_id!r} is not one new_run_id makes")
    path = _runs_root(out) / run_id / "run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(record), indent=2), encoding="utf-8")
    return path


def list_runs(out: Path | str) -> list[str]:
    """Run ids recorded under ``out``, newest first: folders whose name has the run-id shape
    and which hold a ``run.json``."""
    root = _runs_root(out)
    if not root.is_dir():
        return []
    ids = [p.name for p in root.iterdir()
           if p.is_dir() and _RUN_ID_OK.match(p.name) and (p / "run.json").is_file()]
    return sorted(ids, reverse=True)


def read_record(out: Path | str, run_id: str) -> dict[str, Any] | None:
    """The record for ``run_id``, or None. ``run_id`` reaches a path only after it matched an
    entry ``list_runs`` found on disk (the ``_valid_flight`` doctrine)."""
    if run_id not in list_runs(out):
        return None
    loaded: dict[str, Any] = json.loads(
        (_runs_root(out) / run_id / "run.json").read_text(encoding="utf-8"))
    return loaded


def start_run(form: Mapping[str, Any], *, cwd: Path | str | None = None, popen: Any = None,
              now: Any = None, runs_root: Path | str | None = None) -> dict[str, Any]:
    """Write the form's TOML into a new run folder, launch it detached and record it. The form
    must already have passed ``validate_form``; the run name is checked again here because it
    becomes a path.

    The run folder (TOML, log, ``run.json``) goes under ``<runs_root>/_runs``, the folder the
    server lists runs from; the products go to the form's ``out``. With no ``runs_root`` both
    are ``out``. They must agree with the server's ``run_root``, or the page that Launch opens
    cannot find its own run (2026-12-12: an output folder inside the working folder gave 404)."""
    run_id = new_run_id(str(form.get("name", "")), now)
    out = Path(str(form["out"])).resolve()
    home = Path(runs_root).resolve() if runs_root is not None else out
    run_dir = _runs_root(home) / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    toml_path = run_dir / "config.toml"
    toml_path.write_text(build_toml(form), encoding="utf-8")
    log_path = run_dir / "run.log"
    argv = build_argv(form, toml_path, dry_run=False)
    started = _now_iso()
    record: dict[str, Any] = {"run_id": run_id, "pid": None, "argv": argv,
                              "toml": str(toml_path), "log": str(log_path), "out": str(out),
                              "engine": str(form["engine"]), "started": started}
    try:
        record["pid"] = launch_detached(argv, log_path, cwd if cwd is not None else out,
                                        run_id=run_id, popen=popen)
    except Exception as exc:  # noqa: BLE001 - recorded, so the run page shows why
        record["state"] = "failed to start"
        record["error"] = f"{type(exc).__name__}: {exc}"
    write_record(home, record)
    return record


def _pid_alive(pid: int) -> bool:
    """Whether ``pid`` is running. Windows asks the kernel (MSYS ``ps`` misses native
    grandchildren, 2026-09-13); POSIX uses signal 0."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _started_epoch(record: Mapping[str, Any]) -> float:
    import datetime as _dt
    try:
        return _dt.datetime.fromisoformat(str(record["started"])).timestamp()
    except (KeyError, ValueError):
        return 0.0


#: path -> (size, mtime_ns, last 256 bytes, lines, sha1 of first 4 KiB); the status poll
#: re-reads only appended bytes.
_LOG_CACHE: dict[str, tuple[int, int, bytes, list[str], bytes, dict[str, Any]]] = {}
_HEAD = 4096
#: How often the line folds (stage timeline, verdict lines) ran over appended lines only
#: and over a whole log; read by tests/test_run_log_incremental.py.
_FOLD_STATS = {"incremental": 0, "full": 0}


def _fold_new(lines: list[str]) -> dict[str, Any]:
    _FOLD_STATS["full"] += 1
    return {"timeline": _timeline_fold(_timeline_start(), lines),
            "verdicts": [ln for ln in lines if _VERDICT_LINE.match(ln)],
            "exits": _exit_fold([], lines)}


def _fold_more(fold: dict[str, Any], new: list[str]) -> dict[str, Any]:
    _FOLD_STATS["incremental"] += 1
    _timeline_fold(fold["timeline"], new)
    fold["verdicts"].extend(ln for ln in new if _VERDICT_LINE.match(ln))
    _exit_fold(fold["exits"], new)
    return fold


def _exit_fold(exits: list[tuple[str, int]], lines: Iterable[str]) -> list[tuple[str, int]]:
    # Every wrapper exit line, as (run_id, code) in log order; run_status takes the last one
    # naming its run, as the whole-log reverse scan did.
    for line in lines:
        m = _EXIT_LINE.match(line)
        if m:
            exits.append((m.group("run_id"), int(m.group("code"))))
    return exits


def _log_lines(log: Path) -> list[str]:
    """The log's lines, exactly as ``read_text(errors="replace").splitlines()`` gives them.
    An unchanged file is not re-read; a grown one is read from the old end only when the
    old content ended on a newline and its last 256 bytes are unchanged; anything else
    (shrunk, rewritten, a partial last line) is read whole."""
    return _log_view(log)[0]


def _log_view(log: Path) -> tuple[list[str], dict[str, Any] | None]:
    # The log's lines and the line folds over exactly those lines (None for a missing log).
    # Appended lines are folded into the cached state; a whole read rebuilds it.
    if not log.is_file():
        _LOG_CACHE.pop(str(log), None)
        return [], None
    st = log.stat()
    key = str(log)
    hit = _LOG_CACHE.get(key)
    if hit and hit[0] == st.st_size and hit[1] == st.st_mtime_ns:
        return list(hit[3]), hit[5]
    with open(log, "rb") as fh:
        # A grown file is trusted as an append only when its first 4 KiB hash the same and
        # the 256 bytes at the old end are unchanged. Residual: a rewrite that keeps both the
        # first 4 KiB and the last 256 bytes at the old end, changes bytes between them and
        # then grows is read as an append; so is a same-size rewrite that also restores the
        # old mtime_ns. The run wrapper only appends, so neither arises from it.
        if hit and hit[0] < st.st_size and hit[2].endswith(b"\n"):
            head = hashlib.sha1(fh.read(min(_HEAD, hit[0]))).digest()
            fh.seek(hit[0] - len(hit[2]))
            data = fh.read()
            if head == hit[4] and data.startswith(hit[2]):
                new = data[len(hit[2]):]
                added = _decode_lines(new)
                lines = hit[3] + added
                fold = _fold_more(hit[5], added)
                # The head hash covers min(_HEAD, size) bytes, so a log still shorter than
                # _HEAD when last read needs it re-taken, or its next append reads whole.
                head_now = hit[4]
                if hit[0] < _HEAD:
                    fh.seek(0)
                    head_now = hashlib.sha1(fh.read(_HEAD)).digest()
                _LOG_CACHE[key] = (hit[0] + len(new), st.st_mtime_ns,
                                   (hit[2] + new)[-256:], lines, head_now, fold)
                return list(lines), fold
        fh.seek(0)
        data = fh.read()
    lines = _decode_lines(data)
    fold = _fold_new(lines)
    _LOG_CACHE[key] = (len(data), st.st_mtime_ns, data[-256:], lines,
                       hashlib.sha1(data[:_HEAD]).digest(), fold)
    return list(lines), fold


def _decode_lines(data: bytes) -> list[str]:
    import io
    wrapper = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="replace")
    return wrapper.read().splitlines()


def run_status(record: Mapping[str, Any], *, tail_lines: int = 40,
               alive: Any = None) -> dict[str, Any]:
    """What the page shows for one run: state, exit code (from the wrapper's exit line), the
    log's tail, verdict lines (OK / FAILED / Traceback / refused), the ``.call`` stamps written
    under ``out`` since the start, and the newest output file's mtime -- a chunked or ``--jobs``
    run is silent in its log for long stretches, so that mtime is the heartbeat.
    ``alive`` defaults to a process-table check of ``record['pid']``."""
    check = alive if alive is not None else _pid_alive
    log = Path(str(record["log"]))
    lines, fold = _log_view(log)
    if fold is None:
        fold = {"timeline": _timeline_start(), "verdicts": [], "exits": []}
    exit_code: int | None = None
    for run_id, code in reversed(fold["exits"]):
        if run_id == record.get("run_id"):
            exit_code = code
            break
    out = Path(str(record["out"]))
    since = _started_epoch(record)
    calls: list[str] = []
    newest = 0.0
    if out.is_dir():
        for p in out.rglob("*"):
            rel = p.relative_to(out)
            if rel.parts[:1] == (RUNS_DIR,) or not p.is_file():
                continue
            mtime = p.stat().st_mtime
            newest = max(newest, mtime)
            if p.suffix == ".call" and mtime >= since - 1:
                calls.append(rel.as_posix())
    is_alive = exit_code is None and bool(check(int(record.get("pid") or 0)))
    if exit_code is not None:
        state = "finished" if exit_code == 0 else "failed"
    elif record.get("state") == "failed to start":
        state = "failed to start"
    else:
        state = "running" if is_alive else "stopped"
    now = time.time()
    # A run that has ended is timed to its log's last write, not to the moment of viewing.
    end = now if is_alive or not log.is_file() else log.stat().st_mtime
    elapsed = int(max(0.0, end - since)) if since else None
    age = int(max(0.0, now - newest)) if newest else None
    return {"run_id": record.get("run_id"), "state": state, "alive": is_alive,
            "exit_code": exit_code, "log_tail": lines[-tail_lines:],
            "verdict_lines": list(fold["verdicts"]),
            "call_files": sorted(calls), "newest_output_mtime": newest or None,
            "elapsed_s": elapsed, "output_age_s": age,
            "stages": _timeline_finish(fold["timeline"], ended=state != "running",
                                       finished_ok=exit_code == 0)}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "_wrap":
        sys.exit(_wrap(sys.argv[2:]))
    print("usage: python -m arrayprobe.run_page _wrap <run_id> -- <command> [args...]",
          file=sys.stderr)
    sys.exit(2)


# --- HTTP surface (slice 3): the triage server's /run and /runs routes call these --------------

def _esc(value: Any) -> str:
    import html
    return html.escape(str(value))


#: One stylesheet for the four GUI pages (Run, Runs, a run, its results), inline so the page
#: needs no static route and no network: system fonts only. Light and dark follow the browser.
_CSS = """
[hidden]{display:none!important}
.term{text-decoration:underline dotted;cursor:help}
.term a{color:inherit;text-decoration:inherit}
.gl dt:target{background:var(--line)}
:root{color-scheme:light dark;--bg:#F4F8FB;--card:#FFFFFF;--ink:#0B1F3A;--muted:#3A5068;
 --line:#D3E0EA;--ice:#28709F;--beam:#00B4D8;--blue:#28709F;--blue-ink:#1F5F88;
 --green:#1B7A4B;--amber:#9A6A00;--red:#B3261E;--field-line:#6F8599;--on-accent:#FFFFFF;
 --code-bg:#0D1117;--code-ink:#D7DDE5;--fig-bg:#FFFFFF}
@media (prefers-color-scheme:dark){:root{--bg:#07121F;--card:#0E2034;--ink:#E6EEF5;
 --muted:#A9BCCD;--line:#1E3A55;--ice:#7CC4EC;--beam:#00B4D8;--blue:#3F8FC4;--blue-ink:#9AD8F5;
 --green:#2E9E66;--amber:#C99A2E;--red:#F2B8B5;--field-line:#56708A;--on-accent:#07121F;
 --code-bg:#010409;--code-ink:#D7DDE5;--fig-bg:#1E1E1E}}
*{box-sizing:border-box;min-width:0}
html{font-size:17px}
html,body{margin:0}
body{background:var(--bg);color:var(--ink);overflow-x:clip;
 font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px;padding:14px 28px;
 background:var(--card);border-bottom:1px solid var(--line);position:relative;color:var(--ink)}
header::after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:2px;opacity:.8;
 background:linear-gradient(90deg,transparent,var(--beam) 20%,var(--beam) 80%,transparent)}
header .logo{display:flex;align-items:center}
header .logo svg{height:42px;width:auto}
header .titles{display:grid;gap:4px}
header h1{margin:0;font-size:clamp(24px,3vw,30px);line-height:1.15;font-weight:700}
header nav{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:15px}
header a{color:var(--blue-ink);text-decoration:none;border-bottom:1px solid var(--line)}
header a[aria-current=page]{font-weight:700;border-bottom:3px solid var(--beam)}
header .brand{margin:0;font-size:14px;font-weight:600;letter-spacing:.02em;color:var(--muted)}
.light-only{display:flex}.dark-only{display:none}
@media (prefers-color-scheme:dark){.light-only{display:none}.dark-only{display:flex}}
.shell{display:grid;grid-template-columns:240px 1fr;min-height:calc(100vh - 72px)}
@media (max-width:760px){.shell{grid-template-columns:1fr}}
nav.rail{border-right:1px solid var(--line);padding:22px 14px;background:var(--card)}
nav.rail h4{font-size:14px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);
 margin:22px 10px 6px}
nav.rail h4:first-child{margin-top:0}
nav.rail a{display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:8px;
 color:var(--ink);text-decoration:none;min-height:44px}
nav.rail a[aria-current=page]{background:color-mix(in srgb,var(--ice) 14%,transparent);
 font-weight:600}
nav.rail .soon{opacity:.75}
nav.rail .soon em{font-style:normal;font-size:14px;color:var(--muted);margin-left:auto}
.beam{height:2px;background:var(--beam);opacity:.6;margin:6px 0 14px}
main{max-width:1180px;width:100%;padding:28px 36px 48px;display:grid;gap:20px;
 align-content:start}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px}
.card h2{margin:0 0 14px;font-size:19px;line-height:1.25}
.card h3{margin:16px 0 8px;font-size:15px;overflow-wrap:anywhere}
.grid{display:grid;gap:14px 18px;
 grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr))}
label{display:grid;gap:5px;font-size:14px;font-weight:600;color:var(--muted)}
label.check{display:flex;align-items:center;gap:10px;font-weight:500;color:var(--ink);
 font-size:15px;min-height:44px}
input,select{font:inherit;font-size:16px;color:var(--ink);background:var(--bg);
 border:1px solid var(--field-line);border-radius:8px;padding:9px 11px;min-height:44px;width:100%}
input[type=checkbox]{width:20px;height:20px;min-height:0;accent-color:var(--blue)}
:focus-visible{outline:3px solid var(--blue);outline-offset:2px}
header :focus-visible{outline-color:var(--beam)}
details{border-top:1px solid var(--line)}
summary{cursor:pointer;font-weight:650;padding:12px 0;min-height:44px}
fieldset{border:0;margin:0;padding:0 0 14px}
legend{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.actions{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
button{font:inherit;font-weight:650;font-size:16px;border-radius:8px;padding:11px 20px;
 min-height:44px;border:1px solid var(--blue);background:var(--card);color:var(--blue-ink);
 cursor:pointer}
button.primary{background:var(--blue);color:var(--on-accent)}
button:disabled{opacity:.45;cursor:not-allowed}
.hint{font-size:14px;color:var(--muted);margin:0}
.msg{border-left:4px solid var(--amber)}
.verdict{border-left:6px solid var(--line)}
.verdict[data-kind=ok]{border-left-color:var(--green)}
.verdict[data-kind=fail]{border-left-color:var(--red)}
.verdict[data-kind=busy]{border-left-color:var(--amber)}
.verdict ul{margin:8px 0 0;padding-left:20px}
.field{display:grid;gap:5px;align-content:start}
.fhead{display:flex;align-items:center;gap:8px}
.fhead label{display:block}
button.tip{min-height:26px;min-width:26px;padding:0;border-radius:999px;
 font:italic 700 13px/1 Georgia,serif}
small.help{font-size:14px;color:var(--ink);background:var(--bg);border-radius:6px;padding:6px 9px}
textarea{font:inherit;font-size:15px;color:var(--ink);background:var(--bg);
 border:1px solid var(--field-line);border-radius:8px;padding:9px 11px;width:100%;resize:vertical}
pre{margin:0;background:var(--code-bg);color:var(--code-ink);border-radius:10px;padding:14px 16px;
 font:14px/1.5ui-monospace,"Cascadia Mono",Consolas,monospace;overflow:auto;max-height:60vh}
pre:empty{display:none}
.status{display:flex;flex-wrap:wrap;gap:10px 24px;align-items:center;font-size:15px}
.badge{display:inline-block;padding:4px 12px;border-radius:999px;font-weight:700;
 font-size:14px;background:var(--line);color:var(--ink)}
.badge[data-state=running]{background:var(--amber);color:var(--on-accent)}
.badge[data-state=finished],.badge[data-state=done]{background:var(--green);color:var(--on-accent)}
.badge[data-state=failed],.badge[data-state=stopped]{background:var(--red);color:var(--on-accent)}
a.button{display:inline-block;font-weight:650;font-size:16px;border-radius:8px;
 padding:11px 20px;background:var(--blue);color:var(--on-accent);text-decoration:none}
ol.steps{margin:0;padding:0;list-style:none;display:grid;gap:10px;
 grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr))}
ol.steps li{display:grid;gap:6px;align-content:start;padding:12px 14px;border-radius:10px;
 background:var(--bg);border-top:4px solid var(--line)}
ol.steps li[data-state=running]{border-top-color:var(--amber)}
ol.steps li[data-state=done]{border-top-color:var(--green)}
ol.steps li[data-state=failed],ol.steps li[data-state="not run"]{border-top-color:var(--red)}
ol.steps .badge{justify-self:start}
progress{width:100%;height:10px;accent-color:var(--blue)}
ul.files{margin:0;padding:0;list-style:none;display:grid;gap:6px}
ul.files li{padding:6px 10px;background:var(--bg);border-radius:6px;overflow-wrap:anywhere;
 font:14px/1.4 ui-monospace,"Cascadia Mono",Consolas,monospace}
ul.files a{color:var(--blue-ink)}
.plots{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))}
.plots figure{margin:0;background:var(--fig-bg);border-radius:10px;padding:8px;
 border:1px solid var(--line)}
.plots figcaption{font-size:14px;color:var(--muted);padding:4px 6px;overflow-wrap:anywhere}
.plots img{display:block;max-width:100%;height:auto;background:var(--fig-bg)}
.plots .note{font-size:14px;color:var(--ink);margin:8px 6px 4px;line-height:1.45}
.runhead{display:flex;flex-wrap:wrap;gap:12px 28px;align-items:center}
.runhead dl{display:flex;flex-wrap:wrap;gap:8px 24px;margin:0}
.runhead dt{font-size:14px;color:var(--muted)}
.runhead dd{margin:0;font-size:16px;white-space:nowrap;overflow:hidden;
text-overflow:ellipsis;max-width:34ch}
.ftable.files td{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:46ch}
.tech{display:none}
body.show-tech .tech{display:revert}
.techswitch{font-size:14px;color:var(--muted);display:flex;gap:6px;align-items:center;margin-left:auto;white-space:nowrap}
.levers{display:flex;flex-direction:column;gap:10px}
.lever{display:grid;grid-template-columns:minmax(16rem,26rem) 1fr 3.5rem;gap:14px;
align-items:center}
.lever output{text-align:right;font-variant-numeric:tabular-nums}
.lever input[type=checkbox]{justify-self:start}
.lever.changed span,.lever.changed{color:var(--ice)}
.lever.switch{display:flex;gap:10px;align-items:center}
.levers .button{align-self:flex-start}
details>summary{cursor:pointer;list-style:none}
.explain{margin-top:6px}
.explain>summary{font-weight:500;color:var(--muted)}
.explain>summary::after{content:''}
.explain p{margin:4px 0;color:var(--ink)}
details>summary h2{display:inline}
details>summary::after{content:' (show)';color:var(--muted);font-size:14px}
details[open]>summary::after{content:' (hide)'}
#tail{white-space:pre;overflow-x:auto}
.runhead .actions{margin-left:auto}
.ftable{width:100%;border-collapse:collapse;font-size:15px}
.ftable th,.ftable td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);
 vertical-align:top}
.ftable td.mono{font-family:ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
.ftable button{min-height:32px;padding:4px 12px;font-size:14px}
.copied{font-size:14px;color:var(--muted);margin-left:8px}
img{max-width:100%;height:auto;display:block}
.loader{display:flex;align-items:center;gap:14px}
.loader svg{width:72px;height:72px;flex:none}
.tiles{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(160px,1fr))}
.tile{padding:12px 14px;border:1px solid var(--line);border-radius:10px;font-size:14px}
.tile strong{display:block;font-size:22px}
ol.steps li strong::before{content:"";display:inline-block;width:14px;height:14px;
 margin-right:8px;border-radius:50%;border:2px solid var(--line);vertical-align:-2px}
ol.steps li[data-state=running] strong::before{border-color:var(--amber)}
ol.steps li[data-state=done] strong::before{background:var(--green);border-color:var(--green)}
.cards{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
.cards a.card{display:block;text-decoration:none;color:inherit}
.cards a.card h2{color:var(--blue-ink)}
.pix svg{max-width:100%;height:auto}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""


_ASSETS = Path(__file__).with_name("gui_assets")


def _asset(name: str) -> str:
    """One SVG from the package's ``gui_assets`` folder, read once at import."""
    return (_ASSETS / name).read_text(encoding="utf-8").strip()


LOGO_SVG = _asset("logo_c4d_L2_light.svg")
LOGO_DARK_SVG = _asset("logo_c4d_L2_dark.svg")
FAVICON_SVG = _asset("mark_c2_favicon.svg")
LOADER_SVG = _asset("loader_morph.svg")
FAVICON_URI = "data:image/svg+xml," + urllib.parse.quote(FAVICON_SVG, safe="")

# The left rail, in display order: (address, label, group). A new section is one row here.
# An address of None is listed as coming and is not a link.
SECTIONS: list[tuple[str | None, str, str]] = [
    ("/start", "Start", "Pipeline"),
    ("/run", "New run", "Pipeline"),
    ("/runs", "Runs", "Pipeline"),
    ("/compare", "Compare runs", "Pipeline"),
    ("/", "Particle triage", "Pipeline"),
    ("/notebooks", "Notebooks", "Notebooks"),
    ("/glossary", "Glossary", "Help"),
]


def _rail(current: str | None) -> str:
    """The section rail generated from ``SECTIONS``; ``current`` is marked ``aria-current``."""
    out, group = [], None
    for href, label, grp in SECTIONS:
        if grp != group:
            out.append(f"<h4>{_esc(grp)}</h4>")
            group = grp
        if href is None:
            out.append(f'<a class="soon" aria-disabled="true">{_esc(label)}<em>soon</em></a>')
        else:
            cur = ' aria-current="page"' if href == current else ""
            out.append(f'<a href="{href}"{cur}>{_esc(label)}</a>')
    return f'<nav class="rail" aria-label="Sections">{"".join(out)}</nav>'


def _current_section(nav: str) -> str | None:
    """The rail section a page belongs to, read from its header links' ``aria-current``."""
    m = re.search(r'href="([^"]*)" aria-current="page"', nav)
    here = m.group(1) if m else None
    if here is None:
        return "/runs" if "/runs/" in nav else None
    if here.startswith("/runs/"):
        return "/runs"
    return here


def _page_tabs(nav: str) -> str:
    """The header keeps only the links the rail does not already show (a run's own pages),
    so no address appears twice on screen."""
    rail = {href for href, _, _ in SECTIONS if href is not None}
    links = [m.group(0) for m in re.finditer(r'<a href="([^"]*)"[^>]*>.*?</a>', nav)
             if m.group(1) not in rail]
    return f'<nav class="tabs">{"".join(links)}</nav>' if links else ""


#: The "Show technical names" switch, on every page: plain names by default, the real file and
#: variable names when on; remembered in the browser between visits.
_TECH_SWITCH = ('<label class="techswitch"><input type="checkbox" id="showtech"> '
                "Show technical names</label>")
_TECH_JS = ('(function () {\n'
"  var box = document.getElementById('showtech');\n"
'  var on = false;\n'
"  try { on = localStorage.getItem('arrayprobe.showTech') === '1'; } catch (e) {}\n"
"  document.body.classList.toggle('show-tech', on);\n"
'  if (box) {\n'
'    box.checked = on;\n'
"    box.addEventListener('change', function () {\n"
"      document.body.classList.toggle('show-tech', box.checked);\n"
"      try { localStorage.setItem('arrayprobe.showTech', box.checked ? '1' : '0'); } catch (e) {}\n"
'    });\n'
'  }\n'
'})();\n')


def _page(title: str, nav: str, body: str, script: str = "") -> str:
    """A whole GUI page: head with the stylesheet and favicon, the header (wordmark, title
    and page links), the section rail, and ``body`` inside ``<main>``. ``title`` and ``nav``
    arrive already escaped."""
    tail = f"<script>{_TECH_JS}{script}</script>"
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<link rel="icon" type="image/svg+xml" href="{FAVICON_URI}">'
            f"<title>{title}</title><style>{_CSS}</style></head><body>"
            f'<header><a class="logo" href="/" aria-label="arrayprobe">'
            f'<span class="light-only">{LOGO_SVG}</span>'
            f'<span class="dark-only">{LOGO_DARK_SVG}</span></a>'
            f'<div class="titles"><p class="brand">arrayprobe {_esc(_version())}</p>'
            f"<h1>{title}</h1>{_page_tabs(nav)}</div>{_TECH_SWITCH}</header>"
            f'<div class="shell">{_rail(_current_section(nav))}'
            f"<main>{body}</main></div>{tail}</body></html>")


def _options(values: Iterable[str], selected: Any = None) -> str:
    return "".join(f'<option value="{_esc(v)}"{" selected" if str(v) == str(selected) else ""}>'
                   f'{_esc(v)}</option>' for v in values)


def _profile_select_options(selected: Any = None) -> str:
    """The Profile select's options: one per profile, value = the name ``--profile`` takes."""
    from .config import _ALIASES
    chosen = _ALIASES.get(str(selected), selected)  # a loaded CONSTANT spelling selects its entry
    return "".join(
        f'<option value="{_esc(v)}" title="{_esc(py)}"'
        f'{" selected" if str(v) == str(chosen) else ""}>'
        f'{_esc(label)}</option>' for v, label, py in profile_options())


def _field(row: Mapping[str, Any], values: Mapping[str, Any]) -> str:
    """One input for a schema row, named ``table.key``; a bool is a blank/true/false choice."""
    name = f"{row['table']}.{row['key']}"
    label = f"{_esc(row['key'])} ({_esc(row['kind'])}; engines {_esc(', '.join(row['engines']))})"
    if "default" in row:
        label += f" default {_esc(row['default'])}"
    given = values.get(name)
    if row["kind"] == "bool":
        shown = "" if given is None else str(given).lower()
        return (f'<label>{label} <select name="{_esc(name)}"><option value=""></option>'
                f'{_options(("true", "false"), shown)}</select></label>')
    if isinstance(given, list):
        shown = ", ".join(map(str, given))
    else:
        shown = "" if given is None else given
    return f'<label>{label} <input name="{_esc(name)}" value="{_esc(shown)}"></label>'


#: The sections the form tucks into one closed "More settings" area: heading (a short sentence)
#: and a plain label per key. The TOML key stays in a ``tech`` span, shown by the switch.
MORE_SETTINGS: dict[str, tuple[str, dict[str, str]]] = {
    "outputs": ("What files to write", {
        "analysis_ready": "Analysis-ready files", "arm": "ARM-format files",
        "enhanced_attributed": "Enhanced files with per-particle attributes",
        "faithful_attributed": "Faithful files with per-particle attributes",
        "parquet": "Parquet tables", "zarr": "Zarr stores"}),
    "tas": ("Airspeed (how fast the probe moved through the air)", {
        "cutoff_mps": "Highest airspeed accepted (metres per second)",
        "default_mps": "Airspeed to assume when none is recorded (metres per second)",
        "search": "Folders to search for an airspeed file",
        "source": "Where the airspeed comes from"}),
    "time_offset": ("Shifting the probe's clock", {
        "seconds": "Shift (seconds)", "evidence": "Why this shift is used",
        "tas_clock": "Which clock the airspeed file uses"}),
    "v35": ("Processing options", {
        "iNewHabit": "Use the newer particle-shape scheme", "iQC": "Quality-control mode"}),
    "combine": ("Combining two probes", {"borrowed": "Borrow values from the paired probe"}),
}


def _plain_field(row: Mapping[str, Any], values: Mapping[str, Any]) -> str:
    """One input with a plain label; the key, kind and engines sit in a ``tech`` span."""
    name = f"{row['table']}.{row['key']}"
    plain = MORE_SETTINGS[row["table"]][1].get(row["key"], str(row["key"]).replace("_", " "))
    engines = ", ".join(e for e in row["engines"] if e != "3.1.4")
    tech = f"{name} ({row['kind']}; engines {engines})"
    label = f'{_esc(plain)}<span class="tech"> [{_esc(tech)}]</span>'
    if "default" in row:
        label += f" (default {_esc(row['default'])})"
    given = values.get(name)
    if row["kind"] == "bool":
        shown = "" if given is None else str(given).lower()
        return (f'<label>{label} <select name="{_esc(name)}"><option value=""></option>'
                f'{_options(("true", "false"), shown)}</select></label>')
    if isinstance(given, list):
        shown = ", ".join(map(str, given))
    else:
        shown = "" if given is None else given
    return f'<label>{label} <input name="{_esc(name)}" value="{_esc(shown)}"></label>'


def render_fields(schema: Iterable[Mapping[str, Any]] | None = None,
                  values: Mapping[str, Any] | None = None) -> str:
    """One input per schema key a form may post (the optional tables), named ``table.key``.
    ``[enhancements]`` keeps its own fold; the other tables sit under plain headings in one
    closed "More settings" area. The input type follows the key's kind."""
    if schema is None:
        from .config import schema as _schema
        schema = _schema()
    values = values or {}
    groups: dict[str, list[str]] = {}
    for row in schema:
        if row["table"] in MORE_SETTINGS:
            groups.setdefault(row["table"], []).append(_plain_field(row, values))
        elif row["table"] in OPTIONAL_SECTIONS:
            groups.setdefault(row["table"], []).append(_field(row, values))
    out = "".join(f"<details><summary>[{_esc(t)}] settings</summary><fieldset>"
                  f"<legend>[{_esc(t)}]</legend><div class=\"grid\">{''.join(groups[t])}"
                  f"</div></fieldset></details>"
                  for t in OPTIONAL_SECTIONS if t in groups and t not in MORE_SETTINGS)
    inner = "".join(
        f'<fieldset><legend>{_esc(MORE_SETTINGS[t][0])}<span class="tech"> [{_esc(t)}]</span>'
        f'</legend><div class="grid">{"".join(groups[t])}</div></fieldset>'
        for t in OPTIONAL_SECTIONS if t in groups and t in MORE_SETTINGS)
    if inner:
        out += f"<details><summary>More settings</summary>{inner}</details>"
    return out


_LOAD_NAMES = ("engine", "preset", "probe", "tas_file", "stages", "name")


#: What ``load_values`` says about a run file it will not load. Generic on purpose: the
#: loader's own message can quote a value from the file, and the page echoes this text.
LOAD_REFUSED = "the run file could not be loaded as an arrayprobe configuration"
LOAD_OUTSIDE = "the run file is outside the working folder"


def load_values(path: str, root: Path | str | None = None) -> tuple[dict[str, Any], str | None]:
    """Form values read from a run.toml through ``config.load_config``; a file the loader
    refuses gives ``({}, LOAD_REFUSED)``. With ``root`` set, a path that resolves outside it
    gives ``({}, LOAD_OUTSIDE)`` and is not opened (the same confinement as ``list_dir``)."""
    import tomllib

    from .config import ConfigError, load_config
    if root is not None:
        try:
            inside = _inside(Path(path).resolve(), Path(root).resolve())
        except (OSError, ValueError, RuntimeError):
            inside = False
        if not inside:
            return {}, LOAD_OUTSIDE
    try:
        load_config(path)
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except (ConfigError, OSError, ValueError):
        return {}, LOAD_REFUSED
    values: dict[str, Any] = {}
    run = data.get("run", {})
    for key in _LOAD_NAMES:
        if key in run:
            values[key] = run[key]
    if "profile" in data.get("fidelity", {}):
        values["profile"] = data["fidelity"]["profile"]
    if "raw" in run:
        # One path per line: raw_list splits the posted field on lines, so a comma join read
        # back as one path (seen 2026-12-12).
        values["raw"] = "\n".join(raw_list(run["raw"]))
    if "out" in run:
        values["out"] = run["out"]
    for table in OPTIONAL_SECTIONS:
        for key, val in data.get(table, {}).items():
            values[f"{table}.{key}"] = val
    return values, None


#: One line of help per Run-page field: shown as the hover tooltip and, from the (i) button
#: beside the field, as text under it (keyboard and touch). One table, so the two never differ.
FIELD_HELP: dict[str, str] = {
    "engine": "Which processing engine runs: 3.5 (UIOOPS v3.5, the default), soda2 (SODA-2), "
              "or 3.1.4 (only to reproduce an archived ORACLES product; needs Port validation).",
    "preset": "Named settings for one probe and project: probe type, channel and sizing method. "
              "DEMO_2DS_H goes with the demo flight from `arrayprobe make-demo-flight`.",
    "profile": "Which source tree's thresholds the run uses. Every run names one; none is "
               "assumed. stock-v3.5 is stock UIOOPS v3.5; the oracles profiles reproduce the "
               "ORACLES processing.",
    "probe": "The probe type for engine 3.5 when the preset does not fix it (2DS, HVPS, CIP...).",
    "soda2_probe": "SODA-2's own name for the probe; used only when the engine is soda2.",
    "tas_file": "The aircraft's true-airspeed file, which turns counts into concentrations. "
                "The demo flight writes one beside its raw file (*.aircraft.cdf).",
    "raw": "The raw probe file or files to process, as full paths, one per line.",
    "out": "The folder the outputs are written to.",
    "name": "A short label for this run in the Runs list.",
    "protective": "Corrections for upstream defects that destroy data; auto lets the run "
                  "decide (only auto is honoured for UIOOPS runs).",
    "stages": "Which stages to run: 2 read raw, 3 image processing, 4 size distribution "
              "(default 234).",
    "jobs": "How many files to process at once.",
    "s2_jobs": "How many parts to read one raw file in, in parallel (same output).",
    "chunks": "How many parallel chunks to split one file's image processing into (same "
              "output).",
}


def _help(key: str) -> tuple[str, str]:
    """``(title attribute, (i) button plus hidden help text)`` for a Run-page field."""
    text = _esc(FIELD_HELP[key])
    return (f' title="{text}"',
            f'<button type="button" class="tip" aria-label="About this field" '
            f'aria-controls="help-{key}" aria-expanded="false">i</button>'
            f'<small class="help" id="help-{key}" hidden>{text}</small>')


def render_form(schema: Iterable[Mapping[str, Any]] | None = None,
                values: Mapping[str, Any] | None = None, message: str | None = None) -> str:
    """The Run page: the form, posted as JSON to ``/run`` (``dry_run`` true first). ``values``
    prefills it (names as in the form); ``message`` is shown above it."""
    values = values or {}

    def v(key: str) -> str:
        return _esc(values.get(key, ""))

    def _o(key: str, choices: Iterable[str]) -> str:
        return _options(choices, values.get(key))

    soda2_chosen = values.get("probe") if values.get("engine") == "soda2" else None

    def _chk(key: str) -> str:
        return " checked" if values.get(key) else ""

    profile_opts = _profile_select_options(values.get("profile"))
    engine_now = str(values.get("engine") or ENGINES[0])
    hide_v35 = engine_now == "soda2"
    hide_soda2 = engine_now != "soda2"
    hide_pv = engine_now != "3.1.4"

    def fld(key: str, label: str, control: str, hidden: bool = False) -> str:
        title, tip = _help(key)
        button, text = tip.split("<small", 1)
        return (f'<div class="field" id="field-{key}"{" hidden" if hidden else ""}>'
                f'<div class="fhead"><label for="f-{key}"{title}>{label}'
                f'</label>{button}</div>{control}<small{text}</div>')

    def sel(key: str, opts: str, blank: bool = False) -> str:
        first = '<option value=""></option>' if blank else ""
        return f'<select id="f-{key}" name="{key}">{first}{opts}</select>'

    def inp(key: str, extra: str = "") -> str:
        return f'<input id="f-{key}" name="{key}" value="{v(key)}"{extra}>'

    note = (f'<div class="card msg"><p id="msg"><strong>{_esc(message)}</strong></p></div>'
            if message else "")
    nav = _nav("/run")
    num = ' inputmode="numeric"'
    body = f"""{note}
<form id="f" class="card">
<h2>Flight</h2>
<div class="grid">
{fld("engine", "Engine", sel("engine", _o("engine", ENGINES)))}
{fld("preset", "Preset", sel("preset", _o("preset", preset_choices())))}
{fld("profile", "Profile (required)",
     sel("profile", profile_opts, True))}
{fld("probe", "Probe (v3.5)",
     sel("probe", _o("probe", probe_choices_v35()), True), hide_v35)}
{fld("soda2_probe", "Probe (SODA-2)",
     sel("soda2_probe", _options(probe_choices_soda2(), soda2_chosen), True), hide_soda2)}
{fld("tas_file", "TAS file", inp("tas_file"))}
</div>
<h2 style="margin-top:22px">Files</h2>
<div class="grid">
{fld("raw", "Raw file(s), one per line",
     f'<textarea id="f-raw" name="raw" rows="3">{v("raw")}</textarea>')}
{fld("out", "Output folder", inp("out"))}
{fld("name", "Run name", inp("name"))}
</div>
<details><summary>Speed and options</summary><div class="grid">
{fld("protective", "Protective", sel("protective", _o("protective", PROTECTIVE_MODES)))}
{fld("stages", "Stages", inp("stages"))}
{fld("jobs", "Parallel files", inp("jobs", num))}
{fld("s2_jobs", "Raw-file decode jobs", inp("s2_jobs", num))}
{fld("chunks", "Chunks", inp("chunks", num))}
<label class="check"><input type="checkbox" name="jit" value="1"{_chk("jit")}>
JIT kernels</label>
<label class="check" id="check-port_validation"{" hidden" if hide_pv else ""}><input
type="checkbox" name="port_validation" value="1"
{_chk("port_validation")}> Port validation (engine 3.1.4 only)</label>
<label class="check"><input type="checkbox" name="provenance" value="1"{_chk("provenance")}>
Particle provenance (engine 3.5 only, off by default)</label>
</div></details>
{render_fields(schema, values)}
<div class="actions" style="margin-top:18px">
<button type="button" data-dry="1">Check (dry run)</button>
<button type="button" data-dry="0" id="launch" disabled class="primary">Launch</button>
<button type="button" id="save">Save settings</button>
<p class="hint">Launch opens once a dry run passes on the form as it stands. Save settings
writes the form as a run file in the working folder.</p>
</div>
</form>
<div id="verdict" class="card verdict" role="status" aria-live="polite" hidden></div>
<pre id="out"></pre>"""
    script = """
function collect() {
  var form = {};
  new FormData(document.getElementById('f')).forEach(function (v, k) {
    if (v !== '') form[k] = v;
  });
  // One probe name on the wire: the SODA-2 select posts as `probe` when the engine is soda2.
  if (form.engine === 'soda2') { form.probe = form.soda2_probe; }
  delete form.soda2_probe;
  if (form.engine !== '3.1.4') delete form.port_validation;
  if (form.probe === undefined) delete form.probe;
  return form;
}
// Show only the probe list and the options that belong to the chosen engine.
function engineFields() {
  var e = document.getElementById('f-engine').value;
  document.getElementById('field-probe').hidden = (e === 'soda2');
  document.getElementById('field-soda2_probe').hidden = (e !== 'soda2');
  document.getElementById('check-port_validation').hidden = (e !== '3.1.4');
}
document.getElementById('f-engine').addEventListener('change', engineFields);
engineFields();
// The (i) beside a field opens its one-line help under it (the same text as the tooltip).
document.querySelectorAll('#f button.tip').forEach(function (t) {
  t.onclick = function () {
    var help = document.getElementById(t.getAttribute('aria-controls'));
    help.hidden = !help.hidden;
    t.setAttribute('aria-expanded', String(!help.hidden));
  };
});
// The verdict of the last check or launch, in words, above the dry-run text.
function verdict(kind, title, lines) {
  var box = document.getElementById('verdict');
  box.dataset.kind = kind;
  box.textContent = '';
  var h = document.createElement('strong');
  h.textContent = title;
  box.appendChild(h);
  if (lines.length) {
    var ul = document.createElement('ul');
    lines.forEach(function (t) {
      var li = document.createElement('li'); li.textContent = t; ul.appendChild(li);
    });
    box.appendChild(ul);
  }
  box.hidden = false;
}
document.querySelectorAll('#f button[data-dry]').forEach(function (b) {
  b.onclick = function () {
    var form = collect();
    var snapshot = JSON.stringify(form);
    form.dry_run = b.dataset.dry === '1';
    var label = b.textContent;
    b.disabled = true;
    b.textContent = form.dry_run ? 'Checking...' : 'Launching...';
    verdict('busy', form.dry_run ? 'Checking the run (dry run)...' : 'Launching the run...',
            []);
    fetch('/run', {method: 'POST', headers: {'Content-Type': 'application/json'},
                   body: JSON.stringify(form)})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j.run_id && !form.dry_run) { location.href = '/runs/' + j.run_id; return; }
        // Launch is enabled only if the form still equals the one that was checked.
        if (form.dry_run) document.getElementById('launch').disabled =
          !(j.ok && JSON.stringify(collect()) === snapshot);
        if (j.ok) {
          verdict('ok', form.dry_run ? 'Check passed: Launch runs exactly this.'
                                     : 'Launched.', []);
        } else {
          verdict('fail', 'Not ready to run: fix these and check again.',
                  (j.errors || []).length ? j.errors : ['the check did not pass; see below']);
        }
        document.getElementById('out').textContent =
          (j.errors || []).join('\\n') + (j.dry_run_text || '');
      })
      .catch(function () {
        verdict('fail', 'No answer from the arrayprobe GUI server.',
                ['Is `arrayprobe gui` still running in its terminal? Start it again, then '
                 + 'reload this page.']);
      })
      .finally(function () {
        b.textContent = label;
        if (b.dataset.dry === '1') b.disabled = false;
      });
  };
});
// Save settings: the form, validated as for a check, written as a run file to reload later.
document.getElementById('save').onclick = function () {
  var b = this;
  b.disabled = true;
  fetch('/run/save', {method: 'POST', headers: {'Content-Type': 'application/json'},
                      body: JSON.stringify(collect())})
    .then(function (r) { return r.json(); })
    .then(function (j) {
      if (j.ok) {
        verdict('ok', 'Saved to ' + j.path + '; load it later with Load.',
                ['Load: open /run?load=' + j.path]);
      } else {
        verdict('fail', 'Not saved: fix these and save again.', j.errors || []);
      }
    })
    .catch(function () {
      verdict('fail', 'No answer from the arrayprobe GUI server.',
              ['Is `arrayprobe gui` still running in its terminal?']);
    })
    .finally(function () { b.disabled = false; });
};
document.getElementById('f').addEventListener('input', function () {
  document.getElementById('launch').disabled = true;
});
"""
    return _page("Run a flight", nav, body, script)


def _run_flight(record: Mapping[str, Any]) -> str:
    """The raw file(s) a run was given, read from the ``config.toml`` the run page wrote
    (``[run] raw``, or ``[soda2] fn``); an em dash when the file cannot be read."""
    try:
        import tomllib
        cfg = tomllib.loads(Path(str(record["toml"])).read_text(encoding="utf-8"))
        raw = (cfg.get("run") or {}).get("raw") or (cfg.get("soda2") or {}).get("fn")
        names = [Path(str(p)).name for p in ([raw] if isinstance(raw, str) else raw or [])]
    except (KeyError, OSError, ValueError, TypeError):
        names = []
    if not names:
        names = _argv_raw_names(record)
    if not names:
        return "\u2014"
    return names[0] if len(names) == 1 else f"{names[0]} (+{len(names) - 1} more)"


def _argv_raw_names(record: Mapping[str, Any]) -> list[str]:
    """The raw files named on the command line after the run's TOML (``arrayprobe run
    run.toml <raw> ...``, as the demo is started); empty when the record has no argv."""
    argv = record.get("argv")
    if not isinstance(argv, list):
        return []
    args = [str(a) for a in argv]
    tomls = [i for i, a in enumerate(args) if a.lower().endswith(".toml")]
    if not tomls:
        return []
    return [Path(a).name for a in args[tomls[0] + 1:] if not a.startswith("-")]


def _run_row(run_root: Path | str, run_id: str) -> str:
    """One table row of the Runs page, from the run's own record and status; any value that
    cannot be read shows an em dash."""
    dash = "\u2014"
    try:
        record = read_record(run_root, run_id)
        status = run_status(record) if record is not None else None
    except (OSError, ValueError, KeyError):
        record, status = None, None
    link = f'<a href="/runs/{_esc(run_id)}">{_esc(run_id)}</a>'
    if record is None or status is None:
        return f"<tr><td>{link}</td>" + f"<td>{dash}</td>" * 5 + "</tr>"
    started = str(record.get("started") or "")
    when = _esc(started.replace("T", " ")[:19]) if started else dash
    state = _esc(status.get("state") or dash)
    took = dash if status.get("elapsed_s") is None else _hms(status.get("elapsed_s"))
    return (f'<tr><td>{link}</td><td>{when}</td><td>{_esc(_run_flight(record))}</td>'
            f'<td>{_esc(record.get("engine") or dash)}</td>'
            f'<td><span class="badge" data-state="{state}">{state}</span></td>'
            f'<td>{took}</td></tr>')


def render_runs(run_root: Path | str | None) -> str:
    """HTML for ``GET /runs``: a table of the runs recorded under ``run_root``, newest first
    (name linked to its page, start time, raw file, engine, state, time taken); ``None`` (no
    root yet) lists none."""
    ids = list_runs(run_root) if run_root is not None else []
    rows = "".join(_run_row(run_root, i) for i in ids) if run_root is not None else ""
    table = (f'<table class="ftable"><thead><tr><th>Run</th><th>Started</th><th>Flight / raw '
             f'file</th><th>Engine</th><th>State</th><th>Time taken</th></tr></thead>'
             f'<tbody>{rows}</tbody></table>') if rows else "<p>none</p>"
    body = f'<section class="card"><h2>Recorded runs, newest first</h2>{table}</section>'
    return _page("Runs", _nav("/runs"), body)


_POLL_JS = (
    "function _hms(s){if(s===null||s===undefined)return '\u2013';var h=Math.floor(s/3600),"
    "m=Math.floor(s%3600/60),x=s%60;return (h?h+' h ':'')+(h||m?m+' min ':'')+x+' s';}"
    "function _stageNote(s){if(s.state==='not needed')return 'not needed';"
    "var c=s.planned||s.done;var n=(s.planned?s.done+' of '+s.planned:s.done)"
    "+(c===1?' file':' files');"
    "if(s.skipped)n+=', '+s.skipped+' already there';"
    "if(s.percent!==null)n+=' \\u00b7 '+s.percent.toFixed(0)+'%';"
    "return n;}"
    "var rid='__RID__';function poll(){fetch('/runs/'+rid+'/status.json')"
    ".then(function(r){if(!r.ok)throw new Error(r.status);return r.json();}).then(function(j){"
    "document.getElementById('lost').hidden=true;"
    "var s=document.getElementById('state');s.textContent=j.state;s.dataset.state=j.state;"
    "document.title=j.state+' \u00b7 Run '+rid;"
    "document.getElementById('exit').textContent=(j.exit_code===null?'still running':"
    "j.exit_code);"
    "document.getElementById('elapsed').textContent=_hms(j.elapsed_s);"
    "document.getElementById('elapsedlabel').textContent=(j.state==='running'?"
    "'Running for':'Took');"
    "document.getElementById('age').textContent=(j.output_age_s===null?'none yet':"
    "_hms(j.output_age_s)+' ago');"
    "var bad=(j.state==='failed'||j.state==='stopped');var f=document.getElementById('fail');"
    "f.hidden=!bad;if(bad){var v=(j.verdict_lines||[]).slice(-3);"
    "document.getElementById('why').textContent=(j.state==='stopped'?"
    "'It stopped without finishing: the computer may have slept or the process was killed.':"
    "(v.length?v.join(' \u00b7 '):'It ended with exit code '+j.exit_code+"
    "'; the log below shows why.'));}"
    "document.getElementById('see').hidden=(j.state!=='finished');"
    "var ul=document.getElementById('calls');ul.textContent='';"
    "(j.call_files||[]).forEach(function(c){var li=document.createElement('li');"
    "li.textContent=c;ul.appendChild(li);});"
    "document.getElementById('tail').textContent=(j.tail||[]).join('\\n');"
    "var ol=document.getElementById('stages');ol.textContent='';"
    "(j.stages||[]).forEach(function(s){var li=document.createElement('li');"
    "li.dataset.state=s.state;var h=document.createElement('strong');h.textContent=s.label;"
    "var b=document.createElement('span');b.className='badge';b.dataset.state=s.state;"
    "b.textContent=s.state;var d=document.createElement('span');d.className='hint';"
    "d.textContent=_stageNote(s);li.appendChild(h);li.appendChild(b);li.appendChild(d);"
    "if(s.percent!==null){var g=document.createElement('progress');g.max=100;"
    "g.value=s.percent;g.textContent=s.percent+'%';li.appendChild(g);}"
    "ol.appendChild(li);});"
    "var nd=(j.stages||[]).filter(function(s){return s.state!=='not needed';});"
    "document.getElementById('stagesdone').textContent=nd.filter(function(s){"
    "return s.state==='done';}).length+' of '+nd.length;"
    "if(j.state!=='running')document.getElementById('loader').hidden=true;"
    "if(j.state==='running')setTimeout(poll,3000);})"
    ".catch(function(){var l=document.getElementById('lost');l.hidden=false;"
    "l.textContent='Lost contact with the arrayprobe server at '+new Date().toLocaleTimeString()+"
    "'. A run already started keeps going; restart arrayprobe gui to follow it. Retrying.';"
    "setTimeout(poll,10000);});}"
    "poll();")


def _version() -> str:
    """The package version for the header, read lazily (a broken install still renders)."""
    try:
        from arrayprobe import __version__
        return str(__version__)
    except Exception:
        return ""


def _nav(current: str, rid: str | None = None) -> str:
    """The header navigation, in the same order on every page; ``current`` is this page's
    address, marked with ``aria-current``. ``rid`` arrives already escaped."""
    links = [("/run", "New run"), ("/runs", "Runs"), ("/", "Particle triage")]
    if rid is not None:
        links += [(f"/runs/{rid}", "Run and log"), (f"/runs/{rid}/results", "Results")]
    cur = ' aria-current="page"'
    return "".join(f'<a href="{href}"{cur if href == current else ""}>{text}</a>'
                   for href, text in links)


def _render_stages(stages: Iterable[Mapping[str, Any]]) -> str:
    """The processing chain's steps as list items (the page script redraws them on refresh)."""
    items = []
    for s in stages:
        state = _esc(s.get("state"))
        n = s.get("done", 0)
        done = f"{n} of {s['planned']}" if s.get("planned") else f"{n}"
        note = ("not needed" if s.get("state") == "not needed"
                else f"{done} file{'' if (s.get('planned') or n) == 1 else 's'}")
        if s.get("skipped"):
            note += f", {s['skipped']} already there"
        when = (f"{s['first']}" + (f" to {s['last']}" if s.get("last") else "")
                if s.get("first") else "")
        bar = ""
        if s.get("percent") is not None:
            pct = float(s["percent"])
            bar = f'<progress max="100" value="{pct:.1f}">{pct:.0f}%</progress>'
            note += f" · {pct:.0f}%"
        items.append(f'<li data-state="{state}" title="{_esc(when)}">'
                     f'<strong>{_esc(s.get("label"))}</strong>'
                     f'<span class="badge" data-state="{state}">{state}</span>'
                     f'<span class="hint">{_esc(note)}</span>{bar}</li>')
    return "".join(items)


def _hms(seconds: Any) -> str:
    """A duration in seconds as "1 h 2 min 3 s" (an en dash when unknown)."""
    if seconds is None:
        return "\u2013"
    s = int(seconds)
    h, m, x = s // 3600, s % 3600 // 60, s % 60
    return (f"{h} h " if h else "") + (f"{m} min " if h or m else "") + f"{x} s"


def _age(seconds: Any) -> str:
    """How long ago the newest output was written, or "none yet"."""
    return "none yet" if seconds is None else f"{_hms(seconds)} ago"


_ERROR_WORDS = re.compile(r"error|exception|failed|traceback|refus", re.IGNORECASE)
_STAGE_PLAIN = (("S2", "Reading the raw probe file"), ("S3", "Image processing"),
                ("S4", "Size distribution"))


def _clock_seconds(text: Any) -> int | None:
    # "HH:MM:SS" as seconds since midnight, or None.
    try:
        h, m, x = (int(part) for part in str(text).split(":"))
    except (TypeError, ValueError):
        return None
    return h * 3600 + m * 60 + x


def _stage_span(row: Mapping[str, Any]) -> str:
    # The logged first-start to last-finish time of a stage, or "" when the log lacks one.
    a, b = _clock_seconds(row.get("first")), _clock_seconds(row.get("last"))
    if a is None or b is None:
        return ""
    return _hms((b - a) % 86400)


def _kept_line(record: Mapping[str, Any], out: Path) -> str:
    # "N of M particles kept (x %)" from the first processed-particle file the frozen record
    # lists, read the way the results page reads it; "" when none is known or readable.
    for rel in record.get("rejects") or []:
        if rel not in (record.get("outputs") or []):
            continue
        from arrayprobe import quicklook
        try:
            from arrayprobe_uiops.sizedist_core import GOOD_REJECT_CODES
            rows = quicklook.reject_counts(out / rel)
        except (quicklook.QuicklookError, OSError, RuntimeError, KeyError, ImportError):
            continue
        total = sum(n for _, n, _ in rows)
        if not total:
            continue
        kept = sum(n for code, n, _ in rows if code in GOOD_REJECT_CODES)
        return f"{kept:,} of {total:,} particles kept ({100.0 * kept / total:.2f} %)."
    return ""


def render_summary(record: Mapping[str, Any], status: Mapping[str, Any]) -> str:
    """The "What happened" card on the run page: one plain line per stage from the stage
    timeline (done, running or not reached, with the logged duration), and, for a finished
    run, the particles kept and the number of output files; for a failed run the last error
    line of the log. Built only from what the page already knows; a line it has no fact for
    is left out."""
    lines: list[str] = []
    stages = {s.get("stage"): s for s in status.get("stages") or []}
    for key, label in _STAGE_PLAIN:
        row = stages.get(key)
        if row is None:
            continue
        state = row.get("state")
        span = _stage_span(row)
        if state == "done":
            text = "done" + (f", took {span}" if span else "")
        elif state == "running":
            text = "running now"
            if row.get("percent") is not None:
                text += f", {float(row['percent']):.0f} % through the current file"
        elif state == "failed":
            text = "stopped part-way"
        elif state == "skipped":
            text = "already there from an earlier run, so skipped"
        elif state == "not needed":
            text = "not needed for this run"
        elif state == "waiting":
            text = "not reached yet"
        else:
            text = "not reached"
        lines.append(f"{label}: {text}.")
    other = stages.get("S4c")
    if other is not None and other.get("state") in ("done", "running", "failed"):
        span = _stage_span(other)
        word = {"done": "done" + (f", took {span}" if span else ""),
                "running": "running now", "failed": "stopped part-way"}[other["state"]]
        lines.append(f"Combining probes: {word}.")
    state = status.get("state")
    if state == "finished":
        kept = _kept_line(record, Path(str(record.get("out"))))
        if kept:
            lines.append(kept)
        outputs = record.get("outputs")
        if outputs:
            n = len(outputs)
            lines.append(f"{n} output file{'' if n == 1 else 's'} written; each is "
                         "described in the table on the results page.")
    elif state in ("failed", "stopped", "failed to start"):
        tail = [t for t in status.get("log_tail") or [] if str(t).strip()]
        err = next((t for t in reversed(tail) if _ERROR_WORDS.search(str(t))), None)
        if err is None and status.get("verdict_lines"):
            err = status["verdict_lines"][-1]
        if err:
            lines.append(f"The last error in the log: {str(err).strip()} "
                         "(the full log is below).")
    if not lines:
        return ""
    items = "".join(f"<li>{_esc(t)}</li>" for t in lines)
    return f'<section class="card" id="summary"><h2>What happened</h2><ul>{items}</ul></section>'


def render_run(record: Mapping[str, Any], status: Mapping[str, Any]) -> str:
    """HTML for ``GET /runs/<run_id>``: state, exit code, ``.call`` stamps and the
    HTML-escaped log tail from ``run_status``; the page polls
    ``status.json`` every 3 s while running."""
    tail = "\n".join(_esc(line) for line in status.get("log_tail", []))
    calls = "".join(f"<li>{_esc(c)}</li>" for c in status.get("call_files", []))
    rid = _esc(record.get("run_id"))
    state = _esc(status.get("state"))
    nav = _nav(f"/runs/{rid}", rid)
    code = status.get("exit_code")
    failed = status.get("state") in ("failed", "stopped")
    if status.get("state") == "stopped":
        why = ("It stopped without finishing: the computer may have slept or the process "
               "was killed.")
    else:
        verdicts = list(status.get("verdict_lines") or [])[-3:]
        why = (" · ".join(verdicts) if verdicts else
               f"It ended with exit code {code}; the log below shows why.")
    fail_card = (f'<section id="fail" class="card verdict" data-kind="fail" role="alert"'
                 f'{"" if failed else " hidden"}><h2>The run did not finish</h2>'
                 f'<p id="why">{_esc(why) if failed else ""}</p></section>')
    finished = status.get("state") == "finished"
    stages = list(status.get("stages") or [])
    needed = [s for s in stages if s.get("state") != "not needed"]
    done_n = sum(1 for s in needed if s.get("state") == "done")
    stage_n = len(needed)
    running = status.get("state") == "running"
    loader = (f'<section id="loader" class="card loader" aria-hidden="true"'
              f'{"" if running else " hidden"}>'
              f'{LOADER_SVG if running else ""}<span>Processing</span></section>')
    body = (f'{_synthetic_banner(record)}'
            f'<p id="lost" class="card verdict" data-kind="fail" role="alert" hidden></p>'
            f'{fail_card}'
            f'<section class="card status"><span>State <span id="state" class="badge" '
            f'data-state="{state}" role="status">{state}</span></span>'
            f'<span class="tech">Exit code <strong id="exit">'
            f'{"still running" if code is None else _esc(code)}</strong></span>'
            f'<a id="see" class="button" href="/runs/{rid}/results"'
            f'{"" if finished else " hidden"}>See results</a>'
            f'<span class="hint"{"" if running else " hidden"}>updates every 3 s</span>'
            f'</section>'
            f'{loader}'
            f'<section class="tiles"><div class="tile"><span id="elapsedlabel">'
            f'{"Running for" if running else "Took"}</span>'
            f' <strong id="elapsed">'
            f'{_hms(status.get("elapsed_s"))}</strong></div>'
            f'<div class="tile"{"" if running else " hidden"}>Last output written <strong id="age">'
            f'{_age(status.get("output_age_s"))}</strong></div>'
            f'<div class="tile">Stages done <strong id="stagesdone">{done_n} of {stage_n}'
            f'</strong></div></section>'
            f'<section class="card"><h2>Processing chain</h2><ol id="stages" class="steps">'
            f'{_render_stages(status.get("stages") or [])}</ol></section>'
            f'{render_summary(record, status)}'
            f'<section class="card"><details{" open" if running or failed else ""}>'
            f'<summary><h2>Log</h2></summary><pre id="tail">{tail}</pre></details></section>'
            f'<section class="card tech"><h2>Run records (technical)</h2>'
            f'<ul id="calls" class="files">{calls}</ul></section>')
    return _page(f"Run {rid}", nav, body, _POLL_JS.replace("__RID__", rid))


#: Small fixed shadow images for the start page's explainer, one string per slice, "#" a
#: shadowed diode: a droplet, a column, a plate, an aggregate and an edge-touching fragment.
_SHADOWS: tuple[tuple[str, ...], ...] = (
    ("..##..", ".####.", "######", "######", ".####.", "..##.."),
    ("..##..", "..##..", "..##..", "..##..", "..##..", "..##.."),
    ("..#...", ".###.#", "######", "#.###.", "..#...", "......"),
    (".#..#.", "####..", ".#####", "..##.#", ".####.", "#..#.."),
    ("##....", "###...", "##....", "#.....", "......", "......"),
)


def _shadow_strip() -> str:
    """The explainer's shadow images as one inline SVG, 6 diodes by 6 slices each."""
    px, gap = 10, 24
    rects = []
    for i, img in enumerate(_SHADOWS):
        x0 = i * (6 * px + gap)
        rects.append(f'<rect x="{x0}" y="0" width="{6 * px}" height="{6 * px}" '
                     f'fill="none" stroke="currentColor" stroke-opacity="0.3"/>')
        for r, row in enumerate(img):
            for c, ch in enumerate(row):
                if ch == "#":
                    rects.append(f'<rect x="{x0 + c * px}" y="{r * px}" width="{px}" '
                                 f'height="{px}" fill="currentColor"/>')
    width = len(_SHADOWS) * (6 * px + gap) - gap
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {6 * px}" '
            f'width="{width}" height="{6 * px}" role="img" aria-label="Five particle '
            f'shadow images">{"".join(rects)}</svg>')


def render_glossary() -> str:
    """HTML for ``GET /glossary``: every entry of ``gui_glossary`` alphabetically, each with an
    anchor id and its existing definition."""
    entries = [f'<dt id="{_gloss.slug(word)}">{_esc(word)}</dt>'
               f"<dd>{_esc(_gloss.GLOSSARY[word])}</dd>"
               for word in sorted(_gloss.GLOSSARY, key=str.lower)]
    body = ('<section class="card"><h2>Glossary</h2>'
            f'<dl class="gl">{"".join(entries)}</dl></section>')
    return _page("Glossary", '<a href="/glossary" aria-current="page">Glossary</a>', body)


def render_start() -> str:
    """HTML for ``GET /start``: three task cards and a short explainer of what the probe
    records."""
    cards = (("/run", "Process my own data",
              "Choose a raw probe file, an engine and a preset, and launch a run."),
             ("/runs", "Open earlier results",
              "Every run recorded here, newest first, with its log and plots."))
    demo = (f'<form class="card task" method="post" action="{DEMO_ROUTE}" '
            f'onsubmit="this.querySelector(&quot;button&quot;).disabled = true">'
            f"<h2>Try the demo flight</h2>"
            f"<p>One click writes a realistic-looking synthetic flight "
            f"({DEMO_SECONDS} s of cloud passes drawn from invented distributions; "
            f"not a measurement) and processes it.</p>"
            f'<button type="submit" class="primary">Run the synthetic demo</button></form>')
    tiles = demo + "".join(
        f'<a class="card task" href="{h}"><h2>{_esc(t)}</h2><p>{_esc(d)}</p></a>'
        for h, t, d in cards)
    body = (f'<section class="cards">{tiles}</section>'
            f'<section class="card"><h2>What the probe sees</h2>'
            f"<p>An optical array probe shines a laser across a row of photodiodes. A "
            f"particle passing through casts a shadow, recorded one slice at a time; stacked, "
            f"the slices form a shadow image, one pixel per diode. From left to right: a "
            f"droplet, a column, a plate, an aggregate, and a fragment touching the edge of "
            f"the array.</p><div class=\"pix\">{_shadow_strip()}</div>"
            f"<p>arrayprobe sizes each shadow, decides whether to keep it (edge-touching and "
            f"shattered fragments are rejected), and counts the kept particles per size bin "
            f"per second.</p></section>")
    links = [("/start", "Start")]
    nav = "".join(f'<a href="{h}" aria-current="page">{t}</a>' for h, t in links)
    return _page("Start", nav, body)


def _windows_drives() -> list[str]:
    """Drive roots present on this machine (``C:\\`` style), for the picker's top level."""
    lister = getattr(os, "listdrives", None)
    if lister is not None:
        return sorted(lister())
    return [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{c}:\\")]


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def list_dir(path: str | None, root: Path | str | None = None) -> tuple[int, dict[str, Any]]:
    """``(status, JSON body)`` listing one folder for the file picker: names and kinds only,
    folders first, never file contents.

    With ``root`` set the listing is confined to it: ``path`` is resolved and refused (403) when
    it lies outside the resolved root, and an entry whose resolved target leaves the root (a
    symlink or junction out) is left out. With no ``path`` the reply is the root itself, or,
    when unconfined, the drive letters on Windows and ``/`` elsewhere."""
    root_p = Path(root).resolve() if root is not None else None
    if not path:
        if root_p is not None:
            path = str(root_p)
        elif os.name == "nt":
            return 200, {"ok": True, "dir": "", "parent": None,
                         "folders": [{"name": d, "path": d} for d in _windows_drives()],
                         "files": []}
        else:
            path = "/"
    try:
        target = Path(path).resolve()
    except (OSError, ValueError, RuntimeError):
        return 404, {"ok": False, "errors": ["folder not found"]}
    if root_p is not None and not _inside(target, root_p):
        return 403, {"ok": False, "errors": ["folder is outside the allowed root"]}
    if not target.is_dir():
        return 404, {"ok": False, "errors": ["folder not found"]}
    try:
        entries = list(os.scandir(target))
    except OSError:
        return 403, {"ok": False, "errors": ["folder cannot be read"]}
    folders: list[dict[str, str]] = []
    files: list[dict[str, Any]] = []
    for entry in entries:
        try:
            real = Path(entry.path).resolve()
            if root_p is not None and not _inside(real, root_p):
                continue
            if entry.is_dir():
                folders.append({"name": entry.name, "path": str(real)})
            else:
                files.append({"name": entry.name, "path": str(real),
                              "size": entry.stat().st_size})
        except OSError:
            continue
    folders.sort(key=lambda e: e["name"].lower())
    files.sort(key=lambda e: e["name"].lower())
    parent = target.parent if target.parent != target else None
    if root_p is not None and target == root_p:
        parent = None
    return 200, {"ok": True, "dir": str(target), "parent": str(parent) if parent else None,
                 "folders": folders, "files": files}


def allowed_hosts(port: int, bound_host: str | None = None) -> set[str]:
    """The ``Host`` values that name this server: loopback by address and by name, and the
    address it is bound to. The one list the host check and ``same_origin`` both use."""
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if bound_host:
        hosts.add(f"{bound_host}:{port}")
    return hosts


def host_ok(headers: Any, port: int, bound_host: str | None = None) -> bool:
    """True when the ``Host`` header names this server (refuses DNS rebinding)."""
    return headers.get("Host", "") in allowed_hosts(port, bound_host)


def same_origin(headers: Any, port: int, bound_host: str | None = None) -> bool:
    """True when ``Host`` (and ``Origin``, when sent) name this server. A missing ``Origin``
    passes, because browsers omit it on simple GETs; the ``Host`` check is what stops a page
    that rebinds its DNS name to this address."""
    if not host_ok(headers, port, bound_host):
        return False
    origin = headers.get("Origin")
    return origin is None or origin in {f"http://{h}" for h in allowed_hosts(port, bound_host)}


def handle_post(form: Mapping[str, Any], headers: Any, port: int, *,
                cwd: Path | str | None = None,
                runs_root: Path | str | None = None,
                bound_host: str | None = None) -> tuple[int, dict[str, Any]]:
    """``(status, JSON body)`` for ``POST /run``: refuse a foreign origin, validate against the
    whitelists, then either dry-run the driver's preflight or launch detached. A second
    Launch of the same run name in the same second (a double click) gets 409, never a 500;
    a launch that fails leaves its run folder marked ``failed to start``, not half-written."""
    if not same_origin(headers, port, bound_host):
        return 403, {"ok": False, "errors": ["cross-origin request refused"]}
    errors = validate_form(form)
    if errors:
        return 400, {"ok": False, "errors": errors}
    if form.get("dry_run"):
        import tempfile
        with tempfile.TemporaryDirectory(prefix="arrayprobe_run_") as tmp:
            toml_path = Path(tmp) / "config.toml"
            toml_path.write_text(build_toml(form), encoding="utf-8")
            code, text = dry_run(build_argv(form, toml_path, dry_run=True),
                                 cwd if cwd is not None else tmp)
        return 200, {"ok": code == 0, "errors": [], "dry_run_text": text, "run_id": None}
    try:
        record = start_run(form, cwd=cwd, runs_root=runs_root)
    except FileExistsError:
        return 409, {"ok": False, "errors": [RUN_ALREADY_STARTING]}
    if record.get("error"):
        return 500, {"ok": False, "errors": [f"the run could not start: {record['error']}"],
                     "run_id": record["run_id"]}
    return 200, {"ok": True, "errors": [], "dry_run_text": "", "run_id": record["run_id"]}


#: The reply to a second Launch of the same run in the same second (a double click).
RUN_ALREADY_STARTING = ("A run with this name was started a moment ago and is already "
                        "starting. Open it from the runs list.")
#: The route the Start page's demo card posts to.
DEMO_ROUTE = "/start/demo"
#: The demo run's name; the run id ends in it, so every list says the flight is synthetic.
DEMO_RUN_NAME = "demo-synthetic"
#: Seconds of synthetic flight the demo card writes: shorter than the command line's 110 s
#: so a first run finishes quickly, still long enough for several cloud passes.
DEMO_SECONDS = 60
#: The demo flight's file name: ``base<YYMMDDhhmmss>`` so the combine step can read a date.
DEMO_STEM = "base160101000000"
#: The reply to a demo click on a server started without a run root.
DEMO_NO_RUN_ROOT = ("The demo needs a folder to write its run into, and this server has none. "
                    "Restart it with --run-root <folder>.")
#: The words every page about a demo run shows.
SYNTHETIC_NOTE = ("Realistic-looking SYNTHETIC flight: drawn from invented distributions, "
                  "not a measurement.")


def start_demo(headers: Any, port: int, run_root: Path | str, *, popen: Any = None,
               now: Any = None, seconds: int = DEMO_SECONDS,
               bound_host: str | None = None) -> tuple[int, str]:
    """``(status, location or error text)`` for ``POST /start/demo``.

    Refuses a foreign origin; otherwise writes the realistic-looking synthetic flight, its
    synthetic aircraft file and its ``run.toml`` (what ``make-demo-flight --realistic
    --with-config`` writes) into ``<run_root>/_runs/<run_id>/flight``, launches ``arrayprobe
    run <run.toml> <flight> --yes`` detached, records the run and returns 303 to its page.

    The run folder is always created new (``-2``, ``-3`` ... are appended when a run of the
    same second exists), so the demo never enters another run's folder. A provisional record
    (state ``preparing``, no pid) is written as soon as the folder exists; if building the
    flight or launching fails, the error is saved in the record and the redirect still goes
    to the run page, which shows it. Nothing is deleted."""
    if not same_origin(headers, port, bound_host):
        return 403, "cross-origin request refused"
    home = Path(run_root).resolve()
    base_id = new_run_id(DEMO_RUN_NAME, now)
    for n in range(1, 1000):
        run_id = base_id if n == 1 else f"{base_id}-{n}"
        run_dir = _runs_root(home) / run_id
        try:
            run_dir.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            continue
        break
    else:
        return 409, "too many demo runs started in the same second"
    flight_dir = run_dir / "flight"
    flight_dir.mkdir()
    log_path = run_dir / "run.log"
    record: dict[str, Any] = {"run_id": run_id, "pid": None, "argv": [], "toml": "",
                              "log": str(log_path), "out": str(flight_dir), "engine": "3.5",
                              "started": _now_iso(), "synthetic": True,
                              "note": SYNTHETIC_NOTE, "state": "preparing"}
    write_record(home, record)
    try:
        from arrayprobe.tools.make_demo_flight import write_demo_run_toml
        from arrayprobe.tools.make_realistic_demo_flight import (
            build_realistic_demo_flight,
            write_realistic_aircraft,
        )
        raw, _stats = build_realistic_demo_flight(flight_dir / f"{DEMO_STEM}.2DS",
                                                  n_seconds=seconds)
        aircraft = write_realistic_aircraft(raw, n_seconds=seconds)
        toml_path = write_demo_run_toml(raw, aircraft)
        argv = [sys.executable, "-m", "arrayprobe", "run", str(toml_path), str(raw), "--yes"]
        record.update(argv=argv, toml=str(toml_path), started=_now_iso())
        record["pid"] = launch_detached(argv, log_path, flight_dir, run_id=run_id,
                                        popen=popen)
        record["state"] = "launched"
    except Exception as exc:  # noqa: BLE001 - any failure is shown on the run page
        record["state"] = "failed to start"
        record["error"] = f"{type(exc).__name__}: {exc}"
    write_record(home, record)
    return 303, f"/runs/{run_id}"


def _synthetic_banner(record: Mapping[str, Any]) -> str:
    """A notice for a run of the synthetic demo flight, and the error of a run that could not
    start; empty for any other run."""
    error = record.get("error")
    failed = (f'<p class="card verdict" data-kind="fail" role="alert">The run could not '
              f'start: {_esc(error)}</p>') if error else ""
    if not record.get("synthetic"):
        return failed
    return f'<p class="card verdict synthetic" role="note">{_esc(SYNTHETIC_NOTE)}</p>{failed}'


#: The suffix of a run file saved from the Run page.
SAVED_SUFFIX = ".run.toml"


def save_settings(form: Mapping[str, Any], headers: Any, port: int,
                  root: Path | str,
                  bound_host: str | None = None) -> tuple[int, dict[str, Any]]:
    """``(status, JSON body)`` for ``POST /run/save``: write the form as a run file in ``root``.

    The form is validated as for a dry run (``validate_form``) and written by ``build_toml``,
    the writer Launch uses, so the saved file is the one Launch would write and
    ``load_values`` (``/run?load=``) reads it back. The file is ``<root>/<file>.run.toml``,
    where ``file`` defaults to the run name; an existing file is never replaced (``-2``,
    ``-3`` ... are appended), and a target that resolves outside ``root`` is refused."""
    if not same_origin(headers, port, bound_host):
        return 403, {"ok": False, "errors": ["cross-origin request refused"]}
    errors = validate_form(form)
    if errors:
        return 400, {"ok": False, "errors": errors}
    stem = form.get("file") or form.get("name")
    if not isinstance(stem, str) or not _NAME_OK.match(stem) or stem.strip(".") == "":
        return 400, {"ok": False,
                     "errors": ["file name must be 1-64 of letters, digits, '.', '_', '-'"]}
    try:
        root_p = Path(root).resolve()
    except (OSError, ValueError, RuntimeError):
        return 400, {"ok": False, "errors": ["the working folder cannot be resolved"]}
    if not root_p.is_dir():
        return 400, {"ok": False, "errors": ["the working folder does not exist"]}
    text = build_toml(form)
    for n in range(1, 1000):
        target = root_p / (stem + ("" if n == 1 else f"-{n}") + SAVED_SUFFIX)
        try:
            if not _inside(target.resolve(), root_p):
                return 403, {"ok": False, "errors": [LOAD_OUTSIDE]}
            with open(target, "x", encoding="utf-8") as fh:
                fh.write(text)
        except FileExistsError:
            continue
        except (OSError, ValueError, RuntimeError):
            return 500, {"ok": False, "errors": ["the run file could not be written"]}
        return 200, {"ok": True, "errors": [], "path": str(target)}
    return 409, {"ok": False, "errors": ["too many saved files with this name"]}


def get_run_page(run_root: Path | str | None, run_id: str) -> tuple[int, str]:
    """``(status, HTML)`` for ``GET /runs/<run_id>``. The id reaches a path only after it
    matched a record listed on disk."""
    if (run_root is None or not _RUN_ID_OK.match(run_id)
            or run_id not in list_runs(run_root)):
        return 404, f"unknown run {_esc(run_id)!r}"
    record = read_record(run_root, run_id)
    if record is None:
        return 404, f"unknown run {_esc(run_id)!r}"
    return 200, render_run(record, run_status(record))


def get_run_status_json(run_root: Path | str | None, run_id: str) -> tuple[int, dict[str, Any]]:
    """``(status, JSON body)`` for ``GET /runs/<run_id>/status.json``: ``state``, ``tail``,
    ``pid`` and the rest of ``run_status``. The id must be a plain run-id name and must match a
    record listed on disk before it reaches a path; anything else is 404."""
    if (run_root is None or not _RUN_ID_OK.match(run_id)
            or run_id not in list_runs(run_root)):
        return 404, {"ok": False, "errors": ["unknown run"]}
    record = read_record(run_root, run_id)
    if record is None:
        return 404, {"ok": False, "errors": ["unknown run"]}
    body = run_status(record)
    body["tail"] = body["log_tail"]
    body["pid"] = record.get("pid")
    return 200, body


# --- results page ------------------------------------------------------------------------------

_SD_SUFFIXES = (".nc", ".cdf")
#: The variable that makes a netCDF output a size distribution the quick-look plots can draw
#: (``quicklook.psd_png`` reads it); a stage-2 decode or a particle file has none.
_SD_MARKER = "conc_minR"


def _is_size_distribution(path: Path) -> bool:
    """Whether ``path`` is a netCDF file holding ``conc_minR``; any file that cannot be opened
    as netCDF is not one."""
    if not path.name.lower().endswith(_SD_SUFFIXES):
        return False
    try:
        import netCDF4
        with netCDF4.Dataset(path) as ds:
            return _SD_MARKER in ds.variables
    except (OSError, RuntimeError, ValueError):
        return False


def _has_rejects(path: Path) -> bool:
    """Whether ``path`` is a netCDF file holding ``image_auto_reject`` (a processed-particle
    file, which ``quicklook.rejects_png`` draws)."""
    if not path.name.lower().endswith(_SD_SUFFIXES):
        return False
    try:
        import netCDF4
        with netCDF4.Dataset(path) as ds:
            return "image_auto_reject" in ds.variables
    except (ImportError, OSError, RuntimeError, ValueError):
        return False


_STAMP_CAP = 20000
_quicklook_lock = threading.Lock()

#: Rendered quick-look PNGs, keyed by (path, mtime_ns, size, kind, dark). A finished run's
#: outputs do not change, so a repeated request (theme toggle back, page reload) is served
#: from memory instead of re-running matplotlib; a rewritten file has a new key. Bounded.
_PNG_CACHE: dict[tuple[str, int, int, str, bool], bytes] = {}
_PNG_CACHE_MAX = 64


def cached_quicklook_png(path: Path, kind: str, make: Any, *, dark: bool) -> bytes:
    """``make(path, dark=dark)``, memoised on the file's identity (path, mtime_ns, size)."""
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size, kind, bool(dark))
    with _quicklook_lock:
        hit = _PNG_CACHE.get(key)
        if hit is not None:
            return hit
        png = make(path, dark=dark)
        if len(_PNG_CACHE) >= _PNG_CACHE_MAX:
            _PNG_CACHE.pop(next(iter(_PNG_CACHE)))
        _PNG_CACHE[key] = png
        return png


def quicklook_etag(path: Path, kind: str, *, dark: bool) -> str:
    """A strong ETag for the PNG ``cached_quicklook_png`` would return: a hash of the same
    key (path, mtime_ns, size, kind, dark), so it changes exactly when the cache key does."""
    st = path.stat()
    key = f"{path}\0{st.st_mtime_ns}\0{st.st_size}\0{kind}\0{int(bool(dark))}"
    return '"' + hashlib.sha1(key.encode("utf-8", "surrogatepass")).hexdigest() + '"'


def _etag_matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    tags = [t.strip() for t in if_none_match.split(",")]
    return "*" in tags or etag in tags


def _source_label(rel: str) -> str:
    """Which processing step wrote a file, in words, to tell apart two files with one plain name."""
    name = Path(rel).name.lower()
    if name.startswith("sd."):
        return "from the size-distribution step"
    if name.startswith("proc."):
        return "from the image-processing step"
    if ".combined." in name:
        return "for the combined product"
    if name.endswith(".aircraft.cdf"):
        return "the aircraft file supplied"
    if name.endswith((".tas.csv", ".decode", ".nv.csv", ".mk.csv")):
        return "recorded in the raw probe file"
    return Path(rel).name


def run_outputs(record: Mapping[str, Any]) -> list[str]:
    """Output files the run wrote, as paths relative to the record's ``out``: every file under
    it modified since the run started, excluding the run folders and the ``.call`` stamps."""
    out = Path(str(record["out"]))
    since = _started_epoch(record)
    found: list[str] = []
    if out.is_dir():
        for p in out.rglob("*"):
            rel = p.relative_to(out)
            if rel.parts[:1] == (RUNS_DIR,) or not p.is_file() or p.suffix == ".call":
                continue
            if p.stat().st_mtime >= since - 1:
                found.append(rel.as_posix())
    return sorted(found)


#: The share of particles coded ``'h'`` above which the results page explains the code.
HOLLOW_NOTE_SHARE = 0.10


def hollow_note(counts: Iterable[tuple[str, int, str]]) -> str:
    """The plain-language note on reject code ``'h'`` for ``quicklook.reject_counts`` rows,
    or ``""`` when ``'h'`` holds no more than ``HOLLOW_NOTE_SHARE`` of the particles."""
    rows = list(counts)
    total = sum(n for _, n, _ in rows)
    hollow = sum(n for code, n, _ in rows if code == "h")
    if not total or hollow / total <= HOLLOW_NOTE_SHARE:
        return ""
    pct = round(100.0 * hollow / total)
    return (f"About {pct} % of particles are coded 'h' "
            f"({_gloss.term('hollow particle', 'hollow')}, kept). In stock UIOOPS v3.5 "
            "the hollow test looks one pixel off the particle centre, so small solid particles "
            "(2-4 pixels across) are flagged hollow; they are still counted in the size "
            "distribution. The engine's hollow-window correction fixes the flag; it is off by "
            "default and turned on with --hollow-window on, or with hollow_window_fix = true "
            "in the [enhancements] table of the run's configuration file.")


#: Raw optical array probe file suffixes (lower case), described as inputs in the files table.
#: Kept here rather than imported, so the page does not load the driver to label a file; the
#: union of the driver's and the inventory's raw-extension tables must stay inside it
#: (``tests/test_quicklook_png_cache.py``).
RAW_PROBE_SUFFIXES = (".2ds", ".hvps", ".3v", ".3vcpi", ".cip", ".pip", ".dmt", ".sea",
                      ".2d", ".2dc", ".2dp", ".f2dc")


#: What each kind of file a run writes holds, matched on the end of its lower-case name;
#: the first match wins, so a longer ending sits before a shorter one it contains.
OUTPUT_DESCRIPTIONS: tuple[tuple[str, str], ...] = (
    (".call", "Run record: the settings and inputs that made the file of the same name"),
    ("run.toml", "Run settings: the configuration this run was started with"),
    ("run.json", "Run status: when the run started, its process and its state"),
    (".tasqc.json", "True-airspeed check: which seconds of the size distribution had no "
                    "airspeed reading and used a default value"),
    (".load.json", "Run timing record: how long the run took and what else the computer "
                   "was busy with"),
    (".decode", "Decode record: how the raw probe file was read (one process or several)"),
    (".nv.csv", "Probe header words, one row per particle record: the time and the "
                "vertical-channel slice count"),
    (".mk.csv", "Probe mask records: which diodes the probe had switched off, with times"),
    ("_tas.csv", "Aircraft data (true airspeed)"),
    (".aircraft.cdf", "Aircraft data (true airspeed)"),
    (".outputs.json", "List of every file the run made, with sizes and checksums"),
    (".arm.nc", "Size distribution in ARM's file format"),
    (".attributed.nc", "Size distribution with units and descriptions on every variable"),
    (".attributed.zarr", "Size distribution with units and descriptions on every variable"),
    (".attributed.parquet", "Size distribution with units and descriptions on every variable"),
    (".partial", "Unfinished file, still being written"),
    (".done", "Marker that one part of a split run finished"),
    (".log", "Run log"),
)


def _what_it_is(name: str) -> str:
    """A few words saying what an output file holds, read from its name."""
    low = Path(name).name.lower()
    if low.endswith(RAW_PROBE_SUFFIXES):
        return "Raw probe file (input)"
    for ending, text in OUTPUT_DESCRIPTIONS:
        if low.endswith(ending):
            return text
    if low.endswith((".nc", ".cdf")):
        if low.startswith("sd.") or ".sd." in low or "sizedist" in low:
            return "Size distribution: particle counts per size bin, every second"
        if low.startswith("proc.") or ".proc." in low:
            return "Particle-by-particle measurements: size, shape and accept/reject code"
        if ".combined." in low:
            return "Combined size distribution from more than one probe"
        return "Decoded images: every particle image read from the raw probe file"
    if "tas" in low.replace(".", " ").replace("_", " ").split():
        return "Aircraft data (true airspeed)"
    if low.endswith(".csv"):
        return "Table (CSV)"
    return "Output file"


def _size_text(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024  # type: ignore[assignment]
    return f"{n} B"


#: "What am I looking at?" text under each results figure, keyed by figure kind. Plain
#: sentences for a reader who has never seen optical-array-probe data. Each panel links to
#: the glossary page (``gui_glossary``).
FIGURE_EXPLAIN: dict[str, tuple[str, ...]] = {
    "psd": (
        "Each step is one size bin. Left to right is particle size, small to large; up is how "
        "many particles of that size were counted per volume of air.",
        "The vertical axis is logarithmic, so each gridline is ten times the one below it.",
        "A typical cloud falls steeply with size, because small particles are far more "
        "common than large ones.",
        "A flat tail, or a spike at the largest sizes, deserves a look: it can mean a few "
        "stray or shattered particles rather than real cloud.",
    ),
    "timeseries": (
        "Time runs left to right, and the height is the total number of particles per "
        "volume of air, one point per second.",
        "A long stretch at or near zero is clear air, or time the probe was not sampling, "
        "not a fault.",
        "Cloud shows up as raised, uneven stretches; a single isolated spike far above its "
        "neighbours is worth checking against the size distribution.",
    ),
    "rejects": (
        "Each bar counts the particles given one reject code, the reason a particle was set "
        "aside or kept; each bar is labelled with its code and the reason in words.",
        "Accepted particles are the ones that reach the size distribution; the other bars "
        "show why the rest were left out.",
        "Most clouds are dominated by a few codes. A large share in one reason, especially "
        "one you did not expect, is worth checking before trusting the size distribution.",
    ),
}


def _explain_panel(kind: str) -> str:
    """The collapsed "What am I looking at?" panel for a figure kind."""
    sents = FIGURE_EXPLAIN.get(kind)
    if not sents:
        return ""
    return ('<details class="explain"><summary>What am I looking at?</summary>'
            + "".join(f"<p>{_esc(t)}</p>" for t in sents)
            + '<p>Words used here: see the <a href="/glossary">glossary</a>.</p></details>')


def _figure_card(rid: str, kind: str, q: str, alt: str, caption: str, note: str = "") -> str:
    """One figure card, with its "What am I looking at?" panel before the closing tag."""
    card = _figure_card_core(rid, kind, q, alt, caption, note)
    return card[:-len("</figure>")] + _explain_panel(kind) + "</figure>"


def _figure_card_core(rid: str, kind: str, q: str, alt: str, caption: str, note: str = "") -> str:
    """One figure card: the light PNG, with a ``<picture>`` source serving the dark one to a
    dark-themed browser."""
    src =f"/runs/{rid}/{kind}.png?file={q}"
    extra = f'<p class="note">{_esc(note)}</p>' if note else ""
    if kind in ("psd", "timeseries"):
        # Drawn interactively in the browser once its data arrives; the PNG stays until then
        # and for a browser with scripts off.
        run_attr = f' data-run="{rid}"' if kind == "timeseries" else ""
        return (f'<figure data-plot="/runs/{rid}/{kind}.json?file={q}"{run_attr}>'
                f'<div class="iplot">'
                f'</div><picture><source media="(prefers-color-scheme: dark)" '
                f'srcset="{src}&amp;dark=1"><img alt="{alt}" src="{src}" '
                f'onerror="{_FIGURE_ONERROR}"></picture>'
                f'<p class="note iplot-help">Hover for values; drag across to zoom, '
                f'double-click to reset. <a href="{src}&amp;download=1" '
                f'title="PNG with its settings">Download</a></p>'
                f'<p class="note fig-error" role="alert" hidden>{_esc(FIGURE_FAILED)}</p>'
                f"<figcaption>{caption}</figcaption>{extra}</figure>")
    return (f'<figure><picture><source media="(prefers-color-scheme: dark)" '
            f'srcset="{src}&amp;dark=1"><img alt="{alt}" src="{src}" '
            f'onerror="{_FIGURE_ONERROR}"></picture>'
            f'<p class="note"><a href="{src}&amp;download=1" title="PNG with its settings">'
            f"Download</a></p>"
            f'<p class="note fig-error" role="alert" hidden>{_esc(FIGURE_FAILED)}</p>'
            f"<figcaption>{caption}</figcaption>{extra}</figure>")


#: Shown in a figure's place when its image cannot be drawn (the server answers 404 and logs
#: the error; the page shows these words instead of a broken-image icon).
FIGURE_FAILED = ("This figure could not be drawn from the file. The file is still listed "
                 "under Outputs; the server log says why.")
_FIGURE_ONERROR = ("var f=this.closest('figure');f.querySelector('.fig-error').hidden=false;"
                   "this.parentNode.hidden=true;")


_COPY_SCRIPT = """
document.querySelectorAll('button[data-copy]').forEach(function (b) {
  b.addEventListener('click', function () {
    var text = b.getAttribute('data-copy');
    var done = function () {
      var s = b.parentNode.querySelector('.copied');
      if (s) { s.textContent = 'copied'; }
    };
    var fallback = function () {
      var t = document.createElement('textarea');
      t.value = text; document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); done(); } catch (e) { window.prompt('Copy:', text); }
      document.body.removeChild(t);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, fallback);
    } else { fallback(); }
  });
});
document.querySelectorAll('button[data-open]').forEach(function (b) {
  b.addEventListener('click', function () {
    var s = b.parentNode.querySelector('.copied');
    var say = function (m) { if (s) { s.textContent = m; } };
    fetch('/run/open-folder', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({folder: b.getAttribute('data-open')})})
      .then(function (r) { return r.json(); })
      .then(function (j) { say(j.message || ''); })
      .catch(function () { say('could not reach the server'); });
  });
});
"""


def render_results(record: Mapping[str, Any], status: Mapping[str, Any]) -> str:
    """HTML for ``GET /runs/<run_id>/results``: a header naming the run, its engine, when it
    finished and its ``.call`` stamps; the quick-look figures of each size-distribution and
    processed-particle file, each served light and dark; the files table; and each stamp's
    text."""
    out = Path(str(record["out"]))
    rid = _esc(record.get("run_id"))
    frozen = record.get("outputs")
    outputs = list(frozen) if frozen is not None else []
    if frozen is None:
        items = "<tr><td colspan=4>listed once the run has ended</td></tr>"
    else:
        rows = []
        shorts = [_what_it_is(o).split(":")[0] for o in outputs]
        for o in outputs:
            path = out / o
            try:
                size = _size_text(path.stat().st_size)
            except OSError:
                size = ""
            full = _esc(str(path))
            what = _what_it_is(o)
            short = what.split(":")[0]
            if shorts.count(short) > 1:
                short += f" ({_source_label(o)})"
            rows.append(f'<tr><td title="{_esc(what)}">{_esc(short)}</td>'
                        f'<td class="mono tech">{_esc(o)}</td><td>{size}</td>'
                        f'<td><button type="button" data-copy="{full}">Copy path</button>'
                        f'<span class="copied" aria-live="polite"></span></td></tr>')
        items = "".join(rows) or "<tr><td colspan=4>none</td></tr>"
    finished = ""
    if status.get("state") != "running":
        try:
            finished = time.strftime("%Y-%m-%d %H:%M:%S",
                                     time.localtime(Path(str(record.get("log"))).stat().st_mtime))
        except (OSError, TypeError, ValueError):
            finished = ""
    state = _esc(status.get("state"))
    calls = status.get("call_files", [])
    head = (f'{_synthetic_banner(record)}<section class="card runhead"><dl>'
            f'<div><dt>State</dt><dd><span class="badge" data-state="{state}">{state}</span>'
            f"</dd></div>"
            f"<div><dt>Run</dt><dd>{rid}</dd></div>"
            f"<div><dt>Engine</dt><dd>{_esc(record.get('engine') or 'not recorded')}</dd></div>"
            f"<div><dt>Finished</dt><dd>{_esc(finished or 'not yet')}</dd></div>"
            f'<div><dt>Settings recorded</dt><dd title="{_esc(", ".join(calls))}">'
            f"{len(calls)} file{'' if len(calls) == 1 else 's'}</dd></div>"
            f'<div class="tech"><dt>Run record files</dt><dd>{_esc(", ".join(calls)) or "none"}'
            f"</dd></div>"
            f'</dl><div class="actions">'
            f'<button type="button" data-copy="{_esc(str(out))}">Copy folder path</button>'
            f'<span class="copied" aria-live="polite"></span>'
            f'<button type="button" data-open="{_esc(str(out))}">Show folder</button>'
            + (f'<a class="button" href="/runs/{rid}/levers">Try other acceptance settings</a>'
               if record.get("rejects") else "") +
            "</div></section>")
    stamps = ""
    for rel in status.get("call_files", []):
        try:
            text = (out / rel).read_text(encoding="utf-8", errors="replace")[:_STAMP_CAP]
        except OSError:
            text = "(unreadable)"
        stamps += f"<h3>{_esc(rel)}</h3><pre>{_esc(text)}</pre>"
    plots = ""
    for rel in record.get("plots") or []:
        if rel in outputs:
            q = urllib.parse.quote(rel, safe="")
            name = _esc(rel)
            plots += (_figure_card(rid, "psd", q, "size distribution",
                                   f'Mean size distribution<span class="tech">: {name}</span>')
                      + _figure_card(rid, "timeseries", q, "time series",
                                     f'Concentration over time<span class="tech">: {name}</span>'))
    for rel in record.get("rejects") or []:
        if rel in outputs:
            from arrayprobe import quicklook
            try:
                note = hollow_note(quicklook.reject_counts(out / rel))
            except (quicklook.QuicklookError, OSError, RuntimeError, KeyError):
                note = ""
            card = _figure_card(rid, "rejects", urllib.parse.quote(rel, safe=""),
                                "reject codes",
                                f"Particles per {_gloss.term('reject code')}"
                                f'<span class="tech">: {_esc(rel)}</span>',
                                note)
            if rel == record["rejects"][0]:
                try:
                    from arrayprobe import levers_page
                    links = levers_page.rejected_links_html(
                        rid, quicklook.reject_counts(out / rel))
                except (quicklook.QuicklookError, OSError, RuntimeError, KeyError):
                    links = ""
                card = card[:-len("</figure>")] + links + "</figure>"
            plots += card
    nav = _nav(f"/runs/{rid}/results", rid)
    body = (f"{head}"
            f'<section class="card"><h2>Plots</h2>'
            f'{f"<div class=plots>{plots}</div>" if plots else "<p>no size-distribution file</p>"}'
            f'</section>'
            f'<section class="card"><h2>Outputs</h2><table class="ftable files"><thead><tr>'
            f'<th>File</th><th class="tech">File name</th><th>Size</th><th>Path</th></tr></thead>'
            f"<tbody>{items}</tbody></table></section>"
            f'<section class="card tech"><h2>Run records (technical)</h2>'
            f'{stamps or "<p>none</p>"}</section>')
    from arrayprobe import gui_plot
    body = f"<style>{gui_plot.PLOT_CSS}</style>" + body
    return _page(f"Results {rid}", nav, body, _COPY_SCRIPT + gui_plot.PLOT_JS)


def lookup_run(run_root: Path | str | None, run_id: str) -> dict[str, Any] | None:
    """A finished run's record with its outputs listed, or None for an unknown or unfinished
    run (the acceptance-settings page reads only frozen outputs)."""
    if (run_root is None or not _RUN_ID_OK.match(run_id)
            or run_id not in list_runs(run_root)):
        return None
    record = read_record(run_root, run_id)
    if record is None:
        return None
    status = run_status(record)
    if status.get("state") == "running":
        return None
    return freeze_outputs(run_root, record, status)


def get_run_results(run_root: Path | str | None, run_id: str) -> tuple[int, str]:
    """``(status, HTML)`` for ``GET /runs/<run_id>/results``."""
    if (run_root is None or not _RUN_ID_OK.match(run_id)
            or run_id not in list_runs(run_root)):
        return 404, "unknown run"
    record = read_record(run_root, run_id)
    if record is None:
        return 404, "unknown run"
    status = run_status(record)
    return 200, render_results(freeze_outputs(run_root, record, status), status)


def freeze_outputs(run_root: Path | str, record: Mapping[str, Any],
                   status: Mapping[str, Any]) -> dict[str, Any]:
    """The record with its ``outputs`` list: the files the run wrote, computed once by
    ``run_outputs`` after the run has ended and saved into ``run.json``, so the results page
    and the plot routes name only those files and never a later run's. ``plots`` is the subset
    that holds a size distribution (``conc_minR``); only those get quick-look plots, so a
    stage-2 decode, which is also a ``.nc`` file, is listed but never plotted. While the run
    is still going the record is returned unchanged, without ``outputs``."""
    rec = dict(record)
    if status.get("state") == "running" or ("outputs" in rec and "rejects" in rec):
        return rec
    out = Path(str(rec["out"]))
    if "outputs" not in rec:
        rec["outputs"] = run_outputs(rec)
        rec["plots"] = [rel for rel in rec["outputs"] if _is_size_distribution(out / rel)]
    rec["rejects"] = [rel for rel in rec["outputs"] if _has_rejects(out / rel)]
    write_record(run_root, rec)
    return rec


def get_run_plot_data(run_root: Path | str | None, run_id: str, kind: str,
                      rel: str) -> tuple[int, dict | None]:
    """``(status, plot data)`` for the interactive figure of a quick-look route: the same
    checks as :func:`get_run_png` (a frozen output of a finished run, with an sd suffix);
    anything else is 404."""
    from arrayprobe import gui_plot
    if (run_root is None or kind not in ("psd", "timeseries")
            or not _RUN_ID_OK.match(run_id) or run_id not in list_runs(run_root)):
        return 404, None
    record = read_record(run_root, run_id)
    if record is None:
        return 404, None
    record = freeze_outputs(run_root, record, run_status(record))
    if rel not in (record.get("outputs") or []) or rel not in (record.get("plots") or []):
        return 404, None
    path = Path(str(record["out"])) / rel
    try:
        make = gui_plot.psd_data if kind == "psd" else gui_plot.timeseries_data
        st = path.stat()
        key = (str(path), st.st_mtime_ns, st.st_size, kind + ".json", False)
        # The netCDF library is not safe across threads: read under the same lock the PNG
        # figures use, and keep the result, since a finished run's files do not change.
        with _quicklook_lock:
            hit = _PNG_CACHE.get(key)
            if hit is None:
                hit = json.dumps(make(path)).encode()
                if len(_PNG_CACHE) >= _PNG_CACHE_MAX:
                    _PNG_CACHE.pop(next(iter(_PNG_CACHE)))
                _PNG_CACHE[key] = hit
        return 200, json.loads(hit)
    except Exception:  # noqa: BLE001 - the page keeps its PNG when the data cannot be read
        logging.getLogger(__name__).exception("plot data %s of %s failed", kind, rel)
        return 404, None


def get_run_png(run_root: Path | str | None, run_id: str, kind: str,
                rel: str, *, dark: bool = False, if_none_match: str | None = None,
                etag_out: list[str] | None = None) -> tuple[int, bytes]:
    """``(status, PNG bytes)`` for a quick-look route. ``rel`` must equal one of the record's
    frozen ``outputs`` (``freeze_outputs``, which freezes the list here too once the run has
    ended) with an sd suffix; anything else, including any file of a run still going, is 404
    and no other bytes are returned. For an allowed file, its strong ETag
    (``quicklook_etag``) is appended to ``etag_out`` when given, and an ``if_none_match``
    naming it gives ``(304, b"")`` without rendering."""
    from arrayprobe import quicklook
    miss = (404, b"not found")
    if (run_root is None or kind not in ("psd", "timeseries", "rejects")
            or not _RUN_ID_OK.match(run_id) or run_id not in list_runs(run_root)):
        return miss
    record = read_record(run_root, run_id)
    if record is None:
        return miss
    record = freeze_outputs(run_root, record, run_status(record))
    allowed = record.get("rejects" if kind == "rejects" else "plots") or []
    if rel not in (record.get("outputs") or []) or rel not in allowed:
        return miss
    path = Path(str(record["out"])) / rel
    make = {"psd": quicklook.psd_png, "timeseries": quicklook.timeseries_png,
            "rejects": quicklook.rejects_png}[kind]
    try:
        etag = quicklook_etag(path, kind, dark=dark)
        if etag_out is not None:
            etag_out.append(etag)
        if _etag_matches(if_none_match, etag):
            return 304, b""
        return 200, cached_quicklook_png(path, kind, make, dark=dark)
    except Exception:  # noqa: BLE001 - an image request never gets an HTML error page
        logging.getLogger(__name__).exception("quick-look %s of %s failed", kind, rel)
        return miss
