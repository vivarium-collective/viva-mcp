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

    tokens = None  # like ComposeSession.tokens: None means no credential source (anonymous)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def simulators(self):
        class S:
            def to_dict(self):
                # compose-api's real shape (/core/simulator/list): container versions, no names
                return {"versions": [{"container_def_hash": "44b286ce", "database_id": 1, "packages": None}],
                        "timestamp": "2026-12-15T16:00:00"}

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


@pytest.fixture(autouse=True)
def _patch_session(monkeypatch):
    monkeypatch.setattr(server, "_session", lambda: _FakeSession())


async def _call(name, args=None):
    async with Client(server.mcp) as c:
        return await c.call_tool(name, args or {})


@pytest.mark.asyncio
async def test_all_expected_tools_registered():
    """Falsifies: a tool is missing, or one is registered that shouldn't be (list_processes and list_steps,
    which read compose-api's deprecated /core class lists, were removed; an exact match keeps them out)."""
    async with Client(server.mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert {
        # orientation
        "orient",
        # P1
        "whoami",
        "list_simulators",
        "run_simulation",
        "simulation_status",
        "fetch_results",
        "read_results_table",
        "list_simulations",
        "cancel_simulation",
        "change_simulation_visibility",
        # P2
        "simulation_detail",
        "simulation_events",
        "simulation_trace",
        "list_datasets",
        "fetch_dataset",
        "catalog",
        "list_environments",
        "environment_manifest",
        # curated public models (runnable without an account)
        "search_biosimulations",
        "run_biosimulations_project",
        "search_biomodels",
        "run_biomodel",
        # interactive visualization (MCP Apps)
        "visualize_run",
    } == names


async def test_every_tool_says_whether_it_changes_anything():
    """Falsifies: a tool reaches clients without annotations, so they can't tell a read from a run
    (one merge already left ``read_results_table`` without them)."""
    async with Client(server.mcp) as c:
        tools = await c.list_tools()
    missing = [t.name for t in tools if t.annotations is None or t.annotations.readOnlyHint is None]
    assert missing == []


@pytest.mark.asyncio
async def test_orient_tool_returns_playbook_and_honest_tool_map():
    res = await _call("orient")
    data = res.data
    assert data["connector"] == "viva-mcp"
    assert data["backend"] == "compose-api"
    # The playbook is exactly the server's instructions (same text on both surfaces).
    assert data["playbook"] == server.INSTRUCTIONS
    assert server.mcp.instructions == server.INSTRUCTIONS
    # The tools map is built from the real registered tools: it lists itself and the core tools,
    # each with a non-empty one-line purpose, and nothing viva-mcp does not actually have.
    tools = data["tools"]
    for name in ("orient", "whoami", "run_simulation", "fetch_results", "simulation_status",
                 "run_biomodel", "search_biosimulations"):
        assert name in tools, name
        assert tools[name] and "\n" not in tools[name]
    # Honest about compose-api's scope — no study/investigation/discovery tools.
    assert not any(k in tools for k in ("list_studies", "run_study", "discovery_next"))


@pytest.mark.asyncio
async def test_tools_tuple_is_exactly_the_registered_tools():
    """Falsifies: a registered tool is missing from ``_TOOLS``, so ``orient`` never tells the caller
    it exists (read_results_table was, before review), or ``_TOOLS`` names a tool that isn't served."""
    async with Client(server.mcp) as c:
        registered = {t.name for t in await c.list_tools()}
    assert {fn.__name__ for fn in server._TOOLS} == registered


def test_instructions_mention_core_flow_and_token():
    text = server.INSTRUCTIONS
    for phrase in ("compose-api", "run_simulation", "simulation_status", "fetch_results", "read_results_table",
                   "COMPOSE_API_TOKEN", "viva-local"):
        assert phrase in text, phrase


@pytest.mark.asyncio
async def test_list_simulators_tool():
    res = await _call("list_simulators")
    assert res.data == {"simulators": {"versions": [{"container_def_hash": "44b286ce", "database_id": 1,
                                                     "packages": None}],
                                       "timestamp": "2026-12-15T16:00:00"}}


@pytest.mark.asyncio
async def test_simulation_status_tool():
    res = await _call("simulation_status", {"simulation_id": 99})
    assert res.data["simulation_id"] == 99
    assert res.data["status"] == {"status": "completed", "id": 99}


@pytest.mark.asyncio
async def test_run_simulation_missing_document_errors():
    with pytest.raises(Exception, match="document not found"):  # not the anonymous-run refusal, which is a different error
        await _call("run_simulation", {"document_path": "/no/such/file.json"})


def _rejecting_session(monkeypatch, error):
    """A session whose ``simulators()`` fails with ``error``, a real compose-api client exception."""

    class Rejecting(_FakeSession):
        def simulators(self):
            raise error

    monkeypatch.setattr(server, "_session", lambda: Rejecting())


def _bad_request(detail, api_message=None):
    from compose_api_client.ext import BadRequest

    error = BadRequest(400, detail, "the API rejected the request as invalid (HTTP 400 from POST /simulation/run)")
    error.api_message = api_message
    return error


@pytest.mark.asyncio
async def test_rejection_reports_compose_api_violations(monkeypatch):
    # Live 2026-12-07: a composite naming a class its environment lacks came back as a bare
    # "rejected the request as invalid (HTTP 400)"; the reason was dropped.
    violation = {"address": "local:viva_basic_processes.time_series.TimeSeriesStep",
                 "reason": "not among the classes mash-0a364f43c1 provides"}
    _rejecting_session(monkeypatch, _bad_request(
        {"message": "the composite names processes this service will not run", "violations": [violation] * 7}))
    with pytest.raises(Exception) as info:
        await _call("list_simulators")
    text = str(info.value)
    assert "HTTP 400" in text
    assert "the composite names processes this service will not run" in text
    assert "not among the classes mash-0a364f43c1 provides" in text
    assert text.count("TimeSeriesStep") == 5  # capped, as compose-api's CLI caps them


@pytest.mark.asyncio
async def test_rejection_reports_compose_api_message(monkeypatch):
    _rejecting_session(monkeypatch, _bad_request("unsupported file type .txt", api_message="unsupported file type .txt"))
    with pytest.raises(Exception) as info:
        await _call("list_simulators")
    assert "- unsupported file type .txt" in str(info.value)


@pytest.mark.asyncio
async def test_rejection_never_shows_other_response_text(monkeypatch):
    # A proxy's page (not compose-api's own detail) must not reach the caller.
    _rejecting_session(monkeypatch, _bad_request("<html>nginx 400 secret-ish page</html>"))
    with pytest.raises(Exception) as info:
        await _call("list_simulators")
    assert "HTTP 400" in str(info.value)
    assert "nginx" not in str(info.value)


def test_rejection_lines_escape_control_characters():
    lines = server._rejection_lines(_bad_request({"message": "bad\x1b[31m", "violations": ["x" * 900]}))
    assert lines[0] == "bad\\x1b[31m"
    assert len(lines[1]) == server._MAX_REJECTION_CHARS and lines[1].endswith("…")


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
    monkeypatch.setenv("VIVA_MCP_AUTH", "none")
    monkeypatch.delenv("VIVA_MCP_TRANSPORT", raising=False)
    monkeypatch.setattr(
        "sys.argv",
        ["viva-mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "9000", "--path", "/x"],
    )
    server.main()
    middleware = calls["kw"].pop("middleware")
    assert calls["kw"] == {"transport": "http", "host": "0.0.0.0", "port": 9000, "path": "/x"}
    assert [m.cls for m in middleware] == [server._BearerOnly]  # no sign-in: the header check is on


def test_main_http_transport_from_env(monkeypatch):
    calls = _record_run(monkeypatch)
    monkeypatch.setenv("VIVA_MCP_AUTH", "none")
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


@pytest.mark.parametrize("header", [
    "rawtoken123",  # no scheme
    "Basic dXNlcjpwYXNz",  # another kind of credential
    "Bearer",  # no token
    "Bearer a b",  # two tokens
    "Bearer abc,def",  # a character a bearer token can't hold
    "Bearer " + "a" * (server.MAX_BEARER_LENGTH + 1),  # too long
    "Bearer abc\xa0",  # whitespace that isn't HTTP's (a server passes latin-1 bytes through)
    "\x85Bearer abc",
])
def test_token_from_request_takes_only_a_bearer_token(monkeypatch, header):
    """Falsifies: something other than one well-formed bearer token is sent on to compose-api."""
    _patch_headers(monkeypatch, {"authorization": header})
    assert server._token_from_request() is None


def test_bearer_scheme_is_case_insensitive_and_any_length_up_to_the_cap(monkeypatch):
    longest = "a" * server.MAX_BEARER_LENGTH
    _patch_headers(monkeypatch, {"authorization": f"bearer  {longest}"})
    assert server._token_from_request() == longest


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


def test_reach_hint_names_host_and_offline_fallback(monkeypatch):
    # stdio (non-hosted): a blocked host should get actionable guidance — the
    # host to allow-list and the viva-local offline fallback (the Claude
    # cloud-session dead-end this fixes).
    monkeypatch.setattr(server, "_hosted", lambda: False)
    monkeypatch.setattr(server, "_public_url", lambda: "https://compose.cam.uchc.edu")
    msg = server._reach_hint("Connection refused")
    assert "compose.cam.uchc.edu" in msg
    assert "Capabilities" in msg
    assert "viva-local" in msg


def test_reach_hint_hosted_does_not_suggest_client_allowlist(monkeypatch):
    # hosted: the caller doesn't control our network, so don't tell them to
    # allow-list a host — just name what we couldn't reach.
    monkeypatch.setattr(server, "_hosted", lambda: True)
    monkeypatch.setattr(server, "_public_url", lambda: "https://compose.cam.uchc.edu")
    msg = server._reach_hint("Connection refused")
    assert "compose.cam.uchc.edu" in msg
    assert "Capabilities" not in msg


async def test_every_tool_that_can_start_a_public_run_says_to_ask_the_user_first():
    """Falsifies: a tool that can start a run anyone may read (a ``public`` or ``visibility`` argument) gives
    Claude no instruction to get the user's agreement. Covers tools added later."""
    async with Client(server.mcp) as c:
        tools = await c.list_tools()
    able = [t for t in tools if {"public", "visibility"} & set(t.inputSchema.get("properties", {}))]
    assert {t.name for t in able} >= {"run_simulation", "run_biomodel", "run_biosimulations_project"}
    for tool in able:
        assert "ask the user" in " ".join(tool.description.lower().split()), tool.name
    assert "ask before passing public=true" in " ".join(server.INSTRUCTIONS.lower().split())
    # A published model run without an account is public with no argument at all: asking about arguments is not enough.
    for tool in able:
        if tool.name in {"run_biomodel", "run_biosimulations_project"}:
            assert "public whatever you pass, so ask the user" in " ".join(tool.description.split()), tool.name
    assert "before starting any run" in server.INSTRUCTIONS

