# Other ways to use it

This guide is about Claude Science in Claude, using the hosted connector. viva-mcp also runs on your own
computer, in tools that start connectors themselves, such as **Claude Code** (Anthropic's
command-line tool for programming). This page says how that differs. It's for people comfortable with a
terminal; the setup details are in the project's
[README](https://github.com/vivarium-collective/viva-mcp/blob/main/README.md).

## What's different on your computer

| | Hosted (this guide) | On your computer |
|---|---|---|
| Install | Nothing | `uv` (a Python package runner), which fetches viva-mcp itself |
| Signing in | Your compose-api account, through Claude's **Connect** | Your compose-api login or an access token, or none (anonymous, public runs) |
| Your own composites | Work once you're signed in | Work as your account; without one, only if you ask for a public run |
| Files | Send the composite's text; results come into the chat, with a link for a public run | Can submit a composite by its file path: a `.pbg` file, or an `.omex` archive that bundles one with the files it refers to; results are saved inside your working folder |
| Waiting for a run | Start it, then check back | Can also wait for the run to finish in one step |
| Limits | The shared [limits](reference/limits.md) | compose-api's own limits only |

## Claude Code

In a terminal, with [uv](https://docs.astral.sh/uv/) installed, first sign in once. This opens a browser
and saves your login in your computer's keychain:

```bash
uvx --from 'compose-api-client[cli]' compose-api auth login
```

Then add the connector:

```bash
claude mcp add viva-mcp -- uvx 'viva-mcp[login]@latest'
```

`uvx` fetches viva-mcp and runs it; `@latest` makes it check for a newer release each time it starts,
and `[login]` is what lets it use your login. Ask Claude *"Is the viva-mcp connector working?"*: the
answer should say `token_source: login`.

The Vivarium Collective's `viva` plugin for Claude Code, from version 0.36.0, already bundles viva-mcp
with the same login, so you don't need to add it yourself if you use the plugin.

## Running as yourself, or in the open

On your computer the connector acts as, in this order: whoever the `COMPOSE_API_TOKEN` environment
variable names, if it's set; otherwise the login you saved with `compose-api auth login`; otherwise
nobody. Without an account:

- **Published models** still run, and those runs and their results are **public**.
- **Your own composite** is refused unless you ask for a public run, so that unpublished work isn't made
  public by accident.

If a login ends while the connector is running (it expired and couldn't be renewed, or you signed out),
runs stop until you sign in again; they don't quietly become public
([Troubleshooting](troubleshooting.md#your-login-on-your-own-computer)).

## Where results go

`fetch_results` and `fetch_dataset` save only inside your working folder: by default its
`.viva-mcp-downloads` folder. To allow another folder, set `VIVA_MCP_WORKSPACE` to it.
