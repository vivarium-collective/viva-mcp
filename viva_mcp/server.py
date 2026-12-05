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


def _session() -> ComposeSession:
    """A compose-api session configured from the environment."""
    return ComposeSession(
        base_url=os.getenv("COMPOSE_API_URL", DEFAULT_URL),
        token=os.getenv("COMPOSE_API_TOKEN") or None,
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


def main() -> None:
    """Entry point: serve over stdio (the default MCP transport)."""
    mcp.run()


if __name__ == "__main__":
    main()
