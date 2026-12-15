# Status and roadmap

What's built, what's on its way, and what's planned. **Last updated {{ asof }}.** To hear about
changes, watch the project's [releases on GitHub](https://github.com/vivarium-collective/viva-mcp/releases).

## At a glance

| | What | Status |
|---|---|---|
| **The address**, `https://mcp.compose.cam.uchc.edu/mcp` | Being deployed next to compose-api at UConn Health, with its own name and certificate. Until it's live, nothing below can be used from Claude | {bdg-warning}`In progress` |
| Sign in with your compose-api account | Your runs private unless you make them public; your own composites; cancel your runs. Open to accounts given access during the trial | {bdg-success}`Built` |
| Search BioModels and BioSimulations | `search_biomodels`, `search_biosimulations` | {bdg-success}`Built` |
| Run published models | `run_biomodel`, `run_biosimulations_project` | {bdg-success}`Built` |
| Check on runs: status, details, events, trace, recent runs | `simulation_status`, `simulation_detail`, `simulation_events`, `simulation_trace`, `list_simulations` | {bdg-success}`Built` |
| Results and datasets in the chat, with download links for public runs | `fetch_results`, `list_datasets`, `fetch_dataset`, `change_simulation_visibility` | {bdg-success}`Built` |
| Results tables' numbers in the chat, for plots and summaries | `read_results_table` | {bdg-success}`Built` |
| A spatial run played as a movie in the chat | `visualize_run` | {bdg-secondary}`Prototype` |
| Explore the classes you can build composites from | `catalog`, `list_environments`, `environment_manifest` | {bdg-success}`Built` |
| Fair-use limits and safeguards | [Limits](reference/limits.md) | {bdg-success}`Built` |
| A built-in guide Claude can read | `orient` | {bdg-success}`Built` |
| Listed in Claude's connector directory | Find it by name in Claude and add it in one click | {bdg-secondary}`Planned` |

{bdg-success}`Built` means finished and tested. Everything but sign-in and private runs was released
in version 0.3.0; those two come with version 0.4.0, not released yet.
It all works as soon as the address is live.

## In progress

**The address.** The connector is being deployed on compose-api's computing cluster, at
`https://mcp.compose.cam.uchc.edu/mcp`. It gets its own name so that its sign-in stays separate from compose-api's
website. When it's live, this page and [Getting started](getting-started.md) will say so.

**The trial.** Use starts with a small group of compose-api accounts given access to the connector.
What's learned there decides how it opens to everyone.

## Planned

**Opening to everyone.** After the trial, the connector opens to all compose-api accounts, on terms
the trial settles.

**Listing in Claude's connector directory.** Once the address is live and tested, viva-mcp will be
submitted to Anthropic's connector directory, so you can find it by name in Claude and add it in one
click instead of pasting its address.

## Known gaps

None of these is scheduled yet. If one matters to you, say so on the
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

- **Reading a comparison's verdict.** compose-api compares a model's results across simulators, but the
  connector can't read that comparison back yet
  ([details](guides/run-a-published-model.md#about-the-comparison)).
- **Clearer refusals.** Cancelling a run, or changing the visibility of one, that isn't yours gives a
  general refusal instead of compose-api's reason, and a "nothing was found" answer drops
  compose-api's reason too ([details](troubleshooting.md#refused-the-run-isnt-yours)).
- **Links for public runs in private environments.** A public run in an environment that needs a
  particular role still gets a download link that won't open, because the connector can't tell.
- **Your own SBML model.** compose-api can run an SBML model or SED-ML archive of your own, but the
  connector has no tool for it yet ([details](guides/your-own-model.md)).
- **The old simulator list.** `list_simulators` still shows compose-api's deprecated list of simulator
  versions: several hundred KB, with no names a run uses. `list_environments` gives those.

## Claude Science is moving into Claude

The standalone Claude Science desktop app stops working on **16 December 2026**, or **8 January 2027**
on Enterprise plans. Claude Science then runs in ordinary chats in Claude, on the web and in the Claude
desktop app, which is the setup this guide describes. For connectors added in the old app, see
[Getting started](getting-started.md#before-you-start), and Anthropic's
[Claude Science migration FAQ](https://claude.com/docs/claude-science/migration-faq).

## Background

viva-mcp was designed in a public design document (RFC-0009, in the Vivarium Collective's
viva-superpowers project), in four phases:

1. **A connector that runs on your computer.** Built.
2. **The full set of tools.** Built.
3. **A hosted version Claude can reach over the internet.** Built, with sign-in; being deployed.
4. **Bundled with the Vivarium Collective's plugin for Claude Code.** Built, but the plugin still
   bundles an earlier version without the published-model tools ([Other ways to use it](other-ways.md)).

The source code is at
[github.com/vivarium-collective/viva-mcp](https://github.com/vivarium-collective/viva-mcp).
