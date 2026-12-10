# Status and roadmap

What's built, what's on its way, and what's planned. **Last updated {{ asof }}.** To hear about
changes, watch the project's [releases on GitHub](https://github.com/vivarium-collective/viva-mcp/releases).

## At a glance

| | What | Status |
|---|---|---|
| **The public address**, `https://compose.cam.uchc.edu/mcp` | Being deployed next to compose-api at UConn Health. Until it's live, nothing below can be used from Claude | {bdg-warning}`In progress` |
| Search BioModels and BioSimulations | `search_biomodels`, `search_biosimulations` | {bdg-success}`Built` |
| Run published models without an account | `run_biomodel`, `run_biosimulations_project` | {bdg-success}`Built` |
| Check on runs: status, details, events, trace, recent runs | `simulation_status`, `simulation_detail`, `simulation_events`, `simulation_trace`, `list_simulations` | {bdg-success}`Built` |
| Results and datasets in the chat, with download links | `fetch_results`, `list_datasets`, `fetch_dataset` | {bdg-success}`Built` |
| Results tables' numbers in the chat, for plots and summaries (`read_results_table`) | Written; ships in the next release | {bdg-warning}`In progress` |
| Explore the classes you can build composites from | `catalog`, `list_environments`, `list_processes`, `list_steps`, `list_simulators` | {bdg-success}`Built` |
| Fair-use limits and safeguards | [Limits](reference/limits.md) | {bdg-success}`Built` |
| A built-in guide Claude can read (`orient`) | Written; ships in the next release | {bdg-warning}`In progress` |
| Sign in with your own compose-api account | Your runs private and yours; run your own composites; cancel runs | {bdg-secondary}`Planned` |
| Listed in Claude's connector directory | Find it by name in Claude and add it in one click | {bdg-secondary}`Planned` |

{bdg-success}`Built` means finished and released (version 0.2.0); it works as soon as the public
address is live.

## In progress

**The public address.** The connector is released and is being deployed on compose-api's computing
cluster, at `https://compose.cam.uchc.edu/mcp`. When it's live, this page and
[Getting started](getting-started.md) will say so.

**The next release (0.3.0).** Written and tested, not yet released:

- `orient`, a short guide Claude can read, so it keeps to the routine even in long chats;
- `read_results_table`, which passes a results table's numbers into the chat so Claude can plot and
  summarize them. Without it, tables come only as a download link, which Claude usually can't open;
- the connector's logs stop recording what you searched for ([Privacy](reference/privacy.md)).

## Planned

**Sign in with your compose-api account.** Today everyone uses the connector anonymously. The plan:
you click **Connect** on the connector in Claude, sign in on compose-api's own sign-in page with the
account its website and command-line tool use, and Claude then acts as you. Your runs become private
and yours, and you can run your own composites and cancel your runs. The design is written; it needs
configuration on compose-api's sign-in service and a small change to compose-api before it can be
built. Searching and running published models without an account will keep working.

**Listing in Claude's connector directory.** Once the address is live and tested, viva-mcp will be
submitted to Anthropic's connector directory, so you can find it by name in Claude and add it in one
click instead of pasting its address.

## Known gaps

None of these is scheduled yet. If one matters to you, say so on the
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

- **Reading a comparison's verdict.** compose-api compares a model's results across simulators, but the
  connector can't read that comparison back yet
  ([details](guides/run-a-published-model.md#about-the-comparison)).
- **A clear message when cancelling without an account.** The current one talks about signing in again
  and `auth0_domain` settings ([details](troubleshooting.md#a-message-about-signing-in-again)).
- **Your own SBML model.** compose-api can run an SBML model or SED-ML archive of your own, but the
  connector has no tool for it yet ([details](guides/your-own-model.md)).
- **A shorter simulator list.** `list_simulators` returns several hundred KB, too much for a chat.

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
3. **A hosted version Claude can reach over the internet.** Built; being deployed.
4. **Bundled with the Vivarium Collective's plugin for Claude Code.** Built, but the plugin still
   bundles an earlier version without the published-model tools ([Other ways to use it](other-ways.md)).

The source code is at
[github.com/vivarium-collective/viva-mcp](https://github.com/vivarium-collective/viva-mcp).
