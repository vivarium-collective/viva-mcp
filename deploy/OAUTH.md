# Sign-in for viva-mcp (`VIVA_MCP_AUTH=auth0`)

With sign-in on, every caller signs in to **compose-api's own Auth0 tenant** through viva-mcp,
and only people holding the compose-api role **`viva-mcp-user`** get in. Their runs go under
their own compose-api account. There is no anonymous access. This is the trial setup: a short
list of role holders uses the connector end to end before any public release.

## How it fits together

viva-mcp is an **OAuth proxy** (FastMCP's `Auth0Provider`). It is a confidential Auth0 application
of its own, and to MCP clients it is the authorization server:

```
Claude (Connect)
  → finds viva-mcp's OAuth metadata at https://mcp.compose.cam.uchc.edu
  → registers with viva-mcp, then sends the person to viva-mcp's consent page
  → viva-mcp sends them to Auth0, where they sign in with their compose-api account
  → Auth0 refuses anyone without viva-mcp-user (a post-login Action)
  → Auth0 returns to viva-mcp (/auth/callback); viva-mcp keeps the Auth0 token for compose-api's API,
    and a refresh token (it asks for offline_access)
  → Claude gets a token issued by viva-mcp, for viva-mcp only
  → each tool call: viva-mcp checks that token and the role, and calls compose-api
    with the Auth0 token it kept, refreshing it when needed
```

- **No token passthrough.** The token Claude holds is viva-mcp's own and is never sent to
  compose-api. compose-api gets an Auth0 token whose audience is its own API, as it does from
  its web UI. The MCP specification forbids a server to forward the token its client gave it,
  and this design never does.
- **compose-api is unchanged.** It verifies the same issuer, audience and roles claim as today.
- **The role is checked twice.** Auth0 refuses a sign-in to viva-mcp's application without the
  role. viva-mcp also requires the role in the token's `https://api.biosimulations.org/roles` claim,
  on every request (FastMCP's `require_roles`). A caller without it sees no tools and can call none.
- **Sessions outlive one token.** viva-mcp asks Auth0 for `offline_access`, so it holds a refresh
  token and renews the Auth0 token when it expires; the person does not sign in again. It does not
  pass Auth0 the `resource` parameter, so the token's audience is always compose-api's API.
- **Consent screen on.** FastMCP shows its own consent page before Auth0, so another site cannot
  use viva-mcp's Auth0 application to get a token silently (the confused-deputy problem a
  proxy has).
- **Only Claude and local clients receive a sign-in.** A sign-in goes only to Claude's callback
  (`https://claude.ai/api/mcp/auth_callback`, used by claude.ai, Desktop, mobile and Cowork) or
  to `localhost` / `127.0.0.1` on any port (Claude Code, MCP Inspector). Any other redirect URI
  is refused at registration and again at sign-in, for every client: registered ones, ones that
  publish a metadata document (CIMD), and ones that send viva-mcp's Auth0 client ID without
  registering. A client may then use any of these allowed addresses, not only the ones it
  registered (FastMCP's behaviour once patterns are set); a code can still only reach Claude or
  the person's own machine. Another web client, or a desktop app with its own URL scheme, needs
  its callback added to `AUTH0_PROVIDER_OPTIONS` in `viva_mcp/server.py`.

## Settings

| Variable | Production value | Meaning |
|---|---|---|
| `VIVA_MCP_AUTH` | `auth0` | Sign-in on. Over HTTP the server refuses to start unless this is `auth0` or `none`. |
| `VIVA_MCP_AUTH0_DOMAIN` | `dev-bu7yo7484tyxu6a1.us.auth0.com` | compose-api's tenant. |
| `VIVA_MCP_AUTH0_AUDIENCE` | `https://api.compose.cam.uchc.edu` | compose-api's API, so the kept token works there. |
| `VIVA_MCP_AUTH0_CLIENT_ID` | secret `viva-mcp-auth` | viva-mcp's Auth0 application. |
| `VIVA_MCP_AUTH0_CLIENT_SECRET` | secret `viva-mcp-auth` | Its client secret. |
| `VIVA_MCP_BASE_URL` | `https://mcp.compose.cam.uchc.edu` | The public origin. Auth0 returns to `<this>/auth/callback`. |
| `VIVA_MCP_JWT_SIGNING_KEY` | secret `viva-mcp-auth` | Signs the tokens viva-mcp issues; the storage key is derived from it. |
| `VIVA_MCP_REQUIRED_ROLE` | `viva-mcp-user` | The role a caller must hold (default `viva-mcp-user`). |
| `FASTMCP_HOME` | `/data` (a volume) | Registered clients and signed-in users' Auth0 tokens, encrypted. |

`COMPOSE_API_TOKEN` must be unset: the server refuses to start with both.

### Secrets

Made by hand in the `viva-mcp` namespace, never committed:

```bash
kubectl -n viva-mcp create secret generic viva-mcp-auth \
  --from-literal=client-id=<from Auth0> \
  --from-literal=client-secret=<from Auth0> \
  --from-literal=jwt-signing-key="$(openssl rand -base64 48)"
```

Changing `jwt-signing-key` signs everyone out and discards the stored state (it is encrypted with a key
derived from it). Changing the Auth0 client secret does not.

## What we need

**From the Auth0 tenant owner (UCHHPC/auth0-pulumi):**

1. A **Regular Web Application** "viva-mcp": grant types Authorization Code and Refresh Token;
   allowed callback `https://mcp.compose.cam.uchc.edu/auth/callback`; allowed to request the API
   `https://api.compose.cam.uchc.edu`. Its client ID and secret go to the secret above.
   The API must have **Allow Offline Access** on, so this application gets refresh tokens; viva-mcp
   requires `offline_access` in the token's scope and refuses a token without it.
2. A role **`viva-mcp-user`**, assigned to the trial users.
3. A **post-login Action** that denies this application's sign-ins to users without
   `viva-mcp-user` (`api.access.deny`), leaving every other application alone.
4. Confirmation that the existing "BioSim Roles" Action puts the roles claim on access tokens
   for this application too.

**From UConn Health IT:** a DNS name (proposed `mcp.compose.cam.uchc.edu`) pointing at the vxrails
ingress. cert-manager issues the certificate (Let's Encrypt, as for compose-api).

## Open confirmations

- Access-token lifetime for the compose-api API, and the refresh-token policy (rotation,
  lifetime). Both are tenant settings.
- Whether `api.access.deny` in a post-login Action also stops a refresh for someone whose role
  was removed. viva-mcp's own role check applies to the refreshed token either way.

## A signed-in caller without the role

If Auth0's rule is missing or wrong, a person without `viva-mcp-user` can finish signing in. viva-mcp
then lists no tools to them and refuses every call ("insufficient permissions"). Nothing is reached,
but the connector looks empty: check the rule and the person's roles.

## Try it locally

On a Mac, loopback only: an Auth0 application with callback `http://localhost:8000/auth/callback`, then

```bash
VIVA_MCP_AUTH=auth0 VIVA_MCP_BASE_URL=http://localhost:8000 VIVA_MCP_AUTH0_DOMAIN=... \
VIVA_MCP_AUTH0_AUDIENCE=https://api.compose.cam.uchc.edu VIVA_MCP_AUTH0_CLIENT_ID=... \
VIVA_MCP_AUTH0_CLIENT_SECRET=... VIVA_MCP_JWT_SIGNING_KEY=... \
uv run viva-mcp --transport http --host 127.0.0.1 --port 8000
```

and connect an MCP client (Claude Code, MCP Inspector) to `http://localhost:8000/mcp`. Never put a
tunnel or port forward in front of it.
