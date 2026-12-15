# Tools

The connector gives Claude the tools below. You never have to name a tool; describe what you want and
Claude picks. Knowing them helps you follow what Claude is doing, and set
[tool permissions](../getting-started.md#step-4-decide-what-claude-may-do-without-asking) sensibly.

**Starts runs** marks the three tools that start computation on the shared service and use the
[run budget](limits.md#the-run-budget). `cancel_simulation` and `change_simulation_visibility` change
your runs. Every other tool only reads.

```{include} ../_snippets/status.md
```

## Getting oriented

### `orient`

What it does
: Gives Claude a short guide to the connector: the two ways to run something, the start, check and
  fetch routine, and a one-line summary of every tool.

Ask
: *"How does the viva-mcp connector work?"*. Claude may also call it by itself when it's unsure.

### `whoami`

What it does
: Checks that the connector can reach compose-api. Reports which account you're signed in as, and
  compose-api's version.

Ask
: *"Is the viva-mcp connector working?"*

Good to know
: `hosted: true` means the shared hosted connector; `token_source: sign-in` means you're signed in,
  with your account under `principal`. A `health_error` entry means compose-api didn't answer.

## Published models

### `search_biomodels`

What it does
: Searches BioModels and returns matching models' ids, names, formats and links.

You can give
: Search words; how many results; whether to include non-curated models (curated only by default).

Ask
: *"Search BioModels for cell cycle models."*

### `run_biomodel`

**Starts runs**: one per simulator (and per simulation task).

What it does
: Runs a BioModels model on one or more simulators. compose-api also compares their results.

You can give
: The model id (from `search_biomodels`); which simulators: COPASI, Tellurium, VCell (all three if you
  don't say); whether the runs are public (private if you don't say).

You get
: One simulation id per run, the quantities that will be reported, and any warnings.

Ask
: *"Run BIOMD0000000012 with COPASI and Tellurium."*

Good to know
: The comparison's verdict can't be read back through the connector yet
  ([details](../guides/run-a-published-model.md#about-the-comparison)).

### `search_biosimulations`

What it does
: Searches BioSimulations projects and returns their ids and links.

You can give
: Search words; how many results.

Ask
: *"Find BioSimulations projects about Lotka-Volterra."*

### `run_biosimulations_project`

**Starts runs**: one per simulator and simulation task.

What it does
: Re-runs a published BioSimulations project. compose-api also compares the result with what its
  authors published.

You can give
: The project id (from `search_biosimulations`); which simulators (all three if you don't say);
  whether the runs are public (private if you don't say).

You get
: One simulation id per run, the quantities that will be reported, and any warnings.

Ask
: *"Re-run Lotka-Volterra-Andrews with Tellurium."*

## Checking on runs

### `simulation_status`

What it does
: A run's current status: `submitting`, waiting, `running`, `completed`, `failed` and so on
  ([all statuses](../guides/check-on-a-run.md#is-it-finished)).

Ask
: *"Is run 14377 finished?"*

### `simulation_detail`

What it does
: One run in full: start and end times, visibility, where it came from, environment version, labels,
  queue position if held, how many events and datasets it has, and its error message if it failed.

Ask
: *"Give me the details of run 14377."*

### `simulation_events`

What it does
: A run's log of events, in order, a page at a time. Can show only errors, or one kind of event.

Ask
: *"Why did run 14377 fail?"* or *"Show only the errors for run 14377."*

### `simulation_trace`

What it does
: A run's trace: the stages it went through, with timings. Empty for runs that record none.

Ask
: *"Where did run 14377 spend its time?"*

### `list_simulations`

What it does
: Recent runs you can see, newest first: yours and everyone's public runs. Can filter by status, or
  list only yours.

You can give
: How many; a status; only your own runs.

Ask
: *"List the 10 most recent failed runs."*

### `cancel_simulation`

What it does
: Asks the service to stop a run that's waiting or running.

Good to know
: Your own runs, and runs started without an account; it needs an account itself. Someone else's
  run is refused, and a run that has already finished can't be cancelled
  ([Troubleshooting](../troubleshooting.md#refused-the-run-isnt-yours)).

### `change_simulation_visibility`

What it does
: Makes one of your runs **public**, so anyone can read it and its results come with a download
  link, or **private** again, so only you can.

You can give
: The simulation id, and `public` or `private`.

Ask
: *"Make run 14377 public so I can share it."*

Good to know
: Only the account that started a run (or an administrator) can change it, and a run started
  without an account is always public. Runs started together by one comparison (one published model run with several
  simulators) change together. Making a run public lets anyone read it, so the connector tells Claude to ask you first.

## Results

### `fetch_results`

What it does
: A finished run's results: every file listed with its size, the smallest files' text (up to
  {{ inline }} in all), and, for a public run, a download link to everything as a `.zip`.

You can give
: The simulation id; optionally, the names of the files you want.

Ask
: *"What results did run 14377 produce?"*

Good to know
: Tables of numbers are usually larger than {{ inline }}, so they're listed without their text.
  Claude reads their numbers with `read_results_table` instead.

### `read_results_table`

What it does
: The numbers in one table of a finished run's results, reduced to fit in a single answer, so that
  Claude can plot them, compare runs and summarize them. Columns whose value never changes (such as a
  model's fixed parameters) are listed once with their value instead of on every row. The time column
  is always kept; a table without one gets a `row` column numbering its rows. If the table is still
  too large, it keeps every second, third or n-th row, evenly spaced, always including the first and
  last. It also gives each column's lowest, highest, first and last value, and the rows and times of
  the lowest and highest, worked out from every row.

You can give
: The simulation id; optionally which table (the model's report is the default), which columns, and
  at most how many rows.

Ask
: *"Plot PX, PY and PZ against Time for run 14377."* or *"Compare PY in runs 14377 and 14378."*

Good to know
: Values are exactly as the simulator wrote them, not rounded. Asking for fewer columns gets you more
  rows, often all of them. Blank cells, and values a simulator couldn't compute (shown as `nan` or
  `inf`), are left out of the lowest and highest and counted separately, and so are rows with the
  wrong number of cells, so a summary can say how many values it set aside.

### `list_datasets`

What it does
: A run's files listed one by one as datasets, each with a kind and size: its result files, its input,
  and the cluster's log of the job. Without a simulation id, all the datasets you can see.

You can give
: A simulation id; a kind or search words; how many.

Ask
: *"Does run 14377 have any datasets?"*

### `fetch_dataset`

What it does
: One dataset: its text if it's up to {{ inline }}, otherwise its size; a download link if its run is
  public.

Ask
: *"Fetch the first dataset of run 14377."*

### `visualize_run`

{bdg-secondary}`Prototype`

What it does
: Plays a finished spatial run (a two-dimensional field over time, such as a cell or
  reaction-diffusion model's lattice) as a small movie in the chat, with play, pause and a slider.
  It can also play a labelled synthetic example, to show the player without a run.

You can give
: The simulation id, or ask for the example; optionally which field, and at most how many frames.

Ask
: *"Show run 14390's field as a movie."* or *"Show me the example field movie."*

Good to know
: Only lattice fields can be played so far. The player shows only in Claude apps that display
  interactive connector content; elsewhere Claude gets the frames as data.

## Your own model

### `run_simulation`

**Starts runs**.

What it does
: Runs your own process-bigraph composite, given as the file's text.

You can give
: The composite (at most {{ document }}); optionally how long to simulate, a description, and the
  environment to run in, by name (otherwise `registry_env`, the BioSimulators environment); whether
  the run is public (private if you don't say).

Good to know
: The run is private unless you ask for it to be public
  ([Your own model](../guides/your-own-model.md)).

### `catalog`

What it does
: Every package the service knows of: its curation level (tested, installable or listed), source,
  and which environments include it. A composite can use a package only once an environment includes
  it. The best starting point for building a composite.

Ask
: *"What's in the compose-api catalog?"*

### `list_environments`

What it does
: The environments runs happen in, and which packages each includes.

Ask
: *"List the environments and what each one includes."*

### `environment_manifest`

What it does
: Everything one environment provides: each process and step class, what it does, the settings it takes,
  and what it reads and writes. This is what a composite is written from.

You can give
: The environment's name, from `list_environments` (for example `registry_env`).

Ask
: *"What can I use in registry_env? Show each class's settings and ports."*

### `list_processes`

What it does
: compose-api's older list of process classes. It isn't what the environments provide: use
  `environment_manifest` to see what you can put in a composite.

### `list_steps`

What it does
: compose-api's older list of step classes. It isn't what the environments provide: use
  `environment_manifest` to see what you can put in a composite.

### `list_simulators`

What it does
: Every prebuilt simulator setup the service knows, in full, including how each was built.

Good to know
: The answer is several hundred KB, too large to be useful in a chat. Ask Claude to summarise it, or use
  `catalog` instead.
