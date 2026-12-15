# arrayprobe
> Turn raw optical array probe images (2D-S, HVPS, CIP and others) into particle size distributions, in Python, with no licensed software.

New to optical array probes? Read the [OAP Guide for new users](49-optical-array-probes.md).

## Try it

One raw probe file goes in. Out come a picture of every particle the probe recorded, a verdict
on each one (kept or rejected, and why), and the number of particles at each size, second by
second. Two commands make a synthetic flight and process it, with no data of your own (Python
3.12 or newer, in a virtual environment: [Installation](01-installation.md)):

```bash
python -m pip install arrayprobe
arrayprobe demo
```

## Five steps

1. **Install**: [Installation](01-installation.md).
2. **Run the demo** and see what it wrote: [Start here](00b-start-here.md).
3. **Look at the particles**: [Visualisation and triage](03-visualisation.md).
4. **Process your own flight**: [Your first real flight](45-your-first-real-flight.md).
5. **Prefer a form to a configuration file?** [Run and look at a flight in your browser](53-gui.md).

New to the words? [Glossary](11-glossary.md). Worked examples: [Notebook gallery](46-notebook-gallery.md).
Every shattering and inter-arrival option, and when to use each: [Shattering options](50-shattering-options.md).
The per-particle provenance flags and how to read them: [Per-particle provenance flags](51-particle-provenance.md).

## Already use UIOOPS or SODA-2?

[Orientation for OAP scientists](12-orientation.md), the two-page
[Scientist's guide](00a-scientists-guide.md), and
[Migrating from UIOOPS](28-migrating-from-uiops.md) or [from SODA-2](29-migrating-from-soda2.md).

## Is it validated?

Each engine is checked against the original code running unmodified: [Validation](04-validation.md).
What was validated, how fast it runs and how the engines differ, in one place:
[The package at a glance](48-at-a-glance.md).

**Citing.** Please cite UIOOPS alongside this package. A result from `arrayprobe_soda2` also cites SODA-2, in the form its author, Aaron Bansemer, provided:

> Aaron Bansemer. (2026). abansemer/soda2: v2.26.0 (Version v2.26.0) [Computer software]. Zenodo. https://doi.org/10.5281/zenodo.18331418
