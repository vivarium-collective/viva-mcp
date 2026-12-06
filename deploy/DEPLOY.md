# Deploying viva-mcp as a hosted connector

`viva-mcp` is a small, **stateless** FastMCP server that proxies MCP tool calls to
compose-api. Bundled in the `viva` plugin it runs locally over stdio (Claude Code /
Cowork). To reach **claude.ai Chat ("Claude Science")**, which does not launch local
MCP servers, it must run as a **remote HTTP server** at a stable public HTTPS URL.

This directory has everything to stand that up, ideally **co-located with
compose-api** so the proxy hop stays on the same network.

## What you get

- A single container running `viva-mcp --transport http`, serving the MCP
  **Streamable-HTTP** endpoint at **`/mcp`**.
- Default port **8000** (override with `VIVA_MCP_PORT` or `$PORT`).
- No persistent state: it holds nothing between requests; restart freely, scale
  horizontally if ever needed.

Public URL shape: **`https://<host>/mcp`** (e.g. `https://mcp.compose.cam.uchc.edu/mcp`).

## Run it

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
mcp.compose.cam.uchc.edu {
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

## Auth tiers — how hosted runs are attributed

Token resolution is **per request first**, so one deployment supports all three:

1. **Anonymous (default).** No token anywhere → compose-api runs anonymously
   (public). Zero onboarding; all runs public and share the anonymous quota.
   Maps to claude.ai's **"no authentication"** connector mode. Works today.
2. **Shared static token.** Set `COMPOSE_API_TOKEN` on the container, **or** have
   the connector owner configure a static `Authorization: Bearer <token>` header in
   claude.ai (its **"static credential"** mode) — the server forwards it. Either way
   every Chat run is attributed to that one account. Zero user onboarding; no
   per-user privacy. Keep the token in a secret, not the image. Works today.
3. **Per-user OAuth (follow-on).** claude.ai supports per-user auth via **OAuth 2.0
   authorization-code + PKCE** (members click *Connect* and sign in; redirect
   `https://claude.ai/api/mcp/auth_callback`; `client_credentials` is not supported).
   The 0.1.1 per-request passthrough already forwards whatever bearer the request
   carries — but to make that bearer a *per-user* token this server must advertise
   **OAuth resource-server metadata pointing at compose-api's Auth0** (so Claude's
   login yields an Auth0 token compose-api already accepts) and Claude's client must
   be registered (published-client CIMD, DCR, or a registered app). That is a
   FastMCP remote-auth config + an Auth0 app registration — **scope it with the
   compose-api/Auth0 owners**, it is not just the header read. Full wiring + the
   exact Auth0 ask-list: [`OAUTH.md`](OAUTH.md).

Recommended rollout: launch **anonymous** (or a shared static token for a private
pilot) to validate end-to-end — both ship today. Then add **per-user OAuth** as a
follow-on once the Auth0 resource-server wiring is in place. Tiers 1–2 need no
redeploy to switch (request-driven); tier 3 adds the OAuth metadata/endpoints.

## Health & observability

- The MCP endpoint is at `/mcp`; a TCP/HTTP liveness check on the listen port is
  sufficient for a load balancer.
- Deeper check: an MCP client calling the **`whoami`** tool returns `base_url`,
  `token_source` (`anonymous` | `env` | `request`), the resolved principal, and
  compose-api health — useful to confirm auth wiring from the outside.

## Versioning

Pin to a released version. Build from a checked-out tag, or swap the compose
`build:` for `image: ghcr.io/vivarium-collective/viva-mcp:<X.Y.Z>` once images are
published. Current: **0.1.1** (adds per-request token passthrough).

## Listing it

Once the endpoint is live, submit it to the connector directory and add the
one-click button — copy-ready fields and the pre-submission checklist are in
[`DIRECTORY.md`](DIRECTORY.md).
