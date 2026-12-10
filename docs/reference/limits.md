# Limits

The connector is a free, shared service, and every run uses time on a computing cluster. A few limits
keep it fair, so that one busy chat can't crowd out everyone else. This page lists them and says what
to do when you hit one.

```{include} ../_snippets/status.md
```

## The limits

| Limit | Value | Applies to |
|---|---|---|
| Run budget | {{ runs_per_hour }} runs per hour, up to {{ run_burst }} in quick succession | Everyone using the connector, together |
| Requests without an account | {{ anon_rps }} per second, bursts of up to {{ anon_burst }} | Everyone without an account, together |
| Requests with an account {bdg-secondary}`Planned` | {{ rate_rps }} per second, bursts of up to {{ rate_burst }} | Each account separately |
| Downloads at once | {{ fetch_slots }}, each waiting up to {{ fetch_wait }} for its turn | Everyone, together |
| Text passed into the chat | {{ inline }} per answer | Each `fetch_results`, `fetch_dataset` or `read_results_table` answer |
| Your own composite | {{ document }} | Each composite you submit |
| Largest dataset the connector downloads | {{ dataset_max }}; larger ones come as a link only | Each dataset |
| Catalog answers | Up to {{ cache }} old | `catalog`, `list_environments`, `list_processes`, `list_steps`, `list_simulators`, without an account |

## The run budget

This is the limit you're most likely to meet. The connector has **one shared run budget** for everyone
who uses it. It refills steadily, about one run a minute, and holds up to {{ run_burst }}, so a quiet
connector lets you start several runs at once.

What counts is **runs**, not requests. A published model on three simulators uses three runs, so
naming one or two simulators makes the budget go further. Checking status, reading results and
searching don't use the run budget.

When it's spent, run requests get this, and nothing is started:

```{code-block} text
:class: viva-message

this server's simulation budget is used up for now; try again later
```

Wait a few minutes and ask again.

## Requests

Every tool call is a request. Without an account, everyone's requests share one allowance, because the
connector can't tell users apart: requests from Claude all arrive from Anthropic's servers. The
allowance is generous for normal use. Hitting it usually means a very busy moment, or Claude checking a
run's status in a tight loop. The message is:

```{code-block} text
:class: viva-message

Rate limit exceeded for anonymous callers; try again shortly
```

Wait a few seconds and try again. If Claude is checking a run repeatedly, ask it to check once a
minute.

The separate allowance for account holders applies once you can connect an account
{bdg-secondary}`Planned`.

## Downloads

Results pass through the connector on their way to you, so it fetches only {{ fetch_slots }} at a time.
If no slot frees up within {{ fetch_wait }}:

```{code-block} text
:class: viva-message

this server is busy fetching other results; try again in a minute
```

## Size limits

Answers are kept to a size a chat can hold. A file larger than {{ inline }} comes as a **download
link** instead of text. For a table, `read_results_table` fits its numbers into {{ inline }} by
listing fixed values once and keeping evenly spaced rows
([Read results](../guides/read-results.md#getting-the-numbers-into-your-chat)).

## Catalog answers

To keep the service quick, the answers about what's installed (the catalog, environments, process and
step classes, simulators) are reused for up to {{ cache }} for users without an account. Something
added to the service in the last few minutes may not show yet. Run statuses, run lists and results are
always fresh.

## compose-api's own limits

compose-api has limits of its own, for everyone who uses it, through the connector or not. In
particular, runs started **without an account** share a limited number of places on the cluster
(currently 20 active at once). At busy times a new run waits, showing `submitting`, until a place frees
up ([Check on a run](../guides/check-on-a-run.md#is-it-finished)).

## When runs are switched off

The connector's operators can pause all runs, for example during maintenance or when the cluster is
overloaded. Searching, browsing and reading results keep working. Run requests then get:

```{code-block} text
:class: viva-message

simulation runs are switched off on this server for now; browsing still works
```

Try again later. If it lasts, the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues)
will say why.
