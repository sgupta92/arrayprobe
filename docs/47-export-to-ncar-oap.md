# Exporting to NCAR's OAP format
> Write a v3.5 2D-S decode as an NCAR RAF OAP `.2d` file, readable by NCAR's process2d.

`arrayprobe_uiops.export_oap` re-packs the images the v3.5 decoder already wrote (the stage-2
`<flight>.H.nc` or `.V.nc`) into the `.2d` format of NCAR's
[aircraft_oap](https://github.com/NCAR/aircraft_oap) tools. It is opt-in, writes one file per
channel, and changes no product. The format follows aircraft_oap's translate2ds writer.

**See also** [API reference: `arrayprobe_uiops.export_oap`](20-api-v35-pipeline.md#arrayprobe_uiopsexport_oap) · [Your first real flight](45-your-first-real-flight.md).

## The `.2d` format and NCAR's two programs

NCAR's Research Aviation Facility keeps optical array probe images in its own binary format, the
`.2d` file: an XML preamble that names the probes, then fixed-size records, each carrying a time
stamp, the airspeed and a buffer of image slices. The open-source aircraft_oap repository holds
the tools that write and read it, among them two command-line programs:

| Program | What it does | What it does not do |
|---|---|---|
| `translate2ds` | converts a raw SPEC 2D-S or 3V-CPI file into a `.2d` file | size, reject or count particles |
| `process2d` | reads a `.2d` file, sizes each particle, applies its rejections (area ratio, edge touching, an interarrival test against a cutoff fitted to each second) and writes size distributions into a netCDF file | read a raw 2D-S file |

NCAR's route from a raw 2D-S file to size distributions is therefore raw file → `translate2ds` →
`.2d` → `process2d`. `export_oap` takes the place of `translate2ds` in that route, not of
`process2d`: it writes the particles arrayprobe's decoder read from the raw file, so `process2d`,
or any other `.2d` reader, runs on arrayprobe's complete decode. arrayprobe's own processing is
unchanged, and nothing from `process2d` enters it.

## From the command line

```bash
python -m arrayprobe_uiops.export_oap out/flight.H.nc flight_H.2d --probe 2DS
```

It prints the particle and record count, and refuses to overwrite an existing file.

| Option | Default | What it does |
|---|---|---|
| `--probe` | required | the probe the decode came from; only `2DS` is accepted |
| `--timing-convention` | `translate2ds` | `translate2ds`: the sync after particle *k* carries particle *k + 1*'s time, as translate2ds writes; `own`: each particle's own time |
| `--skip-unshaded` | off | drop particles with no shaded pixel (mostly headers that carry only their two timing words), which translate2ds never writes |
| `--project`, `--platform`, `--flight-number`, `--serial` | empty | written into the file's XML preamble |

A particle with no image columns is never written.

## From Python

```python
from arrayprobe_uiops.export_oap import particles_from_decode, write_oap_2ds

probe_id, parts = particles_from_decode("out/flight.H.nc", skip_unshaded=True)
report = write_oap_2ds(parts, "flight_H.2d", probe_id=probe_id,
                       timing_convention="translate2ds")
print(report.particles, report.records)
```

## What the file does not carry

Record-header time is per record, not per particle; TAS is one 16-bit word; housekeeping and mask
packets are not written. The timing counter is the 32-bit value the decode stores.

## How this export compares with translate2ds

Both programs write the same `.2d` format from the same raw file; they read the raw file
differently. Observed by running aircraft_oap at commit 671be04 on one 2D-S flight file (its first
112,000 records, horizontal channel) and reading its source:

- translate2ds converts the records that hold more than five particles. In that file those
  records held 12.6 % of the particle markers (both channels), so its `.2d` file holds fewer
  particles than this export of the same raw file. The share depends on how dense the cloud is.
- translate2ds reads three timing words per particle. The 2D-S in that file wrote two, so
  translate2ds's images end one slice earlier than this export's, and particles with a single
  image word are not converted.
- translate2ds builds each particle's time from those three words, so the particle times in the
  two files differ. On the same particles and images (8,379 matched airborne particles),
  process2d accepted 378 from translate2ds's file that it rejected from this export, and none the
  other way. With the times aligned, 289 remain; the rest follows from the time convention and
  from particles falling into different seconds.
- process2d sizes a particle with no shaded pixel as empty and counts it as a reject.
  translate2ds writes no such particles; `--skip-unshaded` gives the same result here.

These observations cover one file, one channel and one version of translate2ds. Other versions,
other probes and the vertical channel were not tested, and process2d's own processing is the same
in both routes. To see how a file of your own compares, export it with this module and run both
`.2d` files through process2d.
