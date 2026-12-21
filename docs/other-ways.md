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
| Your own composites | Work once you're signed in | Work as your account; without one, only as a public run, which Claude can request by itself |
| Files | Send the composite's text; results come into the chat, with a link for a public run | Can submit a composite by its file path: a `.pbg` file, or an `.omex` archive that bundles one with the files it refers to; results are saved inside your working folder |
| Waiting for a run | Start it, then check back | Can also wait for the run to finish in one step |
| Limits | The shared [limits](reference/limits.md) | compose-api's own limits only |

## Claude Code

For a worked example, signed in as yourself, see [Run from Claude Code](guides/claude-code.md).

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
- **Your own composite** is refused unless the request says the run may be public (`public=True`).
  Claude is told to ask you before it sets that. That is an instruction, not a lock: it could set it
  itself. If your work is unpublished, say that it must not run without your account, and don't let
  Claude use the run tools without your approval.

If a login the running connector has already used ends (it expired and couldn't be renewed, or you
signed out), nothing runs until you sign in again or restart it. From version 0.5.1 the connector also
remembers a login that ended before that, after a restart for example, so a published model isn't sent
without your account, and so public, unless the request says it may be (Claude is told to ask you
first). A computer where you have never tried to sign in or out still runs published models without an
account. Before running anything you want private, ask Claude to
check who you are (`whoami` should report `token_source: login`)
([Troubleshooting](troubleshooting.md#your-login-on-your-own-computer)).

## Where results go

`fetch_results` and `fetch_dataset` save only inside your working folder: by default its
`.viva-mcp-downloads` folder. When the connector is started from `/` or from your home folder itself
(the Claude desktop app starts plugin connectors from `/`), they save in `~/viva-mcp-downloads`
instead. To use a different folder, set `VIVA_MCP_WORKSPACE` to it. Ask Claude for `whoami`: its
`download_root` says which folder is in use.
