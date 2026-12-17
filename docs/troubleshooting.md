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

The address must be exactly `https://mcp.compose.cam.uchc.edu/mcp`. If it's right and still fails, the service
may be down, or (before launch) not deployed yet ([Status and roadmap](status-and-roadmap.md)).

When you add it, choose **OAuth** (or **Sign in now**) for how people sign in. A connector added with
**No sign-in** can't work: remove it and add it again ([Getting started](getting-started.md#step-1-add-the-connector)).

A brief "service unavailable" error at very busy moments comes from a safety limit in front of the
connector. Wait a minute and try again.

### Signing in fails

**Connect** shows viva-mcp's **Application Access Request** page (click **Allow Access**), then
compose-api's sign-in page.

- **Connecting fails right after you sign in** (access denied): your account may not have been given
  access to the connector. During the trial, access is by request: ask on the
  [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues), naming the account you
  signed in with.
- **Any other error**, or you aren't returned to Claude: try **Connect** again. If it keeps failing,
  report what the page said on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

### Connected, but Claude sees no tools

An account without access should be stopped at sign-in, so a connector that signs in but offers
Claude no tools (calls are refused with *"insufficient permissions"*) points to a setup problem on
the service's side. Report it on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues),
naming the account you signed in with.

### The connection check shows `health_error`

The connector is working but couldn't reach compose-api at that moment. Try again in a few minutes; if
it lasts, report it on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).

## Running

### Uploading your own composite

```{code-block} text
:class: viva-message

uploading your own composite needs a compose-api account (connect with your compose-api token). Without one, run a curated public model: search_biosimulations + run_biosimulations_project, or search_biomodels + run_biomodel.
```

```{code-block} text
:class: viva-message

not signed in (no COMPOSE_API_TOKEN, and no stored compose-api login for this server): this run would be ANONYMOUS and its results PUBLIC — anyone could see them. Set COMPOSE_API_TOKEN, or run `compose-api auth login` (needs viva-mcp[login]), to run as yourself, or, only if the user agrees this run may be public, pass public=True.
```

The connector has no compose-api account to run as, and nothing was started. Signed in to the hosted
connector you shouldn't see either. The first comes from a privately run server that doesn't ask people
to sign in; the second from the connector on your own computer, which refuses rather than make your
composite public by accident ([Other ways](other-ways.md#running-as-yourself-or-in-the-open),
[Your own model](guides/your-own-model.md)).

### Your login on your own computer

```{code-block} text
:class: viva-message

your compose-api login has ended or could not be renewed: run `compose-api auth login`, then try again (or restart viva-mcp to go on without an account: a run is then public, and needs the user's agreement)
```

Only the connector on your own computer says this. It was using your saved login, and the login has
ended. Nothing runs, so that nothing becomes public by mistake. Run `compose-api auth login`
(if you installed with `uvx`, the command is
`uvx --from 'compose-api-client[cli]' compose-api auth login`) and ask again. Until you sign in or restart
the connector, nothing runs, not even a run you would agree to make public.

After a restart, from version 0.5.1, it still remembers. A published model is then refused with the message
below until you sign in again or agree to a public run:

```{code-block} text
:class: viva-message

your compose-api login on this computer has ended (you signed out, or a sign-in ended or failed), so this run would be anonymous and PUBLIC: run `compose-api auth login`, or, only if the user agrees this run may be public, pass visibility="public"
```

You can also see it if you ran `compose-api auth logout` without having signed in, or if a first sign-in
failed. If this computer's credential store can't be used at all (possible on Linux, which hasn't been
tested), the connector can't tell that a login ended: ask Claude to check `whoami` before you run anything.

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

```{code-block} text
:class: viva-message

"." is not an environment name
```

Claude asked for an environment called `.` or `..`. Those are folder names, not environment names: ask Claude to use the name `list_environments` shows, such as `registry_env`.


If compose-api finds something wrong with a composite, the message says the request was rejected as
invalid, followed by compose-api's reasons, one per line starting with `-`: for example a class the
service doesn't have, or a missing field. Ask Claude to fix those points and send it again. The
[catalog](guides/your-own-model.md#explore-the-classes-you-can-build-with) shows which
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

The connector on your own computer can also refuse a download folder:

```{code-block} text
:class: viva-message

refusing to write outside the workspace: /Users/you/Downloads is not within /Users/you/project. Pass a dest_dir inside the workspace, or set VIVA_MCP_WORKSPACE to the directory downloads may use.
```

It saves downloads inside your working folder and nowhere else
([Other ways](other-ways.md#where-results-go)).

## Checking on runs and results

### "nothing was found" when asking for results

A message ending like this, with compose-api's own reason on the last line:

```text
nothing was found at GET /results/simulation/results/file (HTTP 404)
- Results for simulation 14377 are not available.
```

means the run exists but its results aren't there yet. Most often the run hasn't finished: check its
status, and ask for results once it's `completed`
([Check on a run](guides/check-on-a-run.md#is-it-finished)).

The same message with the reason *"Simulation with id 14377 not found."* (naming either address)
means compose-api has no run with that id that you may see: check the id. Someone else's private run
answers the same way.

### A run stays `submitting`

`submitting` usually lasts seconds. At busy times compose-api holds runs back until there's room on
the cluster, and they show `submitting` meanwhile. Ask for the run's
details: they show its place in the queue. A misspelt id also shows `submitting`. If the details then
say nothing was found, the id is wrong ([Check on a run](guides/check-on-a-run.md#is-it-finished)).

### Refused: the run isn't yours

Cancelling a run, or changing whether it's public, can fail with a message like *"the API refused …
for this account (HTTP 403); signing in again will not change that"*. The run belongs to another
account. You can cancel your own runs and runs started without an account, and change the
visibility of your own runs only; a run started without an account always stays public. Signing in
again won't change this.

A refusal with HTTP 409 comes with compose-api's reason on the line below. When cancelling, it says
the run has already finished, that it is being handed to the cluster right now (*"cancel again in a
moment"*), or that it has no cluster job to cancel. When changing visibility, it says the run was started together with runs (one
comparison) that aren't all yours, so they can't change together.

### A message about signing in again

A message like *"the API rejected this session's credentials … sign in again"* (it may mention
`auth0_domain` settings, or say *"the simulation was not submitted"*, even when you were cancelling a
run) means compose-api didn't accept your sign-in, and the request didn't go through. On the hosted
connector, disconnect it and **Connect** again ([Getting started](getting-started.md#step-2-sign-in)),
then ask again. On your own computer, the login or token the connector is using isn't valid.

```{code-block} text
:class: viva-message

Error calling tool 'cancel_simulation': this needs a compose-api account (compose-api answered HTTP 401): sign in to the connector, or, running viva-mcp yourself, set COMPOSE_API_TOKEN
```

This comes from a connector with no compose-api account at all, so it can't happen on the hosted
connector, where you're always signed in. Cancelling a run, listing your own runs, and running an
uploaded model that needs an environment compose-api doesn't have yet all need one. On your
own computer, sign in with `compose-api auth login`
(if you installed with `uvx`, the command is
`uvx --from 'compose-api-client[cli]' compose-api auth login`)
or set an access token
([Other ways](other-ways.md#running-as-yourself-or-in-the-open)).

### Changing whether a run is public

```{code-block} text
:class: viva-message

changing a run's visibility needs a compose-api account, and only the run's owner may change it; a run submitted without one is always public
```

Claude gets this from a connector that has no compose-api account (on your own computer with no
login and no token). On the hosted connector you're always signed in, so you won't see it there; a
refusal there is covered in [Refused: the run isn't yours](#refused-the-run-isnt-yours).

Only the account that started a run (or an administrator) can make it public or private. A run
started without an account is public and stays public.

### Results came back without the numbers

The tables of numbers are usually larger than the {{ inline }} the connector passes into a chat, so
`fetch_results` lists them without their text (marked *truncated*). Ask for what you want from the
numbers, such as a plot or a peak, and Claude reads them with `read_results_table`
([Read results](guides/read-results.md#getting-the-numbers-into-your-chat)).

If Claude instead tries to download a public run's link with its own code or web fetching, it usually fails: that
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

The run's files aren't in a form the connector can read. If the run is public, use its download link
to look at them yourself. Either way, report the simulation id on the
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

Too many requests in a short time: from your account (second message), or, on a connector without
sign-in, from everyone together (first). Wait a few seconds. If Claude is
checking a run repeatedly, ask it to check once a minute.

## Still stuck?

Open an issue on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues). Include
what you asked Claude, the exact message, and the simulation id if there is one.
