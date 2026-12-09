# Check on a run

A run keeps going in the background: starting one returns a simulation id straight away, and the run
carries on on the computing cluster by itself. This page shows how to check on a run, see what
happened during it, and find out why it failed. Everything here uses the simulation id, such as `14377`.

```{include} ../_snippets/status.md
```

## Is it finished?

> *"Is run 14377 finished?"*

Claude uses `simulation_status`, which returns the run's current **status**:

| Status | Meaning |
|---|---|
| `submitting` | Accepted by compose-api, but not yet handed to the cluster. Usually seconds; at busy times longer (see below). |
| `waiting`, `pending`, `queued` | On the cluster, waiting for a free place to run. |
| `running` | Being simulated now. |
| `completed` | Finished normally. Its results are ready. |
| `failed` | Stopped with an error. See "Why did it fail?" below. |
| `cancelled` | Stopped on request before finishing. |
| `timeout` | Ran longer than the cluster allows, and was stopped. |
| `out_of_memory` | Needed more memory than the cluster allows, and was stopped. |
| `suspended`, `unknown` | Rare cluster states. Check again shortly. |

You can ask Claude to keep an eye on it: *"Check run 14377 every minute until it's finished."* Every
check is a request, so for long runs, check every minute or so rather than every few seconds
([Limits](../reference/limits.md)).

:::{note}
**A run that stays `submitting`.** Runs started without an account share a limited number of places on
the cluster with everyone else. When those are full, compose-api holds new runs back, and they show
`submitting` until a place frees up. Ask for the run's details (next section): they show its place in
the queue. A misspelt id also shows `submitting`, because compose-api can't tell an unknown run from
one that hasn't reached the cluster. If the details say the run doesn't exist, check the id.
:::

## The full picture of one run

> *"Give me the details of run 14377."*

Claude uses `simulation_detail`. Beyond the status, this shows:

- when the run started and ended
- whether it's public
- the model, simulator and source it came from, and the **environment version** it ran in
  (for example `registry_env@5`)
- its labels, including `viva-mcp` for connector runs
- where it is in the queue, if it's being held
- how many **events** and **datasets** it has
- the error message, if it failed

To cite a run, give its simulation id and environment version: together they identify exactly what
ran, and how.

## Why did it fail?

> *"Why did run 14377 fail?"*

Claude reads the run's **events** with `simulation_events`. Events are the run's log, in order. Each
has a time, a level (`info`, `warning` or `error`) and a short name. A run that went smoothly shows
just the hand-offs to the cluster's job scheduler, SLURM:

```text
info  dispatch.submitted
info  slurm.pending
info  slurm.running
info  slurm.completed
```

A failed run has `error` events saying what went wrong. Ask for only those: *"Show only the errors for
run 14377."* Long logs come a page at a time, and Claude can ask for the next page.

## Where did the time go?

> *"Show me the trace for run 14377."*

Claude uses `simulation_trace`, which returns the run's **trace**: the stages the run went through,
nested inside each other, each with its timings and events. It's useful for long runs with many
stages. Many runs, small published models included, record no trace; then the answer is empty.

## Recent runs

> *"What are the 5 most recent completed runs?"*

Claude uses `list_simulations`, which lists recent runs on the service, newest first, optionally only
those with a given status. Without an account you see **everyone's public runs**, not just yours, so
look for your ids or the `viva-mcp` label. Listing only *your* runs needs an account
{bdg-secondary}`Planned`.

## Stopping a run

{bdg-warning}`Needs an account`: cancelling a run (`cancel_simulation`) needs a compose-api account,
which you can't connect from Claude yet {bdg-secondary}`Planned`. So for now, a run started through the
connector can't be cancelled. If it runs too long, the cluster stops it (status `timeout`).

If you try anyway, the message talks about signing in again and `auth0_domain` settings. You don't need
to change anything: it means cancelling needs an account
([Troubleshooting](../troubleshooting.md#a-message-about-signing-in-again)).
