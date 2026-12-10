# viva-mcp

[![ci](https://github.com/vivarium-collective/viva-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/vivarium-collective/viva-mcp/actions/workflows/ci.yml)

An **MCP server that fronts [compose-api](https://github.com/biosimulations/compose-api)** — the hosted cosimulation service for reproducible biological workflows. It exposes compose-api's run / status / fetch / catalog surface as MCP tools, so **any MCP client — a chat session, Claude Science, or Claude Code — can run process-bigraph composites without a local Workbench server.**

This is **Phase 1 (P1)** of [RFC-0009](https://github.com/vivarium-collective/viva-superpowers/blob/main/docs/rfcs/RFC-0009-hosted-mcp-connector.md): a thin [FastMCP](https://github.com/jlowin/fastmcp) wrapper over the typed `compose-api-client`. compose-api runs the same `process-bigraph` / `bigraph-schema` runtime as the viva ecosystem, so it executes viva composites natively.

## Tools

| Tool | What it does | compose-api |
|---|---|---|
| `orient` | The connector's playbook (same text as the server's MCP instructions) + every tool's one-line purpose; call first if unsure | — |
| `whoami` | Who the server is authed as (or anonymous) + service health | `whoami`, `health` |
| `list_simulators` | The simulators the service can run | `simulators` |
| `list_processes` | Registered process-bigraph processes | `processes` |
| `run_simulation` | Submit a composite: its JSON text as `document`, or (locally) a `document_path`. Detached by default; locally `wait=True` blocks | `submit` / `wait` |
| `simulation_status` | Poll a run's status | `status` |
| `fetch_results` | A finished run's results: written to a local file (stdio), or returned inline with a download link (hosted) | `download` / `results` |
| `read_results_table` | One results CSV's numbers, reduced to fit one answer (constant columns set aside, rows evenly thinned) with each column's range from every row: for plotting and summarizing | `results` |
| `list_simulations` | Recent runs (filter by status / only yours) | `simulations` |
| `cancel_simulation` | Cancel a running simulation | `cancel_simulation` |

Typical flow: `catalog` → `run_simulation(document=…)` → `simulation_status(id)` until terminal → `fetch_results(id)` (and `read_results_table(id)` for a table's numbers). Call `orient` for this flow and the full tool map.

viva-mcp is the **hosted** counterpart to the local **viva-local** connector (vivarium-workbench's `vwb mcp`, which drives a local workspace offline with no account). Both expose `orient` and share tool names where the semantics match (`whoami`, `catalog`, `list_simulators`, `run_simulation`, `simulation_status`, `fetch_results`, `list_simulations`), so a Claude session is oriented the same way on either.

### Curated public models (no account needed)

| Tool | What it does | compose-api |
|---|---|---|
| `search_biosimulations` | Search the public BioSimulations project library | `biosimulations_search` |
| `run_biosimulations_project` | Re-run a published project and compare with its published results; returns `simulation_ids` | `run_biosimulations_project` |
| `search_biomodels` | Search BioModels (curated SBML by default) | `biomodels_search` |
| `run_biomodel` | Run a BioModels model with one or more SED-ML solvers and compare them; returns `simulation_ids` | `run_biomodel` |

These run published models with the SED-ML solvers (copasi, tellurium, vcell). Your own
composites (`run_simulation`) can use any public, registered process class (`catalog`),
including the viva workspaces registered on compose-api.

### Observability, datasets, and registry

| Tool | What it does | compose-api |
|---|---|---|
| `simulation_detail` | One run's detail — latest job, event/dataset counts | `simulation` |
| `simulation_events` | A page of a run's events (filter by level/name; paged) | `events` |
| `simulation_trace` | A run's execution trace as a tree of spans | `trace` |
| `list_datasets` | Data files a run (or the caller) advertised | `datasets` |
| `fetch_dataset` | One dataset file: written locally (stdio), or returned inline with a download link (hosted) | `download_dataset` / `dataset_content` |
| `catalog` | The registry — entries, curation level, providing environments | `catalog` |
| `list_environments` | The environments documents run in | `environments` |
| `list_steps` | Registered process-bigraph Steps (the `/core` steps) | `steps` |

Read `catalog` / `list_environments` before authoring a document to see which process/step classes are available and in which environment.

## Install & run

```bash
uv pip install -e .            # or: pip install -e .
viva-mcp                       # serves over stdio (the default MCP transport)
```

Register it with an MCP client (Claude Code example):

```bash
claude mcp add viva-mcp -- viva-mcp
```

### Hosted (HTTP) transport

For remote MCP clients that connect over a fixed URL (e.g. **claude.ai Chat**), run
the same server over streamable-HTTP instead of stdio:

```bash
VIVA_MCP_AUTH=none viva-mcp --transport http --port 8000   # serves at http://127.0.0.1:8000/mcp
```

Over HTTP the server will not start until `VIVA_MCP_AUTH` says who may call it:

- **`auth0`**: every caller signs in with a compose-api account and must hold the
  `viva-mcp-user` role. viva-mcp calls compose-api with a token it obtained for that caller and
  never forwards the caller's own. This is how production runs: [`deploy/OAUTH.md`](deploy/OAUTH.md).
- **`none`**: no sign-in. Anyone who can reach the server may call it, and a client's own
  `Authorization: Bearer <token>` header is forwarded to compose-api as is. Private deployments only.

All of these are also environment variables (`VIVA_MCP_TRANSPORT`, `VIVA_MCP_HOST`,
`VIVA_MCP_PORT` — `PORT` is honored too — and `VIVA_MCP_PATH`), so a container just
sets `VIVA_MCP_TRANSPORT=http`. Auth is **per-request**: with sign-in, each caller acts as their
own compose-api account; with `none`, as the account of the bearer token they send, else
`COMPOSE_API_TOKEN` from the environment, else anonymously (public runs).

Served over HTTP the server is **hosted** (`VIVA_MCP_HOSTED`, on by default for the HTTP
transports). A hosted server shares no filesystem with its callers, so:

- `run_simulation` takes the composite's text (`document`); `document_path` and `wait=True`
  are refused, and `fetch_results` / `fetch_dataset` return content inline plus a download
  link instead of writing files.
- **Anonymous callers** (`VIVA_MCP_AUTH=none` only) can browse and run curated public models;
  uploading your own composite needs a compose-api account (a bearer token).
- Requests pass a **rate limit** (anonymous callers share one bucket; a token compose-api has
  accepted gets its own), a server-wide **run budget** counted in compose-api runs, and a
  **kill switch** for runs; catalog answers are cached for anonymous callers. Every run is
  tagged `viva-mcp`. Details: [`deploy/DEPLOY.md`](deploy/DEPLOY.md), "Hosted policy".

Limits and switches are in [`deploy/DEPLOY.md`](deploy/DEPLOY.md#hosted-policy).

## Configuration (environment)

| Variable | Default | Meaning |
|---|---|---|
| `COMPOSE_API_URL` | `https://compose.cam.uchc.edu` | compose-api base URL (point at a local instance for dev) |
| `COMPOSE_API_TOKEN` | *(unset)* | Bearer token (stdio / single-identity). Omit to run **anonymously** — anonymous runs are public. Ignored for a request that carries its own `Authorization` header; refused with sign-in. |
| `VIVA_MCP_AUTH` | *(required over HTTP)* | `auth0` (callers sign in, [`deploy/OAUTH.md`](deploy/OAUTH.md)) or `none`. |

Token precedence per call: with sign-in, the signed-in caller's; otherwise a client's `Authorization: Bearer <token>` on the incoming HTTP request, else `COMPOSE_API_TOKEN` from the environment (stdio / local), else anonymous (public runs). To run as yourself locally, obtain a token via the compose-api CLI (`compose-api auth login`, then an automation token) and set `COMPOSE_API_TOKEN`. See the [compose-api CLI docs](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md).

## Develop

```bash
uv venv .venv && . .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q                      # unit tests run offline (compose-api is mocked)
```

## Status & roadmap

P1 + P2 cover the full run/status/fetch/catalog surface plus observability
(trace/events), datasets, and registry/core, and 0.2.0 adds curated public-model runs
— 22 tools (including `orient`), validated live (anonymously) against `compose.cam.uchc.edu`. A **streamable-HTTP transport** (above) is now built
in (RFC-0009 P3) with **per-request token passthrough** (each HTTP client authenticates
as itself), and the connector is bundled in the `viva` plugin for Claude Code / Cowork
over stdio (P4). 0.2.0 makes the HTTP transport safe to host publicly (see above) and
ships its Kubernetes manifests ([`deploy/kustomize/`](deploy/kustomize)), to run next to
compose-api. 0.2.1 adds `orient` and stops hosted
logs from recording the addresses of compose-api requests, which carry search words and ids.
0.3.0 adds `read_results_table`, so a results table too large to pass whole still reaches the chat.
0.4.0 adds sign-in with compose-api accounts, limited to the `viva-mcp-user` role, served at
`https://mcp.compose.cam.uchc.edu/mcp` ([`deploy/OAUTH.md`](deploy/OAUTH.md)).

> **Submitting documents.** `run_simulation` takes a `.pbg` (process-bigraph
> composite) as text, or locally a `.pbg`/`.omex` path. A `.pbg` that references an
> external model file needs an `.omex` bundle instead (local only). The environment is
> inferred from the document's process classes; `list_environments` shows the choices.

## License

Apache-2.0.
