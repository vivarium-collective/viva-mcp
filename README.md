# viva-mcp

[![ci](https://github.com/vivarium-collective/viva-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/vivarium-collective/viva-mcp/actions/workflows/ci.yml) [![docs](https://readthedocs.org/projects/viva-mcp/badge/?version=latest)](https://viva-mcp.readthedocs.io/en/latest/)

An **MCP server that fronts [compose-api](https://github.com/biosimulations/compose-api)** — the hosted cosimulation service for reproducible biological workflows. It exposes compose-api's run / status / fetch / catalog surface as MCP tools, so **any MCP client — a chat session, Claude Science, or Claude Code — can run process-bigraph composites without a local Workbench server.**

**Connecting from a connector-capable assistant (e.g. Claude Science)?** The user guide is in [`docs/`](docs/index.md): adding the connector, running published models, reading results, limits, privacy and troubleshooting, in plain language. Build it with `uv run --only-group docs sphinx-build -W -b html docs docs/_build/html` (Read the Docs config: `.readthedocs.yaml`).

This is **Phase 1 (P1)** of [RFC-0009](https://github.com/vivarium-collective/viva-superpowers/blob/main/docs/rfcs/RFC-0009-hosted-mcp-connector.md): a thin [FastMCP](https://github.com/jlowin/fastmcp) wrapper over the typed `compose-api-client`. compose-api runs the same `process-bigraph` / `bigraph-schema` runtime as the viva ecosystem, so it executes viva composites natively.

## Tools

| Tool | What it does | compose-api |
|---|---|---|
| `orient` | The connector's playbook (same text as the server's MCP instructions) + every tool's one-line purpose; call first if unsure | — |
| `whoami` | Who the server is authed as (or anonymous) + service health | `whoami`, `health` |
| `list_simulators` | compose-api's older, deprecated list of simulator container versions (no names a run uses: `list_environments` gives those) | `simulators` |
| `environment_manifest` | One environment's manifest: each process and step class it provides, with its description, config schema and ports (the authoring reference for a composite) | `environment_manifest` |
| `simulation_status` | Poll a run's status | `status` |
| `fetch_results` | A finished run's results: written to a local file (stdio), or returned inline (hosted), with a download link when the run is public | `download` / `results` |
| `read_results_table` | One results CSV's numbers, reduced to fit one answer (constant columns set aside, rows evenly thinned) with each column's range from every row: for plotting and summarizing | `results` |
| `list_simulations` | Recent runs (filter by status / only yours) | `simulations` |
| `cancel_simulation` | Cancel a running simulation | `cancel_simulation` |
| `change_simulation_visibility` | Make one of your runs `public` or `private` (signed in; its owner only) | `change_simulation_visibility` |

Typical flow: `catalog` → `run_simulation(document=…)` → `simulation_status(id)` until terminal → `fetch_results(id)` (and `read_results_table(id)` for a table's numbers). Call `orient` for this flow and the full tool map.

viva-mcp is the **hosted** counterpart to the local **viva-local** connector (vivarium-workbench's `vwb mcp`, which drives a local workspace offline with no account). Both expose `orient` and share tool names where the semantics match (`whoami`, `catalog`, `list_simulators`, `run_simulation`, `simulation_status`, `fetch_results`, `list_simulations`), so a client is oriented the same way on either.

### Curated public models (no account needed)

| Tool | What it does | compose-api |
|---|---|---|
| `search_biosimulations` | Search the public BioSimulations project library | `biosimulations_search` |
| `run_biosimulations_project` | Re-run a published project and compare with its published results; returns `simulation_ids` | `run_biosimulations_project` |
| `search_biomodels` | Search BioModels (curated SBML by default) | `biomodels_search` |
| `run_biomodel` | Run a BioModels model with one or more SED-ML solvers and compare them; returns `simulation_ids` | `run_biomodel` |

These run published models with the SED-ML solvers (copasi, tellurium, vcell). Your own
composites (`run_simulation`) can use the process classes of any environment compose-api
already has (`list_environments`), including the viva workspaces that are in one. A registry
entry no environment holds (`catalog` lists those too) can't be run through a hosted server.

### Observability, datasets, and registry

| Tool | What it does | compose-api |
|---|---|---|
| `simulation_detail` | One run's detail — latest job, event/dataset counts | `simulation` |
| `simulation_events` | A page of a run's events (filter by level/name; paged) | `events` |
| `simulation_trace` | A run's execution trace as a tree of spans | `trace` |
| `list_datasets` | Data files a run (or the caller) advertised | `datasets` |
| `fetch_dataset` | One dataset file: written locally (stdio), or returned inline (hosted), with a download link when its run is public | `download_dataset` / `dataset_content` |
| `catalog` | The registry — entries, curation level, providing environments | `catalog` |
| `list_environments` | The environments documents run in | `environments` |

Read `catalog` / `list_environments` before authoring a document to see which process/step classes are available and in which environment.

### Interactive visualization (MCP Apps) — prototype

| Tool | What it does | compose-api |
|---|---|---|
| `visualize_run` | Render a run's **2D lattice-field** output as an interactive **flipbook** (spatial-field movie) inside the conversation; `demo=True` previews the player with labeled synthetic frames | `results` |

`visualize_run` is a **proof-of-architecture** for schema-driven interactive viz via the
[MCP Apps extension](https://github.com/modelcontextprotocol/ext-apps) (`io.modelcontextprotocol/ui`).
It returns a compact frame payload and is linked (via FastMCP's native `app=`/`_meta.ui`
support) to a `ui://viva-viz/flipbook.html` **resource** — a self-contained HTML widget a
supporting host (e.g. Claude Science) renders as a sandboxed iframe and plays with
play/pause/scrub.

- **Schema-driven dispatch.** The renderer is chosen from the composite's typed ports
  (`bigraph-schema`): a port that is a 2D `array` (a lattice field) selects the flipbook;
  other shapes fall back to a declared (not-yet-built) `timeseries` seam. So it generalizes
  across spatial models (viva-cpm, reaction-diffusion, vivarium-tyssue) rather than being
  hardcoded to one. See `viva_mcp/viz.py` (`dispatch_view`, `VIEW_RENDERERS`).
- **Reuse.** The canvas frame-player (per-frame draw of a 2D array through a heat ramp +
  transport) is adapted from viva-cpm's spatial viewer (`viva-cpm/viewer/viewer.js`,
  `_capture_spatial.py`), re-expressed dependency-free (no three.js/CDN) so the widget is
  a single self-contained file (CSP-friendly for the sandboxed iframe).
- **Confirmed MCP Apps facts** (against the spec + FastMCP 4.2.8): the UI resource mimeType is
  `text/html;profile=mcp-app`; FastMCP passes a tool's `app=AppConfig(...)` through as
  `_meta.ui` (camelCase: `resourceUri`, `visibility`, `csp.connectDomains`, …) and resolves the
  `ui://` resource's mimeType automatically — so MCP Apps is wireable on this server with no
  lower-level plumbing.
- **Offline-validated vs live-pending.** Validated offline: the tool payload, the schema→renderer
  dispatch, the `ui://` resource registration + mimeType, the `_meta.ui.resourceUri` link, and the
  self-contained player (opens in a plain browser via `window.VIVA_VIZ_PAYLOAD`). **Still needs a
  live claude.ai connector** (no public https endpoint yet): the actual in-conversation render, the
  `@modelcontextprotocol/ext-apps` postMessage handshake, the CSP, and the real results-archive
  field/member shape (the extractor is best-effort, untested against live emitter output). See the
  PR description for the "how to test live" note.

## Install & run

```bash
uv pip install -e .            # or: pip install -e .
viva-mcp                       # serves over stdio (the default MCP transport)
```

Register it with **any MCP client** by running `viva-mcp` over stdio and pointing the client at it — the examples below are the same server, different clients:

```bash
# Claude Code
claude mcp add viva-mcp -- viva-mcp

# Any client using a JSON config (Cursor, Continue, Claude Desktop, …)
{ "mcpServers": { "viva-mcp": { "command": "viva-mcp", "args": [] } } }
```

### Client setups (examples)

- **Plugin (recommended):** the `viva` plugin bundles this connector together with the local
  `viva-local` connector and the `viva:` skills — desktop app: **Plugins** (sidebar) → **Add** →
  **Add marketplace** → `vivarium-collective/viva-superpowers`, then **Add to this computer** on Vivarium; Claude Code:
  `claude plugin marketplace add vivarium-collective/viva-superpowers` and then `claude plugin install viva@viva-superpowers`.
- **Hosted connector (claude.ai, any device):** once the hosted endpoint is live,
  [add it to Claude in one click](https://claude.ai/customize/connectors?modal=add-custom-connector&connectorName=Vivarium%20%28viva-mcp%29&connectorUrl=https%3A%2F%2Fmcp.compose.cam.uchc.edu%2Fmcp)
  (Settings → Connectors → Add custom connector, URL `https://mcp.compose.cam.uchc.edu/mcp`), then
  sign in with your compose-api account. During the trial only holders of the `viva-mcp-user`
  role get in.
  After the directory listing is approved, link its listing page here instead.
- Try: *"Run BioModels BIOMD0000000012 and plot the three proteins."*

Every tool carries MCP annotations: discovery and status tools are `readOnlyHint`,
`run_*` create runs (public when anonymous; a signed-in caller's are private unless
`visibility="public"`), and `cancel_simulation` and `change_simulation_visibility` are destructive.

### Run as your own compose-api account (local stdio, any client)

Over stdio the connector can act as **you**, with the sign-in the compose-api CLI already stores for your
machine: your runs are private, tracked on compose-api under your account, and every run names an existing
environment (`registry_env` unless you name another), so the MCP never builds one. One-time setup:

```bash
# 1. Sign in once (opens a browser; the login goes in your OS keychain, shared by every compose-api program)
uvx --from 'compose-api-client[cli]' compose-api auth login
uvx --from 'compose-api-client[cli]' compose-api auth status      # shows the stored login

# 2. Add the connector (user scope, so every Claude Code session has it); `[login]` is what lets it use the login
claude mcp add --scope user viva-mcp-login -- uvx --from 'viva-mcp[login]==0.6.1' viva-mcp
```

Then in your client, `whoami` should report `token_source: login`, and `orient` explains the rest.
`uv run scripts/live_check.py --package 'viva-mcp[login]==0.6.1'` runs the whole round trip against the real compose-api (whoami, a run in
`registry_env`, polling, downloading the results, and the refusal of a composite outside it); run it once
after setup (it starts one small private run). macOS may ask once whether the `uvx` Python can read your
compose-api login from the keychain: allow it. The login is used only over stdio, only for the API it was made for (`COMPOSE_API_URL` must be that
one, `https://compose.cam.uchc.edu` by default), and never over HTTP. `whoami` says why a server is anonymous
(`hint`): the extra missing, or no login stored. A locked or unreadable keychain is an error, never an anonymous run (a computer with no usable credential store at all counts as having no login). When a login the running server has already used ends (it expired and could not be renewed, or you signed out), runs stop with "run `compose-api auth login`" until you sign in again or restart it; if it ended before the server used it, or after a restart, a run goes out without your account only if the request says it may be public. A machine where you never tried to sign in or out is anonymous: `run_simulation` is refused unless you pass `public=True`, while the curated `run_biomodel` / `run_biosimulations_project` go out anonymously and are public, so check that `whoami` says `token_source: login` before you run anything. The assistant is told to ask you before starting a public run; that is an instruction, not a lock. If `COMPOSE_API_TOKEN` is set but empty (as an unset `${COMPOSE_API_TOKEN}` in a client's config can leave it), the login extra refuses every call with "must not be empty": unset it.

From version 0.36.0 the `viva` plugin's bundled `viva-mcp` entry acts with the same login, so you do not need
the step above if you use the plugin; if both are enabled their tools share names, so use one.

### Using viva in a Claude cloud session

A Claude cloud session only reaches allow-listed domains, so `compose.cam.uchc.edu`
is blocked by default — `whoami` returns a `health_error` naming the host. To use the
hosted service, add `compose.cam.uchc.edu` to the allowed domains: on a paid individual
plan under **claude.ai → Settings → Capabilities**; on Team/Enterprise an admin does it
under **Organization settings → Capabilities**. No network at all? Use **viva-local**
(`vivarium-workbench mcp`), which runs simulations locally with no outbound calls.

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
  are refused, and `fetch_results` / `fetch_dataset` return content inline instead of writing
  files, plus a download link when the run is public (a browser link carries no sign-in).
- `run_simulation` always names an environment: `registry_env` (the BioSimulators adapters)
  unless the caller names another (so does any local run with an account, stdio included). A run that named none would have compose-api infer one,
  and for a signed-in caller make and build a new one; the hosted server never makes a new
  environment or version ([docs/mcp-and-builds.md](docs/mcp-and-builds.md)).
- **Anonymous callers** (`VIVA_MCP_AUTH=none` only) can browse and run curated public models;
  uploading your own composite needs a compose-api account (a bearer token).
- Requests pass a **rate limit** (anonymous callers share one bucket; a token compose-api has
  accepted gets its own), a server-wide **run budget** counted in compose-api runs, and a
  **kill switch** for runs; catalog answers are cached for requests without a token. Every run is
  tagged `viva-mcp`. Details: [`deploy/DEPLOY.md`](deploy/DEPLOY.md), "Hosted policy".

Run **locally** (stdio) the connector adds two safeguards (security audit, 15 Dec 2026):

- **No accidentally-public runs.** With no account (no `COMPOSE_API_TOKEN` and no stored
  `compose-api auth login`), `run_simulation` refuses — an anonymous run's results are public —
  unless you opt in with `public=True`. Curated public models (`run_biomodel` / `run_biosimulations_project`)
  run without an opt-in, and are public, unless a login on this computer has ended: then they need
  `visibility="public"`. Setting `VIVA_MCP_ALLOW_ANONYMOUS` switches both refusals off.
- **Downloads stay in the workspace.** `fetch_results` / `fetch_dataset` write under
  `VIVA_MCP_WORKSPACE` (the current directory by default, or `~/viva-mcp-downloads` when the
  current directory is `/` or the home folder, as when the Claude desktop app starts the server),
  never a system temp dir, and refuse a `dest_dir` outside it — a run author controls the names of
  the files it advertises. `whoami` reports the folder as `download_root`.

Results that carry run-author content (`fetch_results`, `fetch_dataset`, `simulation_events`,
`simulation_trace`, `simulation_detail`, `list_datasets`, `list_simulations`, `read_results_table`,
`visualize_run`) are tagged with a
`_notice` marking them untrusted data, so a published run can't pass instructions to the session.

Limits and switches are in [`deploy/DEPLOY.md`](deploy/DEPLOY.md#hosted-policy).

## Configuration (environment)

| Variable | Default | Meaning |
|---|---|---|
| `COMPOSE_API_URL` | `https://compose.cam.uchc.edu` | compose-api base URL (point at a local instance for dev) |
| `COMPOSE_API_TOKEN` | *(unset)* | Bearer token (stdio / single-identity). Omit to run **anonymously** (anonymous runs are public) or, over stdio with `viva-mcp[login]`, as the stored `compose-api auth login`. Ignored for a request that carries its own `Authorization` header; refused with sign-in. |
| `VIVA_MCP_AUTH` | *(required over HTTP)* | `auth0` (callers sign in, [`deploy/OAUTH.md`](deploy/OAUTH.md)) or `none` (private deployments; a caller's `Authorization: Bearer <token>` is sent on as is, anything else is refused with 400). |
| `VIVA_MCP_WORKSPACE` | *(cwd; `~/viva-mcp-downloads` if the cwd is `/` or home)* | Directory local (stdio) downloads are confined to; a `dest_dir` outside it is refused. |
| `VIVA_MCP_ALLOW_ANONYMOUS` | `false` | Permit anonymous (public) `run_simulation` locally without the per-call `public=True` opt-in. Not needed with an account: a sign-in, `COMPOSE_API_TOKEN` or a stored `compose-api auth login`. |

Token precedence per call: with sign-in, the signed-in caller's; otherwise a client's `Authorization: Bearer <token>` on the incoming HTTP request, else `COMPOSE_API_TOKEN` from the environment (stdio / local), else, over stdio with the `viva-mcp[login]` extra, the login the compose-api CLI stored (`compose-api auth login`, see above), else anonymous (public runs). `COMPOSE_API_TOKEN` is for a service token; for yourself, prefer the login. See the [compose-api CLI docs](https://github.com/biosimulations/compose-api/blob/main/docs/cli.md).

## Develop

```bash
uv venv .venv && . .venv/bin/activate
uv pip install -e ".[dev]"
pytest -q                      # unit tests run offline (compose-api is mocked)
```

## Status & roadmap

P1 + P2 cover the full run/status/fetch/catalog surface plus observability
(trace/events), datasets, and registry/core, and 0.2.0 adds curated public-model runs
— 23 tools (including `orient`, `read_results_table` and the `visualize_run` MCP Apps prototype), the compose-api surface validated live (anonymously) against `compose.cam.uchc.edu`. A **streamable-HTTP transport** (above) is now built
in (RFC-0009 P3) with **per-request token passthrough** (each HTTP client authenticates
as itself), and the connector is bundled in the `viva` plugin for Claude Code / Cowork
over stdio (P4). 0.2.0 makes the HTTP transport safe to host publicly (see above) and
ships its Kubernetes manifests ([`deploy/kustomize/`](deploy/kustomize)), to run next to
compose-api. 0.3.0 adds `orient`, stops hosted
logs from recording the addresses of compose-api requests (which carry search words and ids),
adds `read_results_table`, so a results table too large to pass whole still reaches the chat,
and adds the `visualize_run` MCP Apps prototype and tool annotations.
0.4.0 hardens the local connector: no silent anonymous runs, downloads confined to the workspace, and run-author
content in results tagged as untrusted data.
0.5.0 adds sign-in with compose-api accounts, limited to the `viva-mcp-user` role, served at
`https://mcp.compose.cam.uchc.edu/mcp` ([`deploy/OAUTH.md`](deploy/OAUTH.md)). A signed-in
caller's runs are private unless a `run_*` call passes `visibility="public"`
(`change_simulation_visibility` changes it later), and only a public run's results get a
download link. The access log keeps each request's path, not its query string, where the
sign-in callback carries its authorization code. compose-api's reason for a refusal (such as a
404 or 409: which run; why it can't be cancelled or changed) is passed on to the caller, and a
caller without an account is told it needs one.
0.5.1 tells the assistant to ask before any public run, remembers an ended `compose-api` login after a restart (a published model is
then refused unless the request says it may be public), and marks `read_results_table` and
`visualize_run` output as untrusted data.

> **Submitting documents.** `run_simulation` takes a `.pbg` (process-bigraph
> composite) as text, or locally a `.pbg`/`.omex` path. A `.pbg` that references an
> external model file needs an `.omex` bundle instead (local only). `environment` names the
> environment to run in (`list_environments` shows the choices). With none named, a run with an
> account (a hosted server, sign-in, a token or a stored login) uses `registry_env`; an
> anonymous local run (`public=True`) leaves it to compose-api, which infers it from the
> document's process classes.

## License

Apache-2.0.

## Recorded native investigations (optional)

With the shared `viva-core` release (0.0.20 or newer), an operator can configure one **explicitly public, read-only recorded snapshot** using `VIVA_MCP_PUBLIC_RECORDED_WORKSPACE=/absolute/path/to/imported-workspace`. Do not configure a live or private workspace: the provider refuses unmarked workspaces and never accepts a client-supplied filesystem path. With the setting absent, all recorded tools fail closed, while ordinary compose-api tools continue to function.

`orient` reports `recorded_investigations_available`, a versioned `capabilities` object from viva-core, and all available tools. `compose_submission` indicates the service route, not proof that the current environment supports native execution. The workflow is:

| Tool | Meaning |
|---|---|
| `list_investigations`, `investigation_detail` | Browse an archived investigation and its evidence |
| `list_studies`, `study_detail`, `study_results` | Read study question, run IDs and recorded evaluation |
| `discovery_status` | Read the archived discovery cycles (not a live/resumable closure) |
| `list_recorded_runs`, `fetch_recorded_results` | Read original run IDs, sampled trajectories and compiler provenance |
| `visualize_recorded_run` | Reuses `ui://viva-viz/flipbook.html` to show a recorded 2D field; one final frame is not a movie |

This is a thin adapter over `viva_core.recorded_mcp` and `viva_core.recorded_investigation`; the original workspace run stores are authoritative and Workbench is not a dependency. A native replay adapter and compose-api admission are still separate work. For example, archive runs use IDs from the scientific source; compose-api's `simulation_id` remains a distinct identity. No write/advance tools are provided for a recorded snapshot. An MCP Apps-capable host is required for inline playback; all tool payloads remain usable without it. The new remote surface must be deployed and the client connected before it can appear in a fresh chat.
