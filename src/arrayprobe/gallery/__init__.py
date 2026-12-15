# SPDX-License-Identifier: BSD-3-Clause
"""Notebook gallery core: the registry, run roles, parameter checks and injection.

Standard library only. A gallery notebook carries one code cell tagged ``parameters``
(``RUN_DIR``, ``PRODUCTS``, ``ENGINE``, ``PROBE``, ``PARAMS``); :func:`inject_parameters`
adds an ``injected-parameters`` cell after it, every value written as
``json.loads(<json literal>)`` so no value is ever spliced into the code as source.
"""
from __future__ import annotations

import copy
import json
import re
import tomllib
from importlib import resources
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

ROLES = ("proc", "sd", "combined", "decoded", "call", "log")
ENGINES = ("3.5", "3.1.4", "soda2")
PARAM_NAMES = ("RUN_DIR", "PRODUCTS", "ENGINE", "PROBE", "PARAMS")
ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")
PARAM_TYPES = ("int", "float", "bool", "choice")


def load_registry() -> list[dict]:
    """The registry's ``[[notebook]]`` entries, read from the package data."""
    text = resources.files(__name__).joinpath("registry.toml").read_text(encoding="utf-8")
    return list(tomllib.loads(text).get("notebook", []))


def notebook_text(entry: dict) -> str:
    """The JSON text of an entry's notebook, from the package data."""
    rel = entry["notebook"]
    if not _safe_name(rel):
        raise ValueError(f"unsafe notebook path {rel!r}")
    node = resources.files(__name__)
    for part in PurePosixPath(rel).parts:
        node = node.joinpath(part)
    return node.read_text(encoding="utf-8")


def _safe_name(name: str) -> bool:
    if not isinstance(name, str) or not name or "\x00" in name:
        return False
    if PurePosixPath(name).is_absolute() or PureWindowsPath(name).is_absolute():
        return False
    if PureWindowsPath(name).drive or name.startswith(("/", "\\")):
        return False
    parts = re.split(r"[\\/]", name)
    return ".." not in parts


def _role_of(name: str) -> str | None:
    """The role of one output name, by the driver's naming: ``proc.*.nc``, ``sd.*.nc``,
    ``*.combined.*.cdf``, decoded ``base*.<ch>.nc``, ``*.call`` and ``run.log``."""
    base = re.split(r"[\\/]", name)[-1]
    if base.endswith(".call"):
        return "call"
    if base == "run.log":
        return "log"
    if base.startswith("proc.") and base.endswith(".nc"):
        return "proc"
    if base.startswith("sd.") and base.endswith(".nc"):
        return "sd"
    if ".combined." in base and base.endswith((".cdf", ".nc")):
        return "combined"
    if base.startswith("base") and base.endswith(".nc"):
        return "decoded"
    return None


def run_roles(record: dict) -> dict[str, list[str]]:
    """Classify the names in ``record["outputs"]`` into the fixed roles.

    Only those names are considered; an unknown name maps to nothing. A name containing
    ``..`` or an absolute path raises ``ValueError``.
    """
    roles: dict[str, list[str]] = {r: [] for r in ROLES}
    for name in record.get("outputs") or []:
        if not _safe_name(name):
            raise ValueError(f"refused output name {name!r}")
        role = _role_of(name)
        if role is not None:
            roles[role].append(name)
    for names in roles.values():
        names.sort()
    return roles


def _matches(value, allowed) -> bool:
    if allowed in (None, "*") or allowed == ["*"]:
        return True
    return value in allowed


def applicable(record: dict) -> list[tuple[dict, list[str]]]:
    """``(entry, missing_roles)`` for each registry entry whose engines and probes admit
    the run; ``missing_roles`` lists the entry's ``needs`` the run's outputs lack."""
    roles = run_roles(record)
    out = []
    for entry in load_registry():
        if not _matches(record.get("engine"), entry.get("engines", "*")):
            continue
        probe = record.get("probe")
        if probe is not None and not _matches(probe, entry.get("probes", "*")):
            continue
        missing = [r for r in entry.get("needs", []) if not roles.get(r)]
        out.append((entry, missing))
    return out


def validate_params(entry: dict, form: dict) -> tuple[dict, list[str]]:
    """Typed, range-checked values for an entry's ``params`` from a form; unknown keys
    are errors. Absent keys take the declared default."""
    spec = entry.get("params", {}) or {}
    values: dict = {}
    errors: list[str] = []
    for key in form:
        if key not in spec:
            errors.append(f"unknown parameter {key!r}")
    for key, p in spec.items():
        raw = form.get(key, p.get("default"))
        kind = p.get("type")
        v: Any  # int | float | bool | the raw choice, by ``kind``
        try:
            if kind == "int":
                if isinstance(raw, bool):
                    raise ValueError
                v = int(raw) if not isinstance(raw, float) or raw.is_integer() else None
                if v is None:
                    raise ValueError
            elif kind == "float":
                if isinstance(raw, bool):
                    raise ValueError
                v = float(raw)
                if v != v or v in (float("inf"), float("-inf")):
                    raise ValueError
            elif kind == "bool":
                if isinstance(raw, bool):
                    v = raw
                elif str(raw).lower() in ("true", "1", "on", "yes"):
                    v = True
                elif str(raw).lower() in ("false", "0", "off", "no", ""):
                    v = False
                else:
                    raise ValueError
            elif kind == "choice":
                if raw not in p.get("choices", []):
                    raise ValueError
                v = raw
            else:
                errors.append(f"parameter {key!r} has unknown type {kind!r}")
                continue
        except (TypeError, ValueError):
            errors.append(f"parameter {key!r}: {raw!r} is not a valid {kind}")
            continue
        if kind in ("int", "float"):
            if "min" in p and v < p["min"]:
                errors.append(f"parameter {key!r}: {v} is below {p['min']}")
                continue
            if "max" in p and v > p["max"]:
                errors.append(f"parameter {key!r}: {v} is above {p['max']}")
                continue
        values[key] = v
    return values, errors


def _parameters_index(nb: dict) -> int:
    hits = [i for i, c in enumerate(nb.get("cells", []))
            if c.get("cell_type") == "code"
            and "parameters" in (c.get("metadata", {}).get("tags") or [])]
    if len(hits) != 1:
        raise ValueError(f"expected one cell tagged 'parameters', found {len(hits)}")
    return hits[0]


def inject_parameters(nb_json: dict, run: dict, params: dict) -> dict:
    """A copy of ``nb_json`` with an ``injected-parameters`` cell after the
    ``parameters`` cell.

    ``run`` may carry ``run_dir``, ``products`` (role -> list of paths), ``engine``,
    ``probe`` and ``arrayprobe_file`` (when given, the cell imports arrayprobe and asserts
    its ``__file__`` equals it). Every value is a ``json.loads`` of a JSON literal.
    """
    nb = copy.deepcopy(nb_json)
    idx = _parameters_index(nb)
    values = {
        "RUN_DIR": run.get("run_dir"),
        "PRODUCTS": run.get("products") or {},
        "ENGINE": run.get("engine"),
        "PROBE": run.get("probe"),
        "PARAMS": params or {},
    }
    lines = ["# Injected by arrayprobe.gallery: every value is a JSON literal.", "import json"]
    for name in PARAM_NAMES:
        lines.append(f"{name} = json.loads({json.dumps(json.dumps(values[name]))})")
    path = run.get("arrayprobe_file")
    if path is not None:
        lines.append("import arrayprobe")
        lines.append(f"_EXPECTED_ARRAYPROBE = json.loads({json.dumps(json.dumps(str(path)))})")
        lines.append("assert arrayprobe.__file__ == _EXPECTED_ARRAYPROBE, "
                     "(arrayprobe.__file__, _EXPECTED_ARRAYPROBE)")
    source = "\n".join(lines)
    cell = {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {"tags": ["injected-parameters"]},
        "outputs": [],
        "source": source.splitlines(keepends=True),
    }
    nb["cells"].insert(idx + 1, cell)
    return nb
