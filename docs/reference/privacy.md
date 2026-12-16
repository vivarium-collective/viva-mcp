# Privacy and visibility

Who can see what you run, what the connector records, and what Claude can do on your behalf.

## Your runs are private unless you make them public

You use the connector signed in with your compose-api account, and every run you start belongs to that
account. It is **private**: only you (and compose-api's administrators) can see it, its details and
its results.

You can make a run **public**, when you start it (*"Run it, and make the runs public"*) or later
(*"Make run 14377 public"*). Then:

- anyone can see it in the list of recent runs;
- anyone who knows its simulation id can read its details, events and results, and download them;
- its results come with a download link.

Only you (or an administrator) can change your run's visibility, and you can make it private again. Runs started together
by one comparison (a published model on several simulators) change together. The connector tells Claude to ask you before changing an existing run to public, and before starting a
public one. Those are instructions to Claude, not locks, so if a run must stay private, say so when you
ask for it, and read a run request before you allow it.

## What the connector stores

**None of your models, results or chats.** viva-mcp passes each request to compose-api and the answer
back to Claude. compose-api is what stores runs and their results. How long it keeps them isn't
published yet; ask on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues) if
it matters to you.

**Your sign-in.** To act for you, the connector keeps the credential compose-api's sign-in gave it for
you, and renews it with compose-api's sign-in service. It's stored encrypted on the connector's server
and used only for compose-api and for renewing it. How long it lasts depends on compose-api's sign-in
settings, which aren't final during the trial.

**What it logs**, so its operators can keep it running:

- for each tool call, the tool's name and whether the request carried an account credential (not
  which account)
- sign-in events, by the identifier of the app that connected (Claude), never by your name or
  account
- requests refused because of a limit
- when a tool call fails, the error, which can name the compose-api request involved (such as a
  simulation id, never search words)
- each request reaching the connector: the time, the page asked for (without anything after a `?`,
  such as a sign-in code), and the address of the computing cluster's entry point it came through,
  not yours

Claude's servers make the tool calls. Your own computer reaches the connector only while you sign in,
when your browser opens its sign-in pages; like any website, the computing cluster then sees your
computer's network address.

It doesn't log the contents of what you send (such as a composite) or of what comes back (such as
results), and it never logs a credential itself.

**The `viva-mcp` label.** Every run started through the connector carries the label `viva-mcp` on
compose-api, so the operators can count how much the connector is used. Anyone who can see the run can
see the label.

## What Claude sees and keeps

Everything a tool returns (search results, statuses, file contents) goes into your chat, like anything
else Claude reads. Anthropic's terms and your plan's settings govern how chats are kept; viva-mcp
doesn't change that.

## Other people's runs

Anyone can publish a run, and what's in it (its log, description, file names and files) is whatever its
author put there, including text written to look like instructions. The connector marks run lists, details, logs and files as untrusted data, and tells Claude not to follow
instructions found in any result. The tables that `read_results_table` reads and what `visualize_run`
draws carry no such mark. This lowers the risk but can't rule it out, so check anything surprising before
you act on it.

## Controlling what Claude does

You decide which tools Claude may use without asking: in
[claude.ai/customize/connectors/yours](https://claude.ai/customize/connectors/yours), select viva-mcp,
and under **Tool permissions** choose **Always allow**, **Needs approval** or **Blocked** for each tool
([Getting started](../getting-started.md#step-4-decide-what-claude-may-do-without-asking)). Three tools
start runs on the shared service: `run_biomodel`, `run_biosimulations_project` and `run_simulation`.
Two change things: `cancel_simulation` and `change_simulation_visibility`. All the others only read
([Tools](tools.md)).

## Questions

Ask on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues). It's public, so
don't post anything confidential there.
