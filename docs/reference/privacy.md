# Privacy and visibility

Who can see what you run, what the connector records, and what Claude can do on your behalf.

## Runs without an account are public

Today you use the connector without an account, and every run started without an account is **public**
on compose-api:

- Anyone can see it in the list of recent runs.
- Anyone who knows its simulation id can read its details, events and results, and download them.

That suits published models, which are public already. A run started with an account belongs to that
account and is **private** unless its owner makes it public. Connecting an account from Claude is
{bdg-secondary}`Planned` ([Your own model](../guides/your-own-model.md)).

## What the connector stores

**None of your models, results or chats.** viva-mcp passes each request to compose-api and the answer
back to Claude. compose-api is what stores runs and their results. How long it keeps them isn't
published yet; ask on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues) if
it matters to you.

**What it logs**, so its operators can keep it running:

- for each tool call, the tool's name and whether the request carried an account credential
- every request it makes to compose-api, **including the request's web address**. Addresses contain
  what identifies the request: your search words, and the model, project, simulation and dataset ids.
  {bdg-warning}`Changes with the next release`: from then on, these addresses aren't logged.
- requests refused because of a limit
- when a tool call fails, the error, which can name the compose-api request involved (such as a
  simulation id, never search words)
- each request reaching the connector, with the time and the address of the computing cluster's
  entry point it came through. Your own computer's address never reaches the connector: Claude's
  servers make the requests on your behalf.

It doesn't log the contents of what you send (such as a composite) or of what comes back (such as
results), and it never logs a credential itself.

**The `viva-mcp` label.** Every run started through the connector carries the label `viva-mcp` on
compose-api, so the operators can count how much the connector is used. Anyone who can see the run can
see the label.

## What Claude sees and keeps

Everything a tool returns (search results, statuses, file contents) goes into your chat, like anything
else Claude reads. Anthropic's terms and your plan's settings govern how chats are kept; viva-mcp
doesn't change that.

## Controlling what Claude does

You decide which tools Claude may use without asking: in
[claude.ai/customize/connectors/yours](https://claude.ai/customize/connectors/yours), select viva-mcp,
and under **Tool permissions** choose **Always allow**, **Needs approval** or **Blocked** for each tool
([Getting started](../getting-started.md#step-3-decide-what-claude-may-do-without-asking)). Three tools
start runs on the shared service: `run_biomodel`, `run_biosimulations_project` and `run_simulation`.
All the others only read ([Tools](tools.md)).

## Questions

Ask on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues). It's public, so
don't post anything confidential there.
