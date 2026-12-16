# viva-mcp: run biological simulations from Claude Science

viva-mcp is a **connector** for Claude. A connector gives Claude extra tools it can use while it
works with you. This one lets Claude run biological simulations for you on **compose-api**, a
simulation service run by UConn Health. Claude can find a published model, run it on one or more
simulators, check on the runs, and fetch the results, all from your chat.

You don't install anything. You add the connector to Claude once, sign in with your compose-api
account, then ask in ordinary language:

> *"Find the repressilator model on BioModels and run it with COPASI and Tellurium."*

Claude finds the model, starts the runs, checks on them, and tells you what they produced.

:::{admonition} Status as of {{ asof }}
:class: warning

The connector's address, `https://mcp.compose.cam.uchc.edu/mcp`, **isn't live yet**, so you can't add the
hosted connector today. Everything marked "Built" below should work once the
address is live and sign-in is set up; sign-in hasn't been tried against the real service yet. Use starts as a **trial**: you sign in with a compose-api account that has been given
access to the connector. [Status and roadmap](status-and-roadmap.md) tracks it.
:::

:::{admonition} Using Claude Code?
:class: tip

You can run simulations from it today, on your own computer:
[Run from Claude Code](guides/claude-code.md). That page is subject to change.
:::

## What it does

| You want to… | Status |
|---|---|
| Sign in with your compose-api account; your runs are private unless you make them public | {bdg-success}`Built` |
| Search the BioModels and BioSimulations libraries of published models | {bdg-success}`Built` |
| Run a published model on one or more simulators, and get its results | {bdg-success}`Built` |
| Check on a run: is it finished, what happened, why did it fail; cancel your own runs | {bdg-success}`Built` |
| See which process and step classes the service offers for your own models | {bdg-success}`Built` |
| Run **your own** model (a process-bigraph composite) | {bdg-success}`Built` ([Your own model](guides/your-own-model.md)) |
| Find viva-mcp in Claude's connector directory | {bdg-secondary}`Planned` |

## Start here

::::{grid} 1 2 2 2
:gutter: 3

:::{grid-item-card} Getting started
:link: getting-started
:link-type: doc

Add the connector to Claude, check it works, and run and plot your first model.
:::

:::{grid-item-card} How it works
:link: concepts
:link-type: doc

Models, simulators, runs and results, and where your runs go.
:::

:::{grid-item-card} Guides
:link: guides/run-a-published-model
:link-type: doc

Run a published model, read its results, check on a run, bring your own model.
:::

:::{grid-item-card} Something went wrong?
:link: troubleshooting
:link-type: doc

Every message the connector can show you, what it means, and what to do.
:::
::::

## Getting help

For questions and problems, open an issue on the project's
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues). Say what you asked Claude,
and include the simulation id if there is one. The tracker is public, so don't post anything
confidential.

```{toctree}
:hidden:
:maxdepth: 2

getting-started
concepts
```

```{toctree}
:hidden:
:caption: Guides
:maxdepth: 1

guides/run-a-published-model
guides/read-results
guides/check-on-a-run
guides/your-own-model
guides/claude-code
```

```{toctree}
:hidden:
:caption: Reference
:maxdepth: 1

reference/tools
reference/limits
reference/privacy
troubleshooting
status-and-roadmap
other-ways
```
