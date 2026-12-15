# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`viva-mcp` is a thin FastMCP server that fronts **compose-api** (the hosted process-bigraph cosimulation service, default `https://compose.cam.uchc.edu`). It exposes compose-api's run / status / fetch / catalog / observability surface as MCP tools, so MCP clients can run composites without a local vivarium-workbench. Design: RFC-0009 in `vivarium-collective/viva-superpowers` (P1 = core tools, P2 = observability/datasets/registry, P3 = HTTP transport + per-request auth, P4 = bundled in the `viva` plugin).

## Commands

```bash
uv run --extra dev pytest -q                                   # full suite (offline; what CI runs on 3.11 + 3.12)
uv run --extra dev pytest -q tests/test_server.py::test_catalog_tool   # single test
uv run --only-group docs sphinx-build -E -W --keep-going -b html docs docs/_build/html   # user guide (CI builds fresh; -E re-reads every page so a broken #anchor in an unchanged page still warns)
uv run viva-mcp                                                # stdio (default MCP transport)
VIVA_MCP_AUTH=none uv run viva-mcp --transport http --port 8000   # streamable-HTTP at 127.0.0.1:8000/mcp (no sign-in)
docker build -t viva-mcp . && docker run -p 127.0.0.1:8000:8000 -e VIVA_MCP_AUTH=none viva-mcp   # hosted container (HTTP; refuses to start without VIVA_MCP_AUTH)
```

`uv.lock` is tracked (since #18); relock with `uv lock` when `pyproject.toml` changes, version bumps included. CI runs `uv run`, not `--locked`. The repo has no linter or formatter configured.

## Architecture

All server code is in `viva_mcp/server.py`. Tools share one pattern: `with _session() as s:` → a `ComposeSession` method call → a dict built from `_jsonable(...)`. Tools keep no state between calls; in hosted mode the request-policy middleware does (rate-limit buckets, run budget, verified tokens, catalog cache), all in-process, so a hosted deployment runs one replica. The exceptions are small: `whoami` also calls `health()`, and the two download tools return a path under stdio instead of serialized data.

- **`_session()`** builds a `compose_api_client.ext.ComposeSession` for each call. Token precedence: `_caller_token()` → `COMPOSE_API_TOKEN` env (stdio / single identity) → anonymous (runs are **public**). `COMPOSE_API_URL` sets the base URL.
- **Sign-in** (`VIVA_MCP_AUTH=auth0`, `deploy/OAUTH.md`): `main()` calls `_install_sign_in`, which sets `mcp.auth` to FastMCP's `Auth0Provider` (an OAuth proxy, built by `_auth0_from_env`) and adds `AuthMiddleware(require_roles(...))` on compose-api's `ROLES_CLAIM`. `_signed_in()` is `mcp.auth is not None`. Signed in, `_caller_token()` is `get_access_token().token`: the upstream Auth0 token the proxy keeps for the caller, never the request's Authorization header (that holds the proxy's own token, and forwarding it would be token passthrough). Rate-limit keys use the token's `sub`. Over HTTP `main()` refuses to start unless `VIVA_MCP_AUTH` is `auth0` or `none`; `auth0` with `COMPOSE_API_TOKEN` is refused too.
- **`_token_from_request()`** (`VIVA_MCP_AUTH=none` only) reads the header through `fastmcp.server.dependencies.get_http_headers(include={"authorization"})`. FastMCP strips `authorization` by default, so the explicit `include` is required. It takes only one well-formed RFC 6750 bearer token of at most `MAX_BEARER_LENGTH` characters (`_bearer_token`), and under stdio it returns `None`. Over HTTP, `main()` passes `_http_middleware("none")` to `mcp.run`: `_BearerOnly`, an ASGI check that answers 400 `invalid_request` to any other Authorization value (another scheme, a bare token, two headers), so a malformed header never quietly becomes anonymous. `main()` also warns at startup that callers do not sign in.
- **`_jsonable()`** converts client return values (objects with `to_dict()`, attrs classes, enums, datetimes, bytes) into JSON-able data, falling back to `str` for anything it doesn't recognize.
- **`_id_of()`** pulls the run id from a submit result. compose-api's `SimulationExperiment` stores it as `simulation_database_id`, not `simulation_id`; a regression test guards this.
- **`_CallerFacingErrors`** (middleware, both transports) appends compose-api's own reasons to a tool error from any 4xx it answered (`ApiError`: 400/422, 404, 409, …): its string `detail`, or an invalid document's `message` and first 5 `violations`, escaped. Never a 5xx's detail. A 403 carries no reason (the client's `ForbiddenError` keeps none). A 401 (`AuthError`) for a caller without a credential (`_has_identity()` false) becomes `NEEDS_AN_ACCOUNT` instead of the client's advice to check a CLI profile; with a credential the client's message stands. The client keeps response text out of `str(error)`, so without it a caller sees only "rejected as invalid (HTTP 400)" or "nothing was found at … (HTTP 404)". The rule mirrors the client CLI's `_validation_lines`, which viva-mcp can't import (the CLI is an optional extra). It also swaps the `COMPOSE_API_URL` the server uses (in-cluster when hosted) for the public one (`_public_text`).
- **Downloads** (`fetch_results`, `fetch_dataset`): under stdio they write to a local dir (a temp dir by default) and return `{path, bytes}`. Hosted, they never touch the server's disk: they return text inline (`_inline_files`, smallest first under `VIVA_MCP_INLINE_MAX_BYTES`) plus a download link only when the run is public (`_is_public`: a browser link carries no sign-in, so a private run's answers 404; a private one gets `download_note`; a public run in a private repository's environment still needs its role, which compose-api's run detail doesn't expose), and skip a dataset advertised over `VIVA_MCP_FETCH_MAX_BYTES`. `_HostedPolicy` queues them for one of `VIVA_MCP_FETCH_CONCURRENCY` slots (an `anyio.Semaphore`, awaited in the event loop so waiting never holds a worker thread).
- **Hosted mode** (`_hosted()`, `VIVA_MCP_HOSTED`, on by default over HTTP): `run_simulation` takes JSON text (`document`), refuses `document_path` and `wait`, refuses anonymous uploads (curated `run_biomodel` / `run_biosimulations_project` stay open), and always names an environment (`DEFAULT_ENVIRONMENT`, `registry_env`, unless the caller names one or a `simulator`; also when signed in with hosted mode off): with none named compose-api infers one, and for a signed-in caller makes and builds a new one (`docs/mcp-and-builds.md`; regression test `test_a_hosted_run_always_names_its_environment`). `main()` installs the request policy (`_install_hosted_middleware`), outermost first: `_CallerRateLimit` (anonymous and not-yet-accepted tokens share one bucket; a token gets its own after compose-api's `GET /auth/me` accepts it; `_Recent` remembers acceptances 1 h, refusals 1 min), `_HostedPolicy` (tool-call log, `VIVA_MCP_COMPUTE` kill switch, download slots, and `_RunBudget`), `_AnonymousCatalogCache`. Every run is tagged `viva-mcp`. Env vars: `deploy/DEPLOY.md`, "Hosted policy".
- **Run budget accounting:** `_HostedPolicy` takes one token when it admits a run call and puts a `_RunCharge` in the `_RUN_CHARGE` contextvar; each run tool calls `_report_runs(n)` right after compose-api answers, from its worker thread (FastMCP's `to_thread` copies the context), which settles the other n-1. The budget therefore uses a thread lock, not FastMCP's async one. A failure before reporting is refunded unless the client raised `UncertainOutcomeError`; cancellation is never refunded (FastMCP's `to_thread` is not abandon-on-cancel, so the thread finishes and reports). A new run tool must call `_report_runs`.
- **`main()`** picks the transport from argparse flags, which default to the env vars `VIVA_MCP_TRANSPORT` / `VIVA_MCP_HOST` / `VIVA_MCP_PORT` (or `PORT`) / `VIVA_MCP_PATH`. The Dockerfile sets `VIVA_MCP_TRANSPORT=http`.

`ComposeSession` is defined in `compose_api_client/ext/session.py` inside the venv (`ext/__init__.py` only re-exports it). That file has the authoritative method names, signatures, and default behavior. For example, `run_and_wait` downloads results only when it is given `dest`.

### Adding or changing a tool

1. Add an `@mcp.tool` function in `server.py`. Its docstring is the description MCP clients see, so write it for an LLM caller.
2. Add the name to `test_all_expected_tools_registered` in `tests/test_server.py`, and add the matching method to `_FakeSession` if a test calls the tool.
3. Update the tool tables in `README.md` (and the tool count in its "Status & roadmap" section).
4. Add the tool to the user guide's `docs/reference/tools.md` (a `### \`name\`` section, written for a scientist, not an LLM). `tests/test_docs.py` fails until the tool list there matches `_TOOLS`, until every literal `ToolError`/`RateLimitError` message is quoted in a `viva-message` block (usually `docs/troubleshooting.md`), and until the `LIMITS` the pages substitute (`docs/conf.py`) equal production's (`deploy/kustomize/vxrails/deployment.yaml`, else the code default). A limit changes in `conf.py` only: the tests also refuse a hard-coded copy of one on any page.

### Tests and what they don't prove

In `tests/test_server.py` an autouse fixture swaps `server._session` for `_FakeSession`, so the tool tests run through FastMCP's in-memory `Client` and never reach the network. The token-precedence tests use `_REAL_SESSION`, the real `_session` saved before patching, with `ComposeSession` replaced. `tests/test_hosted.py` runs over FastMCP's real HTTP stack (`asgi_client`) with the real middleware and the real `get_http_headers`; only `ComposeSession` is replaced (`_Compose`). `tests/test_sign_in.py` runs a whole sign-in: the real `Auth0Provider` and middleware, served on a loopback socket, against `FakeAuth0` (discovery, JWKS, authorize, token, real RS256 tokens) on another; FastMCP's real OAuth client signs in and approves the consent page. Only Auth0 and `ComposeSession` are stand-ins, so it cannot catch a difference between `FakeAuth0` and the real tenant (claims, token lifetimes, refresh). `tests/conftest.py` resets hosted mode, `VIVA_MCP_AUTH`, `mcp.auth` and the middleware list per test. Gaps that follow from these mocks:

- Because `_FakeSession` is hand-written, the suite cannot catch a wrong compose-api method name, signature, or return shape. The `simulation_database_id` bug got past it for exactly that reason.
- `_patch_headers` (test_server.py) replaces `get_http_headers` with a stub that ignores `include`. The real header path is covered by `test_bearer_header_uploads_content_as_that_user` in test_hosted.py, which fails if the `include={"authorization"}` opt-in is dropped.
- Hand-built client errors (`BadRequest`, `NotFound`, `AuthError`) are the client's real classes, but their fields are set by the test, not by a real compose-api answer.

Before you trust a change that touches the compose-api contract or the auth path, check it against the installed client and FastMCP source, or make a live call (for example `whoami`, which reports `token_source`) against compose-api.

## Versioning & release

- `pyproject.toml` `version` is the package's only version source. `viva_mcp.__version__` comes from `importlib.metadata`, and `tests/test_version.py` guards that wiring. The deploy docs hardcode the version as prose (`deploy/DEPLOY.md` "Versioning", the commented `image:` tag in `deploy/docker-compose.viva-mcp.yml`), so update those when you bump it.
- Release: push a `vX.Y.Z` tag on a commit on `main`, matching the pyproject version. `.github/workflows/release.yml` refuses a tag that is off `main` or does not match, runs the tests (Python 3.12 only), runs `uv build`, publishes to PyPI through trusted publishing (OIDC, no stored token), then builds and pushes `ghcr.io/vivarium-collective/viva-mcp:X.Y.Z`. Bump `newTag` in `deploy/kustomize/vxrails/kustomization.yaml` in the same PR as the version. Merging deploys nothing: `virtualcell/vcell-fluxcd` pins Flux to one commit of this repo and the image to one digest, and a deploy is a PR there that moves both pins to the release (`deploy/DEPLOY.md`, "Production").
- Dependency floors are the versions the suite and live probes ran against (`fastmcp<5`: the hosted policy subclasses its rate-limit middleware).

## Deployment docs (`deploy/`)

- `DEPLOY.md`: the hosted HTTP container, the reverse proxy / TLS setup, and the three auth tiers: (1) anonymous, (2) a shared static token (env var or a static header), (3) sign-in (`VIVA_MCP_AUTH=auth0`). Without sign-in, a caller's bearer header is sent on to compose-api (tiers 1–2, private deployments only); with sign-in it never is.
- `docker-compose.viva-mcp.yml`: a drop-in service for an existing compose-api stack.
- `OAUTH.md`: sign-in (tier 3, built in 0.4.0). viva-mcp is an OAuth proxy (FastMCP's `Auth0Provider`): the authorization server its MCP clients see, and a confidential client of compose-api's Auth0 tenant. It keeps each caller's Auth0 token and never forwards the caller's own (no token passthrough). It also lists what Novrus and IT must set up.
- `DIRECTORY.md`: the listing copy for the claude.ai connector directory submission.
- `kustomize/vxrails/`: the production manifests (namespace, one-replica Deployment, Service, an Ingress for viva-mcp's own host, `mcp.compose.cam.uchc.edu`, and a volume claim for the sign-in state), deployed by Flux from `virtualcell/vcell-fluxcd`, pinned to one commit of this repo. Validate with `kubectl kustomize` + kubeconform.
