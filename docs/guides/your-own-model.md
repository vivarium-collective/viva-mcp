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
Through the hosted connector you can run published models
([Run a published model](run-a-published-model.md)) and process-bigraph composites, but it can't take a model
file. On your own computer, with viva-mcp running locally (Claude Code), you can bundle a model with your
composite:

1. Put the composite in a file `spike.pbg`, with the model's `model_source` set to the model's file name, for
   example `BIOMD0000000012_url.xml`.
2. Put the SBML file under that same name next to it, and zip both into one archive, `spike.omex`. The file
   names inside the archive must match what the composite says.
3. Ask Claude to run the archive with `run_simulation`, passing it as `document_path` and naming an environment
   from `list_environments`. Ask for the run to be private unless you want it public.

This ran end to end on production (run 14433, private). The compute node gets the model from the archive,
so it doesn't fetch the model by URL. If you'd use the hosted connector for your own model, say so on the
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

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
new environment for a run: it runs what compose-api already has. On your own computer, a run may build one only
if you turn on the switch described in [Building a new environment](#building-a-new-environment-opt-in).

> *"What can I use in registry_env? Show each class's settings and ports."*

Claude uses `environment_manifest`. For each process and step class the environment provides, it gives a
description, the settings it takes (its configuration) and what it reads and writes (its ports). That is
what Claude writes your composite from.

`list_simulators` shows compose-api's older, deprecated list of simulator versions. It runs to several
hundred KB and gives no names a run uses: to choose where a run goes, ask for the environments instead.

## See a real composite

Every published-model run includes the composite compose-api actually ran, as `task1.pbg` in its
results ([Read results](read-results.md)). It's the quickest way to see what one looks like:

> *"Show me task1.pbg from run 14377 and explain its parts."*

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

## Building a new environment (opt-in)

When no environment includes every class your composite uses, compose-api can make one: a mash-up of the entries
your composite needs, built in the background. This is off by default. It needs all of these:

- you run viva-mcp on your own computer (not the hosted connector), signed in with your own stored
  `compose-api auth login`;
- the server has `VIVA_MCP_ALLOW_ENVIRONMENT_BUILDS` set to `1`, `true`, `yes` or `on`;
- no sign-in, request token or `COMPOSE_API_TOKEN` is in effect for that server;
- the run names no environment and no simulator, so compose-api chooses.

Set it on your own server entry, for example:

```bash
claude mcp add --scope user viva-mcp-build -e VIVA_MCP_ALLOW_ENVIRONMENT_BUILDS=1 -- uvx --from 'viva-mcp[login]==0.6.1' viva-mcp
```

What a build costs, and what has no limit yet:

- Each new combination of entries is a build on the shared compute cluster. A build that fails leaves a
  half-made entry in the shared list of environments.
- compose-api runs at most two mash-up builds at once, across all users. While two are under way, another
  person's inferred run can fail with an "environments are being made already" error until one finishes.
- There is no per-user or per-day limit on builds, and no review of a new environment before others can use it.

## Your account

You create a compose-api account with its
[command-line tool](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md)
(`compose-api auth signup`); the same account works on compose-api's website and command-line tool.
During the trial, the connector is open only to accounts that have been given access to it: ask on
the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).
