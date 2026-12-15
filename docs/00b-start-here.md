# Start here
> Install the package, run the demo, look at what it wrote, then point it at your own file. No Python or probe-processing background assumed.

One raw probe file goes in. Out come pictures of every particle the probe recorded, a verdict on
each particle (kept or rejected, and why), and the number of particles at each size, second by
second. You copy the commands below and run them in order. New to optical array probes?
Read the [OAP Guide for new users](49-optical-array-probes.md).

![Left: eight real particle images recorded by a 2D-S probe, drawn on one common scale with a scale bar; right: the particle size distribution arrayprobe computed from the same flight](figures/real_result_ace_ena_20180215.png)

*Figure 1. Raw probe images in, size distribution out: eight accepted particle images (151-1016 µm) from a
2D-S probe, and the mean in-cloud size distribution of the same flight, processed by arrayprobe's default
UIOOPS v3.5 engine. Data: the 2D-S on the U.S. Department of Energy Atmospheric Radiation Measurement (ARM)
aircraft, flight of 2018-02-15. Figure: S. Gupta, made with arrayprobe.*

## 1. Install

You need Python 3.12 or newer. Make a virtual environment, so the package does not touch the
rest of your system, then install into it.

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

More detail, and the optional corrections packages: [Installation](01-installation.md).

## 2. Run the demo

```bash
arrayprobe demo
```

This writes a synthetic, made-up 5-second 2D-S flight and processes it end to end, into a new
folder `arrayprobe-demo` (name a folder after `demo` to write elsewhere). The flight shows what
the processing writes; it is not a measurement. A real flight uses the same command.

## 3. What came out

In `arrayprobe-demo`:

| File | What it is |
|---|---|
| `base160101000000.combined.H.2DS.cdf` | the result: particle size distributions, one per second |
| `sd.base160101000000.H.nc` | size distributions before combining |
| `proc.base160101000000.H.nc` | one row per particle: size, shape, and whether it was kept or rejected |
| `base160101000000.H.nc` | the decoded particle images |
| `run.toml` | the settings the demo ran with; copy it for your own flight (step 5) |
| `*.call` | beside each file: the exact settings that wrote it |

## 4. Look at the particles

```bash
arrayprobe view strip arrayprobe-demo/base160101000000.H.nc arrayprobe-demo/proc.base160101000000.H.nc --out arrayprobe-demo/strip.png
```

Open `arrayprobe-demo/strip.png`: each particle's shadow as the probe recorded it, with its
verdict. [Visualisation and triage](03-visualisation.md) shows the other views.

## 5. Your own file

Copy `arrayprobe-demo/run.toml` and change what describes your data: the probe and its settings,
the aircraft's airspeed, and your raw file on the command line.
[Your first real flight](45-your-first-real-flight.md) walks through each change and the run.

**Next:** [Your first real flight](45-your-first-real-flight.md).

Prefer notebooks? The same steps, with plots, are in the
[Notebook gallery](46-notebook-gallery.md), starting from `1_getting_started/01_start_here.ipynb`.
