# Shattering and inter-arrival options

When a large drop hits a probe tip it can break into many small fragments. The fragments reach the
sensing array one after another, closer together in time than real particles do. The time between
two particles is the inter-arrival time, and a size distribution that keeps the fragments counts
far too many small particles. This page lists every option the package offers for finding them.

## The options

| Option | Engine | How it is switched on | Source | Default |
|---|---|---|---|---|
| No inter-arrival test (`iaThreshType` 0) | UIOOPS 3.5 | none: the engine takes this value when no threshold file is given, and the shattering block then returns before any inter-arrival test (`--ia-thresh-type 0` only sets the value `arrayprobe tune settings` assumes for its effect column) | `src/arrayprobe_uiops/sizedist.py:738`; `src/arrayprobe/cli.py:3092` | the engine's value without a threshold file; no inter-arrival test runs |
| Threshold file (`iaThreshType` 1) | UIOOPS 3.5 | `--iat-file` with a threshold file, with the probe case's `applyIntArrThresh` on | `src/arrayprobe_uiops/sizedist.py:745` | off |
| One threshold per second from the case (`iaThreshType` 2) | UIOOPS 3.5 | `[shattering] ia_thresh_type = 2` in the run file, with `applyIntArrThresh` on | `src/arrayprobe_uiops/sizedist.py:771`; `src/arrayprobe/config.py:751-761` | off |
| Override of the default threshold | UIOOPS 3.5 and 3.1.4 | `--default-int-arr-thresh` (seconds, 0 or more) | `src/arrayprobe/driver/run_flight.py:7132` | the probe case's `defaultIntArrThresh` |
| Per-second threshold table (`iaThreshType` 3) | UIOOPS 3.5 | `iaThreshType` 3 in the probe case, with `applyIntArrThresh` on and a per-second threshold supplied | `src/arrayprobe_uiops/sizedist.py:810` | off |
| Threshold file, explicit twelfth argument | UIOOPS 3.1.4 | `[shattering] threshold_file` in the run file, or `--iat-file` | `src/arrayprobe/config.py:226`; `src/arrayprobe/driver/run_flight.py:6877` | the file name of the ORACLES production call |
| Threshold file from the per-flight table (HVPS) | UIOOPS 3.1.4 | `--iat-source flight-table` | `src/arrayprobe/driver/run_flight.py:6884` | off |
| Re-accept particles flagged as fringes | UIOOPS 3.5 and 3.1.4 | probe case's `reaccptShatrs` (distance `reaccptD`, longest gap `reaccptMaxIA`) | `src/arrayprobe_uiops/sizedist.py:762`, `:672` | off |
| Re-accept every event in a second | UIOOPS 3.1.4 | `[enhancements] reaccept_every_event_fix = true` | module `arrayprobe_enhancements.reaccept_every_event_fix` (held back: not in this release) | off |
| Threshold rule and neighbour count | UIOOPS | `InterArrivalPolicy(enabled=True, rule=..., neighbours=...)`; rules `min_measured`, `twice_tau2`, `min_fitted`; neighbours 0, 1 or 2 | `enhancements_uiops/src/arrayprobe_enhancements/intarr_policy.py:108` | off (`min_measured`, 1 neighbour) |
| Threshold at the crossover dip | UIOOPS | `[enhancements] intarr_threshold_fix` | `enhancements_uiops/src/arrayprobe_enhancements/intarr_threshold_fix.py:126` | off |
| Backwards-clock correction | UIOOPS 3.1.4 | `[enhancements] int_arr_rollback_fix` | `enhancements_uiops/src/arrayprobe_enhancements/int_arr_rollback_fix.py:172` | off |
| Field et al. (2006) fit | UIOOPS, derived from NCAR Process2D | `[enhancements] field2006_shatter` | `enhancements_uiops/src/arrayprobe_enhancements/field2006_shatter.py:291` | off; its effect not yet measured |
| Inter-arrival rejection (bit 2) | SODA-2 | always applied when the size-distribution reject runs | `src/arrayprobe_soda2/reject.py:201` | on |

The enhancement rows are opt-in and leave a run unchanged until named.

## Which to use

- Start with the engine's own setting. It reproduces the original code, so a result can be
  compared with anyone else's.
- If the probe's tips make fragments (large drops, high speed), turn on a threshold: type 2 for
  one number per probe, a threshold file when you have fitted one to your flight.
- Use re-acceptance only if you suspect real particles are being thrown out as fragments. It
  gives particles back that the threshold removed.
- Use the threshold-rule options to see how much the answer depends on which rule you pick.
  Run with the default first, then with each rule, and compare.
- The Field et al. (2006) fit adapts to each second of data. Its effect on real data is not
  measured here; treat it as exploratory until that measurement exists.
- On SODA-2 the inter-arrival test is part of the reject step; there is nothing to switch.

## Read the time between particles

Four figures in `arrayprobe_uiops.intarr_plots` let you check the time between particles in your
own run. Each takes the per-particle `inter_arrival` gaps (seconds) and returns a matplotlib figure.

- `fit_and_cut_figure` shows the histogram of gaps with the two-mode fit, its three thresholds
  and the cut your run applied. Look for two separate humps with the cut in the dip between them;
  a cut inside either hump removes real particles or keeps fragments.
- `gap_size_figure` shows particle size against the gap, and the sizes of the particles the cut
  flags. Look for the flagged particles sitting at small sizes; flagged particles across the whole
  size range can point to a cut set too high.
- `cut_over_time_figure` shows particles per second before and after the cut, and the share of
  short gaps in each 10-second block that holds at least 50 particles (sparser blocks are left
  out, so a sparse flight shows a short or empty line). Look for stretches where the short-gap share jumps; they show where
  the cut removes most.
- `poisson_check_figure` compares the measured gaps with random arrivals, and the short gaps in
  each 10-second block of at least 50 particles with the number chance gives at that block's
  rate. Blocks far above the 1:1 line hold more
  short gaps than chance gives. In dense cloud that can point to shattering; where few particles
  arrive it can point to something in the probe, such as a stuck or streaking diode (one of the probe's light sensors).

To run them on your own particle file, read `inter_arrival` (seconds), `Time` (HHMMSS integers,
converted here to seconds of the day) and `image_diam_minR` (millimetres, times 1000 for
micrometres). Use `Time` rather than `particle_time`, which some readers write as zeros.

```python
import numpy as np
from netCDF4 import Dataset
from arrayprobe_uiops import intarr_plots as ip

with Dataset("proc.base160101000000.H.nc") as nc:
    gap_s = np.ma.filled(nc["inter_arrival"][:], np.nan).astype(float)
    hhmmss = np.ma.filled(nc["Time"][:], 0).astype(int)
    size_um = np.ma.filled(nc["image_diam_minR"][:], np.nan).astype(float) * 1000.0

sec = (hhmmss // 10000) * 3600 + ((hhmmss // 100) % 100) * 60 + hhmmss % 100
cut_s = 6e-6  # the cut your run applied, in seconds

ip.fit_and_cut_figure(gap_s, threshold_s=cut_s).savefig("fit_and_cut.png", dpi=150)
ip.gap_size_figure(gap_s, size_um, cut_s=cut_s).savefig("gap_size.png", dpi=150)
ip.cut_over_time_figure(gap_s, sec, cut_s=cut_s).savefig("cut_over_time.png", dpi=150)
ip.poisson_check_figure(gap_s, sec, cut_s=cut_s).savefig("poisson_check.png", dpi=150)
```

In the graphical interface, the settings page's "Time between particles" section shows the
histogram and the cut-over-time figure for the cut you choose.
