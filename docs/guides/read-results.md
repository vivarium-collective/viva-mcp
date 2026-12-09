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
3. **A download link** to all the files together, as one `.zip` file.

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
The tables of numbers are usually bigger than {{ inline }}, so Claude sees them listed but doesn't get
their contents. This limit keeps one answer from flooding your chat ([Limits](../reference/limits.md)).
:::

## Getting the numbers into your chat

1. Ask Claude for the **download link**. It looks like
   `https://compose.cam.uchc.edu/results/simulation/results/file?simulation_id=14377`. For a public
   run anyone can open it, no sign-in needed.
2. Open it in your browser. It downloads a `.zip` file. Unzip it.
3. Attach the report CSV (in the `reports` folder) to your chat, and ask what you want:

   > *"Here's the report from run 14377. Plot PX, PY and PZ against Time, and tell me which protein
   > peaks first."*

Claude Science can also run code. If that code is allowed to reach the internet in your setup, you
can ask Claude to download and unzip the link itself; if it can't, use the steps above.

## Asking for particular files

Name the files you want:

> *"From run 14377, give me just task1.pblang."*

Claude passes the names to `fetch_results`, and only those files' text is included. The same
{{ inline }} limit applies, so naming a large file doesn't make its text come through.

## Datasets

Some runs also publish **datasets**: extra data files announced separately from the main results. Many
runs have none (the repressilator run had none).

> *"Does run 14377 have any datasets?"*

Claude uses `list_datasets`, then `fetch_dataset` for one you pick. A dataset up to {{ inline }} comes
with its text; a larger one comes as its size and a download link.

## Someone else's run

Runs started without an account are public, so if a colleague gives you a simulation id, you can ask
Claude about that run and fetch its results like your own.
