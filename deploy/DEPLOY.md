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
- No persistent state: restart freely. Its rate limits, run budget and catalog cache live
  in the process, so run **one replica** (see "Hosted policy").

Public URL shape: **`https://<host>/mcp`**. Production: **`https://compose.cam.uchc.edu/mcp`**.

## Production: vxrails, next to compose-api

[`kustomize/vxrails/`](kustomize/vxrails) is what runs in production: a `viva-mcp` namespace
with one Deployment, a Service, and an Ingress that claims only the `/mcp` path of
`compose.cam.uchc.edu` (compose-api's own Ingress keeps `/`; ingress-nginx merges the two by
path, and this Ingress's rate-limit annotations apply to its own path only). The Deployment
reaches compose-api over its in-cluster Service, `http://api.compose-api-rke.svc.cluster.local:8000`.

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

**First deploy only**, in this order: (1) merge and tag `v0.2.0`, so the release workflow pushes
the image; (2) check that the GHCR package `vivarium-collective/viva-mcp` is **public**, because
the Deployment has no `imagePullSecrets`: 0.2.0's first push came out public, but if the package
page ever shows Private, change it in package settings → Change visibility; (3) only then merge
the `virtualcell/vcell-fluxcd` change that points Flux at this repo, pinned to the `v0.2.0`
commit.

Check it from outside with any MCP client against `https://compose.cam.uchc.edu/mcp`: the
`whoami` tool reports `hosted: true`, `token_source`, and compose-api's health.

## Run it elsewhere

**Docker:**

```bash
docker build -t viva-mcp .
docker run -p 8000:8000 \
  -e COMPOSE_API_URL=https://compose.cam.uchc.edu \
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
| `COMPOSE_API_TOKEN` | *(unset)* | Optional shared-service-token (see auth tiers). |
| `VIVA_MCP_PUBLIC_COMPOSE_URL` | `COMPOSE_API_URL` | The compose-api URL put in download links (set it when `COMPOSE_API_URL` is internal). |

## Hosted policy

Over the HTTP transports the server runs **hosted** (`VIVA_MCP_HOSTED`, default on for HTTP,
off for stdio). Its callers are remote, so:

- **No server filesystem on a caller's behalf.** `run_simulation` takes the composite's JSON
  text (`document`, at most `VIVA_MCP_MAX_DOCUMENT_BYTES`); `document_path` and `wait=True`
  are refused. `fetch_results` / `fetch_dataset` return content inline (text up to
  `VIVA_MCP_INLINE_MAX_BYTES`, larger or binary files by name and size) plus a download link,
  and never write files. At most `VIVA_MCP_FETCH_CONCURRENCY` downloads are held in memory at
  once; a dataset advertised larger than `VIVA_MCP_FETCH_MAX_BYTES` is not downloaded at all
  (the caller gets its size and link). compose-api advertises no size for a results archive,
  nor always for a dataset, so those are bounded by the concurrency cap and the pod's memory
  limit only. A download waits for its slot in the event loop, not in a worker thread, so a
  queue of downloads never holds up other tools.
- **Anonymous callers run curated public models only.** They can browse everything and use
  `run_biosimulations_project` / `run_biomodel`; uploading their own composite
  (`run_simulation`) needs a compose-api bearer token, which compose-api verifies.
- **Limits.** These apply to MCP callers only; people using compose-api directly are not
  affected. Anonymous callers share one request bucket: claude.ai users all arrive from
  Anthropic's addresses and clients mint MCP session ids freely, so nothing tells them apart.
  A bearer token gets a bucket of its own once compose-api has accepted it (one `GET /auth/me`,
  remembered for an hour; a refusal for a minute; one check per token at a time); until then its
  requests count as anonymous, and are served the anonymous catalog cache, so a made-up token
  buys nothing. Run tools also draw on one server-wide **run budget**, whoever calls: a call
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
| `VIVA_MCP_ANON_RPS` / `VIVA_MCP_ANON_BURST` | `20` / `100` | Requests per second, and burst, shared by all anonymous callers (and tokens compose-api has not accepted). |
| `VIVA_MCP_RATE_RPS` / `VIVA_MCP_RATE_BURST` | `5` / `30` | Requests per second, and burst, per accepted token. |
| `VIVA_MCP_RUNS_PER_HOUR` / `VIVA_MCP_RUN_BURST` | `60` / `10` | Server-wide budget of compose-api runs (not calls), and burst. |
| `VIVA_MCP_FETCH_CONCURRENCY` | `2` | Hosted downloads held in memory at once; a call that waits 10 s for one is refused. |
| `VIVA_MCP_FETCH_MAX_BYTES` | `67108864` | Largest dataset a hosted `fetch_dataset` downloads. |
| `VIVA_MCP_CACHE_TTL` | `300` | Seconds an anonymous catalog answer is cached (`list_simulators`, `list_processes`, `list_steps`, `catalog`, `list_environments`). |
| `VIVA_MCP_INLINE_MAX_BYTES` | `65536` | Text returned inline per fetch (smallest files first; `fetch_results(files=[…])` picks files). |
| `VIVA_MCP_MAX_DOCUMENT_BYTES` | `1048576` | Largest `document` accepted. |

The limiters live in the process, so run **one replica** (the manifests do); more replicas
would each get their own budget.

## Auth tiers — how hosted runs are attributed

Token resolution is **per request first**, so one deployment supports all three:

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
3. **Per-user OAuth (follow-on).** claude.ai supports per-user auth via **OAuth 2.0
   authorization-code + PKCE** (members click *Connect* and sign in; redirect
   `https://claude.ai/api/mcp/auth_callback`; `client_credentials` is not supported).
   The 0.1.1 per-request passthrough already forwards whatever bearer the request
   carries — but to make that bearer a *per-user* token this server must advertise
   **OAuth resource-server metadata pointing at compose-api's Auth0** (so Claude's
   login yields an Auth0 token for this MCP resource, an audience compose-api must also
   accept: see OAUTH.md) and Claude's client must
   be registered (published-client CIMD, DCR, or a registered app). That is a
   FastMCP remote-auth config + an Auth0 app registration — **scope it with the
   compose-api/Auth0 owners**, it is not just the header read. Full wiring + the
   exact Auth0 ask-list: [`OAUTH.md`](OAUTH.md).

Recommended rollout: launch **anonymous** (or a shared static token for a private
pilot) to validate end-to-end — both ship today. Then add **per-user OAuth** as a
follow-on once the Auth0 resource-server wiring is in place. Tiers 1–2 need no
redeploy to switch (request-driven); tier 3 adds the OAuth metadata/endpoints.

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
  `token_source` (`anonymous` | `env` | `request`), the resolved principal, and
  compose-api health — useful to confirm auth wiring from the outside.

## Versioning

Pin to a released version: `image: ghcr.io/vivarium-collective/viva-mcp:<X.Y.Z>` (pushed
by the release workflow from 0.2.0 on), or build from a checked-out tag. Current: **0.4.0**
(0.2.0: hosted policy and curated public-model tools; 0.4.0: connector security hardening — refuse silent anonymous local runs, confine stdio downloads to the workspace, tag run results as untrusted data; 0.3.0: the `orient` tool, request
addresses kept out of hosted logs, `read_results_table` (a results table's numbers reduced to
fit one answer), the `visualize_run` MCP Apps prototype, and tool annotations).

## Listing it

Once the endpoint is live, submit it to the connector directory and add the
one-click button — copy-ready fields and the pre-submission checklist are in
[`DIRECTORY.md`](DIRECTORY.md).
