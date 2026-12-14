# Getting started

This page takes you from nothing to a plotted simulation. You'll add the viva-mcp connector to Claude,
sign in, turn it on in a chat, check that it can reach the simulation service, run a published model,
and plot the result.

:::{admonition} Status as of {{ asof }}
:class: warning

The connector's address, `https://mcp.compose.cam.uchc.edu/mcp`, is being deployed and isn't reachable yet, so
Step 1 will fail until it is. [Status and roadmap](status-and-roadmap.md) tracks it. To hear
when it changes, watch the project's
[releases on GitHub](https://github.com/vivarium-collective/viva-mcp/releases).
:::

## Before you start

- **Claude Science.** Claude Science runs in ordinary chats in Claude, on the web and in the Claude
  desktop app. It needs a Pro, Max, Ultra, Team or Enterprise plan, and is in beta. On Team and
  Enterprise an admin turns it on, and it isn't available to some organizations yet. If you see
  **Request access** at [claude.ai/science](https://claude.ai/science), selecting it asks your admin
  ([Anthropic's FAQ](https://claude.com/docs/claude-science/migration-faq)).
- **A compose-api account with access to the connector.** compose-api is the simulation service the
  connector runs on. You create an account with its
  [command-line tool](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md)
  (`compose-api auth signup`). During the trial the connector is open only to accounts that have been
  given access: ask on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).
  Your runs are **private** unless you make them public ([Privacy](reference/privacy.md)).
- **Coming from the old Claude Science app?** The standalone Claude Science desktop app stops working
  on 16 December 2026, or 8 January 2027 on Enterprise plans. Connectors you added there don't move
  over by themselves. On Pro, Max and Ultra, the last screen of the move has an **Add** button for
  some custom connectors; otherwise add viva-mcp again as below.

## Step 1: Add the connector

viva-mcp isn't in Claude's connector directory yet {bdg-secondary}`Planned`, so you add it as a
*custom connector* by its address:

```text
https://mcp.compose.cam.uchc.edu/mcp
```

How you add it depends on your plan. The menu names below come from
[Anthropic's guide to adding a custom connector](https://claude.com/docs/connectors/custom/add-unlisted).
Claude's screens change from time to time; if yours look different, follow that guide.

::::{tab-set}

:::{tab-item} Your own account (Pro, Max, Ultra)
1. Go to [claude.ai/customize/connectors](https://claude.ai/customize/connectors). In the sidebar
   this is **Customize > Connectors**, or **Plugins**, whichever yours shows.
2. Select **Add**, then **Add custom connector**.
3. Paste the address above, and `viva-mcp` as the name if it asks for one. Click **Continue**.
4. When it asks how people sign in, choose **OAuth** (on some screens, **Sign in now**). Keep the
   OAuth client setting Claude selects; you don't need a client ID or secret.
5. Click **Add**, then **Connect**, and sign in as described in Step 2.
:::

:::{tab-item} Team or Enterprise
An organization **Owner** adds the connector once for everyone. On Enterprise, so can a member whose
custom role includes managing the organization's libraries.

1. Go to **Organization settings > Connectors**
   ([claude.ai/admin-settings/connectors](https://claude.ai/admin-settings/connectors)).
2. Select **Add** (or **Add connector**), then the option for a custom connector. If asked for the
   type, choose **Web**.
3. Paste the address above. If the dialog shows **Continue**, click it.
4. Use `viva-mcp` as the name, and choose **OAuth** (on some screens, **Sign in now**) for how people
   sign in. Keep the OAuth client setting Claude selects.
5. Click **Add**.

Each member then opens
[claude.ai/customize/connectors/yours](https://claude.ai/customize/connectors/yours), finds viva-mcp,
clicks **Connect**, and signs in with their own compose-api account (Step 2).
:::

::::

## Step 2: Sign in

**Connect** opens viva-mcp's **Application Access Request** page, asking you to let Claude use the
connector for you. Click **Allow Access**, and compose-api's sign-in page follows: sign in with your
compose-api account. You're then returned to Claude, and the connector shows as connected. Claude
remembers the sign-in, so you don't sign in for each chat; if it asks you to sign in again, do.

During the trial, only accounts that have been given access can sign in. Any other account is refused
at sign-in, so connecting fails ([Troubleshooting](troubleshooting.md#signing-in-fails)).

## Step 3: Turn it on in a chat

Start a new chat. Click **+** in the message box, find **viva-mcp** under **Connectors** (or
**Plugins**), and switch it on.

## Step 4: Decide what Claude may do without asking

Claude can ask for your approval before it uses one of the connector's tools. When it asks, choose
**Allow once**, or **Always allow** to stop being asked for that tool
([Anthropic's guide](https://claude.com/docs/connectors/getting-started)).

You can also set every tool in advance: open
[claude.ai/customize/connectors/yours](https://claude.ai/customize/connectors/yours), select viva-mcp,
and under **Tool permissions** choose **Always allow**, **Needs approval** or **Blocked** for each
tool. Three tools start computation on the shared service: `run_biomodel`,
`run_biosimulations_project` and `run_simulation`. Two change things: `cancel_simulation` and
`change_simulation_visibility`. A sensible setup is **Needs approval** for those five and
**Always allow** for the rest, which only read.

## Step 5: Check the connection

Ask Claude:

> *"Use viva-mcp to check that the connector can reach the simulation service."*

Claude uses the `whoami` tool. Claude may put the answer in its own words; what matters is:

- **It's the hosted connector** (`hosted: true`).
- **You're signed in** (`token_source: sign-in`), with your compose-api account under `principal`.
- **The service answered**: there's a `health` entry with compose-api's version number.

If there's a `health_error` entry instead, the connector is up but can't reach compose-api right now.
If the tool call fails altogether, see [Troubleshooting](troubleshooting.md#connecting).

## Step 6: Run your first model

The repressilator is a classic small model: three genes that switch each other off in a ring. Ask:

> *"Find the repressilator model on BioModels and run it with COPASI and Tellurium."*

Claude searches BioModels, finds `BIOMD0000000012` ("Elowitz2000 - Repressilator"), and starts it on
both simulators. You get one **simulation id** per simulator, for example `14377` and `14378`. A
model this size finishes in about half a minute. Then ask:

> *"Are they finished? If so, what results did the COPASI run produce?"*

Claude lists the result files. The small files come with their text. The tables of numbers are
larger than the connector passes into a chat at once ({{ inline }}), so they're listed without their
contents. Step 7 gets their numbers. The runs are private, so there's no download link; to share them
or get one, ask Claude to make them public ([Read results](guides/read-results.md#getting-the-whole-files)).

## Step 7: Plot it

Ask:

> *"Plot PX, PY and PZ against Time for the COPASI run."*

Claude reads the numbers from the run's report table with `read_results_table` and draws the chart.
That tool fits the table into one answer: the model's fixed parameters are listed once instead of on
every row, and if it's still too large, evenly spaced rows are kept, always including the first and
last. Each quantity's lowest and highest values, and when they occur, are worked out from every row,
so a summary never misses a peak.

The run covers the first 10 minutes of model time, the time span set by the simulation description
that comes with this model, so the plot shows the three proteins building up from zero rather than the
oscillations the model is known for. Values are in the model's own units, which the model's page on
BioModels gives.
[Read results](guides/read-results.md) explains the other files.

## Where next

- [Run a published model](guides/run-a-published-model.md): searching, choosing simulators,
  re-running a BioSimulations project.
- [How it works](concepts.md): what's behind each step.
- [Limits](reference/limits.md): how many runs the connector allows, and why.
