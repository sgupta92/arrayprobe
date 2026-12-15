# Exporting to SPIF
> Write a v3.5 2D-S decode as a SPIF file, the Single Particle Image Format.

`arrayprobe_uiops.export_spif` writes the images the v3.5 decoder already wrote (the stage-2
`<flight>.H.nc` or `.V.nc`) into a netCDF-4 file laid out as the
[SPIF specification](https://graemenott.github.io/SPIF/spif_definition.html) describes. It is
opt-in, writes one file per channel, and changes no product.

**See also** [API reference: `arrayprobe_uiops.export_spif`](20-api-v35-pipeline.md#arrayprobe_uiopsexport_spif) · [Exporting to NCAR's OAP format](47-export-to-ncar-oap.md).

## From the command line

```bash
python -m arrayprobe_uiops.export_spif out/flight.H.nc flight_H.spif.nc
```

It prints the image count, and refuses to overwrite an existing file or to write a decode that is
not a 2D-S.

| Option | Default | What it does |
|---|---|---|
| `--resolution` | 10 | pixel size in micrometres |
| `--arm-separation` | 63 | distance between the probe arms in millimetres |
| `--wavelength` | 785 | laser wavelength in nanometres |
| `--resolution-err`, `--array-rate`, `--antishatter-tips` | none | written as fill values unless given |
| `--title` | `2D-S images` | the file's `title` attribute |

The three defaults come from the two engines' own probe tables. UIOOPS v3.5 (`sizeDist.m`, the 2DS
case) and SODA-2 (`soda2_probespecs.pro`, the 2D-S blocks) agree on 10 µm and 63 mm; only SODA-2
gives the wavelength. Neither table carries the resolution uncertainty, the array clock rate or
whether the arms have anti-shatter tips, so those are written as fill values with a comment until
you pass them. The file's instrument group records where each default came from.

## From Python

```python
from arrayprobe_uiops.export_spif import write_spif_2ds

n = write_spif_2ds("out/flight.H.nc", "flight_H.spif.nc", array_rate=None)
```

## Layout

One group per channel (`H` or `V`), holding the instrument variables, a `core` group and an empty
`raw` group. `core/image` is every image flattened in turn, slice by slice; `startpixel`, `width`
(the 128 diodes) and `height` (slices) rebuild each one. A pixel is 1 where the diode was shaded.

## What the file does not carry

- `timestamp` is the time of the decoded record holding the image, to the millisecond. The 32-bit
  particle timing counter is not converted to nanoseconds, because that needs the airspeed.
- `overload` is 0 for every image: the decode exposes no per-particle overload flag.
- The `raw` group is empty: the decode does not keep the raw buffers.
- `Conventions` is written as `SPIF` without a version number, because the specification
  publishes none.
- Only 2D-S decodes are written.
