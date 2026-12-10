# Your first real flight
> After `arrayprobe demo`, process a raw probe file of your own with one run file and one command.

The demo runs a synthetic file whose settings fit only that file. A flight of your own takes the same
command, `arrayprobe run <run.toml> <raw file>`, with a run file that describes your probe. This page
is the short path; [Add a campaign](44-add-a-campaign.md) is the full one, with checks at every step.

**See also** [Start here](00b-start-here.md) · [Configuration](06-configuration.md) ·
[CLI reference](13-cli-reference.md) · [Probes](33-probes.md).

## What you need

- A raw file from an optical array probe (SPEC, DMT, PMS or SEA).
- The probe's name and channel, and the flight's mean air pressure and temperature, from the
  aircraft's own data.
- A true-airspeed source: the v3.5 engine refuses a 2D-S or HVPS run without one.

## Start from a run file

Copy the run file `arrayprobe demo` wrote, or a real one:

```bash
cp arrayprobe-demo/run.toml run.toml
```

The demo's file selects `profile = "stock-v3.5"`, `engine = "3.5"`, `preset = "DEMO_2DS_H"`,
`stages = "234c"` (decode, framing, size distribution, combine; see the
[glossary](11-glossary.md#pipeline-stages-and-test-terms)) and the demo's own airspeed file in `tas_file`. A working configuration for
recorded data is `examples/configs/cip_uiops/cip_run.toml` (a CIP in a SEA file, v3.5); its
folder's `README.md` says what it processes.

## Change three things

1. **`preset`.** `DEMO_2DS_H` fits only the synthetic file. Declare your probe in a presets file
   you own, `my_campaigns.toml`, name it in `run.toml` with `presets = "my_campaigns.toml"`, and
   set `preset` to its `name`:

   ```toml
   [[campaign]]
   name = "MY_CAMPAIGN_2DS_H"
   probe = "2DS"
   orientation = "H"
   project = "MY_CAMPAIGN"
   d_choice = 6
   sa_method = 0
   pres_pa = 85000.0
   temp_c = 5.0
   provenance = "from the flight's aircraft file; not validated against a product"
   ```

   Replace the pressure and temperature with your flight's means and say where they came from in
   `provenance`. `d_choice` picks the size definition and `sa_method` the sample area; the values
   above are the ones the demo preset uses ([Add a campaign](44-add-a-campaign.md#3-choose-a-preset-and-an-engine)
   explains every field).
2. **The airspeed.** Either take it from the probe's own record, with a `[tas]` table in `run.toml`:

   ```toml
   [tas]
   source = "probe"
   ```

   or, from the aircraft's data, write a file with `arrayprobe make-tas-file` and name it in
   `tas_file` ([step 4](44-add-a-campaign.md#4-supply-the-true-airspeed-file) shows both commands).
3. **`out`.** A folder for this flight's products. Without it, output goes to an `output` folder
   beside `run.toml`.

Leave `engine = "3.5"` and `profile = "stock-v3.5"` for new data; see
[Choosing an engine](27-choosing-an-engine.md).

## Run it

Keep the raw file's name as the probe wrote it, `base` and then `YYMMDDHHMMSS`
(`base160906064017.2DS`): the combine step reads the flight date from it, and the dry run
refuses a file renamed to anything else.

```bash
arrayprobe run run.toml /path/to/raw/file.2DS --dry-run
arrayprobe run run.toml /path/to/raw/file.2DS
```

`--dry-run` prints the settings and decodes nothing. Without `--yes` the run asks you to confirm
them first; where no terminal can answer (a detached run, CI) it refuses to start unless you add
`--yes`.

## What came out

The same files as the demo, named after your raw file: the image file, `proc.` (one row per
particle), `sd.` (the size distribution) and, with stage `c`, the combined product, each with a
`.call` stamp beside it. [Start here](00b-start-here.md#3-what-came-out) says what each holds;
`arrayprobe provenance <out> --require` checks that every product is stamped.

## Look at the particles

Run these from the folder holding the products (`out`). Each only reads them; see
[Visualisation](03-visualisation.md) for what each shows.

```bash
arrayprobe gallery --decoded-dir . --flight <stem>.H --out galleries
arrayprobe triage --decoded-dir . --reviewer YOUR_NAME
```

`gallery` files every particle by second and class; `triage` serves a viewer at
`http://127.0.0.1:8765/` (Ctrl+C stops it) where you label particles. `<stem>.H` is the raw
file's name without its extension, plus the channel letter.

## When the run refuses

- **No engine or preset**: both are required.
- **No airspeed file** on a v3.5 2D-S or HVPS run.
- **A presets entry** with a missing field, an unknown key or an empty `provenance`.
- **An empty raw file**: `arrayprobe inventory` flags it; see
  [step 1](44-add-a-campaign.md#1-inventory-the-raw-files).
- **A threshold the run file may not set**: `[thresholds]` takes only a `regime` and a few named
  fields such as `area_ratio_z`; any other threshold is refused. See
  [Tune thresholds](43-tune-thresholds.md).
