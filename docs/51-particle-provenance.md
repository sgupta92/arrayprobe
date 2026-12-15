# Per-particle provenance flags

Image processing makes several decisions about each particle: whether stray pixels were cleaned
off its image, whether a size rule changed its hollow verdict, and which branch of the reject
test accepted it. The reject letter in `image_auto_reject` records the verdict, but several
different paths end in the same letter. The `particle_provenance` variable records the path, one
byte per particle, so you can tell them apart.

## What the variable is

`particle_provenance` is a `byte` variable on the same `time` dimension as `image_auto_reject`
and the other per-particle `image_*` variables in the processed (proc) file. Each bit is an
independent flag, so a particle can carry several at once.

It is written only by engine 3.5, and only when asked: `--provenance on` for the batch driver (see
the next section), or `imgproc_sm_v35(..., particle_provenance=True)` from Python. Both default
to off. A file written without it is identical to one written before the
feature existed. When it is on, the file's global attribute `arrayprobe_particle_provenance`
names the flag layout (`on:v1`). Engine 3.1.4 never writes it.

## Switching it on or off

The batch driver takes `--provenance on|off`. With no flag, or `--provenance off`, an engine 3.5
run writes no extra variable; `--provenance on` writes it. The switch is set on the command line only; a run file has no key for it. Under engine 3.1.4 an explicit `--provenance on` is refused
with an error, because that engine reproduces the archived record and writes no extra variable;
with no flag it resolves to off.

The run record (the `.call` sidecar) of an engine 3.5 run made with `--provenance on` carries
`provenance=on:v1`. A run with the flag off writes no `provenance=` entry, so its record is the
same as one made before the variable existed.

## Products made before this variable existed

A v3.5 product whose run record has no `provenance=` entry is read as written with the flag off.
A default run matches it, so the product is kept; a run with `--provenance on` treats it as out
of date and processes it again, this time writing the variable.

## The flags

| Mask | Name | Set when |
|---|---|---|
| 1 | `stray_pixel_correction_ran` | The stray-pixel correction was on for this particle. |
| 2 | `stray_pixels_removed` | The correction removed at least one pixel from the image. |
| 4 | `hollow_size_rule_overrode` | The size-dependent hollow rule, which is off unless a run turns it on, gave a different hollow verdict from the one the pre-decision made. |
| 8 | `accepted_by_zero_area_fallthrough` | The image had zero area and, because the zero-area reject is off, the particle was accepted as `'0'`. Stock settings keep the zero-area reject on, so this flag is set only under a configuration that turns it off. |
| 16 | `accepted_by_hollow_small_hole` | The hollow branch accepted the particle as `'0'` because its largest hole is one diode or less. The hollow branch runs only when the hollow reject is on. |
| 32 | `hollow_side_recompute_ran` | The second, transposed hollow test ran. Its hollow verdict is discarded, as in UIOOPS; the hole size and edge length it measures replace the first test's. |

The mask 64 is reserved and never set. No flag repeats a reject letter; the verdict stays in
`image_auto_reject`.

## Reading it with image_auto_reject

The letter `'0'` means "accepted", but a particle reaches it by three paths:

1. It passed every test and was accepted in the ordinary way. Neither flag 8 nor flag 16 is set.
2. It had zero area and the zero-area reject is off. Flag 8 is set.
3. It went down the hollow branch and was accepted because its largest hole is one diode or
   less. Flag 16 is set.

Without `particle_provenance`, these three look the same in `image_auto_reject`. Flags 1 and 2
likewise separate "the stray-pixel correction ran and found nothing" (1 set, 2 clear) from "the
correction was off" (both clear). Take the verdict from `image_auto_reject` and the path from
`particle_provenance`.

## Reading it

The variable's own `flag_masks` and `flag_meanings` attributes describe the layout, so a reader
needs no table of its own. `flag_masks` is stored as `int8`, so the top bit would read as -128;
mask with `& 0xFF`, or view the values as `uint8`, before comparing.

```python
import numpy as np
import netCDF4

with netCDF4.Dataset("flight.proc.nc") as f:
    var = f["particle_provenance"]
    masks = np.asarray(var.flag_masks).view(np.uint8)
    names = var.flag_meanings.split()
    prov = np.asarray(var[:]).view(np.uint8)
    reject = f["image_auto_reject"][:]

for mask, name in zip(masks, names):
    print(name, int(np.count_nonzero(prov & mask)))

# Accepted particles, split by the path that accepted them
accepted = reject == ord("0")
print("zero-area fall-through:", np.count_nonzero(accepted & ((prov & 8) != 0)))
print("hollow small hole:", np.count_nonzero(accepted & ((prov & 16) != 0)))
```

## Counting flags per second

`arrayprobe_uiops.provenance_view.per_second(proc_path)` returns a dictionary with the key
`"second"` and one count array per flag name, one entry per second that holds at least one
particle. Seconds come from the per-particle `Time` variable (HHMMSS), converted to seconds of
day. No midnight correction is applied, so a file crossing midnight reports the post-midnight
seconds as small values. It raises `KeyError` if the file has no `particle_provenance` or `Time`.

```python
from arrayprobe_uiops import provenance_view

counts = provenance_view.per_second("flight.proc.nc")
for sec, n in zip(counts["second"], counts["stray_pixels_removed"]):
    print(int(sec), int(n))
```

## Size cost

One byte per particle. Measured on a NETCDF4 proc file of 17.8 million particles, it added 1.0
byte per particle, +0.5 %.
