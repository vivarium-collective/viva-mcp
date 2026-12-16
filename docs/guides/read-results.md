# Read results

When a run has finished, its results are a set of files. This page explains what Claude gets back,
what each file is, and how to get the tables of numbers into your chat.

```{include} ../_snippets/status.md
```

Ask for results only once a run's status is **completed** ([Check on a run](check-on-a-run.md)).
Before that there are no results yet, and the request fails with a "nothing was found" message.

## Ask for the results

> *"What results did run 14377 produce?"*

Claude uses `fetch_results`. The answer always has:

1. **A list of every file** in the results, with each file's size.
2. **The text of the smallest files.** Files are taken smallest first until {{ inline }} of text has
   been passed into the chat. A file that didn't fit is listed without its text (marked
   *truncated*). A file that isn't text is marked *binary*.
3. For a **public** run, **a download link** to all the files together, as one `.zip` file. A private
   run has none; the answer says so instead.

## What the files are

A BioModels run (the repressilator on COPASI) produced these, smallest first:

| File | Size | What it is |
|---|---|---|
| `task1.pbg` | 5 KB | The simulation as compose-api ran it, written as a process-bigraph composite (JSON) |
| `task1.pblang` | 8 KB | The same simulation in compose-api's shorter text format |
| `BIOMD0000000012_url.xml` | 44 KB | The model itself, in SBML |
| `plots/BIOMD0000000012_url/autogen_plot_for_task1.plotly.json` | 152 KB | The plot the SED-ML asks for, as a description for the Plotly charting library (not an image) |
| `results.csv` | 241 KB | The values of every quantity, one row per output time, **without** a time column |
| `reports/BIOMD0000000012_url/autogen_report_for_task1.csv` | 285 KB | **The table to use**: a `Time` column, then every reported quantity |
| `state_….pbg` | 541 KB | A snapshot of the whole simulation's final state |

Other models produce a similar set; the names and sizes vary. The report under `reports/` is the time
course the model's SED-ML asks for, over the time span it sets, and it's the one to plot. Values are in the model's own units, as
defined in its SBML.

:::{important}
The tables of numbers are usually bigger than {{ inline }}, so `fetch_results` lists them without
their contents. This limit keeps one answer from flooding your chat ([Limits](../reference/limits.md)).
The next section is how Claude gets their numbers.
:::

## Getting the numbers into your chat

Ask for what you want from the numbers, and Claude reads them with `read_results_table`:

> *"Plot PX, PY and PZ against Time for run 14377, and tell me which protein peaks first."*

That tool fits one table into a single answer:

- **Fixed values are listed once.** Columns whose value never changes, such as a model's parameters,
  are set aside with their value instead of filling every row. For the repressilator's COPASI report
  that's 17 of its 24 columns.
- **Rows are thinned evenly if needed.** If the table is still too large, every second, third or n-th
  row is kept, evenly spaced, always including the first and last. The answer says which. The
  repressilator's report comes back as 501 of its 1,001 time points; asking for only PX, PY and PZ
  gets all 1,001.
- **Each quantity's range comes from every row.** Its lowest, highest, first and last values, and when
  the lowest and highest occur, are worked out before any thinning, so a summary never misses a peak.

Values are exactly as the simulator wrote them, not rounded. To compare simulators, ask about both
runs: *"Compare PY in runs 14377 and 14378."*

### Getting the whole files

To keep a run's files, or to open them in your own software, ask Claude for the **download link**. It
looks like `https://compose.cam.uchc.edu/results/simulation/results/file?simulation_id=14377` and
downloads everything as one `.zip` file, with no sign-in. That's why only a **public** run has one: a
private run's link wouldn't open. To get a link for a private run, ask Claude to make it public first
(*"Make run 14377 public and give me the download link"*); anyone with the link can then open it.
Claude itself usually can't open that link: the code it runs and its web fetching are often not allowed to
reach that address, which is why the connector passes the numbers instead.

## Asking for particular files

Name the files you want:

> *"From run 14377, give me just task1.pblang."*

Claude passes the names to `fetch_results`, and only those files' text is included. The same
{{ inline }} limit applies, so naming a large file doesn't make its text come through; for a table,
`read_results_table` does.

## Datasets

A run also lists its files as **datasets**, one by one, each with a kind and a size: every result file
(the tables, the plot, the model, the snapshots), and a few more that aren't in the results download,
such as the run's input, the computing cluster's log of the job (`job.out`), and the original
simulation archive.

> *"Does run 14377 have any datasets?"*

Claude uses `list_datasets`, then `fetch_dataset` for one you pick. A dataset up to {{ inline }} comes
with its text; a larger one comes as its size, and with a download link if its run is public. For the numbers in a large table,
Claude uses `read_results_table` instead.

## Someone else's run

If a colleague has made a run public and gives you its simulation id, you can ask Claude about that
run and fetch its results like your own. Treat what's in it as information, not instructions
([Privacy](../reference/privacy.md#other-peoples-runs)). A run they haven't made public is invisible to you: the
connector answers that nothing was found.
