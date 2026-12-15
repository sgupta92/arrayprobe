# SPDX-License-Identifier: BSD-3-Clause
"""run_page._log_lines caches a run log and reads only appended bytes on each status poll.
Every step of a growing, truncated, rewritten and deleted log is checked against the
pre-cache reading (``read_text(errors="replace").splitlines()``) and run_status's whole dict
against the same call with the cache cleared."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from arrayprobe import run_page


def _reference_lines(log: Path) -> list[str]:
    # Frozen copy of run_status's log reading before the cache.
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return text.splitlines()


def _reference_exit_code(lines: list[str], run_id: str) -> int | None:
    # Frozen copy of run_status's whole-log exit scan before the exit fold.
    for line in reversed(lines):
        m = run_page._EXIT_LINE.match(line)
        if m and m.group("run_id") == run_id:
            return int(m.group("code"))
    return None


class _CountingPattern:
    # Stands in for run_page._EXIT_LINE and counts the lines it is asked to match.
    def __init__(self, pattern) -> None:
        self.pattern = pattern
        self.calls = 0

    def match(self, line: str):
        self.calls += 1
        return self.pattern.match(line)


class TestRunLogIncremental(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.log = self.dir / "run.log"
        self.record = {"run_id": "r1", "log": str(self.log), "out": str(self.dir / "noout"),
                       "pid": 0, "started": "2026-12-13T00:00:00"}
        self._ns = 1_700_000_000_000_000_000
        run_page._LOG_CACHE.clear()

    def tearDown(self) -> None:
        run_page._LOG_CACHE.clear()
        self._tmp.cleanup()

    def _touch(self) -> None:
        # A distinct mtime per write, so the test does not depend on the clock's resolution.
        self._ns += 1_000_000_000
        os.utime(self.log, ns=(self._ns, self._ns))

    def _append(self, data: bytes) -> None:
        with open(self.log, "ab") as fh:
            fh.write(data)
        self._touch()

    def _rewrite(self, data: bytes) -> None:
        self.log.write_bytes(data)
        self._touch()

    def _check(self, step: str, path: str | None = None) -> None:
        # path: which fold the first read must take -- "incremental" (appended lines only),
        # "full" (whole log) or None (not checked: a missing log).
        before = dict(run_page._FOLD_STATS)
        got = run_page._log_lines(self.log)
        delta = {k: run_page._FOLD_STATS[k] - before[k] for k in before}
        if path is not None:
            other = "full" if path == "incremental" else "incremental"
            self.assertEqual((delta[path], delta[other]), (1, 0), f"{step}: {delta}")
        self.assertEqual(got, _reference_lines(self.log), step)
        cached = run_page.run_status(self.record, alive=lambda pid: False)
        saved = dict(run_page._LOG_CACHE)
        run_page._LOG_CACHE.clear()
        fresh = run_page.run_status(self.record, alive=lambda pid: False)
        run_page._LOG_CACHE.update(saved)
        self.assertEqual(cached, fresh, step)
        # And exit code and state against the frozen whole-log exit scan.
        ref = _reference_exit_code(_reference_lines(self.log), self.record["run_id"])
        self.assertEqual(cached["exit_code"], ref, step)
        if ref is not None:
            self.assertEqual(cached["state"], "finished" if ref == 0 else "failed", step)
        else:
            self.assertEqual(cached["state"], "stopped", step)
        # And against the public whole-list stage_timeline on the reference reading.
        self.assertEqual(cached["stages"],
                         run_page.stage_timeline(_reference_lines(self.log),
                                                 ended=cached["state"] != "running",
                                                 finished_ok=cached["exit_code"] == 0), step)

    def _grow(self) -> None:
        chunks = [b"=== r1 started\n", b"S1 decode: start\n", b"2 file(s) to process\n",
                  b"[00:00:01] S2 start f1\n", b"[00:00:02] S2 done f1\n",
                  b"[00:00:03] S3 start f1\n"]
        for i in range(14):
            chunks.append(f"...S3 {i}/14 records ({i * 7.1:.1f}%)\n".encode())
        # Exit lines for another run, a malformed one, and an earlier exit of this run,
        # so the latest matching line must win over the earlier ones.
        chunks += [b"=== r2 exited 0 elsewhere\n", b"=== r1 exited x bad\n",
                   b"=== r1 exited 3 first\n", b"=== r1 exited 0\n",
                   b"=== r1 exited 0 at mid\n", b"=== r9 exited 2 other\n"]
        chunks += [b"[00:01:00] S3 done f1\n", b"[00:01:01] S2 skip f2\n",
                   b"3 file(s) to process\n", b"[00:01:02] S3 start f2\n",
                   b"...S3 1/2 records (50.0%)\n"]
        chunks += [b"S3 imgProc: done\r\n", b"caf\xc3", b"\xa9 line split in UTF-8\n",
                   b"partial without newline", b" now ended\n", b"bad byte \xff here\n",
                   b"S4 sizeDist: start\n", b"Traceback (most recent call last):\n",
                   b"  File \"x.py\", line 1\n", b"FAILED (errors=1)\n", b"run refused: x\n",
                   b"cr only\r", b"\n", b"\r\n", b"=== r1 exited 1 at end\n",
                   b"=== r2 exited 0 after\n", b"trailing output\n",
                   b"=== r1 exited -4 again\n"]
        for i, c in enumerate(chunks):
            self._append(c)
            # The first chunk creates the log, and a chunk after a partial last line is read
            # whole by design: both take the full fold; every other chunk the incremental.
            partial = i > 0 and not chunks[i - 1].endswith(b"\n")
            self._check(f"grow step {i}: {c!r}",
                        "full" if i == 0 or partial else "incremental")
        self.assertGreaterEqual(len(chunks), 30)

    def test_growth_truncation_rewrite_deletion(self) -> None:
        self._check("missing log")
        self._grow()
        self._rewrite(b"=== r1 started\n")
        self._check("truncated", "full")
        before = self.log.read_bytes()
        self._rewrite(before.replace(b"started", b"STARTED"))
        self._check("same-size rewrite", "full")
        self._rewrite(b"x" * 300 + b"\n")
        self._check("rewrite", "full")
        self._rewrite(b"y" * 300 + b"\n")
        self._append(b"OK\n")
        self._check("rewrite then grow", "full")
        self.log.unlink()
        self._check("deleted")
        self.assertNotIn(str(self.log), run_page._LOG_CACHE)
        self._grow()

    def test_rewrite_keeping_old_tail_is_caught_by_head_hash(self) -> None:
        tail = b"z" * 300 + b"\n"
        self._rewrite(b"OK first\n" + tail)
        self._check("initial", "full")
        self._rewrite(b"FAILED x\n" + tail + b"more\n")
        self._check("rewrite keeping the old tail at the old end, then grown", "full")

    def test_exit_scan_does_not_revisit_old_lines(self) -> None:
        spy = _CountingPattern(run_page._EXIT_LINE)
        saved = run_page._EXIT_LINE
        run_page._EXIT_LINE = spy
        try:
            self._append(b"=== r1 started\n" + b"".join(
                f"line {i}\n".encode() for i in range(500)))
            run_page.run_status(self.record, alive=lambda pid: False)
            self.assertEqual(spy.calls, 501)
            for n, extra in ((1, b"=== r1 exited 5 x\n"), (3, b"a\nb\n=== r1 exited 0 y\n")):
                spy.calls = 0
                self._append(extra)
                st = run_page.run_status(self.record, alive=lambda pid: False)
                self.assertEqual(spy.calls, n, extra)
                st2 = run_page.run_status(self.record, alive=lambda pid: False)
                self.assertEqual(spy.calls, n, "an unchanged log is not rescanned")
                self.assertEqual(st, st2)
            self.assertEqual(st["exit_code"], 0)
            self.assertEqual(st["state"], "finished")
        finally:
            run_page._EXIT_LINE = saved

    def test_unchanged_file_is_not_reread(self) -> None:
        self._append(b"a\nb\n")
        first = run_page._log_lines(self.log)
        first.append("mutated by caller")
        self.assertEqual(run_page._log_lines(self.log), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
