# New to optical array probes? Read this first
> What the instrument records, what the words on the other pages mean, and what arrayprobe does with a raw file. No probe or Python background assumed.

## What an optical array probe is

An optical array probe (OAP) is an aircraft-mounted instrument that counts and images cloud
droplets, ice crystals, snow and rain. A laser shines across a gap, through which air flows in
flight, onto a row of light detectors (photodiodes).

A particle crossing the beam shadows some diodes. The probe reads the row over and over; each
reading is a *slice*, a record of which diodes were dark at that instant. Stacked, the slices a
particle makes as it crosses the beam are a picture of its shadow.

The raw file holds only these shadows, plus housekeeping such as the probe's record of true air
speed. Nothing in it is yet a size or a concentration.

## Commonly used probe types

Commonly used probe types include the 2D-S, HVPS, CIP, PIP, 2DC, 2DP and Fast2DC. They differ in
diode spacing (the pixel size) and in how many diodes they have, which together set the width of
the strip of air imaged and so the range of sizes each probe measures well. Two that are often
flown together cover small and large particles between them:

| Probe | Nominal size range |
|---|---|
| 2D-S (Lawson et al., 2006) | 10–1280 µm |
| HVPS-3 | 150–19 200 µm |

*Table 1. Nominal size ranges of the 2D-S and HVPS-3, as given in Table 1 of Gupta et al. (2021).*


A small-pixel probe such as the 2D-S resolves small particles; a wide-array probe such as the
HVPS catches large snowflakes and drops. The array width is not a hard size limit: depending on
how particles are counted, one can be recorded up to about twice the width.

Each probe has its own page: [The seven probes](33-probes.md).

## Images, size bins, size distributions and concentrations

**Particle image.** The stack of slices one particle made: its shadow, pixel by pixel (Figure 1, left).

**Size.** A shadow can be measured along the array, along the flight direction, by its area, or
by the diameter of the smallest enclosing circle. arrayprobe computes all of them and uses the
smallest enclosing circle by default.

**Size bin.** One size interval. Each probe has a fixed ladder of bins, smallest first; each
particle is counted in the bin its size falls in.

**Concentration.** The particle count divided by the volume of air the probe sampled
(Heymsfield and Parrish, 1978):

> sample volume = sample area × true air speed × live time

The *sample area* is how much of the beam a particle of that size can be counted in; the *true air
speed* is how fast air moved through the probe; the *live time* is the part of each second the
probe could record.

**Size distribution.** The concentration in every size bin, one set per second of flight: how many
particles of each size were in this air (Figure 1, right). arrayprobe writes it per cubic
centimetre of air per centimetre of size (cm⁻⁴).

![Left: eight real particle images recorded by a 2D-S probe, drawn on one common scale with a scale bar; right: the particle size distribution arrayprobe computed from the same flight](figures/real_result_ace_ena_20180215.png)

*Figure 1. Raw probe images in, size distribution out: eight accepted particle images (151-1016 µm) from a
2D-S probe, and the mean in-cloud size distribution of the same flight, processed by arrayprobe's default
UIOOPS v3.5 engine. Data: the 2D-S on the U.S. Department of Energy Atmospheric Radiation Measurement (ARM)
aircraft, flight of 2018-02-15. Figure: S. Gupta, made with arrayprobe.*

## Why some particles are rejected

Not every shadow is a trustworthy particle. An ice crystal striking the probe's tips can shatter
into fragments that arrive in a quick burst; they are removed because their inter-arrival time is
below a threshold. A particle touching the array's edge was only partly seen, so its size is
unknown. Images that look hollow or too elongated are flagged too. A hollow image, one with an
empty middle, is what an out-of-focus drop gives; Korolev (2007) treats the sizing of such
out-of-focus images. A rejected particle stays in the output with a code saying why, so every
decision can be checked.

## What arrayprobe does with a raw file

1. **Decode.** Unpacks the manufacturer's raw format into particle images and saves the probe's
   true-air-speed record beside them.
2. **Frame.** Splits the slices into particles and describes each: arrival time, size, shape class
   after Holroyd (1987), and whether it is accepted.
3. **Size and count.** Removes rejected and shattered particles, bins the rest and divides by the
   air sampled: a size distribution for every second.
4. **Combine.** Joins a flight's raw files into one product on one time line.

Beside every file it writes, arrayprobe records the settings that made it.

## References

- Heymsfield, A. J. and Parrish, J. L.: A Computational Technique for Increasing the Effective
  Sampling Volume of the PMS Two-Dimensional Particle Size Spectrometer, J. Appl. Meteorol., 17,
  1566–1572, https://doi.org/10.1175/1520-0450(1978)017<1566:ACTFIT>2.0.CO;2, 1978.
- Gupta et al. (2021). *Atmos. Chem. Phys.*, 21, 4615-4635, doi:10.5194/acp-21-4615-2021.
- Lawson, R. P., O'Connor, D., Zmarzly, P., Weaver, K., Baker, B., Mo, Q., and Jonsson, H.: The
  2D-S (Stereo) Probe: Design and Preliminary Tests of a New Airborne, High-Speed, High-Resolution
  Particle Imaging Probe, J. Atmos. Ocean. Technol., 23, 1462–1477,
  https://doi.org/10.1175/JTECH1927.1, 2006.
- Holroyd (1987), *J. Atmos. Oceanic Technol.* **4**, 498-511.
- Korolev, A. (2007), *J. Atmos. Oceanic Technol.* **24**, 376–389 — out-of-focus sizing.

## Where to go next

- [Start here](00b-start-here.md): install and run the demo.
- [How a size distribution is built](22-how-a-size-distribution-is-built.md): the four steps in detail.
- [Glossary](11-glossary.md): every term on one page.

---

