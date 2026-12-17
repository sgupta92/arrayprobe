# Release notes — arrayprobe

Release notes, in [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) shape.

**What belongs here:** what a user of the package needs to know. What changed, and whether it can
change their numbers. Design reasoning lives under `docs/developer/`.

**Does it change my numbers?** Each entry says so. Unless an entry says otherwise, no default
run and no validated flight is affected.

The current release is 0.3.1; the first public release was 0.1.0.

## [Unreleased]

## [0.3.1] - 2026-12-17

### Release summary — **0.3.1**

0.3.1 is a patch to 0.3.0. `arrayprobe run` now accepts the two options the 0.3.0 pages announced, the enhancement packages install beside the core at the matching version, the README's first steps run as written, and several help texts, messages and documentation pages now name only what the package ships.
**Does it change my numbers?** No: no default run and no validated flight is affected.

### Fixed

- `arrayprobe run` accepts `--decision-record` and `--hollow-window on|off`, which the 0.3.0 documentation named but the command refused. A run given neither is unchanged. The CLI reference lists both.
- `arrayprobe config init --probe 2DS` no longer writes the synthetic demonstration preset into your run file; the preset is left unset, with a commented list of the shipped presets.
- The run file written by `arrayprobe config init` carries a commented example under `[enhancements]` and says where to confirm that a setting took effect.
- Messages from the processing driver that named driver-only options now name the run-file key to set instead.
- `arrayprobe gui --browse-anywhere` help describes what the option does: it widens `/browse` and the run-file loader to any folder.
- The enhancement packages and the core's `enhancements` extra require arrayprobe 0.3.1 or later (below 0.4), so a mismatched pair no longer installs.
- The README's typed demo writes into its own folder, so every stage runs instead of being skipped as already done.

### Changed

- Python 3.14 is listed among the supported versions in the package metadata.
- The README leads with installation, the demo, the browser interface (`arrayprobe gui`) and a short snippet that opens a result; how to run the tests and how to contribute are in `CONTRIBUTING.md`.

### Documentation

- The installation page quotes the extras (`pip install "arrayprobe[jit]"`), so the commands work in zsh; a check fails on an unquoted extra.
- A check requires every `--option` named in the README and the user pages to be defined by an `arrayprobe` command or the batch driver.
- The validation, conventions and command-line-tools pages no longer name development scripts the package does not ship.
- The engine guide walks one file through both engines.
- The enhancements page explains the two corrections the v3.5 engine applies by default and how to switch each off.
- The user pages and the `--protective` help say "defects that alter the output" where they said "data-destroying defects", the wording of the paper.
- The README's result snippet labels the size distribution correctly: concentration per bin, cm-3 (it said cm-4, per unit size).
- The configuration page shows the commented `[enhancements]` example that `arrayprobe config init` writes.
- The 0.3.0 entry below said v3.1.4 products were unchanged byte for byte; the public package ships no v3.1.4 engine, and the entry now says so.

## [0.3.0] - 2026-12-15

### Release summary — **0.3.0**

0.3.0 adds a browser interface for the whole processing chain: start a run, follow it, read the
results, re-judge which particles are kept, compare runs and open the example notebooks, all
without leaving the browser. The command line is unchanged and stays the full-featured path.
**Does it change my numbers?** No: no default run and no validated flight is affected.

### Added

- The GUI's **Runs** page is a table, newest first: started, raw file, engine, state and time
  taken.
- The settings page and glossary name the **short-gap mode** (particles that follow the
  previous one very closely) and both of its causes: fragments of a shattered particle in
  cloud, and a stuck or streaking diode where few particles arrive.
- `arrayprobe_uiops.intarr_plots.poisson_check_figure`: measured gaps against random (Poisson) arrivals at the median rate, and the short gaps in each 10-second block against the number chance gives at that block's rate.
- The settings page's **Time between particles** section also shows particles per second before and after the chosen cut, and the share of short gaps through the run.
- The shattering-options page explains how to read the four inter-arrival figures on your own particle file.
- Two more inter-arrival figures in `arrayprobe_uiops.intarr_plots`: `gap_size_figure` (time between particles against particle size, with the size distribution of the particles the cut flags beside it) and `cut_over_time_figure` (particles per second before and after the cut, and the share of short gaps per 10-second block, against the flight-wide share).
- On the results page, drag across the concentration time series to zoom, then follow **See particles from … to …** for that window's particles: how many there were, how many were kept, and up to 48 pictures chosen evenly through the window. In a busy window the pictures come from the particles at least 4 pixels long, and the page says so.
- A run's page opens with a plain **What happened** summary above the log: a line per stage, and for a finished run the particles kept and the files written.
- On the results page, a link per reject reason opens pictures of the particles rejected for it.
- The New run form keeps its optional settings in a closed **More settings** area under plain headings (what files to write, airspeed, shifting the probe's clock, processing options, combining two probes). The setting names show with **Show technical names**.
- The GUI's results page has an acceptance-settings page, `/runs/<run id>/levers`: switches and sliders re-judge a finished run's particles from its particle file, without reprocessing. It shows tiles, the accepted size distribution against the run's own, a reasons table, pictures of the particles that change, a **Stock UIOPS settings** button with a **Differs from stock UIOPS** line, a **Time between particles** section (shattering cut, count of close gaps, histogram) and a **Corrections and options** section that builds the command for a new run and never starts one. **Does it change my numbers?** No: the run's files are untouched.
- `--decision-record` (default engine, serial runs only, off by default) writes a per-particle CSV of the reject chain's decisions beside each particle file, as `<particle file>.decisions.csv`, and stamps `decision_record=on` into the `.call` record only when on. The acceptance-settings page uses it to make edge-touching particles' verdicts exact and to list every reason a particle fails. **Does it change my numbers?** No: the particle file is the same with it on or off.
- The results page's size-distribution and concentration figures are interactive: hover for values, drag to zoom, double-click to reset. The PNG remains for a browser with scripts off. **Does it change my numbers?** No.
- **Download** on a GUI figure gives a ZIP of the PNG, a JSON file of the run, settings, package version, engine and profile, and a README. **Does it change my numbers?** No.
- The GUI gained **Compare runs** (`/compare`: differing settings, particle counts and both size distributions on one figure), **Notebooks** (the example notebooks, read-only), **Show folder** on the results page, hover glossary terms with a **Show technical names** switch, and a `?` key on the particle page that lists the labelling keys. **Does it change my numbers?** No.
- v3.5 and SODA-2 netCDF products carry their `.call` record inside the file, as the global attributes `arrayprobe_call` and `arrayprobe_call_sha256`, so a copied file still says how it was made. Reading a stamp falls back to the in-file copy when there is no sidecar and its SHA-256 matches. The release's own v3.1.4 engine, which the public package does not ship, was unchanged, byte for byte. **Does it change my numbers?** No.

- `python -m arrayprobe_uiops.export_spif DECODE OUT` (opt-in) writes a v3.5 2D-S decode as a
  netCDF-4 file in the SPIF layout. It refuses to overwrite and refuses a decode that is not a
  2D-S. **Does it change my numbers?** No.
- An opt-in correction on the v3.5 engine for an upstream defect: the hollow test's window sits
  one pixel off the particle centre, so small solid particles (2-4 pixels long) are read as
  hollow. `--hollow-window on` or `[enhancements] hollow_window_fix = true` centres it, and the
  run record says `hollow_window=on`. **Does it change my numbers?** Only when you turn it on.
- `--provenance on` (v3.5 engine, off by default) writes a per-particle `particle_provenance`
  flag saying which decision path each particle took, with CF `flag_masks` and
  `flag_meanings`. **Does it change my numbers?** No; with it off every output byte is unchanged.
- `arrayprobe config init --probe NAME` writes a run file from a shipped preset (2DS, CIP); an
  unknown name lists the known ones. `arrayprobe config init` writes every key the loader
  accepts, commented out.
- `arrayprobe gui` opens a Start page: the synthetic demo, your own data, earlier results.
- New pages: "OAP Guide for new users" (the newcomer page, renamed), "Shattering options",
  "Particle provenance", and "Your first ten minutes" at the top of the GUI page. The
  navigation group "Guides" is now "How-to".
- A five-notebook pipeline track, from decode to quick look, is the first ordered path in the
  notebook gallery.

### Changed

- The GUI header shows the new arrayprobe logo.
- Faster image processing on the v3.5 engine: the minimum enclosing circle runs on exact
  integers, and the stray-pixel correction returns early when an image cannot hold a stray.
  **Does it change my numbers?** No; both are byte-identical.
- The log lines for the corrections that are on by default (stray pixels, NCAR 2DC timing) say
  how to turn each off, in the run file or on the command line.
- When a parallel worker fails, the run's own log repeats the last lines of that worker's log, so
  the cause survives when the worker logs are in a temporary folder.
- SODA-2's `rejectionflag` carries CF `long_name`, `flag_masks` and `flag_meanings`; no value
  changes.
- The README badge and every citation name the all-versions DOI 10.5281/zenodo.23574622.
- The findings page written for the UIOPS developers moves off the public site's navigation.
- The README's quickstart names `arrayprobe gui`, the browser interface.

### Fixed

- A run no longer fails at its last rename when another program briefly holds the file (Windows):
  the rename retries for about three seconds, then fails with a message naming both files.
- A second run started in the same Python process no longer inherits the first run's stray-pixel
  and NCAR 2DC timing settings.
- The first pipeline notebook drew particles inverted (it read an unshadowed diode as shadowed);
  pipeline notebooks 3 and 5 grouped particles by seconds since the probe started instead of the
  image time.
- With `--decision-record`, the per-particle CSV now sits beside the finished particle file; it
  was left under the particle file's temporary `.partial` name.
- One check decides whether a file is netCDF: classic, 64-bit-offset, CDF-5 and HDF5 headers
  are accepted, and an unreadable file is not. A missing or unreadable `--tas-file` is still
  reported by name before processing starts.
- The two enhancement packages install beside arrayprobe 0.3.0: they, and the core's
  `enhancements` extra, required versions below 0.3.
- The first example notebook's saved output no longer shows a folder on the machine that ran it.
- Two issue templates named a documentation page this release removes; they now point at the
  page on the review of the upstream code.

## [0.2.0] - 2026-12-09

### Release summary — **0.2.0**

0.2.0 makes the first run easier: one command to try it, a starter configuration, and shorter,
grouped help and docs. **Does it change my numbers?** No: no default run and no validated flight is
affected. One export changes: see Fixed.

### Added

- `arrayprobe demo` builds a synthetic flight, processes it and tells you where the output is, in
  one command.
- `arrayprobe config init [PATH]` writes a commented starter `run.toml` for the default engine. It
  will not overwrite a file unless you pass `--force`.
- `export_oap --skip-unshaded` (opt-in, off by default) leaves out particles with no shaded pixel,
  as NCAR's Process2D does.
- `arrayprobe gallery` accepts the processed (`proc`) file.
- New pages: "New to optical array probes? Read this first", "Your first real flight", "At a
  glance", the notebook gallery and "Export to NCAR OAP".

### Changed

- `arrayprobe --help` is grouped by task and opens with three plain lines. `import arrayprobe` and
  `--help` start faster: heavy modules load on first use.
- A raw file whose name does not carry the flight date and start time is refused before
  processing starts, with a message saying why, instead of failing at the combine step.
- Giving the raw file before the run settings now tells you the argument order:
  `arrayprobe run <run.toml> <raw file>`.
- The documentation has a grouped side panel, a short landing page, one Start here path and a
  shorter README with a real-result figure. Every example notebook says what you will learn and
  which data it uses, and ends with what to try next.
- The enhancement packages accept arrayprobe 0.2.

### Fixed

- `export_oap` no longer writes a particle that has no image in the exported channel. Process2D
  read such a particle as empty and counted it as a reject. This changes the exported file only;
  size distributions are unaffected.

## [0.1.1] - 2026-12-02

### Release summary — **0.1.1**

0.1.1, a maintenance release. **Does it change my numbers?** No: no default run and no validated
flight is affected.

### Fixed

- `arrayprobe check-counts` no longer refuses a v3.1.4 size-distribution file whose stamp predates
  the interarrival-threshold key. It uses that probe's built-in default and says the value was
  assumed.
- The parallel diode tuning (`tune/diodes.py`) no longer waits without a bound for a stuck worker
  process at shutdown. Results are unchanged.
- A run naming an enhancement held back from this package is refused with a message saying to
  remove it from the run configuration.

### Changed

- `--version` names the default engine and the SODA-2 version:
  `arrayprobe 0.1.1 (engines: UIOOPS v3.5 default; SODA-2 v2.26.0)`.
- Help text is in plain words: each option says what it does and what its default is, without
  development history. `--help` expands UIOOPS once and notes that its repository is spelled UIOPS.
- On an install without the v3.1.4 engine, no help text or message names it or its values,
  including a mistyped `--engine` and the `--profile`, `--tas-file` and `--preset` help. No
  default changes.
- `--tas-grid` help states the default: `regular` for a run with no archived product and an
  airspeed source, `probe` otherwise.

### Added

- A new upstream finding: the perpendicular hollow scan's verdict is discarded while its hole
  geometry is used. The finding count is now 124.

### Documentation

- The six enhancements that need the v3.1.4 engine are marked as held back from this package on
  every page that mentions them, and the example configuration no longer turns one on.
- Known gaps, HVPS: the job logs name the inter-arrival call, and the archive's threshold
  configuration is inferred by comparison, not recorded.
- The licence notice keeps the Apache-2.0 pointer in its own section.
- Dead links into local folders and to an unshipped status file are removed.
- The demo preset names `arrayprobe make-demo-flight`.
- Internal attributions are removed from source comments.
- The README's statement on combining `--enhancements` with `--chunks` is corrected to what the
  driver does.

## [0.1.0] - 2026-11-02

### Release summary — **0.1.0**

**What it contains.** Two engines behind one driver: the UIOOPS engine, a port of UIOOPS v3.5
and the default for new data, and the SODA-2 engine, the independent second opinion. The earlier
port of UIOOPS v3.1.4, the anchor that reproduces archived UIOOPS products, is the validation
reference and is not part of this package. See the "Choosing an engine" documentation page.

**Validation.** Each engine is checked against the original it reproduces. The v3.1.4 port, kept outside this
package as the validation anchor, reproduces archived MATLAB products cell by cell — on one flight 33,027 of 33,027 cells, with
15,987,236 particles matching to the particle; the v3.5 and SODA-2 engines match their original
sources executing under Octave and GDL; and SODA-2 beside an independently archived SODA-2 output
accepts 18,017 particles against 17,817 on one flight (figures in `docs/04-validation.md`; the
SODA-2 comparison in `docs/developer/SODA2_BESIDE_UIOPS.md`).

**Citation.** SODA-2 is cited as Aaron Bansemer. (2026). abansemer/soda2: v2.26.0 (Version v2.26.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.18331418 — the form its author, Aaron Bansemer, provided (2026-10-06); `CITATION.cff` carries it as a reference.

**Corrections on by default (engine 3.5 only; the v3.1.4 validation port never applies them).** Detail in
[`docs/developer/TWO_ENGINES.md`](TWO_ENGINES.md).

| Correction | Probes | Opt-out |
|---|---|---|
| Stray-pixel removal before sizing | every engine-3.5 run | `--stray-pixel off` or `[enhancements] stray_pixel_fix = false` |
| 2D-S sized on the 2D-S bin table, not HVPS's | 2D-S whose project name falls to v3.5's `otherwise` branch | `--protective off` or `[enhancements] bin_table_fix = false` |
| Particle-clock offset derived from the data | probetype 1 (CIP/PIP) outside UIOOPS's clock-offset table | `--protective off` |
| Zero-sample-volume seconds written `NaN`; duplicated seconds moved into the gap | probetype 2 (2D-S/HVPS) | `--protective off` |

**Corrections on by default for probes with no archived product.** On CIP/PIP, 2DC/2DP and
Fast2DC the driver also writes each of these as a separate `enh` product, recorded in the `.call`
stamp; `--protective off` skips them, and the 2D-S/HVPS lineage that reproduces archived products
never gets them. Detail in [`enhancements_uiops/docs/CORRECTIONS.md`](../../enhancements_uiops/docs/CORRECTIONS.md).

| Correction | Probes |
|---|---|
| Glitched header times dropped before they cascade into a 24-hour time error | CIP/PIP |
| `particle_time` recovered from its 8-bit integer collapse | 2DC/2DP, Fast2DC |
| Duplicated airspeed seconds collapsed onto a regular one-second grid | CIP/PIP, 2DC/2DP, Fast2DC |

**Limits of this release.**
- The engine and package rename follows in a later release; import names are unchanged here.
- Re-validation of the archived reference flights on current code covers 13 of 14, not counting the
  product of record.
- The held-out synthetic-dataset test is pending.
- Known gaps needing outside input: PECAN runs need a user-supplied parameter file; 2DP needs a
  user-supplied `tas_max`; SODA-2's `ERODE` border rule is unconfirmed under GDL; HVPS counts
  match the archived product only under a per-flight inter-arrival call inferred by comparison
  (within 0.5 % on four of the six 2016 flights and on 2017-08-26; 2016-09-10, 2016-09-25 and
  2017-08-13 open), while one fixed call gives 1.24 and 1.09 times the archived count on two
  flights; the archive's per-flight configuration is not recorded, so HVPS counts are not
  quoted as validated; CIP, PIP, 2DC and 2DP have no raw-plus-product reference pair, so they are
  checked at code level only. See the "Known gaps" documentation page.

**What changed.** This is the first release of the package, so there is no earlier release to
compare against: everything above is new in 0.1.0.

**Does it change my numbers?** Not applicable: there are no earlier released numbers for this
release to change.

### Added

- `arrayprobe inventory` lists every raw input with its size and flags empty or truncated files.
  The driver runs the same check before decoding: an empty file is refused unless
  `--accept-flagged` is given, a file ending in a partial record is decoded with a warning, and
  the run's `.call` stamp records what was found.
- `arrayprobe reproduce-report` writes a report of what a run used and produced, for checking a
  result against another run.
- `arrayprobe check-counts` and the `count_closure` module show, second by second, that the binned
  counts add up to the accepted particles, with every excluded particle attributed to its reason.
  The comparison against a probe's own reported total is not available yet.
- `arrayprobe attributed --layout particles` writes one Parquet row per particle (needs the
  `[parquet]` extra); the default per-dimension layout is unchanged.
- Triage: an optional habit label per particle, from the UIOOPS v3.5 habit vocabulary, and the
  agreement between two reviewers as Cohen's kappa.
- Documentation: an "Add a campaign" page with a worked example whose output is checked by a
  test; inventory, particle-layout, reproduce-report and count-closure sections; the opt-ins
  notebook shows `--accept-flagged`; the installation page explains how to verify a download.
- Release workflow: build-provenance attestations (Sigstore) for every distribution file,
  checkable with `gh attestation verify`.
