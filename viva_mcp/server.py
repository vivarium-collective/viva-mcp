"""The viva-mcp FastMCP server.

A thin, stateless wrapper over ``compose_api_client.ext.ComposeSession``. Each tool
opens a session, makes one call, and returns a JSON-able result. Auth and the base
URL come from the environment so the same server runs anonymously (public runs),
with an automation token, or pointed at a local compose-api:

* ``COMPOSE_API_URL``   — base URL (default ``https://compose.cam.uchc.edu``)
* ``COMPOSE_API_TOKEN`` — optional bearer token; omit for anonymous (public) runs

RFC-0009 (vivarium-collective/viva-superpowers) is the design. This is Phase 1: the
run / status / fetch / catalog surface over the live service.
"""
from __future__ import annotations

import datetime as _dt
import enum
import os
import tempfile
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

try:  # attrs ships with compose-api-client; used for generic serialization
    import attrs as _attrs
except Exception:  # pragma: no cover - attrs is a hard dep of the client
    _attrs = None

from compose_api_client.ext import ComposeSession

DEFAULT_URL = "https://compose.cam.uchc.edu"

mcp = FastMCP(
    "viva-mcp",
    instructions=(
        "Run process-bigraph composites on compose-api (a hosted cosimulation "
        "service) and fetch their results. Typical flow: list_simulators to see "
        "what can run, run_simulation to submit a composite document (detached -> "
        "returns an id), simulation_status to poll, fetch_results to download. "
        "Set COMPOSE_API_TOKEN to run as yourself; without it, runs are anonymous "
        "and public."
    ),
)


def _token_from_request() -> str | None:
    """The compose-api bearer token carried by the incoming HTTP request, if any.

    This is what makes a hosted HTTP deployment multi-user: each client sends its
    own ``Authorization: Bearer <token>`` and the server acts as *that* user for the
    duration of the call, instead of a single shared service token. FastMCP strips
    ``authorization`` from its forwarded header set by default, so it is opted back
    in explicitly. Returns ``None`` under stdio or when no auth header is present
    (``get_http_headers`` yields an empty dict when there is no live HTTP request),
    so local/stdio use cleanly falls back to the environment token.
    """
    try:
        from fastmcp.server.dependencies import get_http_headers
    except Exception:
        return None
    try:
        headers = get_http_headers(include={"authorization"})
    except Exception:
        return None
    auth = (headers.get("authorization") or "").strip()
    if not auth:
        return None
    if auth[:7].lower() == "bearer ":
        auth = auth[7:].strip()
    return auth or None


def _session() -> ComposeSession:
    """A compose-api session.

    Token resolution is per-request first: a bearer token on the incoming HTTP
    request wins (the hosted, multi-user path), else ``COMPOSE_API_TOKEN`` from the
    environment (stdio / single-identity local use), else anonymous (public runs).
    """
    return ComposeSession(
        base_url=os.getenv("COMPOSE_API_URL", DEFAULT_URL),
        token=_token_from_request() or os.getenv("COMPOSE_API_TOKEN") or None,
    )


def _jsonable(obj: Any) -> Any:
    """Best-effort conversion of a client return value into JSON-able data.

    Handles the client's ``to_dict()`` models, attrs instances, enums, datetimes,
    bytes, and nested lists/dicts; falls back to ``str`` for anything exotic.
    """
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, enum.Enum):
        return obj.value
    if isinstance(obj, (_dt.datetime, _dt.date)):
        return obj.isoformat()
    if isinstance(obj, bytes):
        return {"_bytes": len(obj)}
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [_jsonable(v) for v in obj]
    to_dict = getattr(obj, "to_dict", None)
    if callable(to_dict):
        try:
            return _jsonable(to_dict())
        except Exception:
            pass
    if _attrs is not None and _attrs.has(type(obj)):
        return _jsonable(_attrs.asdict(obj, recurse=False))
    if hasattr(obj, "__dict__") and vars(obj):
        return {k: _jsonable(v) for k, v in vars(obj).items() if not k.startswith("_")}
    return str(obj)


def _id_of(obj: Any) -> int | None:
    # compose-api's SimulationExperiment carries the run id as
    # ``simulation_database_id``; keep the other names for robustness.
    for attr in ("simulation_database_id", "simulation_id", "id", "database_id"):
        v = getattr(obj, attr, None)
        if isinstance(v, int):
            return v
    return None


@mcp.tool
def whoami() -> dict:
    """Who the server is authenticated as (or anonymous), and service health.

    Use this first to confirm the connector can reach compose-api and whether a
    token is in effect.
    """
    with _session() as s:
        out: dict[str, Any] = {"base_url": os.getenv("COMPOSE_API_URL", DEFAULT_URL)}
        out["token_source"] = (
            "request" if _token_from_request()
            else "env" if os.getenv("COMPOSE_API_TOKEN")
            else "anonymous"
        )
        try:
            out["principal"] = _jsonable(s.whoami())
        except Exception as e:  # anonymous sessions may not resolve a principal
            out["principal"] = None
            out["principal_error"] = str(e)
        try:
            out["health"] = _jsonable(s.health())
        except Exception as e:
            out["health_error"] = str(e)
        return out


@mcp.tool
def list_simulators() -> dict:
    """List the simulators compose-api can run (the run catalog)."""
    with _session() as s:
        return {"simulators": _jsonable(s.simulators())}


@mcp.tool
def list_processes() -> dict:
    """List the process-bigraph processes registered on the service."""
    with _session() as s:
        return {"processes": _jsonable(s.processes())}


@mcp.tool
def run_simulation(
    document_path: str,
    simulator: str | None = None,
    interval: float = 1.0,
    description: str | None = None,
    wait: bool = False,
    timeout: float = 600.0,
) -> dict:
    """Submit a composite/SED-ML document to compose-api for simulation.

    ``document_path`` is a local path to the composite or SED-ML document. By
    default the run is **detached**: the tool returns a simulation id and status;
    poll with ``simulation_status`` and collect with ``fetch_results``. Set
    ``wait=True`` to block (up to ``timeout`` seconds) and return the terminal
    status in one call — use only for short runs.
    """
    doc = Path(document_path).expanduser()
    if not doc.is_file():
        raise FileNotFoundError(f"document not found: {doc}")
    with _session() as s:
        if wait:
            experiment, state, paths = s.run_and_wait(
                doc, simulator=simulator, interval=interval, timeout=timeout
            )
            return {
                "waited": True,
                "simulation_id": _id_of(experiment),
                "experiment": _jsonable(experiment),
                "status": _jsonable(state),
                "downloaded": [str(p) for p in (paths or [])],
            }
        experiment = s.submit(
            doc, simulator=simulator, interval=interval, description=description
        )
        return {
            "waited": False,
            "detached": True,
            "simulation_id": _id_of(experiment),
            "experiment": _jsonable(experiment),
            "next": "poll simulation_status(simulation_id), then fetch_results(simulation_id)",
        }


@mcp.tool
def simulation_status(simulation_id: int) -> dict:
    """Current status of a submitted simulation (poll until terminal)."""
    with _session() as s:
        return {"simulation_id": simulation_id, "status": _jsonable(s.status(simulation_id))}


@mcp.tool
def fetch_results(simulation_id: int, dest_dir: str | None = None) -> dict:
    """Download a finished simulation's results to a local file.

    Writes the results archive to ``dest_dir`` (a temp dir by default) and returns
    the path and size rather than the raw bytes, so the host can open or publish
    the file. Call only once the run is terminal (see ``simulation_status``).
    """
    out_dir = Path(dest_dir).expanduser() if dest_dir else Path(tempfile.mkdtemp(prefix="viva-mcp-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    with _session() as s:
        path = s.download(simulation_id, out_dir)
    p = Path(path)
    return {
        "simulation_id": simulation_id,
        "path": str(p),
        "bytes": p.stat().st_size if p.exists() else None,
    }


@mcp.tool
def list_simulations(limit: int = 20, mine: bool = False, status: str | None = None) -> dict:
    """List recent simulations on the service (filter by status, or only yours)."""
    with _session() as s:
        return {"simulations": _jsonable(s.simulations(limit=limit, mine=mine, status=status))}


@mcp.tool
def cancel_simulation(simulation_id: int) -> dict:
    """Cancel a running simulation."""
    with _session() as s:
        return {"simulation_id": simulation_id, "result": _jsonable(s.cancel_simulation(simulation_id))}


# ---- P2: run observability, datasets, registry / core ----


@mcp.tool
def simulation_detail(simulation_id: int) -> dict:
    """Detail for one simulation: its latest job, and how many events and datasets its run recorded.

    Richer than ``simulation_status`` (which is just the current job state) — use it to see whether a
    finished run produced events/datasets worth fetching.
    """
    with _session() as s:
        return {"simulation_id": simulation_id, "detail": _jsonable(s.simulation(simulation_id))}


@mcp.tool
def simulation_events(
    simulation_id: int,
    after: int | None = None,
    limit: int = 200,
    level: str | None = None,
    event: str | None = None,
) -> dict:
    """A page of a run's events, in the order recorded (logs/progress/warnings).

    Pass the returned ``next_cursor`` as ``after`` for the next page; narrow with ``level`` (e.g.
    "error") or an ``event`` name. Use this to see why a run behaved as it did.
    """
    with _session() as s:
        return {
            "simulation_id": simulation_id,
            "events": _jsonable(s.events(simulation_id, after=after, limit=limit, level=level, event=event)),
        }


@mcp.tool
def simulation_trace(simulation_id: int) -> dict:
    """A run's execution trace as a tree of spans, each with its own events — where the run spent its time."""
    with _session() as s:
        return {"simulation_id": simulation_id, "trace": _jsonable(s.trace(simulation_id))}


@mcp.tool
def list_datasets(
    simulation_id: int | None = None,
    kind: str | None = None,
    q: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict:
    """The data files runs advertised: one simulation's (pass ``simulation_id``) or all the caller may read.

    Filter by ``kind`` or query ``q``; page with the returned ``next_offset``. Fetch one with
    ``fetch_dataset``.
    """
    with _session() as s:
        return {
            "datasets": _jsonable(
                s.datasets(simulation_id=simulation_id, kind=kind, q=q, limit=limit, offset=offset)
            )
        }


@mcp.tool
def fetch_dataset(dataset_id: str, dest_dir: str | None = None) -> dict:
    """Download one dataset (a file a run advertised) to a local file; returns the path and size.

    ``dataset_id`` comes from ``list_datasets``. Writes into ``dest_dir`` (a temp dir by default).
    """
    out_dir = Path(dest_dir).expanduser() if dest_dir else Path(tempfile.mkdtemp(prefix="viva-mcp-ds-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    with _session() as s:
        path = s.download_dataset(dataset_id, out_dir)
    p = Path(path)
    return {"dataset_id": dataset_id, "path": str(p), "bytes": p.stat().st_size if p.exists() else None}


@mcp.tool
def catalog() -> dict:
    """The registry: every entry with its curation level and the environments that provide its classes.

    This is the authoritative view of what the service can run — read it before authoring a document
    to see which process/step classes are available and where.
    """
    with _session() as s:
        return {"catalog": _jsonable(s.catalog())}


@mcp.tool
def list_environments() -> dict:
    """The environments documents run in, with what their interface manifests hold.

    A submitted document's environment is inferred from its process classes; this lists the choices.
    """
    with _session() as s:
        return {"environments": _jsonable(s.environments())}


@mcp.tool
def list_steps() -> dict:
    """List the process-bigraph Steps registered on the service (the /core steps catalog; see also list_processes)."""
    with _session() as s:
        return {"steps": _jsonable(s.steps())}


def main() -> None:
    """Entry point.

    Serves over **stdio** by default — the standard local MCP transport the viva
    plugin bundles for Claude Code / Cowork. Pass ``--transport http`` (or set
    ``VIVA_MCP_TRANSPORT=http``) for the hosted path (RFC-0009 P3) that claude.ai
    Chat and other remote MCP clients connect to over a fixed ``https://`` URL.

    Auth is per-request first: over the HTTP transports a client's own
    ``Authorization: Bearer <token>`` header identifies it to compose-api (so one
    hosted deployment serves many users), falling back to ``COMPOSE_API_TOKEN`` from
    the environment (stdio / single-identity local use), else anonymous public runs.
    """
    import argparse

    parser = argparse.ArgumentParser(
        prog="viva-mcp",
        description="MCP server fronting compose-api (run/status/fetch/catalog).",
    )
    parser.add_argument(
        "--transport",
        default=os.getenv("VIVA_MCP_TRANSPORT", "stdio"),
        choices=["stdio", "http", "streamable-http", "sse"],
        help="MCP transport (default: stdio; env VIVA_MCP_TRANSPORT).",
    )
    parser.add_argument(
        "--host",
        default=os.getenv("VIVA_MCP_HOST", "127.0.0.1"),
        help="Bind host for http transports (env VIVA_MCP_HOST; 0.0.0.0 to serve externally).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("VIVA_MCP_PORT") or os.getenv("PORT") or "8000"),
        help="Bind port for http transports (env VIVA_MCP_PORT or PORT; default 8000).",
    )
    parser.add_argument(
        "--path",
        default=os.getenv("VIVA_MCP_PATH", "/mcp"),
        help="URL path for http transports (env VIVA_MCP_PATH; default /mcp).",
    )
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port, path=args.path)


if __name__ == "__main__":
    main()
