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
        "whoami",
        "list_simulators",
        "list_processes",
        "run_simulation",
        "simulation_status",
        "fetch_results",
        "list_simulations",
        "cancel_simulation",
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
