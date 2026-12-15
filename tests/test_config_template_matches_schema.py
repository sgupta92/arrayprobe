# SPDX-License-Identifier: BSD-3-Clause
"""The ``arrayprobe config init`` template names every key the loader accepts, with its default."""

import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from arrayprobe import config
from arrayprobe.config_init import run_toml_template

# A commented key or table header is written with no space after the "#"; the one older
# commented key (tas_file) keeps its space.
_UNCOMMENT = re.compile(r"^#\s?((?:[A-Za-z_]\w* = .*)|(?:\[[a-z0-9_.]+\]))$")


def _schema():
    s = {
        "run": set(config._RUN_KEYS),
        "thresholds": set(config._THRESHOLD_KEYS),
        "combine": set(config._COMBINE_KEYS),
        "v35": set(config._V35_KEYS),
        "arm": set(config._ARM_KEYS),
        "tas": set(config._TAS_KEYS),
        "time_offset": set(config._TIME_OFFSET_KEYS),
        "outputs": set(config._OUTPUTS_KEYS),
    }
    for name, keys in config._SECTION_KEYS.items():
        s[name] = set(keys)
    return s


def _template_doc():
    lines = []
    for line in run_toml_template().splitlines():
        m = _UNCOMMENT.match(line)
        lines.append(m.group(1) if m else line)
    return tomllib.loads("\n".join(lines) + "\n")


class TestTemplateMatchesSchema(unittest.TestCase):
    def test_every_accepted_key_is_in_the_template_and_no_other(self):
        doc = _template_doc()
        schema = _schema()
        for section, keys in schema.items():
            self.assertEqual(set(doc.get(section, {})), keys, section)
        extra = set(doc) - set(schema) - {"enhancements"}
        self.assertEqual(extra, set())

    def test_values_equal_the_code_defaults(self):
        doc = _template_doc()
        # [export].format is checked against the engine, not the dataclass default: the loader
        # refuses any value other than the format the run's engine writes.
        self.assertEqual(doc["export"]["format"], config._ENGINE_FORMAT[doc["run"]["engine"]])
        self.assertIs(doc["outputs"]["analysis_ready"], True)  # absent means true (config.py)
        self.assertIs(doc["outputs"]["zarr"], False)  # absent means false (config.py)
        self.assertIs(doc["outputs"]["parquet"], False)
        self.assertEqual(doc["arm"]["data_level"], "c1")  # the export's own default
        self.assertEqual(doc["run"]["engine"], "3.5")
        self.assertIn(doc["run"]["engine"], config._ENGINES)


_KEY_LINE = re.compile(r"^#([A-Za-z_]\w* = .*)$")
_HEADER_LINE = re.compile(r"^#?(\[[a-z0-9_.]+\])$")

# Keys the loader accepts only together with partners; each group is switched on together and
# the template's note must name the partners.
_PARTNERS = {
    # config.py, _load_time_offset: all three [time_offset] keys or none.
    "seconds": ("evidence", "tas_clock"),
    "evidence": ("seconds", "tas_clock"),
    "tas_clock": ("seconds", "evidence"),
    # config.py, _load_arm: the three ARM identifiers are required together.
    "site_id": ("platform_id", "facility_id"),
    "platform_id": ("site_id", "facility_id"),
    "facility_id": ("site_id", "platform_id"),
    # config.py, _load_arm: data_level is accepted only with the three identifiers.
    "data_level": ("site_id", "platform_id", "facility_id"),
}

# config.py, [fidelity]: authordefaults replaces profile; naming both is refused, so the
# test switches the profile line off when it switches authordefaults on.
_REPLACES_PROFILE = "authordefaults"

# config.py, [fidelity]: an authordefaults file's name is the hash of its content and it must
# hold a base_profile, so an empty placeholder cannot stand in; the line is skipped here.
# pecan_params likewise needs rows for the run's own date and probe.
_NEEDS_VALID_FILE = {"authordefaults", "pecan_params"}


def _key(line):
    return _KEY_LINE.match(line).group(1).split(" = ")[0]


class TestEachCommentedLineLoads(unittest.TestCase):
    """Uncommenting one example line (with its table header) leaves a file the loader accepts.

    Files a line names are created empty in the temporary folder, in case the loader checks
    that they exist, so a failure is the value's and not a missing file's.
    """

    def test_each_single_uncommented_line_loads(self):
        lines = run_toml_template().splitlines()
        failures = []
        for idx, line in enumerate(lines):
            if not _KEY_LINE.match(line) or _key(line) in _NEEDS_VALID_FILE:
                continue
            on = {idx}
            for j in range(idx - 1, -1, -1):  # the governing table header, if commented out
                if _HEADER_LINE.match(lines[j]):
                    if lines[j].startswith("#"):
                        on.add(j)
                    break
            partners = _PARTNERS.get(_key(line), ())
            for partner in partners:
                on.update(j for j, o in enumerate(lines)
                          if _KEY_LINE.match(o) and _key(o) == partner)
                near = "\n".join(lines[max(0, idx - 8):idx + 4])
                self.assertIn(partner, near, f"{line!r}: its note does not name {partner}")
            off = {i for i, o in enumerate(lines)
                   if _key(line) == _REPLACES_PROFILE and o.startswith("profile = ")}
            text = "\n".join(s[1:] if i in on else s for i, s in enumerate(lines)
                             if i not in off) + "\n"
            with tempfile.TemporaryDirectory() as tmp:
                for name in ("other_probe.tas.csv", "presets.toml",
                             "authordefaults-e3b0c44298fc1c14.toml"):
                    (Path(tmp) / name).write_text("", encoding="utf-8")
                (Path(tmp) / "pecan.csv").write_text(
                    "start_s,end_s,intar_threshold_s\n", encoding="utf-8")
                (Path(tmp) / "my_profiles.py").write_text("", encoding="utf-8")
                sys.path.insert(0, tmp)
                path = Path(tmp) / "run.toml"
                path.write_text(text, encoding="utf-8", newline="\n")
                try:
                    config.load_config(path)
                except Exception as exc:  # the loader's own refusal is the finding
                    failures.append(f"{line!r}: {exc}")
                finally:
                    sys.path.remove(tmp)
                    sys.modules.pop("my_profiles", None)
        self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
