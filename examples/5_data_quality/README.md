# 5. Data quality

**What it is for.** Finding things that go wrong between a probe and a size distribution.
Each notebook shows one artifact, how it looks in the images and in the numbers, and how to
test your own data for it.

**Who it is for.** Anyone who has a size distribution that looks odd, and anyone who wants to
check a dataset before drawing conclusions from it.

**Order.** Notebooks 01 to 11 are the checks and fixes, each written so you can run it on
your own files. Notebook 12 is a short explainer that shows each artifact in
pictures; it is new and awaiting your review, and no check depends on it.

1. `01_find_stuck_diodes`: Stuck diodes: what they do to a size, and the two-pass mask that corrects them, with a stuck diode as seen in images.
2. `02_airspeed_and_stuck_airspeed`: where airspeed comes from, and how to catch a held value that passes range checks.
3. `03_clock_offsets`: a clock offset between two products, and particle times left on the probe clock.
4. `04_stray_pixel_images`: Stray pixels and images in pieces: find images with stray pixels beside a real particle, and images that break into pieces.
6. `06_duplicated_seconds`: Time-column checks: seconds written twice, and a particle clock that rolls over or steps back.
7. `07_hollow_particles`: Hollow (ring) images and the Korolev size correction, between chains.
9. `09_shattering_interarrival_fit`: Shattering: fragments in a burst, and three ways to set the inter-arrival cut.
10. `10_check_the_phase_assumption`: test whether a campaign called liquid-only flew through sub-zero cloud.
11. `11_image_assisted_threshold`: let labelled images choose a size threshold.
12. `12_particle_gallery` (new, awaiting your review): What is not a particle: a gallery of optical array probe artifacts, including edge-touching particles and two particles read as one.

**Overlaps with existing notebooks.** `12_particle_gallery` is a
picture-first explainer on the same artifacts that notebooks 01 to 09 detect. Of the pairs
you named: `07_hollow_particles` here vs a planned Korolev out-of-focus and hollow notebook for `4_methods_and_literature`
(new): to be decided when the new notebook is written.

**What you need.** Found by reading each notebook's code cells. Run from the repository root.
Of the existing notebooks, only `09` needs the enhancements package.

| Notebook | Beyond the core package | Data |
|---|---|---|
| `01_find_stuck_diodes` | Uses core modules only (`diode_report`, `masks`, `cli`, `config`) | Demo flight generated in the notebook |
| `02_airspeed_and_stuck_airspeed` | xarray, netCDF4 | Demo airspeed file generated. The appended stuck-airspeed section has placeholders `my_aircraft_state.nc` and `my_probe_housekeeping.nc` for **files you supply** |
| `03_clock_offsets` | xarray, netCDF4 | Two demo products generated. `PRODUCT_A` / `PRODUCT_B` are placeholders for **two products you supply**; the scan on them runs only if both exist |
| `04_stray_pixel_images` | v3.5 engine `stray_pixel` module; scipy for the images-in-pieces section | Synthetic images built in the notebook; optional `decoded_images.npz` **you supply** (`.npz`, one 2D array per particle), used only if the path exists |
| `06_duplicated_seconds` | xarray | Demo data; placeholders `my_probe_1Hz.nc` and `my_particle_file.nc` for **files you supply** |
| `07_hollow_particles` | v3.5 engine `reject` module (`is_it_hollow`), netCDF4, xarray | Synthetic particles; optional processed file **you supply**, used only if the path exists |
| `09_shattering_interarrival_fit` | Enhancements package (required); also puts `enhancements_uiops/src` (next to `examples/`, at the repository root) on the path, so it needs either the install or a checkout | Synthetic arrival times |
| `10_check_the_phase_assumption` | None (matplotlib only) | Synthetic data |
| `11_image_assisted_threshold` | v3.5 engine modules (`measure`, `reject`, `profiles`) | Synthetic labelled images; no files |
| `12_particle_gallery` (new) | Not yet known | Not yet known |
