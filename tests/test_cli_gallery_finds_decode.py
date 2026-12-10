# SPDX-License-Identifier: BSD-3-Clause
"""``arrayprobe gallery`` takes the proc file alone and finds the decode beside it.

The older ``--decoded-dir`` + ``--flight`` form is still accepted; both resolve the same
decode path (scope row 14). No rendering runs here: the decode is absent, so the handler
stops at its "missing input" message, which names the path it resolved.
"""

import contextlib
import io
import os
import tempfile
import unittest

from arrayprobe import cli

FLIGHT = "base160101000000.H"


def _run(argv):
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        rc = cli.main(argv)
    return rc, err.getvalue()


class GalleryFindsDecode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.proc = os.path.join(self.tmp.name, f"proc.{FLIGHT}.nc")
        open(self.proc, "wb").close()
        self.out = os.path.join(self.tmp.name, "g")

    def test_proc_file_alone_resolves_the_decode(self):
        rc, err = _run(["gallery", self.proc, "--out", self.out])
        self.assertEqual(rc, 2)
        self.assertIn("missing input:", err)
        self.assertIn(os.path.join(self.tmp.name, FLIGHT), err)

    def test_old_form_resolves_the_same_decode(self):
        rc_new, err_new = _run(["gallery", self.proc, "--out", self.out])
        rc_old, err_old = _run(["gallery", "--decoded-dir", self.tmp.name,
                                "--flight", FLIGHT, "--out", self.out])
        self.assertEqual(rc_old, 2)
        self.assertEqual(os.path.normcase(err_new), os.path.normcase(err_old))

    def test_both_forms_together_are_refused(self):
        rc, err = _run(["gallery", self.proc, "--flight", FLIGHT, "--out", self.out])
        self.assertEqual(rc, 2)
        self.assertIn("not both", err)

    def test_neither_form_is_refused(self):
        rc, err = _run(["gallery", "--out", self.out])
        self.assertEqual(rc, 2)
        self.assertIn("--decoded-dir and --flight", err)

    def test_a_non_proc_name_is_refused(self):
        rc, err = _run(["gallery", os.path.join(self.tmp.name, f"{FLIGHT}.nc"),
                        "--out", self.out])
        self.assertEqual(rc, 2)
        self.assertIn("is not a proc.", err)


if __name__ == "__main__":
    unittest.main()
