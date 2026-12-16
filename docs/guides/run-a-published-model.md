# Run a published model

You can run any model from **BioModels**, or any project from **BioSimulations**.
This page covers both, what Claude gets back, and what to ask next. If you haven't added the connector
yet, start with [Getting started](../getting-started.md).

```{include} ../_snippets/status.md
```

:::{note}
Your runs are **private** unless you ask for them to be public, for example *"Run BIOMD0000000012
with COPASI, and make the runs public"*. A public run's results come with a download link
([Privacy](../reference/privacy.md)).
:::

## What you can choose

For a published model you choose **the model** and **which simulators** run it: COPASI, Tellurium,
VCell, or any combination ([How it works](../concepts.md#simulators)). Everything else is fixed by the
simulation description (SED-ML) that comes with the model: time span, parameter values, initial
conditions and reported quantities. For some BioModels entries, the repressilator among them, that file
was generated automatically by BioModels with a short default time span (10 minutes for the
repressilator), not taken from the original paper. Changing any of it means building your own model
([Your own model](your-own-model.md)).

## From BioModels

### 1. Find the model

Describe what you're after; Claude searches with `search_biomodels`.

> *"Search BioModels for repressilator models."*

You get a short list of matches, each with an id, a name, its format and a link:

| Id | Name |
|---|---|
| `BIOMD0000000012` | Elowitz2000 - Repressilator |
| `BIOMD0000000412` | Pokhilko2012_CircClock_RepressilatorFeedbackloop |

The search covers BioModels' **curated** models unless you say otherwise: *"…including non-curated
models."* If you already know the id, skip the search.

### 2. Run it

> *"Run BIOMD0000000012 with COPASI and Tellurium."*

Claude uses `run_biomodel`. The service starts one run per simulator and returns:

- **One simulation id per simulator**, for example `14377` (COPASI) and `14378` (Tellurium). If the
  model's SED-ML defines several simulation tasks, you get one per task and simulator.
- **The quantities that will be reported**, such as `PX`, `PY` and `PZ`, the three repressor proteins.
- **Warnings**, if any. For the repressilator, both simulators warn that they don't report the 12
  reaction rates its SED-ML asks for, so those columns are left out. A warning doesn't mean the run
  failed.

If you don't name any simulators, the model runs on all three, which uses three runs of the
[run budget](../reference/limits.md#the-run-budget).

### 3. Wait, then look

A small model finishes in about half a minute; large ones take longer.

> *"Are the runs finished?"*

Once both say **completed**:

> *"What results did the COPASI run produce?"*

The tables of numbers are too large to come with their text, so to plot or compare them, ask for
that and Claude reads them with `read_results_table`
([Read results](read-results.md#getting-the-numbers-into-your-chat)).

### About the comparison

When a model runs on more than one simulator, compose-api compares their results, column by column,
with each other and with results published for the model where there are any. It records whether
they agree within tolerance.

{bdg-warning}`Not yet available`: the connector has no tool that reads this comparison back, so Claude
can't report its verdict yet. Claude can compare the numbers itself once you've attached both runs'
tables. If you'd use a comparison tool, say so on the
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

## From BioSimulations

A BioSimulations **project** bundles a model with the exact simulation its authors ran, and usually
their published results. Re-running one checks that those results still reproduce.

> *"Find a Lotka-Volterra project on BioSimulations."*

Claude uses `search_biosimulations` and lists projects with ids such as `Lotka-Volterra-Andrews` and a
link to each project's page.

> *"Re-run Lotka-Volterra-Andrews with Tellurium."*

Claude uses `run_biosimulations_project`. It works like a BioModels run: one simulation id per
simulator and simulation task, the reported quantities, and any warnings. As with BioModels, naming no
simulators runs all three, and the comparison note above applies.

## Prompts to try

- *"Find a circadian clock model on BioModels and run it with COPASI and Tellurium."*
- *"Run BIOMD0000000012 with Tellurium only, as a public run. When it's done, give me the download
  link."*
- *"What models does BioModels have on glycolysis? List five."*

## If something goes wrong

- **"this server's simulation budget is used up for now"**: the connector's shared run budget is
  spent. Wait a few minutes and try again ([Limits](../reference/limits.md#the-run-budget)).
- **A run ends as `failed`**: ask *"Why did run 14377 fail?"* ([Check on a run](check-on-a-run.md)).
- Anything else: [Troubleshooting](../troubleshooting.md).
