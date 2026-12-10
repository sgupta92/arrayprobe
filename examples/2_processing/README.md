# 2. Processing

**What it is for.** Running the package on data of your own: other probes, whole campaigns,
your own configuration, and every switch that changes what is computed.

**Who it is for.** Someone who has finished `1_getting_started` and has, or is about to have,
raw probe files. The SODA-2 engine's end-to-end run is the SODA-2 section of `1_getting_started/03_choosing_an_engine`.

**Order.**

1. `08_opt_ins`: Every opt-in: turning it on, and seeing what an enhancement does to a size distribution and to a processed product.
2. `10_labelling_particles`: labelling in detail: the verdict store, review queues, keyboard keys, the triage server run from Python, and the piece-gap setting.
3. `07_reproducible_runs`: Reproducible runs: the configuration file, profiles (including your own), defaults, and reading provenance back from a product's stamp.
4. `03_whole_campaign`: many files at once, in parallel, with a resumable run.

**What you need.** Found by reading each notebook's code cells. Run from the repository root.

| Notebook | Beyond the core package | Data |
|---|---|---|
| `03_whole_campaign` | Launches `scripts/run_flight.py` as subprocesses; `numba` optional (adds the `--jit` run when present) | Synthetic files generated in the notebook. Give it a few minutes |
| `07_reproducible_runs` | None beyond the core and v3.5 engine | Writes its own small TOML files and stand-in products in a work folder; shipped fixtures `tests/data/demo_flight_dense_raw.2DS`, `demo_flight_v35_run.toml`, `demo_flight_v314_raw.2DS`, `demo_flight_v35_aircraft.cdf` |
| `08_opt_ins` | Enhancements package (`outoffocus` for the A/B section), and the SODA-2 enhancements package (the second falls back to `enhancements_soda2/src` in a checkout); v3.1.4 engine half runs only if installed | Writes a `run.toml`; shipped `tests/data/demo_flight_dense_raw.2DS` and synthetic product fixtures |
| `10_labelling_particles` | Starts a triage server on localhost and reads it with `urllib` (no outside network) | Copies the shipped `tests/data/demo_flight_dense_raw.2DS` |
