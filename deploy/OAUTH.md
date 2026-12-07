# Per-user OAuth for viva-mcp (tier 3) — wiring + the Auth0 ask-list

This is the follow-on that lets each scientist's runs go under **their own
compose-api identity** in claude.ai Chat, instead of anonymous/shared. It is not
needed to launch (tiers 1–2 in [`DEPLOY.md`](DEPLOY.md) ship today); do it once the
pilot is validated.

## How it fits together

claude.ai remote connectors authenticate a user with **OAuth 2.0 authorization-code
+ PKCE (S256)**. `client_credentials` (machine-to-machine) is **not** supported.
The flow:

```
Claude (user clicks Connect)
  → reads viva-mcp's protected-resource metadata (resource = https://compose.cam.uchc.edu/mcp)
  → is sent to the authorization server (compose-api's Auth0 tenant)
  → user signs in or signs up, consents (PKCE)
  → Claude gets a per-user access token whose audience is the MCP resource
  → Claude calls https://compose.cam.uchc.edu/mcp with  Authorization: Bearer <user-token>
  → viva-mcp verifies it (issuer, audience, expiry, signature via Auth0's JWKS)
  → and forwards it to compose-api, which accepts that audience too
```

**viva-mcp is only the OAuth *resource server*; compose-api's Auth0 tenant is the
*authorization server*.** Users sign in with the same accounts compose-api's web UI and
CLI use, so this is compose-api's vetting, not a new identity store.

**The audience.** MCP clients ask for a token *for the MCP server* (RFC 8707 resource
indicator), and FastMCP's `Auth0MCPProvider` binds the audience it accepts to the server's
resource URL. compose-api today verifies one audience, `https://api.compose.cam.uchc.edu`
(`compose_api/authentication.py`, `kustomize/config/compose-api-rke/api.env`). So the token
Claude gets carries `aud = https://compose.cam.uchc.edu/mcp`, and compose-api must be told to
accept that audience as well: a deliberate, explicit trust of tokens minted for the MCP
resource, rather than a passthrough of tokens meant for something else.

## viva-mcp side

`fastmcp.server.auth.providers.auth0.Auth0MCPProvider` (FastMCP's resource server for Auth0
"Auth for MCP", DCR/CIMD), behind `VIVA_MCP_AUTH=oauth`:

- `config_url` = the tenant's `/.well-known/openid-configuration`;
  `base_url` = `https://compose.cam.uchc.edu`. It publishes the protected-resource metadata
  and verifies tokens against Auth0's JWKS.
- The hosted policy then keys rate limits on the verified `sub` and lifts the
  "anonymous runs curated models only" rule for signed-in users.
- The path-suffixed metadata (`/.well-known/oauth-protected-resource/mcp`) has to be routed
  to viva-mcp too: one more path on its Ingress.

## What we need (Auth0 tenant owner, via auth0-pulumi; plus one compose-api change)

1. **An Auth0 API** with identifier **`https://compose.cam.uchc.edu/mcp`**.
2. **Client registration for Claude:** Dynamic Client Registration, or Client ID Metadata
   Documents (CIMD), on the tenant; Authorization Code + PKCE; callback
   **`https://claude.ai/api/mcp/auth_callback`**.
3. The tenant's **Resource Parameter Compatibility Profile**, so the `resource` parameter
   selects that API.
4. **Scopes / roles:** whether any role (like the existing `long-runs`) should gate MCP use, and
   confirmation that `sub` is the claim compose-api attributes runs to.
5. **compose-api:** accept a list of audiences (`AUTH0_AUDIENCE` →
   `https://api.compose.cam.uchc.edu` and `https://compose.cam.uchc.edu/mcp`).

With these in place: set `VIVA_MCP_AUTH=oauth` and the discovery URL, add the metadata path to
the Ingress, release. Anonymous browsing and curated runs stay available.

## Open confirmations

- Whether to use DCR vs published-client vs a manual app (tenant policy — their call).
- Token lifetime / refresh behavior acceptable for interactive chat sessions.
- Whether per-user quotas/limits on compose-api differ from anonymous.
