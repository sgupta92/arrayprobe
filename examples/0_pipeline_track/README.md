# 0. Pipeline track

**What it is for.** One synthetic flight, followed through the processing chain one stage at a
time, for a reader who knows nothing of optical array probe processing.

**Who it is for.** Anyone new who wants to understand what each stage does before running it on
their own data. `1_getting_started/01_start_here` is the one-command version.

**Order.** Read top to bottom; each notebook opens the file its predecessor wrote and rebuilds it if it is missing.

1. `01_decode`: what a probe records, and how a raw file is unpacked into one picture per particle.
2. `02_image_processing`: measuring each particle picture and deciding to keep or reject it.
3. `03_inter_arrival_times`: the gaps between particles, and how bursts from shattered ice are removed.
4. `04_size_distribution`: counting kept particles per size range per second and turning counts into concentrations.
5. `05_quick_look`: one page that answers "is this flight usable?".

**What you need.** All five run from the repository root (each starts with a guard that checks
the working directory), build their own synthetic data and need no file you supply. They write to
`examples/0_pipeline_track/output/`, which is not tracked.

Run from the repository root (`jupyter notebook examples/`).
