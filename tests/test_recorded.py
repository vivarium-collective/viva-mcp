"""The optional recorded provider is feature-gated and fails closed.

Registration is gated on an operator having configured a public recorded
snapshot (VIVA_MCP_PUBLIC_RECORDED_WORKSPACE). With the feature off, viva-mcp's
surface is exactly its compose-api tools — it advertises no study / investigation
/ discovery tools (see tests/test_server.py). The tool definitions and the
readers themselves live in viva-core (viva_core.recorded_mcp /
viva_core.recorded_investigation); this adapter only supplies the host wiring.
"""
import asyncio
import json
import os
import subprocess
import sys

import pytest
from fastmcp import Client, FastMCP
from viva_mcp import recorded, server


def test_unconfigured_registers_no_recorded_tools(monkeypatch):
    # The server was imported with the feature off, so none of the recorded
    # tools reach the surface and orient reports the feature unavailable.
    monkeypatch.delenv(recorded.ENV, raising=False)
    assert not recorded.configured()

    async def check():
        async with Client(server.mcp) as c:
            names = {t.name for t in await c.list_tools()}
            assert not ({"list_investigations", "investigation_detail", "list_studies",
                         "study_detail", "study_results", "discovery_status",
                         "list_recorded_runs", "fetch_recorded_results",
                         "visualize_recorded_run"} & names)
            answer = (await c.call_tool("orient", {})).data
            assert not answer["recorded_investigations_available"]
            assert answer["capabilities"]["compose_submission"]

    asyncio.run(check())


def _recorded_archive(root):
    """A minimal operator-approved recorded snapshot (marker files only)."""
    (root / "workspace.yaml").write_text("name: archive\nrecorded_snapshot: true\n")
    (root / "recorded-import.json").write_text(json.dumps({"format": "viva-recorded-investigation/v1"}))
    (root / "investigations").mkdir()
    (root / "studies").mkdir()
    return root


def test_configured_surfaces_the_shared_recorded_tools(tmp_path, monkeypatch):
    monkeypatch.setenv(recorded.ENV, str(_recorded_archive(tmp_path)))
    assert recorded.configured()
    # Gated on configuration: a freshly built host registers the viva-core tools.
    funcs = recorded.register_recorded_tools(FastMCP("test"))
    names = {f.__name__ for f in funcs}
    assert {"list_investigations", "investigation_detail", "list_studies",
            "study_detail", "study_results", "discovery_status",
            "list_recorded_runs", "fetch_recorded_results",
            "visualize_recorded_run"} <= names


def test_reject_live_workspace(tmp_path, monkeypatch):
    (tmp_path / "workspace.yaml").write_text("name: private-workspace\n")
    (tmp_path / "recorded-import.json").write_text("{}")
    monkeypatch.setenv(recorded.ENV, str(tmp_path))
    with pytest.raises(Exception, match="Only explicitly imported"):
        recorded._workspace()


#: Imports the server in a fresh interpreter, because registration happens at import.
_PROBE = """
import asyncio, json, sys
if sys.argv[1] == "absent":
    sys.modules["viva_core"] = None
from fastmcp import Client
from viva_mcp import server

async def main():
    async with Client(server.mcp) as c:
        names = [t.name for t in await c.list_tools()]
        print(json.dumps({"names": names, "orient": (await c.call_tool("orient", {})).data}))

asyncio.run(main())
"""


def _probe(viva_core, snapshot, **env_extra):
    env = {k: v for k, v in os.environ.items() if k != recorded.ENV}
    if snapshot:
        env[recorded.ENV] = str(snapshot)
    done = subprocess.run([sys.executable, "-c", _PROBE, viva_core], env=env | env_extra,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout), done.stderr


@pytest.mark.parametrize("viva_core", ["absent", "too old"])
@pytest.mark.parametrize("snapshot_configured", [False, True])
def test_the_server_works_without_a_usable_viva_core(tmp_path, viva_core, snapshot_configured):
    env = {}
    if viva_core == "too old":
        # A release before 0.0.20 has the package but none of the modules used here.
        package = tmp_path / "old" / "viva_core"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("")
        env["PYTHONPATH"] = str(package.parent)
    (tmp_path / "snapshot").mkdir()
    snapshot = _recorded_archive(tmp_path / "snapshot") if snapshot_configured else None
    answer, stderr = _probe(viva_core, snapshot, **env)
    assert "list_investigations" not in answer["names"]
    assert "run_simulation" in answer["orient"]["tools"]
    assert not answer["orient"]["recorded_investigations_available"]
    assert "capabilities" not in answer["orient"]
    # An operator who configured a snapshot is told why its tools are missing.
    assert ("viva-mcp[recorded]" in stderr) == snapshot_configured


def test_a_configured_server_registers_the_recorded_tools(tmp_path):
    answer, _ = _probe("installed", _recorded_archive(tmp_path))
    assert {"list_investigations", "visualize_recorded_run"} <= set(answer["names"])
    assert answer["orient"]["recorded_investigations_available"]
    assert answer["orient"]["capabilities"]["recorded_readback"]
