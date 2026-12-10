# 7. Analysis and outputs

**What it is for.** Comparing products and probes, and writing results in forms that other
people and other tools can read, with a record of how each file was made.

**Who it is for.** Users who have processed data and need to compare it, share it, or feed it
to other software.

**Order.**

1. `01_cip_vs_2ds`: Two probes, one grid: comparing a CIP and a 2D-S, the four ways the comparison misleads, and checking where their ranges overlap.
3. `03_comparing_processing_chains_in_db`: Comparing two processing chains: particle by particle, then comparing two chains' size distributions on a common time axis, with lag scan, cloud-leg composites and differences in dB.
4. `04_output_formats_and_tables`: One output file in every format, opened, and how fast each reads: netCDF, Zarr, Parquet tables and an analysis-ready export that loses no value.
5. `05_ml_particle_table`: a machine-learning-ready particle table, split by file.

**What you need.** Found by reading each notebook's code cells. Every notebook generates its
own input; none needs a file you supply. Run from the repository root.

| Notebook | Beyond the core package | Data |
|---|---|---|
| `01_cip_vs_2ds` | `arrayprobe.tools.probe_comparison` (core); v3.5 engine `sizedist_tables`; scipy; enhancements package (`probe_crossover`) for the range-overlap section | Synthetic 2D-S and CIP products written in the notebook; seeded random data |
| `03_comparing_processing_chains_in_db` | Enhancements package (`analysis`), used by the appended composite sections; xarray, pandas for the particle-by-particle section | Seeded random data; a synthetic particle stream |
| `04_output_formats_and_tables` | **zarr** (required) and, for the Parquet cells, `pyarrow` and `pandas` via the `[parquet]` extra (guarded: prints an install line and skips); enhancements package (`arco_export`), xarray, netCDF4 for the analysis-ready export | Stand-in products built in the notebook |
| `05_ml_particle_table` | pandas (required) | Synthetic label sidecars built in the notebook |
