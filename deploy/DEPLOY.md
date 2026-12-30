# Deploying viva-mcp as a hosted connector

`viva-mcp` is a small FastMCP server that proxies MCP tool calls to
compose-api. Bundled in the `viva` plugin it runs locally over stdio (Claude Code /
Cowork). To reach **claude.ai Chat ("Claude Science")**, which does not launch local
MCP servers, it must run as a **remote HTTP server** at a stable public HTTPS URL.

This directory has everything to stand that up, ideally **co-located with
compose-api** so the proxy hop stays on the same network.

## What you get

- A single container running `viva-mcp --transport http`, serving the MCP
  **Streamable-HTTP** endpoint at **`/mcp`**.
- Default port **8000** (override with `VIVA_MCP_PORT` or `$PORT`).
- Its rate limits, run budget and catalog cache live in the process, so run **one replica** (see
  "Hosted policy"). With sign-in on, registered clients and signed-in users' tokens are kept,
  encrypted, under `FASTMCP_HOME`: put that on a volume so a restart signs nobody out.
- Over HTTP it will not start until `VIVA_MCP_AUTH` says who may call: `auth0` (sign-in, see
  [`OAUTH.md`](OAUTH.md)) or `none` (anyone who can reach it).

Public URL shape: **`https://<host>/mcp`**. Production: **`https://mcp.compose.cam.uchc.edu/mcp`**,
with sign-in.

## Production: vxrails, next to compose-api

[`kustomize/vxrails/`](kustomize/vxrails) is what runs in production: a `viva-mcp` namespace
with one Deployment, a Service, a volume claim for the sign-in state, and an Ingress for viva-mcp's
own hostname, `mcp.compose.cam.uchc.edu`. Sign-in needs a whole origin: OAuth metadata is looked up
at the host's root, and the sign-in pages' cookies should not share compose-api's origin. The
Deployment reaches compose-api over its in-cluster Service,
`http://api.compose-api-rke.svc.cluster.local:8000`. Before the first sign-in deploy, create the
`viva-mcp-auth` secret ([`OAUTH.md`](OAUTH.md), "Secrets").

**First deploy** (the sign-in release; nothing has been deployed before it), in this order, because
the pod cannot start without each of these: (1) the Auth0 application, role and rule exist
([`OAUTH.md`](OAUTH.md), "What we need"); (2) the `viva-mcp-auth` secret is in the `viva-mcp`
namespace; (3) `mcp.compose.cam.uchc.edu` resolves to the vxrails ingress, so cert-manager can get
its certificate; (4) the GHCR package `vivarium-collective/viva-mcp` is **public**, because the
Deployment has no `imagePullSecrets` (if the package page ever shows Private, change it in package
settings → Change visibility); (5) only then move the vcell-fluxcd pins to the release (below). At startup the server fetches Auth0's configuration, so Auth0 must be reachable from the
cluster.

Flux applies it from `virtualcell/vcell-fluxcd`
(`clusters/vxrails/viva-mcp-{source,kustomization}.yaml`), which pins this repo to **one
commit** (`ref.commit`, with `branch: main`, so the commit must be on `main`) and the image to one
digest (the Flux Kustomization's `images[].digest`). **Merging here, or re-pushing an image
tag, deploys nothing**: the cluster's admins review every change that reaches it. Never
force-push `main`: Flux stops syncing if the pinned commit disappears. A release:

1. In one PR, bump `version` in `pyproject.toml` and `newTag` in
   `kustomize/vxrails/kustomization.yaml` to `X.Y.Z`. Merge it and push the tag `vX.Y.Z` on
   the merge commit. The release workflow tests, publishes to PyPI, and pushes
   `ghcr.io/vivarium-collective/viva-mcp:X.Y.Z`.
2. After the release run's `image` job has succeeded (and the package is still public), open
   a `virtualcell/vcell-fluxcd` PR with Jim (`jcschaff`) as reviewer that moves both pins:
   `commit` in `clusters/vxrails/viva-mcp-source.yaml` to `git rev-parse vX.Y.Z^{commit}`,
   and `digest` in `clusters/vxrails/viva-mcp-kustomization.yaml` to the image index digest
   (`docker buildx imagetools inspect ghcr.io/vivarium-collective/viva-mcp:X.Y.Z`, the
   `Digest:` line; the release run logs the same value). In the PR body, link
   `https://github.com/vivarium-collective/viva-mcp/compare/<old>...<new>` and state the
   `deploy/kustomize/` diff (or "none"), since the pin diff alone doesn't show what deploys.
   Its merge deploys; tag that merge commit `deploy-viva-mcp-X.Y.Z`.

Check it from outside with any MCP client against `https://mcp.compose.cam.uchc.edu/mcp`: after
signing in, the `whoami` tool reports `hosted: true`, `token_source: sign-in`, and compose-api's health.

## Run it elsewhere

**Docker:**

```bash
docker build -t viva-mcp .
docker run -p 127.0.0.1:8000:8000 \
  -e COMPOSE_API_URL=https://compose.cam.uchc.edu \
  -e VIVA_MCP_AUTH=none \
  viva-mcp
# -> MCP Streamable-HTTP at http://0.0.0.0:8000/mcp
```

**docker compose** (co-located with an existing compose-api stack): see
[`docker-compose.viva-mcp.yml`](docker-compose.viva-mcp.yml) — add the service and
point `COMPOSE_API_URL` at the internal compose-api address.

**Reverse proxy / TLS:** terminate TLS at your proxy (nginx/Caddy/Traefik) and
forward to the container's port. Example (Caddy):

```
<host> {
    reverse_proxy localhost:8000
}
```

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `COMPOSE_API_URL` | `https://compose.cam.uchc.edu` | compose-api base URL. Point at the **internal** service when co-located. |
| `VIVA_MCP_TRANSPORT` | `http` | `http` = Streamable-HTTP (the remote transport). |
| `VIVA_MCP_HOST` | `0.0.0.0` | Bind host. |
| `VIVA_MCP_PORT` / `PORT` | `8000` | Listen port. |
| `VIVA_MCP_PATH` | `/mcp` | URL path of the MCP endpoint. |
| `VIVA_MCP_AUTH` | *(required over HTTP)* | `auth0`: callers sign in ([`OAUTH.md`](OAUTH.md) lists its settings). `none`: no sign-in. |
| `COMPOSE_API_TOKEN` | *(unset)* | Optional shared-service-token (see auth tiers). |
| `VIVA_MCP_PUBLIC_COMPOSE_URL` | `COMPOSE_API_URL` | The compose-api URL put in download links (set it when `COMPOSE_API_URL` is internal). |

## Hosted policy

Over the HTTP transports the server runs **hosted** (`VIVA_MCP_HOSTED`, default on for HTTP,
off for stdio). Its callers are remote, so:

- **No server filesystem on a caller's behalf.** `run_simulation` takes the composite's JSON
  text (`document`, at most `VIVA_MCP_MAX_DOCUMENT_BYTES`); `document_path` and `wait=True`
  are refused. `fetch_results` / `fetch_dataset` return content inline (text up to
  `VIVA_MCP_INLINE_MAX_BYTES`, larger or binary files by name and size) plus, for a public run,
  a download link (a private run's link would answer 404: a browser carries no sign-in), and
  never write files. At most `VIVA_MCP_FETCH_CONCURRENCY` downloads are held in memory at
  once; a dataset advertised larger than `VIVA_MCP_FETCH_MAX_BYTES` is not downloaded at all
  (the caller gets its size, and its link if the run is public). compose-api advertises no size for a results archive,
  nor always for a dataset, so those are bounded by the concurrency cap and the pod's memory
  limit only. A download waits for its slot in the event loop, not in a worker thread, so a
  queue of downloads never holds up other tools.
- **Every run names its environment.** `run_simulation` sends `registry_env` unless the caller
  names an environment (or a prebuilt `simulator`). A run that named none would have compose-api
  infer one, and for a signed-in caller make and build a new one, so the server never lets it: it
  runs only environments compose-api already has ([`docs/mcp-and-builds.md`](../docs/mcp-and-builds.md)).
  This holds with sign-in even when `VIVA_MCP_HOSTED=0`, and for any caller with a token; with
  `VIVA_MCP_HOSTED=0` and `VIVA_MCP_AUTH=none` (a private deployment) only an anonymous caller's run is left to
  compose-api, as locally.
- **Anonymous callers run curated public models only** (`VIVA_MCP_AUTH=none`; with sign-in there are none). They can browse everything and use
  `run_biosimulations_project` / `run_biomodel`; uploading their own composite
  (`run_simulation`) needs a compose-api bearer token, which compose-api verifies.
- **Limits.** These apply to MCP callers only; people using compose-api directly are not
  affected. Anonymous callers share one request bucket: claude.ai users all arrive from
  Anthropic's addresses and clients mint MCP session ids freely, so nothing tells them apart.
  A bearer token gets a bucket of its own once compose-api has accepted it (one `GET /auth/me`,
  remembered for an hour; a refusal for a minute; one check per token at a time); until then its
  requests count as anonymous, so a made-up token buys nothing. Only requests without a token
  are served from the catalog cache: compose-api's answer to a token can include what only its
  roles may see. Run tools also draw on one server-wide **run budget**, whoever calls: a call
  reserves one run and is charged for every run it started (a curated model runs once per
  solver and SED-ML task), even when the caller gives up before the answer; a call that fails
  or starts nothing is refunded, unless compose-api may have started it anyway (the client's
  uncertain outcome after a timeout). The ingress adds a
  per-IP backstop, which answers **503** when exceeded (ingress-nginx's controller-wide
  default). All of this sits in front of compose-api's own caps (20 active runs for all
  anonymous callers together, interval ≤ 1000), which MCP runs share with everyone else.
- **Watching and stopping.** Every run is tagged `viva-mcp` (`list_simulations` /
  `ComposeSession.simulations(tags=["viva-mcp"])` count them); each tool call is logged with
  its name and whether the caller had a token (no arguments are logged, nor the addresses of
  the server's requests to compose-api, which carry search words and ids; a failed call's error
  names the compose-api route that failed, which can include an id), and refusals are logged
  as `rate_limited` / `run_budget_exhausted`. `VIVA_MCP_COMPUTE=off` stops all runs and leaves
  browsing up.

| Variable | Default | Meaning |
|---|---|---|
| `VIVA_MCP_HOSTED` | on for HTTP, off for stdio | The hosted rules above. |
| `VIVA_MCP_COMPUTE` | `on` | `off` refuses every run tool. |
| `VIVA_MCP_ANON_RPS` / `VIVA_MCP_ANON_BURST` | `20` / `100` | Requests per second, and burst, shared by all anonymous callers (and tokens compose-api has not accepted). Unused with sign-in, where every caller has a verified token naming its user (`sub`). |
| `VIVA_MCP_RATE_RPS` / `VIVA_MCP_RATE_BURST` | `5` / `30` | Requests per second, and burst, per accepted token, or per signed-in user. |
| `VIVA_MCP_RUNS_PER_HOUR` / `VIVA_MCP_RUN_BURST` | `60` / `10` | Server-wide budget of compose-api runs (not calls), and burst. |
| `VIVA_MCP_FETCH_CONCURRENCY` | `2` | Hosted downloads held in memory at once; a call that waits 10 s for one is refused. |
| `VIVA_MCP_FETCH_MAX_BYTES` | `67108864` | Largest dataset a hosted `fetch_dataset` downloads. |
| `VIVA_MCP_CACHE_TTL` | `300` | Seconds the answer to a request without a token is cached (`list_simulators`, `catalog`, `list_environments`, `environment_manifest`), so it can be that much older than compose-api's. |
| `VIVA_MCP_INLINE_MAX_BYTES` | `65536` | Text returned inline per fetch (smallest files first; `fetch_results(files=[…])` picks files). |
| `VIVA_MCP_MAX_DOCUMENT_BYTES` | `1048576` | Largest `document` accepted. |

The limiters live in the process, so run **one replica** (the manifests do); more replicas
would each get their own budget.

## Auth tiers — how hosted runs are attributed

Tiers 1 and 2 run with `VIVA_MCP_AUTH=none`; tier 3 is `VIVA_MCP_AUTH=auth0`. With `none` the
server logs a warning at startup, and a request's `Authorization` header must be exactly one
`Bearer <token>` (RFC 6750, within `MAX_BEARER_LENGTH`): anything else, such as `Basic`, a bare token
or two headers, is refused with HTTP 400 `invalid_request` rather than run anonymously or sent on to
compose-api. Token resolution is **per request first**:

1. **Anonymous (default).** No token anywhere → compose-api runs anonymously
   (public). Zero onboarding; all runs public and share the anonymous quota. On a
   hosted server anonymous callers run curated public models only (see "Hosted
   policy"). Maps to claude.ai's **"no authentication"** connector mode. Works today.
2. **Shared static token.** Set `COMPOSE_API_TOKEN` on the container, **or** have
   the connector owner configure a static `Authorization: Bearer <token>` header in
   claude.ai (its **"static credential"** mode) — the server forwards it. Either way
   every Chat run is attributed to that one account. Zero user onboarding; no
   per-user privacy. Keep the token in a secret, not the image. Works today.
   **Private deployments only:** with `COMPOSE_API_TOKEN` set, every caller without a token of
   its own acts as that account, so it can upload composites and cancel runs that account may
   cancel. The server logs a warning at startup when it is set on a hosted server; never set
   it on a public one.
3. **Sign-in (`VIVA_MCP_AUTH=auth0`), production.** Each caller signs in to compose-api's Auth0
   tenant through viva-mcp, which is an OAuth proxy, and must hold the `viva-mcp-user` role. Runs
   go under the caller's own account. viva-mcp calls compose-api with an Auth0 token it obtained
   for the caller and never forwards the token the caller sent. No anonymous access. Settings,
   secrets and what Auth0 and IT provide: [`OAUTH.md`](OAUTH.md).

Tiers 1 and 2 forward a caller's bearer header to compose-api as is. That is right for a private
deployment, but the MCP specification forbids a public server to do it. A public deployment uses
tier 3.

## Automation uses its own run-only token — never a person's

Security audit (15 Dec 2026), step 15. Unattended automation — a scheduled job or a
GitHub bot that runs simulations on its own — is the riskiest pattern when it carries a
*person's* long-lived login: a stored full-access credential acting with no one approving
each run. The rule for any viva-mcp automation:

- **Automation authenticates as itself**, with a compose-api token issued for that job —
  never a real person's token, and never a shared human account.
- **That token is run-only and short-lived.** It should carry only the run/read scope the
  job needs (not build or administer) and expire on the order of the job, not forever.
  Scoped, expiring tokens are a compose-api/Auth0 capability (audit step 7); until they
  exist, use the narrowest dedicated service account available and rotate it.
- **A person's login is never stored where automation runs** — not in a CI secret, a cron
  environment, a GitHub Actions secret, or an image. Put the job's *own* token in that
  secret instead (tier 2: `COMPOSE_API_TOKEN`, or a static `Authorization` header).
- Remember that on a hosted deployment `COMPOSE_API_TOKEN` makes *every* tokenless caller
  act as that account (the server warns at startup), so set it only to an
  automation/service token and only on a **private** deployment — never on a public one.

This is an operational rule, not something the connector enforces on its own: viva-mcp
forwards whatever token it is given. The enforcement side — scoped, expiring tokens — lands
with the compose-api/Auth0 work in audit step 7.

## Health & observability

- The MCP endpoint is at `/mcp`; a TCP/HTTP liveness check on the listen port is
  sufficient for a load balancer.
- Deeper check: an MCP client calling the **`whoami`** tool returns `base_url`,
  `token_source` (`anonymous` | `env` | `request` | `sign-in`), the resolved principal, and
  compose-api health — useful to confirm auth wiring from the outside.

## Versioning

Pin to a released version: `image: ghcr.io/vivarium-collective/viva-mcp:<X.Y.Z>` (pushed
by the release workflow from 0.2.0 on), or build from a checked-out tag. Current: **0.6.2**
(0.2.0: hosted policy and curated public-model tools; 0.3.0: the `orient` tool, request
addresses kept out of hosted logs, `read_results_table` (a results table's numbers reduced to
fit one answer), the `visualize_run` MCP Apps prototype, and tool annotations; 0.4.0: connector
security hardening — refuse silent anonymous local runs, confine stdio downloads to the workspace,
tag run results as untrusted data; 0.5.0: sign-in with a compose-api account and the
`viva-mcp-user` role, `VIVA_MCP_AUTH` required over HTTP, over stdio the stored
`compose-api auth login` (`viva-mcp[login]`), run visibility (`visibility=`,
`change_simulation_visibility`), download links for public runs only, an access log without
query strings, where sign-in callbacks carry their code, compose-api's reason for a refusal
(such as a 404 or 409) passed on to the caller, and a caller without an account told it needs one; 0.5.1: Claude told to ask before any public run, an ended
stored login remembered after a restart, table and movie output marked as untrusted data;
0.5.2: the `environment_manifest` tool, and a catalog cache that holds only requests without a
token;
0.6.0: `list_processes` and `list_steps` removed; 0.6.1: an opt-in switch to let compose-api make
an environment for a local stored login; 0.6.2: downloads go to `~/viva-mcp-downloads` when
launched from `/` or the home folder, optional recorded-investigation tools, `viva-core` in the
`recorded` extra only).

## Listing it

Once the endpoint is live, submit it to the connector directory and add the
one-click button — copy-ready fields and the pre-submission checklist are in
[`DIRECTORY.md`](DIRECTORY.md).
