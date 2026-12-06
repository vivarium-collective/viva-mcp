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
  → discovers our MCP server's protected-resource metadata
  → is sent to the authorization server (compose-api's Auth0 tenant)
  → user signs in to Auth0, consents (PKCE)
  → Claude gets a per-user access token (audience = compose-api)
  → Claude calls https://<HOST>/mcp with  Authorization: Bearer <user-token>
  → viva-mcp forwards that token to compose-api   ← already works (0.1.1 passthrough)
```

The key design choice: **viva-mcp is only the OAuth *resource server*; compose-api's
Auth0 tenant is the *authorization server*.** That way the token Claude obtains is a
real compose-api/Auth0 token, so the existing per-request passthrough needs no change
to the call path — compose-api accepts the user's token as it already does for the
compose-api CLI. We do **not** build our own identity store.

## viva-mcp side (our work — FastMCP remote auth)

FastMCP supports acting as an OAuth-protected resource server. We add (behind a
`VIVA_MCP_AUTH=oauth` flag, defaulting off so anonymous/static keep working):

- **Protected-resource metadata** at `/.well-known/oauth-protected-resource`
  advertising the Auth0 issuer as the authorization server and the resource
  (`https://<HOST>/mcp`).
- The **Auth0 issuer / discovery URL** and the **audience** compose-api expects, as
  config (`VIVA_MCP_OAUTH_ISSUER`, `VIVA_MCP_OAUTH_AUDIENCE`).
- Bearer **verification** of the incoming token against Auth0's JWKS (validate
  issuer, audience, expiry) before forwarding. (The raw passthrough already forwards
  it; verification is the added guard so we reject junk early.)

This is config + a FastMCP auth provider, not a custom OAuth implementation. It is
ready to wire the moment the Auth0 values below exist; until then the flag stays off.

## What we need from the Auth0 owners (Jim / Alex)

Please provide / set up, in the compose-api Auth0 tenant:

1. **Issuer / discovery URL** — `https://<tenant>.<region>.auth0.com/` (its
   `/.well-known/openid-configuration`).
2. **An API / audience** that represents compose-api (the `aud` value compose-api
   validates on access tokens) — the identifier string, e.g.
   `https://compose.cam.uchc.edu/api`.
3. **Register Claude as an OAuth client** — one of:
   - allow **Dynamic Client Registration (DCR)** on the tenant, **or**
   - allow Anthropic's **published client** via its Client ID Metadata Document, **or**
   - create an **Application** manually and share the client_id.
   With **Authorization Code + PKCE** enabled (no client secret required for PKCE).
4. **Allowed callback / redirect URL** on that client:
   **`https://claude.ai/api/mcp/auth_callback`**.
5. **Scopes** the user token should carry for compose-api (e.g. `openid profile`
   plus any compose-api run/read scopes), and confirmation of **which claim maps to
   the compose-api principal** (so a run is attributed to the right user).
6. **Confirm** compose-api already accepts a user access token with that audience on
   its API (it does for the CLI login) — i.e. no server-side change needed on
   compose-api, just the token reaching it.

With 1–6 in hand we flip `VIVA_MCP_AUTH=oauth`, set the issuer/audience env, and
redeploy — tiers 1–2 remain available for clients that don't OAuth.

## Open confirmations

- Whether to use DCR vs published-client vs a manual app (tenant policy — their call).
- Token lifetime / refresh behavior acceptable for interactive chat sessions.
- Whether per-user quotas/limits on compose-api differ from anonymous.
