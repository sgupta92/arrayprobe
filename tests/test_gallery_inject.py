# SPDX-License-Identifier: BSD-3-Clause
"""Parameter injection and validation, and the time_stream notebook in demo mode."""
import contextlib
import io
import json
import unittest

from arrayprobe import gallery

TRICKY = 'a "quoted" path\nwith a newline\'; import os; os.system("x") #'


def _nb():
    entry = next(e for e in gallery.load_registry() if e["id"] == "time_stream")
    return json.loads(gallery.notebook_text(entry))


def _exec_cells(nb):
    """Execute every code cell in one namespace (as scripts/execute_example_notebooks.py
    does), skipping IPython magics; returns (namespace, stdout)."""
    ns: dict = {"__name__": "__main__"}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        for c in nb["cells"]:
            if c["cell_type"] != "code":
                continue
            src = "".join(line for line in c["source"] if not line.lstrip().startswith("%"))
            exec(compile(src, "<cell>", "exec"), ns)
    return ns, buf.getvalue()


class TestInject(unittest.TestCase):
    def test_position_and_tag(self):
        nb = _nb()
        out = gallery.inject_parameters(nb, {}, {})
        tags = [c.get("metadata", {}).get("tags", []) for c in out["cells"]]
        i = next(k for k, t in enumerate(tags) if "parameters" in t)
        self.assertIn("injected-parameters", tags[i + 1])
        self.assertEqual(len(out["cells"]), len(nb["cells"]) + 1)
        self.assertEqual(sum("injected-parameters" in t for t in tags), 1)

    def test_json_round_trip_never_spliced(self):
        run = {"run_dir": TRICKY, "products": {"proc": [TRICKY]}, "engine": "3.5",
               "probe": "2DS"}
        out = gallery.inject_parameters(_nb(), run, {"k": TRICKY})
        cell = next(c for c in out["cells"]
                    if "injected-parameters" in c["metadata"].get("tags", []))
        src = "".join(cell["source"])
        self.assertNotIn("import os", src.replace("\\", "").split("json.loads")[0])
        ns: dict = {}
        exec(compile(src, "<inj>", "exec"), ns)
        self.assertEqual(ns["RUN_DIR"], TRICKY)
        self.assertEqual(ns["PRODUCTS"], {"proc": [TRICKY]})
        self.assertEqual(ns["PARAMS"], {"k": TRICKY})
        self.assertEqual(ns["ENGINE"], "3.5")
        self.assertNotIn("os", ns)
        for line in src.splitlines()[2:]:
            self.assertRegex(line, r"^[A-Z_]+ = json\.loads\(\".*\"\)$")

    def test_arrayprobe_assert_only_with_path(self):
        out = gallery.inject_parameters(_nb(), {}, {})
        cell = next(c for c in out["cells"]
                    if "injected-parameters" in c["metadata"].get("tags", []))
        self.assertNotIn("import arrayprobe", "".join(cell["source"]))
        import arrayprobe
        out = gallery.inject_parameters(_nb(), {"arrayprobe_file": arrayprobe.__file__}, {})
        cell = next(c for c in out["cells"]
                    if "injected-parameters" in c["metadata"].get("tags", []))
        exec(compile("".join(cell["source"]), "<inj>", "exec"), {})
        bad = gallery.inject_parameters(_nb(), {"arrayprobe_file": "/elsewhere.py"}, {})
        cell = next(c for c in bad["cells"]
                    if "injected-parameters" in c["metadata"].get("tags", []))
        with self.assertRaises(AssertionError):
            exec(compile("".join(cell["source"]), "<inj>", "exec"), {})

    def test_two_parameters_cells_refused(self):
        nb = _nb()
        nb["cells"].append(json.loads(json.dumps(
            next(c for c in nb["cells"] if "parameters" in c["metadata"].get("tags", [])))))
        with self.assertRaises(ValueError):
            gallery.inject_parameters(nb, {}, {})

    def test_demo_mode_runs_and_says_synthetic(self):
        ns, out = _exec_cells(gallery.inject_parameters(_nb(), {}, {}))
        self.assertEqual(ns["SOURCE"], "synthetic")
        self.assertIn("[synthetic] particle_time (synthetic): duplicates 0, decreases 1", out)
        self.assertIn("[synthetic] time (synthetic): duplicates 1, decreases 0", out)


class TestRunMode(unittest.TestCase):
    """Run mode on a run folder with a record: the printed counts equal an independent
    netCDF4 count of the same variables. The products are small netCDF files written here
    (no tracked demo-flight proc/sd fixture exists in tests/data)."""

    def test_run_mode_counts_match_netcdf4(self):
        import tempfile
        from pathlib import Path

        import netCDF4
        import numpy as np

        # Time: duplicates (shared records), one midnight crossing and one other decrease;
        # Time_in_seconds: two decreases; particle_time all zero, as UIOPS writes it for
        # 2DS/HVPS/3VCPI.
        files = {
            "proc": {"Time": [235958, 235958, 235959, 0, 0, 1, 0],
                     "Time_in_seconds": [10.0, 10.5, 10.25, 11.0, 11.0, 10.0, 12.0],
                     "particle_time": [0, 0, 0, 0, 0, 0, 0]},
            "sd": {"time": [100.0, 101.0, 101.0, 103.0, 102.0]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "flight"
            out.mkdir()
            products = {}
            for role, variables in files.items():
                path = out / f"{role}.base000000000000.H.nc"
                with netCDF4.Dataset(path, "w", format="NETCDF3_CLASSIC") as d:
                    d.createDimension("n", len(next(iter(variables.values()))))
                    for var, vals in variables.items():
                        d.createVariable(var, "f8", ("n",))[:] = vals
                products[role] = [str(path)]
            record = {"outputs": [Path(p[0]).name for p in products.values()],
                      "out": str(out), "engine": "3.5"}
            roles = gallery.run_roles(record)
            self.assertEqual(roles["proc"], ["proc.base000000000000.H.nc"])
            self.assertIn("time_stream", [e["id"] for e, m in gallery.applicable(record)
                                          if not m])
            run = {"run_dir": tmp, "engine": "3.5", "probe": "2DS",
                   "products": {k: [str(out / n) for n in v] for k, v in roles.items()}}
            ns, text = _exec_cells(gallery.inject_parameters(_nb(), run, {}))
            proc, sd = products["proc"][0], products["sd"][0]
            pn, sn = Path(proc).name, Path(sd).name
            with netCDF4.Dataset(proc) as d:
                rec = np.asarray(d.variables["Time"][:], dtype=float)
                tis = np.asarray(d.variables["Time_in_seconds"][:], dtype=float)
            with netCDF4.Dataset(sd) as d:
                sdt = np.asarray(d.variables["time"][:], dtype=float)
            crossings = sum(1 for a, b in zip(rec[:-1], rec[1:], strict=True)
                            if a >= 230000 and b < 10000)
            self.assertEqual((int((np.diff(rec) < 0).sum()), crossings), (2, 1))
            self.assertIn(f"[run] {pn} Time: decreases {int((np.diff(rec) < 0).sum())}, "
                          f"midnight crossings {crossings}", text)
            self.assertIn(f"[run] {pn} Time_in_seconds: decreases "
                          f"{int((np.diff(tis) < 0).sum())}, smallest step "
                          f"{np.diff(tis).min():g} s", text)
            self.assertIn(f"[run] {pn} particle_time: all zero, skipped", text)
            self.assertNotIn("particle_time: duplicates", text)
            step = np.diff(sdt)
            self.assertIn(f"[run] {sn} time: duplicates {int((step == 0).sum())}, "
                          f"decreases {int((step < 0).sum())}", text)
            for line in text.splitlines():
                self.assertTrue(line.startswith(f"[run] {pn} ")
                                or line.startswith(f"[run] {sn} "), line)


class TestValidateParams(unittest.TestCase):
    ENTRY = {"params": {
        "n": {"type": "int", "default": 5, "min": 1, "max": 10},
        "x": {"type": "float", "default": 0.5, "min": 0.0},
        "b": {"type": "bool", "default": False},
        "c": {"type": "choice", "default": "a", "choices": ["a", "b"]},
    }}

    def test_defaults_and_types(self):
        v, e = gallery.validate_params(self.ENTRY, {"n": "7", "b": "true"})
        self.assertEqual(e, [])
        self.assertEqual(v, {"n": 7, "x": 0.5, "b": True, "c": "a"})

    def test_refusals(self):
        for form in [{"zzz": 1}, {"n": "11"}, {"n": "0"}, {"n": "abc"}, {"n": True},
                     {"x": "-1"}, {"x": "nan"}, {"b": "maybe"}, {"c": "z"}]:
            _, e = gallery.validate_params(self.ENTRY, form)
            self.assertTrue(e, form)


if __name__ == "__main__":
    unittest.main()
