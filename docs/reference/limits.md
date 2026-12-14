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
| Requests | {{ rate_rps }} per second, bursts of up to {{ rate_burst }} | Each account separately |
| Downloads at once | {{ fetch_slots }}, each waiting up to {{ fetch_wait }} for its turn | Everyone, together |
| Text passed into the chat | {{ inline }} per answer | Each `fetch_results`, `fetch_dataset` or `read_results_table` answer |
| Your own composite | {{ document }} | Each composite you submit |
| Largest dataset the connector downloads | {{ dataset_max }}; larger ones come as a link only, for a public run | Each dataset |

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

Every tool call is a request. Each account has its own allowance, generous for normal use. Hitting it
usually means Claude checking a run's status in a tight loop. The message is:

```{code-block} text
:class: viva-message

Rate limit exceeded for this token; try again shortly
```

Wait a few seconds and try again. If Claude is checking a run repeatedly, ask it to check once a
minute.

## Downloads

Results pass through the connector on their way to you, so it fetches only {{ fetch_slots }} at a time.
If no slot frees up within {{ fetch_wait }}:

```{code-block} text
:class: viva-message

this server is busy fetching other results; try again in a minute
```

## Size limits

Answers are kept to a size a chat can hold. A file larger than {{ inline }} comes without its text,
with a **download link** if the run is public. For a table, `read_results_table` fits its numbers into {{ inline }} by
listing fixed values once and keeping evenly spaced rows
([Read results](../guides/read-results.md#getting-the-numbers-into-your-chat)).

## compose-api's own limits

compose-api has limits of its own, for everyone who uses it, through the connector or not. At busy
times a new run waits, showing `submitting`, until there's room on the cluster
([Check on a run](../guides/check-on-a-run.md#is-it-finished)).

## When runs are switched off

The connector's operators can pause all runs, for example during maintenance or when the cluster is
overloaded. Searching, browsing and reading results keep working. Run requests then get:

```{code-block} text
:class: viva-message

simulation runs are switched off on this server for now; browsing still works
```

Try again later. If it lasts, the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues)
will say why.
