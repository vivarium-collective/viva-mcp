# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`viva-mcp` is a thin FastMCP server that fronts **compose-api** (the hosted process-bigraph cosimulation service, default `https://compose.cam.uchc.edu`). It exposes compose-api's run / status / fetch / catalog / observability surface as MCP tools, so MCP clients can run composites without a local vivarium-workbench. Design: RFC-0009 in `vivarium-collective/viva-superpowers` (P1 = core tools, P2 = observability/datasets/registry, P3 = HTTP transport + per-request auth, P4 = bundled in the `viva` plugin).

## Commands

```bash
uv run --extra dev pytest -q                                   # full suite (offline; what CI runs on 3.11 + 3.12)
uv run --extra dev pytest -q tests/test_server.py::test_catalog_tool   # single test
uv run --only-group docs sphinx-build -W --keep-going -b html docs docs/_build/html   # user guide (what CI's docs job runs)
uv run viva-mcp                                                # stdio (default MCP transport)
uv run viva-mcp --transport http --host 0.0.0.0 --port 8000    # streamable-HTTP at /mcp
docker build -t viva-mcp . && docker run -p 8000:8000 viva-mcp # hosted container (HTTP by default)
```

`uv run` writes a `uv.lock`, but none is tracked and CI doesn't use one. Don't commit it unless you mean to start tracking it. The repo has no linter or formatter configured.

## Architecture

All server code is in `viva_mcp/server.py`. Tools share one pattern: `with _session() as s:` → a `ComposeSession` method call → a dict built from `_jsonable(...)`. Tools keep no state between calls; in hosted mode the request-policy middleware does (rate-limit buckets, run budget, verified tokens, catalog cache), all in-process, so a hosted deployment runs one replica. The exceptions are small: `whoami` also calls `health()`, and the two download tools return a path under stdio instead of serialized data.

- **`_session()`** builds a `compose_api_client.ext.ComposeSession` for each call. Token precedence: a request's `Authorization: Bearer` header (hosted, multi-user) → `COMPOSE_API_TOKEN` env (stdio / single identity) → anonymous (runs are **public**). `COMPOSE_API_URL` sets the base URL.
- **`_token_from_request()`** reads the header through `fastmcp.server.dependencies.get_http_headers(include={"authorization"})`. FastMCP strips `authorization` by default, so the explicit `include` is required. The `Bearer ` prefix is optional, and under stdio the function returns `None`.
- **`_jsonable()`** converts client return values (objects with `to_dict()`, attrs classes, enums, datetimes, bytes) into JSON-able data, falling back to `str` for anything it doesn't recognize.
- **`_id_of()`** pulls the run id from a submit result. compose-api's `SimulationExperiment` stores it as `simulation_database_id`, not `simulation_id`; a regression test guards this.
- **`_CallerFacingErrors`** (middleware, both transports) appends compose-api's own reasons to a tool error from a 400/422: its string `detail`, or an invalid document's `message` and first 5 `violations`, escaped. The client keeps response text out of `str(error)`, so without it a caller sees only "rejected as invalid (HTTP 400)". The rule mirrors the client CLI's `_validation_lines`, which viva-mcp can't import (the CLI is an optional extra). It also swaps the `COMPOSE_API_URL` the server uses (in-cluster when hosted) for the public one (`_public_text`).
- **Downloads** (`fetch_results`, `fetch_dataset`): under stdio they write to a local dir (a temp dir by default) and return `{path, bytes}`. Hosted, they never touch the server's disk: they return text inline (`_inline_files`, smallest first under `VIVA_MCP_INLINE_MAX_BYTES`) plus a public download link, and skip a dataset advertised over `VIVA_MCP_FETCH_MAX_BYTES`. `_HostedPolicy` queues them for one of `VIVA_MCP_FETCH_CONCURRENCY` slots (an `anyio.Semaphore`, awaited in the event loop so waiting never holds a worker thread).
- **Hosted mode** (`_hosted()`, `VIVA_MCP_HOSTED`, on by default over HTTP): `run_simulation` takes JSON text (`document`), refuses `document_path` and `wait`, and refuses anonymous uploads (curated `run_biomodel` / `run_biosimulations_project` stay open). `main()` installs the request policy (`_install_hosted_middleware`), outermost first: `_CallerRateLimit` (anonymous and not-yet-accepted tokens share one bucket; a token gets its own after compose-api's `GET /auth/me` accepts it; `_Recent` remembers acceptances 1 h, refusals 1 min), `_HostedPolicy` (tool-call log, `VIVA_MCP_COMPUTE` kill switch, download slots, and `_RunBudget`), `_AnonymousCatalogCache`. Every run is tagged `viva-mcp`. Env vars: `deploy/DEPLOY.md`, "Hosted policy".
- **Run budget accounting:** `_HostedPolicy` takes one token when it admits a run call and puts a `_RunCharge` in the `_RUN_CHARGE` contextvar; each run tool calls `_report_runs(n)` right after compose-api answers, from its worker thread (FastMCP's `to_thread` copies the context), which settles the other n-1. The budget therefore uses a thread lock, not FastMCP's async one. A failure before reporting is refunded unless the client raised `UncertainOutcomeError`; cancellation is never refunded (FastMCP's `to_thread` is not abandon-on-cancel, so the thread finishes and reports). A new run tool must call `_report_runs`.
- **`main()`** picks the transport from argparse flags, which default to the env vars `VIVA_MCP_TRANSPORT` / `VIVA_MCP_HOST` / `VIVA_MCP_PORT` (or `PORT`) / `VIVA_MCP_PATH`. The Dockerfile sets `VIVA_MCP_TRANSPORT=http`.

`ComposeSession` is defined in `compose_api_client/ext/session.py` inside the venv (`ext/__init__.py` only re-exports it). That file has the authoritative method names, signatures, and default behavior. For example, `run_and_wait` downloads results only when it is given `dest`.

### Adding or changing a tool

1. Add an `@mcp.tool` function in `server.py`. Its docstring is the description MCP clients see, so write it for an LLM caller.
2. Add the name to `test_all_expected_tools_registered` in `tests/test_server.py`, and add the matching method to `_FakeSession` if a test calls the tool.
3. Update the tool tables in `README.md` (and the tool count in its "Status & roadmap" section).
4. Add the tool to the user guide's `docs/reference/tools.md` (a `### \`name\`` section, written for a scientist, not an LLM). `tests/test_docs.py` fails until the tool list there matches `_TOOLS`, until every literal `ToolError`/`RateLimitError` message is quoted in a `viva-message` block (usually `docs/troubleshooting.md`), and until the `LIMITS` the pages substitute (`docs/conf.py`) equal production's (`deploy/kustomize/vxrails/deployment.yaml`, else the code default). A limit changes in `conf.py` only: the tests also refuse a hard-coded copy of one on any page.

### Tests and what they don't prove

In `tests/test_server.py` an autouse fixture swaps `server._session` for `_FakeSession`, so the tool tests run through FastMCP's in-memory `Client` and never reach the network. The token-precedence tests use `_REAL_SESSION`, the real `_session` saved before patching, with `ComposeSession` replaced. `tests/test_hosted.py` runs over FastMCP's real HTTP stack (`asgi_client`) with the real middleware and the real `get_http_headers`; only `ComposeSession` is replaced (`_Compose`). `tests/conftest.py` resets hosted mode and the middleware list per test. Gaps that follow from these mocks:

- Because `_FakeSession` is hand-written, the suite cannot catch a wrong compose-api method name, signature, or return shape. The `simulation_database_id` bug got past it for exactly that reason.
- `_patch_headers` (test_server.py) replaces `get_http_headers` with a stub that ignores `include`. The real header path is covered by `test_bearer_header_uploads_content_as_that_user` in test_hosted.py, which fails if the `include={"authorization"}` opt-in is dropped.
- Hand-built client errors (`BadRequest`, `NotFound`, `AuthError`) are the client's real classes, but their fields are set by the test, not by a real compose-api answer.

Before you trust a change that touches the compose-api contract or the auth path, check it against the installed client and FastMCP source, or make a live call (for example `whoami`, which reports `token_source`) against compose-api.

## Versioning & release

- `pyproject.toml` `version` is the package's only version source. `viva_mcp.__version__` comes from `importlib.metadata`, and `tests/test_version.py` guards that wiring. The deploy docs hardcode the version as prose (`deploy/DEPLOY.md` "Versioning", the commented `image:` tag in `deploy/docker-compose.viva-mcp.yml`), so update those when you bump it.
- Release: push a `vX.Y.Z` tag on a commit on `main`, matching the pyproject version. `.github/workflows/release.yml` refuses a tag that is off `main` or does not match, runs the tests (Python 3.12 only), runs `uv build`, publishes to PyPI through trusted publishing (OIDC, no stored token), then builds and pushes `ghcr.io/vivarium-collective/viva-mcp:X.Y.Z`. Deploy by bumping `newTag` in `deploy/kustomize/vxrails/kustomization.yaml`.
- Dependency floors are the versions the suite and live probes ran against (`fastmcp<5`: the hosted policy subclasses its rate-limit middleware).

## Deployment docs (`deploy/`)

- `DEPLOY.md`: the hosted HTTP container, the reverse proxy / TLS setup, and the three auth tiers: (1) anonymous, (2) a shared static token (env var or a static header), (3) per-user OAuth. Per-request header passthrough is the mechanism that serves tiers 2 and 3.
- `docker-compose.viva-mcp.yml`: a drop-in service for an existing compose-api stack.
- `OAUTH.md`: the planned per-user OAuth (tier 3). viva-mcp acts only as the OAuth *resource server*; compose-api's Auth0 tenant is the authorization server. Not built yet.
- `DIRECTORY.md`: the listing copy for the claude.ai connector directory submission.
- `kustomize/vxrails/`: the production manifests (namespace, one-replica Deployment, Service, an Ingress for `/mcp` only on `compose.cam.uchc.edu`), deployed by Flux from `virtualcell/vcell-fluxcd`. Validate with `kubectl kustomize` + kubeconform.
