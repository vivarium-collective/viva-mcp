# Your own model

Besides published models, compose-api runs models you build yourself as **process-bigraph
composites**: pieces of simulation code (processes and steps) wired together and written as a JSON
`.pbg` file ([How it works](../concepts.md#your-own-model-composites)). This page covers what you can do
today, which is explore what's available to build with, and what running your own composite needs.

:::{admonition} Status as of {{ asof }}
:class: warning

**Running your own composite needs a compose-api account, and you can't connect one from Claude yet.**
Signing in with your compose-api account is {bdg-secondary}`Planned` (see "What's coming" below).
Until then you can do everything on this page except the run itself.
:::

**What about my own SBML model?** compose-api itself can run an SBML model, or a SED-ML archive, of
your own, using its [command-line tool](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md).
The connector doesn't offer that yet: through Claude you can run published models
([Run a published model](run-a-published-model.md)) and, with an account, process-bigraph composites.
If you'd use it, say so on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

## Explore the classes you can build with (works today)

A composite can use only process and step classes the service has installed. These tools show what's
available. None of them needs an account.

**The catalog** is the authoritative list. Start here.

> *"What's in the compose-api catalog? Group the entries by curation level."*

Claude uses `catalog`. Each entry is a software package that provides process and step classes, with:

- **Curation level**: how far the service has checked it. `tested` means the service runs its tests;
  `installable` means it installs cleanly; `listed` means it's known but not checked.
- **Its source**: repository and version.
- **Environments**: which [environments](../concepts.md#glossary) include it.

> *"List the environments and what each one includes."*

Claude uses `list_environments`. The service picks the environment a composite runs in from the
classes it uses.

`list_processes` and `list_steps` list the process and step classes registered directly with
compose-api, with their inputs. `list_simulators` lists every prebuilt simulator setup in full,
including how each was built. The answer is several hundred KB, too much for a chat, so ask Claude to
summarise it or use the catalog instead.

## See a real composite

Every published-model run includes the composite compose-api actually ran, as `task1.pbg` in its
results ([Read results](read-results.md)). It's the quickest way to see what one looks like:

> *"Show me task1.pbg from run 14377 and explain its parts."*

## Running a composite (needs an account)

With an account connected, you'd give Claude your composite, or ask Claude to write one from the
catalog, and say *"Run it."* Claude passes the file's text to `run_simulation`. You get a simulation id
to follow like any other run ([Check on a run](check-on-a-run.md)).

- **Size.** A composite can be at most {{ document }} of text.
- **Your choices.** Besides the composite itself: how long to simulate, a description, and optionally a
  prebuilt simulator environment by name (otherwise the service works out the environment).
- **Runs are private.** A run started with your account belongs to you, and is private unless you make
  it public.
- **If it's rejected**, the answer lists compose-api's reasons, such as an unknown class or a missing
  field, so Claude can fix the composite and try again.
- **Files on your computer.** The hosted connector can't read files from your computer: it takes the
  composite's text. Submitting a file by its path works only with the connector on your own computer.

Without an account, `run_simulation` answers with this, and nothing is started:

```{code-block} text
:class: viva-message

uploading your own composite needs a compose-api account (connect with your compose-api token). Without one, run a curated public model: search_biosimulations + run_biosimulations_project, or search_biomodels + run_biomodel.
```

("token" here means your account's sign-in credential.)

## What's coming

{bdg-secondary}`Planned`: **sign in with your compose-api account.** You'll click **Connect** on the
connector in Claude and sign in on compose-api's own sign-in page, with the same account its website
and command-line tool use. From then on your runs are yours and private, and you can run your own
composites and cancel your runs. The design is written. It needs changes on compose-api's sign-in
side before it can be built. [Status and roadmap](../status-and-roadmap.md) will say when it's
available.

compose-api accounts themselves already exist: you create one with compose-api's
[command-line tool](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md)
(`compose-api auth signup`). Until the connector supports sign-in, that account is usable with
compose-api directly, not through Claude.

:::{dropdown} For organization Owners: why not give the connector one shared credential?
Claude lets an Owner attach a fixed credential to a custom connector, sent with every request.
viva-mcp would pass it to compose-api, so everyone in the organization would act as that one account.
We don't recommend it:

- compose-api credentials **expire**, typically within a day, so the connector would stop working
  until someone replaced the credential.
- Everyone would share **one identity**: their runs would be indistinguishable, and anyone could cancel
  anyone else's.

If your organization needs this anyway, raise it on the
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).
:::
