# SPDX-License-Identifier: BSD-3-Clause
"""Step 3 of the stray-pixel correction (both stray-pixel rules): the batch driver's default,
opt-out, port-validation refusal and ``.call`` stamp.
"""
import unittest
from unittest import mock

from arrayprobe.driver import run_flight as rf
from arrayprobe_uiops import stray_pixel as sp


class ResolveDefault(unittest.TestCase):
    def test_engine_35_defaults_on(self):
        self.assertTrue(rf.resolve_stray_pixel("3.5"))

    def test_cli_off_is_the_opt_out(self):
        self.assertFalse(rf.resolve_stray_pixel("3.5", "off"))

    def test_config_false_is_the_opt_out(self):
        self.assertFalse(rf.resolve_stray_pixel("3.5", None, False))

    def test_cli_wins_over_config(self):
        self.assertTrue(rf.resolve_stray_pixel("3.5", "on", False))
        self.assertFalse(rf.resolve_stray_pixel("3.5", "off", True))

    def test_port_validation_is_off(self):
        self.assertFalse(rf.resolve_stray_pixel("3.1.4"))
        self.assertFalse(rf.resolve_stray_pixel("3.1.4", "off"))

    def test_port_validation_refuses_on(self):
        with self.assertRaises(ValueError):
            rf.resolve_stray_pixel("3.1.4", "on")
        with self.assertRaises(ValueError):
            rf.resolve_stray_pixel("3.1.4", None, True)


def _calls(name):
    """Every call in run_flight.py whose callee is ``name`` or ``<anything>.name``."""
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(rf))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            callee = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
            if callee == name:
                out.append(node)
    return out


def _forwards_stray_pixel(call):
    import ast
    return any(k.arg == "stray_pixel_fix" and isinstance(k.value, ast.Name)
               and k.value.id == "STRAY_PIXEL" for k in call.keywords)


class S3PassesTheResolvedValue(unittest.TestCase):
    def test_imgproc_call_site_forwards_stray_pixel(self):
        calls = _calls("imgproc_sm_v35")
        self.assertTrue(calls, "no imgproc_sm_v35 call in run_flight.py")
        self.assertTrue(all(_forwards_stray_pixel(c) for c in calls),
                        "an imgproc_sm_v35 call does not pass stray_pixel_fix=STRAY_PIXEL")

    def test_chunk_merge_call_site_forwards_stray_pixel(self):
        calls = _calls("merge_chunks_v35")
        self.assertTrue(calls, "no merge_chunks_v35 call in run_flight.py")
        self.assertTrue(all(_forwards_stray_pixel(c) for c in calls))


class MainResetsTheDeclaration(unittest.TestCase):
    """``STRAY_PIXEL_DECLARED`` comes from this run's ``[enhancements]`` alone: a second
    in-process ``main()`` does not resolve against the previous config's declaration."""

    def _main_refused_before_compute(self):
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            return rf.main(["--engine", "3.5", "--profile", "stock-v3.5",
                            "--preset", "ORACLES_2016_2DS_H",
                            "--probe-case", "no-such-case-9f3a", "nosuch-raw.2DS"])

    def test_main_clears_a_leaked_declaration(self):
        from tests import _run_flight_state
        _run_flight_state.preserve(self, rf)
        for leaked in (False, True):
            rf.STRAY_PIXEL_DECLARED = leaked
            rf.NCAR_2DC_TIMING_DECLARED = leaked
            self.assertEqual(self._main_refused_before_compute(), 2)
            self.assertIsNone(rf.STRAY_PIXEL_DECLARED)
            self.assertIsNone(rf.NCAR_2DC_TIMING_DECLARED)
            # The next resolution sees no declaration: the engine default (on) holds.
            self.assertTrue(rf.resolve_stray_pixel("3.5", None, rf.STRAY_PIXEL_DECLARED))

    def test_two_consecutive_runs_do_not_share_the_declaration(self):
        from tests import _run_flight_state
        _run_flight_state.preserve(self, rf)
        rf.STRAY_PIXEL_DECLARED = False  # what a first run's stray_pixel_fix = false leaves
        self.assertFalse(rf.resolve_stray_pixel("3.5", None, rf.STRAY_PIXEL_DECLARED))
        self.assertEqual(self._main_refused_before_compute(), 2)
        self.assertTrue(rf.resolve_stray_pixel("3.5", None, rf.STRAY_PIXEL_DECLARED))


class Stamp(unittest.TestCase):
    def test_v35_stamp_carries_on_token(self):
        with mock.patch.object(rf, "ENGINE", "3.5"), mock.patch.object(rf, "STRAY_PIXEL", True):
            self.assertEqual(rf.stray_pixel_fragment(), f" stray_pixel={sp.STAMP_ON}")
            self.assertIn(f" stray_pixel={sp.STAMP_ON}", rf.proc_call_label())

    def test_v35_stamp_carries_off_token(self):
        with mock.patch.object(rf, "ENGINE", "3.5"), mock.patch.object(rf, "STRAY_PIXEL", False):
            self.assertIn(" stray_pixel=off", rf.proc_call_label())

    def test_v314_stamp_has_no_key(self):
        with mock.patch.object(rf, "ENGINE", "3.1.4"):
            self.assertEqual(rf.stray_pixel_fragment(), "")

    def test_old_stamp_reads_as_off(self):
        want = "engine=3.5 profile=x call=(iQC=0) stray_pixel=off software=v"
        old = "engine=3.5 profile=x call=(iQC=0) software=v"
        self.assertTrue(rf._stamps_equivalent(old, want))

    def test_old_stamp_is_stale_against_on(self):
        want = f"engine=3.5 profile=x call=(iQC=0) stray_pixel={sp.STAMP_ON} software=v"
        old = "engine=3.5 profile=x call=(iQC=0) software=v"
        self.assertFalse(rf._stamps_equivalent(old, want))

    def test_other_setting_is_refused(self):
        on = f"engine=3.5 profile=x stray_pixel={sp.STAMP_ON}"
        off = "engine=3.5 profile=x stray_pixel=off"
        self.assertFalse(rf._stamps_equivalent(on, off))
        self.assertFalse(rf._stamps_equivalent(off, on))


class LogLineNamesTheConfigKey(unittest.TestCase):
    """The run log tells a config-file user which key turns the correction off."""

    def test_line_names_the_config_key_and_the_flag(self):
        for state in ("on", "off"):
            line = rf.stray_pixel_log_line(state)
            self.assertTrue(line.startswith(f"stray-pixel {state} (default on;"), line)
            self.assertIn("[enhancements] stray_pixel_fix = false", line)
            self.assertIn("--stray-pixel off", line)

    def test_main_logs_through_the_helper(self):
        import inspect
        src = inspect.getsource(rf.main)
        self.assertIn("log(stray_pixel_log_line(args.stray_pixel))", src)
        self.assertNotIn("--stray-pixel off for the stock path", src)


class SiblingDefaultOnLinesNameTheConfigKey(unittest.TestCase):
    """Every default-on correction's log line names its config key, through one helper."""

    CASES = (
        ('ncar_2dc_timing_log_line', 'ncar-2dc-timing', 'ncar_2dc_timing_fix',
         '--ncar-2dc-timing', 'args.ncar_2dc_timing'),
    )

    def test_each_line_names_the_config_key_and_the_flag(self):
        for helper, name, key, flag, _arg in self.CASES:
            for state in ("on", "off"):
                line = getattr(rf, helper)(state)
                self.assertTrue(line.startswith(f"{name} {state} (default on;"), line)
                self.assertIn(f"[enhancements] {key} = false", line)
                self.assertIn(f"{flag} off on the command line", line)

    def test_main_logs_through_each_helper(self):
        import inspect
        src = inspect.getsource(rf.main)
        for helper, _name, _key, _flag, arg in self.CASES:
            self.assertIn(f"log({helper}({arg}))", src)

    def test_key_none_names_the_flag_only(self):
        line = rf.default_on_log_line("x", "on", None, "--x")
        self.assertEqual(line, "x on (default on; turn it off with --x off on the command line)")

    def test_no_stock_path_wording_remains_in_the_driver(self):
        import inspect
        self.assertNotIn("for the stock path", inspect.getsource(rf))


class CommandLine(unittest.TestCase):
    def test_flag_is_parsed_and_documented(self):
        import ast
        flags = [c for c in _calls("add_argument") if c.args
                 and isinstance(c.args[0], ast.Constant) and c.args[0].value == "--stray-pixel"]
        self.assertEqual(len(flags), 1, "--stray-pixel is not declared exactly once")
        self.assertTrue(any(k.arg == "help" for k in flags[0].keywords),
                        "--stray-pixel has no help text")
        resolved = [c for c in _calls("resolve_stray_pixel") if c.args
                    and isinstance(c.args[0], ast.Attribute)
                    and isinstance(c.args[0].value, ast.Name)
                    and c.args[0].value.id == "args" and c.args[0].attr == "engine"]
        self.assertTrue(resolved, "main() does not resolve the flag from args.engine")

    def test_chunk_worker_receives_the_value(self):
        import ast

        def _first_text(node):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                return node.value
            if isinstance(node, ast.JoinedStr) and node.values:
                return _first_text(node.values[0])
            return ""

        sent = [c for c in _calls("append")
                if isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name)
                and c.func.value.id == "jit_tail" and c.args
                and _first_text(c.args[0]).startswith("stray_pixel=")]
        self.assertTrue(sent, "the parent does not send stray_pixel= to a chunk worker")
        read = [c for c in _calls("startswith") if c.args
                and isinstance(c.args[0], ast.Constant) and c.args[0].value == "stray_pixel="]
        self.assertTrue(read, "the chunk worker does not read stray_pixel=")


if __name__ == "__main__":
    unittest.main()
