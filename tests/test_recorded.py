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
            assert not (await c.call_tool("orient", {})).data["recorded_investigations_available"]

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
