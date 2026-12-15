# SPDX-License-Identifier: BSD-3-Clause
"""``run_flight._is_netcdf`` is defined once, and it is the strict magic check."""
import ast
import tempfile
import unittest
from pathlib import Path

from arrayprobe.driver import run_flight as rf


class TestIsNetcdfSingle(unittest.TestCase):
    def _file(self, data: bytes) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [f.unlink() for f in d.iterdir()] or d.rmdir())
        p = d / "f.bin"
        p.write_bytes(data)
        return p

    def test_classic_64bit_and_hdf5_accepted(self):
        for head in (b"CDF\x01rest", b"CDF\x02rest", b"CDF\x05rest",
                     b"\x89HDF\r\n\x1a\n"):
            self.assertTrue(rf._is_netcdf(self._file(head)), head)
            self.assertTrue(rf._is_netcdf(str(self._file(head))), head)

    def test_text_and_empty_rejected(self):
        self.assertFalse(rf._is_netcdf(self._file(b"time,tas\n1,2\n")))
        self.assertFalse(rf._is_netcdf(self._file(b"")))
        self.assertFalse(rf._is_netcdf(self._file(b"CDF")))

    def test_missing_and_unreadable_rejected(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(d.rmdir)
        self.assertFalse(rf._is_netcdf(d / "absent.nc"))
        self.assertFalse(rf._is_netcdf(d))  # a directory cannot be opened

    def test_defined_exactly_once(self):
        src = Path(rf.__file__).read_text(encoding="utf-8")
        tree = ast.parse(src)
        names = [n.name for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == "_is_netcdf"]
        self.assertEqual(names, ["_is_netcdf"])
        self.assertNotIn("_has_netcdf_magic", src)


if __name__ == "__main__":
    unittest.main()
