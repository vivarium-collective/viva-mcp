"""Unit tests for the viva-mcp server — no network.

Tools are exercised through FastMCP's in-memory client with ``_session`` monkey-
patched to a fake, so these run anywhere without reaching compose-api.
"""
from __future__ import annotations

import datetime as dt
import enum
import json

import pytest
from fastmcp import Client

from viva_mcp import server


# ---- pure helpers -----------------------------------------------------------

class _Color(enum.Enum):
    RED = "red"


def test_jsonable_scalars_and_containers():
    assert server._jsonable({"a": [1, 2.0, "x", True, None]}) == {"a": [1, 2.0, "x", True, None]}


def test_jsonable_enum_datetime_bytes():
    assert server._jsonable(_Color.RED) == "red"
    assert server._jsonable(dt.date(2026, 12, 5)) == "2026-12-05"
    assert server._jsonable(b"abcd") == {"_bytes": 4}


def test_jsonable_to_dict_object():
    class HasToDict:
        def to_dict(self):
            return {"k": 1}

    assert server._jsonable(HasToDict()) == {"k": 1}


def test_jsonable_is_always_json_serializable():
    class Weird:
        pass

    json.dumps(server._jsonable({"obj": Weird(), "n": 3}))  # must not raise


def test_id_of_prefers_simulation_id():
    class Exp:
        simulation_id = 42
        id = 7

    assert server._id_of(Exp()) == 42

    class NoId:
        pass

    assert server._id_of(NoId()) is None


def test_id_of_reads_compose_api_simulation_database_id():
    # compose-api's SimulationExperiment exposes the run id as
    # ``simulation_database_id`` (not ``simulation_id``); it must be found, and
    # ``simulator_database_id`` (the simulator, not the run) must not win.
    class SimulationExperiment:
        simulation_database_id = 14355
        simulator_database_id = 311

    assert server._id_of(SimulationExperiment()) == 14355


# ---- tool wiring via in-memory client --------------------------------------

class _FakeSession:
    """Context-manager stand-in for ComposeSession."""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def simulators(self):
        class S:
            def to_dict(self):
                return {"simulators": ["copasi", "tellurium"]}

        return S()

    def status(self, simulation_id):
        return {"status": "completed", "id": simulation_id}

    # --- P2 ---
    def simulation(self, simulation_id):
        return {"simulation_id": simulation_id, "n_events": 3, "n_datasets": 1}

    def events(self, simulation_id, *, after=None, limit=200, level=None, event=None):
        return {"events": [{"event": "start"}], "next_cursor": None, "after": after, "level": level}

    def catalog(self):
        return [{"entry": "viva_cobra.processes.fba.FBAStep", "level": "tested"}]

    def steps(self):
        return [{"name": "RAMEmitter"}]


@pytest.fixture(autouse=True)
def _patch_session(monkeypatch):
    monkeypatch.setattr(server, "_session", lambda: _FakeSession())


async def _call(name, args=None):
    async with Client(server.mcp) as c:
        return await c.call_tool(name, args or {})


@pytest.mark.asyncio
async def test_all_expected_tools_registered():
    async with Client(server.mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert {
        # P1
        "whoami",
        "list_simulators",
        "list_processes",
        "run_simulation",
        "simulation_status",
        "fetch_results",
        "list_simulations",
        "cancel_simulation",
        # P2
        "simulation_detail",
        "simulation_events",
        "simulation_trace",
        "list_datasets",
        "fetch_dataset",
        "catalog",
        "list_environments",
        "list_steps",
    } <= names


@pytest.mark.asyncio
async def test_list_simulators_tool():
    res = await _call("list_simulators")
    assert res.data == {"simulators": {"simulators": ["copasi", "tellurium"]}}


@pytest.mark.asyncio
async def test_simulation_status_tool():
    res = await _call("simulation_status", {"simulation_id": 99})
    assert res.data["simulation_id"] == 99
    assert res.data["status"] == {"status": "completed", "id": 99}


@pytest.mark.asyncio
async def test_run_simulation_missing_document_errors():
    with pytest.raises(Exception):
        await _call("run_simulation", {"document_path": "/no/such/file.json"})


@pytest.mark.asyncio
async def test_catalog_tool():
    res = await _call("catalog")
    assert res.data["catalog"] == [{"entry": "viva_cobra.processes.fba.FBAStep", "level": "tested"}]


@pytest.mark.asyncio
async def test_simulation_events_tool_passes_filters():
    res = await _call("simulation_events", {"simulation_id": 7, "after": 5, "level": "error"})
    assert res.data["simulation_id"] == 7
    assert res.data["events"]["after"] == 5
    assert res.data["events"]["level"] == "error"


# --- transport selection (RFC-0009 P3) -------------------------------------

def _record_run(monkeypatch):
    calls = {}
    monkeypatch.setattr(server.mcp, "run", lambda **kw: calls.setdefault("kw", kw))
    return calls


def test_main_defaults_to_stdio(monkeypatch):
    calls = _record_run(monkeypatch)
    monkeypatch.delenv("VIVA_MCP_TRANSPORT", raising=False)
    monkeypatch.setattr("sys.argv", ["viva-mcp"])
    server.main()
    assert calls["kw"] == {}  # mcp.run() with no transport = stdio


def test_main_http_transport_from_flags(monkeypatch):
    calls = _record_run(monkeypatch)
    monkeypatch.delenv("VIVA_MCP_TRANSPORT", raising=False)
    monkeypatch.setattr(
        "sys.argv",
        ["viva-mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "9000", "--path", "/x"],
    )
    server.main()
    assert calls["kw"] == {"transport": "http", "host": "0.0.0.0", "port": 9000, "path": "/x"}


def test_main_http_transport_from_env(monkeypatch):
    calls = _record_run(monkeypatch)
    monkeypatch.setenv("VIVA_MCP_TRANSPORT", "http")
    monkeypatch.setenv("VIVA_MCP_PORT", "7070")
    monkeypatch.setattr("sys.argv", ["viva-mcp"])
    server.main()
    assert calls["kw"]["transport"] == "http"
    assert calls["kw"]["port"] == 7070


# --- per-request token passthrough (RFC-0009 P3) ---------------------------

# autouse _patch_session swaps server._session per-test; keep the real one to
# exercise its actual token-resolution precedence.
_REAL_SESSION = server._session

def _patch_headers(monkeypatch, headers):
    """Stand in for FastMCP's request-header accessor (what a live HTTP request
    would expose); an empty dict models stdio / no active request."""
    import fastmcp.server.dependencies as deps
    monkeypatch.setattr(deps, "get_http_headers", lambda **kw: dict(headers))


def test_token_from_request_none_without_http(monkeypatch):
    _patch_headers(monkeypatch, {})
    assert server._token_from_request() is None


def test_token_from_request_strips_bearer(monkeypatch):
    _patch_headers(monkeypatch, {"authorization": "Bearer abc.def"})
    assert server._token_from_request() == "abc.def"


def test_token_from_request_accepts_raw_token(monkeypatch):
    _patch_headers(monkeypatch, {"authorization": "rawtoken123"})
    assert server._token_from_request() == "rawtoken123"


def _record_session_token(monkeypatch):
    captured = {}

    def _fake_ctor(*, base_url, token):
        captured["base_url"] = base_url
        captured["token"] = token
        return _FakeSession()

    monkeypatch.setattr(server, "ComposeSession", _fake_ctor)
    return captured


def test_session_prefers_request_token_over_env(monkeypatch):
    monkeypatch.setenv("COMPOSE_API_TOKEN", "env-token")
    monkeypatch.setattr(server, "_token_from_request", lambda: "req-token")
    captured = _record_session_token(monkeypatch)
    _REAL_SESSION()
    assert captured["token"] == "req-token"


def test_session_falls_back_to_env_token(monkeypatch):
    monkeypatch.setenv("COMPOSE_API_TOKEN", "env-token")
    monkeypatch.setattr(server, "_token_from_request", lambda: None)
    captured = _record_session_token(monkeypatch)
    _REAL_SESSION()
    assert captured["token"] == "env-token"


def test_session_anonymous_when_no_token(monkeypatch):
    monkeypatch.delenv("COMPOSE_API_TOKEN", raising=False)
    monkeypatch.setattr(server, "_token_from_request", lambda: None)
    captured = _record_session_token(monkeypatch)
    _REAL_SESSION()
    assert captured["token"] is None
