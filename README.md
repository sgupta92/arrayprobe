# arrayprobe

[![tests](https://github.com/sgupta92/arrayprobe/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/sgupta92/arrayprobe/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/arrayprobe)](https://pypi.org/project/arrayprobe/)
[![docs](https://github.com/sgupta92/arrayprobe/actions/workflows/pages.yml/badge.svg?branch=main)](https://sgupta92.github.io/arrayprobe/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23574622.svg)](https://doi.org/10.5281/zenodo.23574622)

**Documentation:** https://sgupta92.github.io/arrayprobe/

`arrayprobe` processes the raw data recorded by airborne optical array probes (OAPs), the
instruments that image cloud and precipitation particles as they pass through a laser beam. It reads
the probe's raw binary files (2D-S, HVPS, CIP, PIP, 2DC, 2DP and Fast2DC), reconstructs each
particle's image, accepts or rejects every particle, and computes one-second particle size
distributions, combined into one product per flight. Every run writes a `.call` record of exactly
how each stage was called, so a result can be traced and repeated.

Two processing engines ship, each a Python translation of an established processing code and
checked against that original running unmodified: **UIOOPS v3.5** (the default; its repository is
spelled UIOPS), from the McFarquhar group's MATLAB, and **SODA-2**, from NCAR's IDL.

**New here?** Start with the [Start here notebook](examples/1_getting_started/01_start_here.ipynb):
a synthetic flight processed end to end, with no data needed.

![What a user runs: a raw probe file goes to the UIOOPS engine (v3.5, default) or the SODA-2 engine, with opt-in enhancements above them, to a combined flight product of particle images, particle properties and size distributions, with a .call record per stage](docs/figures/package_overview.svg)

A validation anchor was created to test the processing against real data: an earlier port of UIOOPS v3.1.4, not part of this package, reproduces archived flight products cell by cell.

## Install

You need Python 3.12 or newer. Make a virtual environment and install into it.

On Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install arrayprobe
```

On Linux or macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install arrayprobe
```

Optional: `pip install "arrayprobe[extra]"` adds plotting and fitting (scipy, matplotlib, psutil);
`pip install arrayprobe-uiops-enhancements arrayprobe-soda2-enhancements` adds the opt-in
corrections for each engine. Details: [Installation](docs/01-installation.md).

## Quickstart

One command, from any empty folder:

```bash
arrayprobe demo
```

It makes a synthetic 2D-S flight and processes it end to end into `./arrayprobe-demo`, with no
data of your own. The flight shows what the processing writes; it is not a measurement. `demo` is
these two commands, which you can also type yourself. Give them a folder of their own
(here `by-hand`): in `arrayprobe-demo` every stage is already done, so the second command would
skip them all.

```bash
arrayprobe make-demo-flight --dense --with-config by-hand/base160101000000.2DS
arrayprobe run by-hand/run.toml by-hand/base160101000000.2DS --yes
```

The first writes a synthetic raw file and a settings file, `run.toml`, beside it; the second runs
the whole chain and ends by printing `ALL DONE`.

### Read your result

The result is the combined product, `base160101000000.combined.H.2DS.cdf`. Open it in Python
(needs `xarray`, installed with `pip install "arrayprobe[extra]"`):

```python
import arrayprobe
ds = arrayprobe.open_product("arrayprobe-demo/base160101000000.combined.H.2DS.cdf", decode="cf")
print(list(ds.data_vars))
print(ds["Bin Midpoints"].values)             # bin centres, mm
print(ds["Size Distribution cm-3"].values)    # per bin and second, cm-3 (per bin, not per unit size)
print(ds["Number Concentration cm-3"].values) # total per second, cm-3
```

`Counts` holds the particles accepted per bin and second; `Time Vector` is each second as a
MATLAB date number (days).

### The browser version

Prefer a browser? `arrayprobe gui` opens the same pipeline in a page: start a run, follow it, and read the results.

```bash
# working folder = the current folder; opens your browser
arrayprobe gui
arrayprobe gui --workdir my-runs --port 8765
```

The page is served on your own machine only (127.0.0.1); stop it with Ctrl-C.

### Look at the particles

```bash
arrayprobe view strip arrayprobe-demo/base160101000000.H.nc arrayprobe-demo/proc.base160101000000.H.nc --out arrayprobe-demo/strip.png
arrayprobe gallery --decoded-dir arrayprobe-demo --flight base160101000000.H --out arrayprobe-demo/galleries
```

### Your own data

Copy `arrayprobe-demo/run.toml` next to your raw file and change what describes your probe,
aircraft and airspeed (paths in it are read relative to the file, and the demo's airspeed file
does not come with it). Keep the raw file's name as the probe wrote it (`base` and then
`YYMMDDHHMMSS`): the run reads the flight date from it. Then run:

```bash
arrayprobe run <your run.toml> <your raw file>
```

[Your first real flight](docs/45-your-first-real-flight.md)
walks through each change.

## Documentation

Start at [Start here](docs/00b-start-here.md):
install, the demo, what it wrote, then your own file. Everything else, from the probes to the
validation and the API, is indexed from [the docs home](docs/00-index.md).
`arrayprobe --help` lists the main commands. To run the test suite or work on the code, see
[CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

**Author:** Siddhant Gupta (Argonne National Laboratory).
**Advisors and collaborators:** Joe O'Brien and Bobby Jackson (ANL), Greg McFarquhar and Yongjie
Huang (University of Oklahoma), Aaron Bansemer (NCAR MMM).
**Data providers:** Peter Brechner and Saurabh Patil (University of Oklahoma).

This package exists because of UIOOPS and SODA-2 and the work of their developers: the McFarquhar
group's UIOOPS developers, and Aaron Bansemer (NCAR), who wrote and maintains SODA-2. They wrote and
still maintain the originals; credit for the processing methods is theirs.

## Generative AI

Much of the porting, testing and documentation was written with the help of Anthropic's Claude,
under the author's direction; the author reviewed and is responsible for the result.

## Licence and citation

BSD-3-Clause, with the UIOOPS maintainers' permission; derived from UIOOPS (GPLv3 upstream). [LICENSE](LICENSE) and
[NOTICE.md](NOTICE.md) carry the full text and attribution. An independent port; it is not a UIOOPS or SODA-2 release.

Cite this package as: Gupta, S. (2026). arrayprobe [Computer software]. Zenodo.
[`10.5281/zenodo.23574622`](https://doi.org/10.5281/zenodo.23574622) (all versions; each release also has its own DOI)

Please cite UIOOPS alongside it: McFarquhar et al. (2018),
[`10.5281/zenodo.1285969`](https://doi.org/10.5281/zenodo.1285969) (the methodology), and UIOOPS v3.5,
[`10.5281/zenodo.18945998`](https://doi.org/10.5281/zenodo.18945998) (the release the default engine
ports), and say which engine
produced your numbers.

`arrayprobe_soda2` translates NCAR's SODA-2 (3-clause BSD); a result derived from it cites
SODA-2, as its author asks:

> Aaron Bansemer. (2026). abansemer/soda2: v2.26.0 (Version v2.26.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.18331418
