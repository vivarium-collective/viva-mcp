# Troubleshooting

Find the message you got, or the problem you're seeing. Text in grey boxes is exactly what the
connector says; Claude usually passes it on, sometimes in its own words.

## Connecting

### viva-mcp doesn't appear in my chat

- Check it's switched on for this chat: click **+** in the message box and look under **Connectors**
  (or **Plugins**).
- Check it's added: [claude.ai/customize/connectors](https://claude.ai/customize/connectors). On Team
  and Enterprise, an Owner adds it first, then each member clicks **Connect**
  ([Getting started](getting-started.md#step-1-add-the-connector)).
- On Team and Enterprise, your organization may not allow custom connectors. Ask your Owner.

### Adding the connector fails, or Claude can't reach it

The address must be exactly `https://compose.cam.uchc.edu/mcp`. If it's right and still fails, the
service may be down, or (before launch) not deployed yet ([Status and roadmap](status-and-roadmap.md)).

A brief "service unavailable" error at very busy moments comes from a safety limit in front of the
connector. Wait a minute and try again.

### The connection check shows `health_error`

The connector is working but couldn't reach compose-api at that moment. Try again in a few minutes; if
it lasts, report it on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

## Running

### Uploading your own composite

```{code-block} text
:class: viva-message

uploading your own composite needs a compose-api account (connect with your compose-api token). Without one, run a curated public model: search_biosimulations + run_biosimulations_project, or search_biomodels + run_biomodel.
```

Running your own composite needs a compose-api account, which you can't connect from Claude yet.
Nothing was started. Run a published model instead, or see [Your own model](guides/your-own-model.md).

### The run budget

```{code-block} text
:class: viva-message

this server's simulation budget is used up for now; try again later
```

The connector's shared run budget is spent for the moment, and nothing was started. It refills at about
one run a minute ([Limits](reference/limits.md#the-run-budget)).

### Runs switched off

```{code-block} text
:class: viva-message

simulation runs are switched off on this server for now; browsing still works
```

The operators have paused runs. Searching and reading results still work. Try again later.

### A composite that's too large or isn't valid JSON

```{code-block} text
:class: viva-message

`document` is larger than this server accepts (1048576 bytes)
```

```{code-block} text
:class: viva-message

`document` is not valid JSON: Expecting value: line 1 column 1 (char 0)
```

The composite you (or Claude) sent is over {{ document }}, or isn't well-formed JSON. The second message
ends with where the JSON goes wrong. Ask Claude to check the composite and send it again.

### compose-api rejected the composite

If compose-api finds something wrong with a composite, the message says the request was rejected as
invalid, followed by compose-api's reasons, one per line starting with `-`: for example a class the
service doesn't have, or a missing field. Ask Claude to fix those points and send it again. The
[catalog](guides/your-own-model.md#explore-the-classes-you-can-build-with-works-today) shows which
classes exist.

### Files on your computer, waiting, or saving to a folder

```{code-block} text
:class: viva-message

this is a hosted server: it cannot read files from your machine. Pass the composite's JSON text as `document` instead.
```

```{code-block} text
:class: viva-message

this is a hosted server: runs are detached. Poll simulation_status(simulation_id), then call fetch_results(simulation_id).
```

```{code-block} text
:class: viva-message

this is a hosted server: it cannot write to your machine. Omit `dest_dir`.
```

```{code-block} text
:class: viva-message

pass exactly one of `document` (the composite's JSON text) or `document_path`
```

These are addressed to Claude more than to you. The connector runs on a server, not on your computer,
so it can't open your files, can't wait for a run to finish inside one request, and can't save results
into your folders. Claude normally corrects itself and tries again the right way. If it doesn't, say
*"Send the composite's text instead"* or *"Start the run, then check on it"*.

## Checking on runs and results

### "nothing was found" when asking for results

A message ending like this:

```text
nothing was found at GET /results/simulation/results/file (HTTP 404)
```

means the run hasn't finished, so there are no results yet. Check its status first, and ask for results
once it's `completed` ([Check on a run](guides/check-on-a-run.md#is-it-finished)). The same message
naming `/simulations/…` (from asking for a run's details) means compose-api has no run with that id:
check the id.

### A run stays `submitting`

`submitting` usually lasts seconds. At busy times compose-api holds runs started without an account
until a place on the cluster frees up, and they show `submitting` meanwhile. Ask for the run's
details: they show its place in the queue. A misspelt id also shows `submitting`. If the details then
say nothing was found, the id is wrong ([Check on a run](guides/check-on-a-run.md#is-it-finished)).

### A message about signing in again

Cancelling a run without an account gives a message like *"the API rejected this session's credentials
and this session cannot be renewed; sign in again…"*, mentioning `auth0_domain` settings. You don't
need to change anything. It means cancelling needs a compose-api account, which you can't connect from
Claude yet ([Check on a run](guides/check-on-a-run.md#stopping-a-run)).

### Changing whether a run is public

```{code-block} text
:class: viva-message

changing a run's visibility needs a compose-api account, and only the run's owner may change it; a run submitted without one is always public
```

Only the account that started a run can make it public or private. A run started without an
account is public and stays public.

### Results came back without the numbers

The tables of numbers are usually larger than the {{ inline }} the connector passes into a chat, so
`fetch_results` lists them without their text (marked *truncated*). Ask for what you want from the
numbers, such as a plot or a peak, and Claude reads them with `read_results_table`
([Read results](guides/read-results.md#getting-the-numbers-into-your-chat)).

If Claude instead tries to download the link with its own code or web fetching, it usually fails: that
address is often blocked for Claude. Ask it to use `read_results_table`.

### Reading a results table

These come from `read_results_table`, the tool Claude uses to read a table's numbers. Most say what to
ask for instead, and Claude usually corrects itself without you doing anything.

```{code-block} text
:class: viva-message

no table named 'report.csv' in run 14379's results; its tables: ['reports/BIOMD0000000012_url/autogen_report_for_task1.csv', 'results.csv']
```

```{code-block} text
:class: viva-message

no column named ['P1'] in 'reports/BIOMD0000000012_url/autogen_report_for_task1.csv'; its columns: ['Time', 'PX', 'PY', 'PZ', 'X', 'Y', 'Z', 'beta', 'alpha0', 'alpha', 'eff', 'n', 'KM', 'tau_mRNA', 'tau_prot', 't_ave', 'kd_mRNA', 'kd_prot', 'k_tl', 'a_tr'] and 4 more
```

A table or column name was wrong. The message lists the real ones (the first 20 columns, for a wide
table); ask again with one of them.

```{code-block} text
:class: viva-message

'reports/BIOMD0000000012_url/autogen_report_for_task1.csv' has 24 columns, too many to show in one answer; ask for fewer `columns`, such as ['Time', 'PX', 'PY', 'PZ', 'X', 'Y', 'Z', 'beta', 'alpha0', 'alpha', 'eff', 'n', 'KM', 'tau_mRNA', 'tau_prot', 't_ave', 'kd_mRNA', 'kd_prot', 'k_tl', 'a_tr'] and 4 more
```

The table has too many changing columns to fit in one answer. Ask for the few quantities you need, for
example *"just PX, PY and PZ"*.

```{code-block} text
:class: viva-message

run 14379's results have no CSV table; fetch_results lists its files
```

```{code-block} text
:class: viva-message

'results.csv' has no rows of data
```

```{code-block} text
:class: viva-message

'results.csv' is too large for this server to read (90000000 bytes); fetch_results gives its download link when the run is public
```

The run produced no table, an empty one, or one too large for the connector to read (over
{{ dataset_max }}). Ask Claude which files the run produced. If the run is public, use its download
link for the whole set.

```{code-block} text
:class: viva-message

'results.csv' is not UTF-8 text
```

```{code-block} text
:class: viva-message

'results.csv' is not a readable CSV table: field larger than field limit (131072)
```

```{code-block} text
:class: viva-message

'results.csv' is damaged in the results archive
```

```{code-block} text
:class: viva-message

run 14379's results are not a readable archive
```

The run's files aren't in a form the connector can read. Use the download link to look at them
yourself, and report the simulation id on the
[issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

### Playing a run as a movie

```{code-block} text
:class: viva-message

pass a `simulation_id` (a finished spatial-field run) to visualize, or `demo=True` for a labeled synthetic lattice-field preview of the player.
```

Claude asked for a movie without saying which run. Give it the simulation id of a finished spatial
run, or ask for the example.

### Busy fetching

```{code-block} text
:class: viva-message

this server is busy fetching other results; try again in a minute
```

Other downloads are in progress. Wait a minute and ask again.

### Too many requests

```{code-block} text
:class: viva-message

Rate limit exceeded for anonymous callers; try again shortly
```

```{code-block} text
:class: viva-message

Rate limit exceeded for this token; try again shortly
```

Too many requests in a short time: from everyone without an account together (first message), or
from one account (second; accounts are {bdg-secondary}`Planned`). Wait a few seconds. If Claude is
checking a run repeatedly, ask it to check once a minute.

## Still stuck?

Open an issue on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues). Include
what you asked Claude, the exact message, and the simulation id if there is one.
