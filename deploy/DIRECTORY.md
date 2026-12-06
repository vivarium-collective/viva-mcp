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
| **Server URL** | `https://<HOST>/mcp`  *(e.g. `https://mcp.compose.cam.uchc.edu/mcp` — fill once hosted)* |
| **Transport** | Remote MCP over Streamable-HTTP |
| **Auth** | Launch: **No authentication** (anonymous public runs) or a static credential. Follow-on: **OAuth 2.0** (per-user) — see [`OAUTH.md`](OAUTH.md). |
| **Publisher** | Vivarium Collective |
| **Support / contact** | `<SUPPORT_CONTACT>`  *(email or URL — supply at submission)* |
| **Source** | https://github.com/vivarium-collective/viva-mcp |
| **License** | Apache-2.0 |

## Short description (≈1 sentence)

> Submit process-bigraph / SED-ML composites to [compose-api](https://github.com/biosimulations/compose-api), the hosted cosimulation service, and fetch their results — list simulators, run a model, poll status, download outputs — all from a chat.

## Long description

> **viva-mcp** connects Claude to **compose-api**, a hosted service that runs
> reproducible biological simulations on the `process-bigraph` / `bigraph-schema`
> runtime. Ask Claude to list the available simulators and registered processes,
> submit a composite or SED-ML document, poll a run to completion, and download the
> results and datasets — plus inspect a run's execution trace and events. It is the
> same runtime the Vivarium ecosystem uses, so it executes viva composites natively.
>
> Runs are anonymous and public by default; connect with your own account (once
> per-user OAuth is enabled) to keep runs under your identity.

## Data & privacy note (for the listing)

> viva-mcp is a stateless proxy: it holds no data between requests. Documents you
> submit and results you fetch pass through to/from compose-api, which runs and
> stores them under the identity the request authenticates as (anonymous/public by
> default). No personal data is collected by the connector itself.

## Example prompts (for the listing + first-run)

1. "List the simulators viva-mcp can run, and which environments they're in."
2. "Run this composite on compose-api and tell me when it finishes: `<path-or-pasted-doc>`."
3. "Submit this SED-ML/OMEX, poll until it's done, then download the results and summarize the time course."
4. "Show the execution trace and any error events for run `<id>`."

## One-click add ("Add to Claude" button)

For the README / docs once the URL is live (Markdown):

```markdown
[![Add viva-mcp to Claude](https://img.shields.io/badge/Add_to-Claude-da7756)](https://claude.ai/connect?url=https%3A%2F%2F<HOST>%2Fmcp)
```

Or the manual path, for the docs:

> In claude.ai → **Settings → Connectors → Add custom connector**, paste
> `https://<HOST>/mcp`, and (Team/Enterprise) have an owner add it in organization
> settings so members can Connect.

## Pre-submission checklist

- [ ] Hosted endpoint live at a stable HTTPS URL, `…/mcp` reachable (MCP `initialize` → 200).
- [ ] Auth mode decided and configured (anonymous / static / OAuth).
- [ ] `<HOST>` and `<SUPPORT_CONTACT>` filled in above and in the README badge.
- [ ] Icon/logo supplied if the directory asks for one.
- [ ] A worked example run captured to link from the listing.
