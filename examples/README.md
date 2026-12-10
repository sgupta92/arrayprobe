# Examples

Runnable notebooks, grouped into seven tracks. Almost every notebook builds its own small
input (a synthetic probe flight, or seeded random size distributions), so you can run it
without any campaign data. Each track folder has its own README with the reading order, what
you need, and which notebooks read a file you supply.

## How to use the tracks

If you are new, open `1_getting_started/01_start_here.ipynb` and work through that track in
order; it takes about an hour and needs no knowledge of Python or of probe processing. After
that, pick the track that matches what you want to do next:

- `2_processing`: run the package on your own files.
- `3_validation`: find out whether a result can be trusted.
- `4_methods_and_literature`: the published methods the processing follows.
- `5_data_quality`: something odd in a size distribution (a spike, an empty second, a particle
  too big to be real); each notebook shows one artifact, how it looks, and how to test your own
  data for it.
- `6_science`: turn size distributions into quantities such as water content and reflectivity.
- `7_analysis_and_outputs`: compare products and write files others can read.

Notebooks are numbered within each track; read a track top to bottom the first time, then dip
in by title.

The notebooks run from a clone of the repository, not from a PyPI install: they start at the
repository root and read its `scripts/` and `tests/data/` folders. From a clone of the
repository, run a notebook from the repository root (`jupyter notebook examples/`); the working
directory matters because the notebooks locate the demo data from there.

"Prerequisites" lists the notebooks to read first and what each notebook imports or reads
beyond the core package, taken from its code cells. "Enhancements" means the
`arrayprobe-uiops-enhancements` package. "The v3.1.4 engine" is an earlier translation of
UIOOPS v3.1.4, which is not part of this package; a section that uses it carries a note inside
the notebook.

## 1_getting_started

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 01 | [`01_start_here`](1_getting_started/01_start_here.ipynb) | Process one synthetic probe file and look at the particle images, verdicts and size distribution | None; demo data generated, shipped fixtures |
| 02 | [`02_quickstart`](1_getting_started/02_quickstart.ipynb) | The raw-file-to-size-distribution chain in five cells | 01; demo data generated |
| 03 | [`03_choosing_an_engine`](1_getting_started/03_choosing_an_engine.ipynb) | Choosing an engine, and running SODA-2 end to end: the two engines, what each is for, and how they differ on the same known-truth data | 02; runs the v3.5 and SODA-2 engines on the same data; shipped SODA-2 config |
| 05 | [`05_triage_and_gallery`](1_getting_started/05_triage_and_gallery.ipynb) | Look at particles as a contact sheet and a gallery, and start the triage page to label them | 02; shipped raw demo file |
| 06 | [`06_read_products`](1_getting_started/06_read_products.ipynb) | How to open the output files directly and read what each variable means | 02 |
| 07 | [`07_working_with_an_ai_assistant`](1_getting_started/07_working_with_an_ai_assistant.ipynb) | Working with an AI coding assistant: first prompts, your own data, and responsibility (what stays out of a prompt, the mistakes it makes and the check for each) | 06; no data |

## 2_processing

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 03 | [`03_whole_campaign`](2_processing/03_whole_campaign.ipynb) | Run many files at once, in parallel, and resume an interrupted run | 1_getting_started; numba optional; a few minutes |
| 07 | [`07_reproducible_runs`](2_processing/07_reproducible_runs.ipynb) | Reproducible runs: the configuration file, profiles (including your own), defaults, and reading provenance back from a file | 1_getting_started/02; runs the v3.5 engine; shipped fixtures |
| 08 | [`08_opt_ins`](2_processing/08_opt_ins.ipynb) | Every opt-in: turning it on, and seeing what an enhancement does to a size distribution and to a processed product | 07; enhancements and SODA-2 enhancements (guarded); shipped fixtures |
| 10 | [`10_labelling_particles`](2_processing/10_labelling_particles.ipynb) | Labelling in detail: the verdict store, review queues, keyboard keys, the server run from Python | 1_getting_started/05; local triage server; shipped raw demo file |

## 3_validation

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 01 | [`01_validate_against_a_product`](3_validation/01_validate_against_a_product.ipynb) | Compare a processed product with a reference, on demo data and then on your own two files | 1_getting_started/03; last section needs two files you supply; optional field-campaign subset cut |
| 02 | [`02_known_truth`](3_validation/02_known_truth.ipynb) | Check each engine against a flight whose true particles are known | 3_validation/01; runs the v3.5 and SODA-2 chains against the known truth |
| 03 | [`03_preregistered_test`](3_validation/03_preregistered_test.ipynb) | Write a hypothesis and pass rule down before the data, then score it reproducibly | 3_validation/01; stand-in data generated |

## 4_methods_and_literature

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 01 | [`01_enclosing_circle_conventions`](4_methods_and_literature/01_enclosing_circle_conventions.ipynb) | How three enclosing-circle definitions size the same particles | None; synthetic |
| 02 | [`02_sample_area_conventions`](4_methods_and_literature/02_sample_area_conventions.ipynb) | How three sample-area conventions change concentration | None; synthetic |

## 5_data_quality

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 01 | [`01_find_stuck_diodes`](5_data_quality/01_find_stuck_diodes.ipynb) | Stuck diodes: what they do to a size, and the two-pass mask that corrects them; a stuck diode as seen in images | None; demo data generated |
| 02 | [`02_airspeed_and_stuck_airspeed`](5_data_quality/02_airspeed_and_stuck_airspeed.ipynb) | Where airspeed comes from and how to catch a held value | None; stuck-airspeed section uses files you supply |
| 03 | [`03_clock_offsets`](5_data_quality/03_clock_offsets.ipynb) | Find a clock offset between products, or on the probe | None; scan on your own products uses two files you supply |
| 04 | [`04_stray_pixel_images`](5_data_quality/04_stray_pixel_images.ipynb) | Stray pixels and images in pieces: stray pixels beside a real particle, and images that break into pieces | scipy for the pieces section; synthetic images; optional `.npz` you supply |
| 06 | [`06_duplicated_seconds`](5_data_quality/06_duplicated_seconds.ipynb) | Time-column checks: seconds written twice, and a particle clock that rolls over or steps back | None; files you supply to run on your data |
| 07 | [`07_hollow_particles`](5_data_quality/07_hollow_particles.ipynb) | Hollow (ring) images and the Korolev size correction, between chains | None; optional processed file you supply |
| 09 | [`09_shattering_interarrival_fit`](5_data_quality/09_shattering_interarrival_fit.ipynb) | Shattering: fragments in a burst, and three ways to set the inter-arrival cut | enhancements (required) |
| 10 | [`10_check_the_phase_assumption`](5_data_quality/10_check_the_phase_assumption.ipynb) | Test whether the cloud was really liquid | None; synthetic |
| 11 | [`11_image_assisted_threshold`](5_data_quality/11_image_assisted_threshold.ipynb) | Let labelled images choose a size threshold | None; synthetic |
| 12 | [`12_particle_gallery`](5_data_quality/12_particle_gallery.ipynb) | What is not a particle: a gallery of optical array probe artifacts, from an ordinary day to edge-touching particles and two particles read as one | 1_getting_started/05 and 01; enhancements for the edge section |

## 6_science

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 01 | [`01_microphysics_moments`](6_science/01_microphysics_moments.ipynb) | Bulk quantities from a size distribution, and comparing them between products | None; SODA-2 engine, scipy |
| 02 | [`02_counting_uncertainty`](6_science/02_counting_uncertainty.ipynb) | Per-second counting uncertainty | enhancements |
| 03 | [`03_explicit_bin_edges`](6_science/03_explicit_bin_edges.ipynb) | Bin edges, widths and re-binning | None |
| 04 | [`04_size_definition_sensitivity`](6_science/04_size_definition_sensitivity.ipynb) | How much the size definition shifts the result, in dB | enhancements |
| 05 | [`05_ice_water_content_mass_relation`](6_science/05_ice_water_content_mass_relation.ipynb) | Ice water content and the mass-diameter relation | enhancements |
| 07 | [`07_gamma_fitting`](6_science/07_gamma_fitting.ipynb) | Fit a gamma distribution to a size distribution, by least squares and by the method of moments | 01; no enhancements |

## 7_analysis_and_outputs

| # | Notebook | What you learn | Prerequisites |
|---|---|---|---|
| 01 | [`01_cip_vs_2ds`](7_analysis_and_outputs/01_cip_vs_2ds.ipynb) | Two probes, one grid: comparing a CIP and a 2D-S, avoiding four misleading comparisons, and checking where their ranges overlap | enhancements for the overlap section; synthetic products written in the notebook |
| 03 | [`03_comparing_processing_chains_in_db`](7_analysis_and_outputs/03_comparing_processing_chains_in_db.ipynb) | Comparing two processing chains: particle by particle, then size distributions in dB with cloud-leg composites | enhancements; xarray, pandas |
| 04 | [`04_output_formats_and_tables`](7_analysis_and_outputs/04_output_formats_and_tables.ipynb) | One output file in every format, opened, and how fast each reads, including an analysis-ready export | zarr (required); enhancements; `[parquet]` extra optional |
| 05 | [`05_ml_particle_table`](7_analysis_and_outputs/05_ml_particle_table.ipynb) | A machine-learning-ready particle table | pandas |

SODA-2 is cited in the form its author, Aaron Bansemer, provided:

> Aaron Bansemer. (2026). abansemer/soda2: v2.26.0 (Version v2.26.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.18331418
