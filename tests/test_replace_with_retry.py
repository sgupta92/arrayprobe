# SPDX-License-Identifier: BSD-3-Clause
"""The driver's partial-then-rename survives a briefly locked file.

On Windows a rename raises ``PermissionError`` ([WinError 5]) while another
program holds the file open. ``run_flight.replace_with_retry`` retries a few
times with a short backoff, then re-raises naming both files. The lock is
simulated by patching ``os.replace``; ``time.sleep`` is patched so the test
never waits.
"""

from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._repo import needs_source

from arrayprobe.driver import run_flight

_REAL_REPLACE = run_flight.os.replace


def _locked_then_free(failures: int):
    calls = {"n": 0}

    def fake(src, dst):
        calls["n"] += 1
        if calls["n"] <= failures:
            raise PermissionError(13, "Access is denied")
        _REAL_REPLACE(src, dst)

    return fake, calls


class TestReplaceWithRetry(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_lock_that_clears_is_retried_and_the_stamp_is_written(self) -> None:
        out = self.dir / "base160101000000.combined.H.2DS.cdf"
        fake, calls = _locked_then_free(2)
        with mock.patch.object(run_flight.os, "replace", side_effect=fake), \
                mock.patch.object(run_flight.time, "sleep") as sleep:
            run_flight.write_stamp(out, "engine=3.5 stage=combine")
        self.assertEqual(calls["n"], 3)
        self.assertEqual(sleep.call_count, 2)
        sidecar = run_flight.call_path(out)
        self.assertEqual(sidecar.read_bytes().replace(b"\r\n", b"\n"),
                         b"engine=3.5 stage=combine\n")
        self.assertFalse(sidecar.with_name(sidecar.name + ".partial").exists())

    def test_success_first_time_does_not_sleep(self) -> None:
        src = self.dir / "a.partial"
        dst = self.dir / "a"
        src.write_bytes(b"x")
        with mock.patch.object(run_flight.time, "sleep") as sleep:
            run_flight.replace_with_retry(src, dst)
        sleep.assert_not_called()
        self.assertEqual(dst.read_bytes(), b"x")

    def test_lock_that_never_clears_reraises_naming_the_files(self) -> None:
        src = self.dir / "b.partial"
        dst = self.dir / "b"
        src.write_bytes(b"x")
        fake, calls = _locked_then_free(10**6)
        with mock.patch.object(run_flight.os, "replace", side_effect=fake), \
                mock.patch.object(run_flight.time, "sleep") as sleep:
            with self.assertRaises(PermissionError) as ctx:
                run_flight.replace_with_retry(src, dst)
        self.assertEqual(calls["n"], run_flight.REPLACE_ATTEMPTS)
        self.assertEqual(sleep.call_count, run_flight.REPLACE_ATTEMPTS - 1)
        msg = str(ctx.exception)
        self.assertIn(str(src), msg)
        self.assertIn(str(dst), msg)
        self.assertIn("holds one of the files open", msg)
        self.assertIsInstance(ctx.exception.__cause__, PermissionError)
        self.assertTrue(src.exists())
        self.assertFalse(dst.exists())

    def test_other_errors_are_not_retried(self) -> None:
        with mock.patch.object(run_flight.os, "replace",
                               side_effect=FileNotFoundError(2, "missing")), \
                mock.patch.object(run_flight.time, "sleep") as sleep:
            with self.assertRaises(FileNotFoundError):
                run_flight.replace_with_retry(self.dir / "c.partial",
                                              self.dir / "c")
        sleep.assert_not_called()


class TestLibraryStampWritersRetry(unittest.TestCase):
    """The engine's own stamp writers share the driver's retrying rename."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assert_retried(self, write, sidecar: Path) -> None:
        from arrayprobe_uiops import atomic_io

        fake, calls = _locked_then_free(2)
        with mock.patch.object(atomic_io.os, "replace", side_effect=fake), \
                mock.patch.object(atomic_io.time, "sleep") as sleep:
            write()
        self.assertEqual(calls["n"], 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertTrue(sidecar.is_file())
        self.assertFalse(sidecar.with_name(sidecar.name + ".partial").exists())

    def test_provenance_write_retries(self) -> None:
        from arrayprobe_uiops import provenance

        product = self.dir / "x.H.nc"
        self._assert_retried(
            lambda: provenance.write(product, engine="3.5", profile=None, stage="decode"),
            provenance.call_path(product))

    def test_combine_call_sidecar_retries(self) -> None:
        from arrayprobe_uiops import combine

        out = self.dir / "x.combined.cdf"
        self._assert_retried(
            lambda: combine._write_call_sidecar(out, [self.dir / "a.sd.nc"]),
            out.with_name(out.name + ".call"))


_SRC = Path(__file__).resolve().parents[1] / "src"

# (file under src/, enclosing function, reason). Every other bare rename in
# shipped code goes through replace_with_retry.
RENAME_ALLOW_LIST = {
    ("arrayprobe_uiops/atomic_io.py", "replace_with_retry",
     "the helper itself"),
    ("arrayprobe/driver/run_flight.py", "stage2",
     "staging to staging on a file this run has just written; no viewer can hold it"),
    ("arrayprobe/triage_server.py", "_load_or_build_index",
     "a cache write that catches PermissionError on purpose and fails fast"),
}


def _bare_renames(tree: ast.AST) -> list[tuple[str, int]]:
    """(enclosing function, line) of every ``os.replace``/``os.rename`` call."""
    found: list[tuple[str, int]] = []

    def visit(node: ast.AST, func: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = func
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = child.name
            if (isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
                    and child.func.attr in ("replace", "rename")
                    and isinstance(child.func.value, ast.Name)
                    and child.func.value.id == "os"):
                found.append((func, child.lineno))
            visit(child, name)

    visit(tree, "<module>")
    return found


def _violations(root: Path, allow: set) -> list[str]:
    allowed = {(f, fn) for f, fn, _ in allow}
    out = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for func, line in _bare_renames(tree):
            if (rel, func) not in allowed:
                out.append(f"{rel}:{line} in {func}")
    return out


class TestNoBareRenameInShippedCode(unittest.TestCase):
    """A rename into a user-visible path retries on a transient lock."""

    @needs_source
    def test_shipped_src_has_no_unlisted_bare_rename(self) -> None:
        bad = _violations(_SRC, RENAME_ALLOW_LIST)
        self.assertEqual(bad, [], "route these through "
                         "arrayprobe_uiops.atomic_io.replace_with_retry, or add them "
                         "to RENAME_ALLOW_LIST with a reason")

    @needs_source
    def test_every_allow_list_entry_still_matches_a_rename(self) -> None:
        live = set()
        for path in _SRC.rglob("*.py"):
            rel = path.relative_to(_SRC).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"))
            live |= {(rel, func) for func, _ in _bare_renames(tree)}
        for f, fn, reason in RENAME_ALLOW_LIST:
            self.assertTrue(reason)
            self.assertIn((f, fn), live, f"stale allow-list entry {f}:{fn}")

    def test_a_planted_violation_is_caught(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "pkg").mkdir()
            (root / "pkg" / "w.py").write_text(
                "import os\n\ndef save(a, b):\n    os.replace(a, b)\n\n"
                "def keep(a, b):\n    os.rename(a, b)\n", encoding="utf-8")
            bad = _violations(root, {("pkg/w.py", "keep", "planted allowance")})
            self.assertEqual(bad, ["pkg/w.py:4 in save"])


if __name__ == "__main__":
    unittest.main()


PRESUITE_GUARD = True
