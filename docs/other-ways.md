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
| Signing in | Your compose-api account, through Claude's **Connect** | A compose-api access token set on your computer, or none (anonymous, public runs) |
| Your own composites | Work once you're signed in | Work with a compose-api access token set on your computer |
| Files | Send the composite's text; results come into the chat, with a link for a public run | Can submit a composite by its file path: a `.pbg` file, or an `.omex` archive that bundles one with the files it refers to; results are saved to a folder |
| Waiting for a run | Start it, then check back | Can also wait for the run to finish in one step |
| Limits | The shared [limits](reference/limits.md) | compose-api's own limits only |

## Claude Code

In a terminal, with [uv](https://docs.astral.sh/uv/) installed:

```bash
claude mcp add viva-mcp -- uvx viva-mcp@latest
```

`uvx` fetches viva-mcp and runs it; `@latest` makes it check for a newer release each time it starts.

The Vivarium Collective's `viva` plugin for Claude Code also bundles viva-mcp, but it's pinned to an
earlier version (0.1.1). That version lacks the published-model tools (`search_biomodels`,
`run_biomodel`, `search_biosimulations`, `run_biosimulations_project`). Use the command above until
the plugin is updated.

## Your own composites, on your computer

On your computer the connector acts as whoever the `COMPOSE_API_TOKEN` environment variable names, or
anonymously if it isn't set. compose-api doesn't yet offer a way to get such a token for personal use.
If you need one, ask on the [issue tracker](https://github.com/vivarium-collective/viva-mcp/issues).
