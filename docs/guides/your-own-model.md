# Your own model

Besides published models, compose-api runs models you build yourself as **process-bigraph
composites**: pieces of simulation code (processes and steps) wired together and written as a JSON
`.pbg` file ([How it works](../concepts.md#your-own-model-composites)). This page covers exploring
what's available to build with, and running your composite. You need to be signed in with your
compose-api account ([Getting started](../getting-started.md#step-2-sign-in)).

```{include} ../_snippets/status.md
```

**What about my own SBML model?** compose-api itself can run an SBML model, or a SED-ML archive, of
your own, using its [command-line tool](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md).
The connector doesn't offer that yet: through Claude you can run published models
([Run a published model](run-a-published-model.md)) and process-bigraph composites.
If you'd use it, say so on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

## Explore the classes you can build with

A composite can use only process and step classes the service has installed. These tools show what's
available. None of them starts a run.

**The catalog** lists every package the service knows of, and how far each has been checked.

> *"What's in the compose-api catalog? Group the entries by curation level."*

Claude uses `catalog`. Each entry is a software package that provides process and step classes, with:

- **Curation level**: how far the service has checked it. `tested` means the service runs its tests;
  `installable` means it installs cleanly; `listed` means it's known but not checked.
- **Its source**: repository and version.
- **Environments**: which [environments](../concepts.md#glossary) include it. A package no environment
  includes yet can't be used in a composite on the hosted connector.

> *"List the environments and what each one includes."*

Claude uses `list_environments`. On the hosted connector a composite runs in `registry_env`, the
BioSimulators environment (the COPASI, Tellurium and VCell solvers, ReaDDy, and SED-ML tools), unless
you name another environment that includes the classes it uses. The hosted connector never builds a
new environment for a run: it runs what compose-api already has.

> *"What can I use in registry_env? Show each class's settings and ports."*

Claude uses `environment_manifest`. For each process and step class the environment provides, it gives a
description, the settings it takes (its configuration) and what it reads and writes (its ports). That is
what Claude writes your composite from.

`list_processes` and `list_steps` show compose-api's older list of classes, which isn't what the
environments provide. `list_simulators` lists every prebuilt simulator setup in full,
including how each was built. The answer is several hundred KB, too much for a chat, so ask Claude to
summarise it or use the catalog instead.

## See a real composite

Every published-model run includes the composite compose-api actually ran, as `task1.pbg` in its
results ([Read results](read-results.md)). It's the quickest way to see what one looks like:

> *"Show me task1.pbg from run 14377 and explain its parts."*

## Wiring steps into a workflow

A composite isn't limited to one simulator. Because each piece is a class with ports, you can wire a
small workflow and run it in one go. `registry_env` provides the building blocks for this besides the
COPASI/Tellurium/VCell solvers:

- a **simulator** step or process produces a results table (for example `TelluriumUTCStep`,
  `CopasiUTCStep`);
- a **comparison** step checks one table against another or against reference data (`ComparisonTool`,
  `MSEComparison`);
- a **statistics** step summarises a table (`StatsTool`, `SumOfSquaresTool`);
- **SED-ML** steps turn results into the standard outputs (`DataGenerators`, `Plots`, `Report`).

So a composite can, in a single run, simulate a model, compare the result against a reference, and
write a report — not just integrate one model. Ask Claude to read `environment_manifest` for the
settings and ports of each class, then to wire them:

> *"Using registry_env, write a composite that runs this SBML model with Tellurium and with COPASI,
> compares the two result tables with MSEComparison, and reports the summary. Then run it."*

Metabolic (dynamic-FBA) workflows wire the same way with **viva-cobra**: a Michaelis–Menten uptake
process (`MichaelisMentenUptakeProcess`) feeds an FBA step (`FBAStep`) each interval. viva-cobra runs
through the connector for a signed-in account.

:::{note}
Each class must be named by its full address, `local:<module>.<Class>` (for example
`local:viva_cobra.processes.fba.FBAStep`). compose-api refuses the `local:!…` form.
:::

## Running a composite

Give Claude your composite, or ask Claude to write one from an environment's classes, and say *"Run it."* Claude passes the file's text to `run_simulation`. You get a simulation id
to follow like any other run ([Check on a run](check-on-a-run.md)).

- **Size.** A composite can be at most {{ document }} of text.
- **Your choices.** Besides the composite itself: how long to simulate, a description, and optionally the
  environment to run in, by name (otherwise `registry_env`).
- **Runs are private.** A run belongs to you, and is private unless you ask for it to be public, when
  you start it or later ([Privacy](../reference/privacy.md)).
- **If it's rejected**, the answer lists compose-api's reasons, such as an unknown class or a missing
  field, so Claude can fix the composite and try again.
- **Files on your computer.** The hosted connector can't read files from your computer: it takes the
  composite's text. Submitting a file by its path works only with the connector on your own computer.

With the connector on your own computer and no account
([Other ways to use it](../other-ways.md)), `run_simulation` first refuses: it answers with this, and nothing is started. Claude can then ask again
with `public=True`, which makes the run public. It is told to ask you first, but that is an instruction to
Claude, not a lock. So if your work is unpublished, say so before it tries:

```{code-block} text
:class: viva-message

not signed in (no COMPOSE_API_TOKEN, and no stored compose-api login for this server): this run would be ANONYMOUS and its results PUBLIC — anyone could see them. Set COMPOSE_API_TOKEN, or run `compose-api auth login` (needs viva-mcp[login]), to run as yourself, or, only if the user agrees this run may be public, pass public=True.
```

## Your account

You create a compose-api account with its
[command-line tool](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md)
(`compose-api auth signup`); the same account works on compose-api's website and command-line tool.
During the trial, the connector is open only to accounts that have been given access to it: ask on
the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).
