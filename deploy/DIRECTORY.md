# Connector directory submission — viva-mcp

Copy-ready listing for submitting viva-mcp to Anthropic's connector directory
(claude.ai → Settings → Connectors), plus the one-click add snippet. Fill the two
placeholders — the hosted URL and the support contact — at submission time.

## Listing fields

| Field | Value |
|---|---|
| **Name** | viva-mcp |
| **Tagline** | Run reproducible biological simulations in chat. |
| **Category** | Science / Research (biology, systems biology, simulation) |
| **Server URL** | `https://compose.cam.uchc.edu/mcp` |
| **Transport** | Remote MCP over Streamable-HTTP |
| **Auth** | Launch: **No authentication**: browse, and run curated public models (anonymous, public runs). Follow-on: **OAuth 2.0** sign-in with compose-api accounts for your own composites — see [`OAUTH.md`](OAUTH.md). |
| **Publisher** | Vivarium Collective |
| **Support / contact** | `<SUPPORT_CONTACT>`  *(email or URL — supply at submission)* |
| **Source** | https://github.com/vivarium-collective/viva-mcp |
| **License** | Apache-2.0 |

## Short description (≈1 sentence)

> Find and run published biological models (BioSimulations, BioModels) and process-bigraph composites on [compose-api](https://github.com/biosimulations/compose-api), the hosted cosimulation service, and read their results — all from a chat.

## Long description

> **viva-mcp** connects Claude to **compose-api**, a hosted service that runs
> reproducible biological simulations on the `process-bigraph` / `bigraph-schema`
> runtime. Ask Claude to list the available simulators and registered processes,
> submit a composite or SED-ML document, poll a run to completion, and download the
> results and datasets — plus inspect a run's execution trace and events. It is the
> same runtime the Vivarium ecosystem uses, so it executes viva composites natively.
>
> Without an account you can search BioSimulations and BioModels and re-run published
> models (runs are public). Running your own composites needs a compose-api account.

## Data & privacy note (for the listing)

> viva-mcp is a stateless proxy: it holds no data between requests. Documents you
> submit and results you fetch pass through to/from compose-api, which runs and
> stores them under the identity the request authenticates as (anonymous/public by
> default). No personal data is collected by the connector itself.

## Example prompts (for the listing + first-run)

1. "Find a Lotka-Volterra model on BioSimulations, re-run it, and compare the result with the published one."
2. "Search BioModels for a circadian clock model, run it with copasi and tellurium, and summarize the time course."
3. "What process classes and environments can a composite use on compose-api?"
4. "Show the execution trace and any error events for run `<id>`."

## One-click add ("Add to Claude" button)

For the README / docs once the URL is live (Markdown):

```markdown
[![Add viva-mcp to Claude](https://img.shields.io/badge/Add_to-Claude-da7756)](https://claude.ai/connect?url=https%3A%2F%2Fcompose.cam.uchc.edu%2Fmcp)
```

Or the manual path, for the docs:

> In claude.ai → **Settings → Connectors → Add custom connector**, paste
> `https://compose.cam.uchc.edu/mcp`, and (Team/Enterprise) have an owner add it in organization
> settings so members can Connect.

## Pre-submission checklist

- [ ] Hosted endpoint live at a stable HTTPS URL, `…/mcp` reachable (MCP `initialize` → 200).
- [ ] Auth mode decided and configured (anonymous / static / OAuth).
- [ ] `<SUPPORT_CONTACT>` filled in above.
- [ ] Icon/logo supplied if the directory asks for one.
- [ ] A worked example run captured to link from the listing.
