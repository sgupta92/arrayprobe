# Installation
> Python 3.12 or newer, one dependency set, no compiler and no licensed software.

## From PyPI

You need Python 3.12 or newer. Make a virtual environment and install the package into it.

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1          # cmd: .venv\Scripts\activate
python -m pip install arrayprobe
```

macOS / Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install arrayprobe
```

Check that it worked:

```bash
python -m arrayprobe --help         # or: arrayprobe --help
arrayprobe demo
```

Success: `--help` prints a first line beginning `usage: arrayprobe`, and `arrayprobe demo` makes
a synthetic flight, processes it and writes the results into a new folder `arrayprobe-demo`.
[Start here](00b-start-here.md) says what it wrote.

**That is all most readers need.** After activation, `python` and `arrayprobe` are the venv's,
and the rest of the site uses those two names. To skip activation, call the venv's Python by path:

```bash
.venv/Scripts/python.exe -m arrayprobe --help   # Windows
# .venv/bin/python -m arrayprobe --help         # Linux / macOS
```

**If pip stops with `No matching distribution found for numpy==2.5.3`**, the venv was made from
Python older than 3.12 (many Linux distributions still ship 3.11; `python --version` says which).
Delete `.venv` and make it again with `python3.12 -m venv .venv` (`py -3.12 -m venv .venv` on
Windows).

## Other ways to install

### Optional corrections packages

The opt-in corrections for the UIOOPS engines and for the SODA-2 engine are two separate packages.
Each depends on `arrayprobe` and is never imported by it; uninstalling either leaves the port's
suite untouched. See [Enhancements](05-enhancements.md).

```bash
python -m pip install arrayprobe-uiops-enhancements arrayprobe-soda2-enhancements
```

### From a clone (developers)

For an editable install with every pinned dependency and the test suite. The editable install
and the suite are described in [CONTRIBUTING](../CONTRIBUTING.md).

```bash
git clone https://github.com/sgupta92/arrayprobe.git
cd arrayprobe
py -3.12 -m venv .venv                     # Windows
# python3.12 -m venv .venv                 # Linux / macOS
.venv\Scripts\Activate.ps1                 # Windows PowerShell (cmd: .venv\Scripts\activate)
# source .venv/bin/activate                # Linux / macOS
python -m unittest discover -s tests -p "test_*.py"
```

From a clone, **a run collects 4,728 tests on this release, no MATLAB, no Octave, no reference
data required** (the shipped source holds 5864 test methods; modules that need the upstream
source trees skip as a whole). The upstream sources are not redistributed:
`python scripts/fetch_upstream.py --dest <dir>` downloads them at the pinned commit, checks each
against the SHA-256 manifests in `scripts/upstream/`, and prints the environment-variable lines the
skipped modules read. Most oracle reference outputs are committed; checks that need ones cut
from real campaign data report as skipped, with the reason (they were run against Octave during
development).

### From a source distribution

```bash
cd arrayprobe
python -m pip install build
python -m build                       # writes dist/*.whl and dist/*.tar.gz
pip install dist/arrayprobe-*.tar.gz  # into any environment you like
```

The tarball carries the tests and the 72 tracked oracle fixtures. Run the suite from the
unpacked directory (from a clone, the tests would import the source tree instead):

```bash
tar xzf dist/arrayprobe-*.tar.gz && cd arrayprobe-*/
pip install ".[pinned]"   # the pinned dependency set
python -m unittest discover -s tests -p "test_*.py"
```

On Python 3.12, unittest collects 4,728 tests on this release, and 656 of those skip, each naming
its reason (campaign data that is not shipped, or an optional piece). The shortfall against a clone is not a gap: thirty test modules
check only that this repository's documents agree with each other, so they do not ship;
`MANIFEST.in` names them.

### Pinned versions and extras

`pip install -e ".[pinned]"` from a checkout installs the exact versions this project runs:
`numpy`, `netCDF4`, `pytest`, `ruff`, `mypy`, `reportlab`, `pypdf`, `scipy`, `matplotlib`, `numba`
(`--jit` kernels) and `psutil` (records machine load beside run timings; without it a run prints
`LOAD RECORD: UNRECORDED`). `scipy` and `numba` load only when used, so no compiler is needed.

`pip install "arrayprobe[extra]"` uses version ranges instead. Three of them matter:

- **`scipy>=1.16`**: older scipy moves the inter-arrival shattering threshold beyond this
  project's tolerance (only when a real threshold file is supplied, not with the 6 µs default).
- **`numba` is not in `[extra]`**, because it caps numpy's version. Without it nine
  kernel-equivalence tests skip. `--jit` needs `pip install "arrayprobe[jit]"` (or
  `[extra,jit,zarr]` together); the driver stops before decoding if numba is missing.
- **`netCDF4>=1.7.2`** is the first release with wheels for every supported Python; an older one
  fails on 3.13 with *did not find netCDF version 4 headers*.

The floor is 3.12 because `[pinned]` pins numpy exactly, and that numpy needs 3.12.

### Example notebooks

The [example notebooks](../examples/) run from a clone (they read its `scripts/` and
`tests/data/` folders). From a clone, `".[pinned]"` already holds `matplotlib` and `xarray`, so add
`python -m pip install jupyter`; otherwise install
`python -m pip install "arrayprobe[extra,zarr]" jupyter`. Start Jupyter from the repository root:

```bash
python -m jupyter notebook examples/
```

Started from `examples/`, every notebook fails on its second cell with
`ModuleNotFoundError: No module named 'make_demo_flight'`; that is the folder, not the install.

### Verifying a download

`SHA256SUMS` is attached to each GitHub Release (for this one, the
[v0.3.1 GitHub Release](https://github.com/sgupta92/arrayprobe/releases/tag/v0.3.1)). Put it in
the root of the unpacked source and run:

```bash
sha256sum -c SHA256SUMS          # Linux; on macOS: shasum -a 256 -c SHA256SUMS
```

```powershell
Get-Content SHA256SUMS | ForEach-Object { $h, $p = $_ -split '  ', 2; if ((Get-FileHash -Algorithm SHA256 -LiteralPath $p -ErrorAction SilentlyContinue).Hash -eq $h) { "OK      $p" } else { "FAILED  $p" } }
```

Success: every file prints `OK` and none prints `FAILED`. It guards against a damaged download;
it is not a signature. A Windows clone with `core.autocrlf=true` changes line endings and fails
the check; clone with `git clone -c core.autocrlf=false`.

Wheels and source distributions also carry Sigstore build attestations. Check a file with
`gh attestation verify <file> --repo sgupta92/arrayprobe`; a pass proves the release workflow
built it from the named commit and it has not changed since.

### Octave and GDL (developers only)

Needed only to regenerate reference outputs. **GNU Octave** (`winget install GNU.Octave` on
Windows, or your package manager's `octave`) runs the UIOOPS v3.5 `.m` sources; add
`pkg load netcdf` for the netCDF oracles, and the three `CGAL_*` MEX sources compile under
`mkoctfile --mex`. **GDL** does the same for the SODA-2 port's IDL `.pro` sources.

### Do I need CGAL?

**No.** The three geometry routines UIOOPS ships as compiled MEX binaries are computed here in
pure Python and NumPy, with no compiler step. Only two of them are CGAL; the third, `CGAL_minR`,
calls Bernd Gärtner's standalone `Miniball`.

### How the suite is verified

[GitHub Actions](https://github.com/sgupta92/arrayprobe/actions/workflows/tests.yml) runs the
suites on **Linux, macOS and Windows**, against **Python 3.12 and 3.13**, plus a job that builds
the source distribution and installs it clean: eleven jobs on a manual dispatch or a release tag,
five on a branch push. Line coverage differs slightly by platform (91 % on Linux, 92 % on one
Windows machine); it is reported, never enforced. `massBL` and `vt` differ across platforms by about 1e-15 relative, well inside
their tolerance; see [Conventions](09-conventions.md).
