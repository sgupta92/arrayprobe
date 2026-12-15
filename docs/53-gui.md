# Run and look at a flight in your browser
> Fill in a form instead of writing a configuration file, check it, start the run, and follow its progress, all in your web browser.

## Your first ten minutes

This section is for you if you have never used an optical array probe. The probe flies on an
aircraft. It takes a shadow picture of every cloud drop, ice crystal or rain drop that passes
through its laser beam. The software turns those pictures into sizes and counts.

### Start the page

Open a terminal in an empty folder you can write to, for example a new folder called
`arrayprobe-work`; the runs you start are kept there, in a folder called `_runs`. Type
`arrayprobe --version` first: if it prints a version, the package is installed (otherwise see
[Installation](01-installation.md)). Then type `arrayprobe gui`. Your browser opens the Start
page. It has three cards: **Try the demo flight**, **Process my own data** and **Open earlier
results**. To stop the page later, press Ctrl-C in that terminal.

![The Start page, with Try the demo flight, Process my own data and Open earlier results](figures/gui_first_run_start.png)

### Run the demo

On the **Try the demo flight** card, click **Run the synthetic demo**. It writes a 60-second
synthetic flight and processes it; the run page opens after a few seconds, once the flight is
written. The demo flight is synthetic: its particles come from invented
distributions, not from a measurement. Use it to learn the pages, never to quote a number. The
**What the probe sees** card on the Start page explains the shadow pictures.

`arrayprobe gui` gives the demo a folder to write into: the working folder. The
`arrayprobe triage` command does not, unless you pass `--run-root <folder>`. Without it, the demo
click is refused with "The demo needs a folder to write its run into, and this server has none."

### Read the run page

The run page of the synthetic demo shows three tiles: **Running for** (**Took** once the run
ends), **Last output written** and **Stages done**. Under **Processing chain** it lists the
stages: Read raw, Image processing, Size distribution and Combine. Each is marked as it
finishes. The page refreshes every 3 s while the run works. If the run fails, a card titled
**The run did not finish** says why.

![The run page of the synthetic demo flight, with its stages and elapsed time](figures/gui_first_run_run.png)

### Read the results

When the run ends, click **See results**. The screenshots below come from the synthetic demo
flight, not a measurement.

![Size distribution and concentration over time for the synthetic demo flight](figures/gui_first_run_results.png)

**Mean size distribution.** It shows how many particles there are at each size, averaged over
the flight. Small particles are far more common than large ones, so the axis is logarithmic and
the curve falls to the right.

**Concentration over time.** It shows the number of particles per volume of air, second by
second. It rises when the aircraft is in cloud and drops towards zero outside it.

![Particles by reject code for the synthetic demo flight, with the note on the hollow flag](figures/gui_first_run_rejects.png)

**Particles per reject code.** Each particle image gets a one-letter code. Some codes remove the
particle from the counts. Others mark it but keep it.

**The note on code 'h'.** When more than 10 % of particles are coded 'h' (hollow, kept), a note
appears under the figure. In stock UIOOPS v3.5 the hollow test looks one pixel off the particle
centre. So small solid particles, 2 to 4 pixels across, are flagged hollow. They are still
counted in the size distribution. The engine's hollow-window correction (off by default) fixes
the flag.

The results page also lists every output file under **Outputs**, each with a **Copy path**
button. A **Copy folder path** button copies the run's folder.

### Process your own file

Go back to the Start page and click **Process my own data**. This opens the form described in the
steps below: fill it in, check it with a dry run, then launch it. To find an earlier run again,
click **Open earlier results**.

## Reference: the five steps

No file to write and no notebook to open. Five steps, each one command or one click. The page
is served from your own computer, on 127.0.0.1 only.

## 1. Start the page

In a terminal, in the folder you want the work to go into:

```bash
arrayprobe gui
```

The command creates the working folder if it does not exist (the current folder unless you give
`--workdir <folder>`), starts a local server on port 8765 (change it with `--port <number>`) and
opens the Start page in your browser once the server is listening; if it does not answer within
8 seconds the command prints the address instead. To start the server without opening a browser, add
`--no-browser` and open `127.0.0.1:8765/start` in your browser yourself. Press Ctrl-C in the terminal to stop it.

## 2. Fill in the form, or load a run file

The form offers the engine, the preset, profile and probe, the raw file or files, the output
folder, a name for the run, the protective mode, the run-shape settings (parallel files, raw-file decode jobs, chunks,
JIT kernels), the stages, a TAS file, for engine 3.1.4 the port-validation tick and, for engine
3.5, the particle-provenance tick (off unless ticked; see
[Per-particle provenance flags](51-particle-provenance.md)), followed by
one field per optional setting the configuration file accepts; type the paths into the text boxes. If you already have a run file,
open `127.0.0.1:8765/run?load=<path to the run file>` in your browser and the form fills in from it. The
run file must be inside the working folder; a file outside it, or one that cannot be read as a
configuration, is reported above the form without quoting its contents.

The server also lists folders at `/browse?dir=<folder>`: names and kinds only, never file
contents, for the working folder and the folders inside it, and only for requests whose `Host` names this server
(a missing `Origin` is accepted, as browsers omit it on simple reads; a foreign one is refused). The form itself has no picker button; paste the paths. To
let the listing and the run-file loader reach any folder on this machine, start the page with
`arrayprobe gui --browse-anywhere`.

### Keep the form short with "More settings"

Below the main fields, a closed **More settings** area holds the rarer options. Click it to
open it. Its settings sit under plain headings, such as "What files to write", "Airspeed (how
fast the probe moved through the air)", "Shifting the probe's clock", "Processing options" and
"Combining two probes", and each setting has a plain label. Leave a setting empty to keep the
default. To see the real setting name beside a label, switch on **Show technical names** at the
top of the page.

## 3. Check with a dry run

Click **Check (dry run)**. The page lists every problem it finds, or shows the summary of
settings the run would use, without processing anything. **Launch** stays disabled until a dry
run passes, and any later change to the form disables it again.

## 4. Launch

Click **Launch**. The run starts in the background, and the page moves to that run's own page.
Closing the tab does not stop the run; the **runs** link at the top of the Run page lists the
runs recorded under the working folder's `_runs` folder.

## 5. Watch it

The run's page shows its state, its exit code, the `.call` files the steps wrote and the tail of
its log, and refreshes every 3 seconds while the run is going. Its **results** link opens a page
listing the output files (worked out once, when the run has ended, and kept in the run's record,
so a file written there later is not listed; two runs writing into the same output folder at the
same time can still list each other's files), the text of each `.call` stamp and, for each size-distribution file,
a size-distribution plot and a time-series plot. For
individual particles, the working folder is also what `arrayprobe triage` reads: see
[Visualisation and triage](03-visualisation.md).

### Read "What happened"

Above the log, a **What happened** card says in one plain line per step whether it is done,
running or not reached yet, and how long a finished step took. A step that was already there from
an earlier run is marked as skipped. When the run has finished, the card also gives the number of
particles kept and the number of output files written. When a run stopped with an error, it
quotes the last error line from the log; the full log is below it.

To try it with no data of your own, make the synthetic demo flight first (the command writes a
small file the form can then use):

```bash
arrayprobe make-demo-flight demo/base160101000000.2DS
arrayprobe gui
```

## Look at a finished run more closely

The pages below work on a run that has finished. None of them changes the run's files.

### Interactive figures

The mean size distribution and the concentration-over-time figure on the results page are drawn
in the browser. Hover to read the value under the pointer, with its units. Drag across the
figure to zoom, and double-click to reset. A long time series is reduced to at most 4,000 points
for the browser, keeping each stretch's minimum and maximum so a spike still shows. A browser
with scripts off shows the PNG instead.

### Download a figure

Every figure has a **Download** link. It gives a ZIP holding the figure as a PNG (the light
version), a JSON file naming the run, the kind of figure, the settings that produced it, the
package version and the engine and profile recorded for the run, and a short README. The same
bundle is offered for the acceptance-settings figure and the run comparison below.

### See the particles behind each reject reason

On the results page, each reason a particle was rejected has a link, **See particles rejected
as** that reason, with the count beside it. The link opens a page of pictures of those particles,
up to 48, evenly spaced through the file. Under each picture you read its length in pixels, its
elongation (length over width) and how much of its box the shadow fills. A run that rejected no
particle has no links. The pictures come from the decoded raw file (the images read from the
probe's raw data, which the run keeps beside its output); when it is not beside the particle
file (the run's output with one row per particle), the page gives the count with no pictures.

### See the particles from a stretch of time

On the concentration-over-time figure, drag across a stretch to zoom. A link then appears under
the figure: **See particles from** the start **to** the end of your window. It opens a page for
that window, for windows of an hour or less. The page gives how many particles were recorded,
how many were kept and how many rejected, and shows up to 48 pictures, evenly spaced through the
window. Kept means the particle enters the size distribution: accepted outright (code 0) or
kept with a flag, such as a hollow image (codes H, h, u and R). When at least 48 particles in the
window are 4 pixels or longer, the pictures come from those, because smaller ones are too small to
show a shape; the page says so when it does this. Under each picture you read its time, length,
elongation and shadowed share, and the reason it was kept or rejected.

### Try other acceptance settings

On a run's results page, **Try other acceptance settings** opens `/runs/<run id>/levers`. It
re-judges the run's particles with settings you choose, using the particle file the run already
wrote, so nothing is reprocessed. Five controls follow the order in which the image step
applies its tests: a switch for rejecting particles the hollow test flags, sliders for the most
elongated a particle may be and the most elongated one touching the array's edge may be, a
slider for the least share of its box a particle must shadow, and a switch for rejecting images
with no shadowed area. Moving a control applies it at once.

The page shows:

- **Tiles** for the particles accepted with your settings out of the total, those newly
  rejected, those newly accepted, and the number the run's own settings accepted.
- **Size distribution of accepted particles**, the run's settings against yours, with a
  Download link.
- **Particles by reason**, the count rejected for each reason under the run's settings and
  under yours.
- **Particles that change**: pictures of the particles your settings newly reject and newly
  accept, evenly spaced through those that change, up to 24 each way. When the run's decoded
  raw file is not beside its particle file, they are listed without pictures.
- **Every reason a particle fails**, a table of each test judged on its own, beside the count
  of particles each rejects first. It needs the decision record described below.
- **Time between particles**: a field for the shattering cut in microseconds (particles that
  follow the previous one more closely than this are treated as fragments of a particle that
  broke on the probe; see [Shattering options](50-shattering-options.md)), a histogram of
  the gaps with the cut marked, and the count of particles that follow the previous one more
  closely than the cut. This is a plain count of gaps, taken before re-acceptance by size, so
  it is not the number the size distribution would reject. A second figure shows particles per
  second before and after the cut, and the share of short gaps in each 10-second block that holds
  at least 50 particles.

**Reset to the run's settings** returns every control to the run's values. **Stock UIOOPS
settings** sets them to UIOOPS's own, and the line **Differs from stock UIOOPS** lists where the
current settings depart from them.

The last section, **Corrections and options**, lists the options of each processing step with
the value this run used. Tick or change the ones you want and click **Build the command**: the
page prints the command line for a new run with those choices, and notes which choices only
re-run the size distribution, which re-run image processing and which need a full re-run. It
never starts a run; copy the command into a terminal. An option with no command-line flag is
listed with a note to set it in the run's configuration file.

### The per-particle decision record

Add the batch driver's `--decision-record` to a run's command to also write, beside each particle file, a CSV with
one row per particle recording the reject chain's decisions (the tests the image step applies
to each particle in turn). It is named after the particle
file with `.decisions.csv` appended, and it is stamped into the run's `.call` record only when
on. The particle file is the same either way. The option is for runs that process one file at a
time on the default engine (3.5): it is refused with `--chunks` or `--jobs`, and on any other engine. It is off by
default.

The acceptance-settings page uses the record in two ways. It makes the verdicts for particles
that touch the edge of the array exact: without it, the particle file keeps an edge-corrected
area (the shadow's area estimated as if the particle continued past the edge) rather than the
count of shadowed pixels the test used, so those verdicts are approximate and the
page says how many. And it fills the **Every reason a particle fails** table.

### Compare runs

**Compare runs** in the left rail opens `/compare`. Pick run A and run B. The page shows the
settings that differ, the particle counts, and the two mean size distributions on one figure,
which can be downloaded like any other. Two copies of the same run, or a run with no
size-distribution file, are reported instead of drawn.

### Notebooks

**Notebooks** in the left rail lists the example notebooks in reading order and shows each
read-only. Nothing in a notebook runs in the browser.

### Show folder, the glossary and technical names

**Show folder** on a results page opens the run's output folder in your file browser; it opens
only folders inside the working folder. **Copy folder path** copies it instead.

Pages use plain names for settings and outputs. Terms a newcomer may not know, such as
shattering, hollow particle and reject code, are underlined: hover over one for a one-line
explanation. The **Show technical names** switch at the top of every page adds the real setting,
file and variable names beside the plain ones; the browser remembers the choice between visits.

### Keys on the particle page

On the particle page (`arrayprobe triage`), press `?` to show the list of keys, and press it
again or `Esc` to close it. The keys label the particle in view and move to the previous or
next one, so a long labelling pass needs no mouse.
