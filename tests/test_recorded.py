"""The optional provider fails closed and uses the existing MCP App metadata."""
import asyncio
import pytest
from fastmcp import Client
from viva_mcp import recorded, server


def test_unconfigured(monkeypatch):
    monkeypatch.delenv(recorded.ENV, raising=False)
    assert not recorded.configured()
    async def check():
        async with Client(server.mcp) as c:
            tools = {t.name:t for t in await c.list_tools()}
            assert "visualize_recorded_run" in tools
            assert tools["visualize_recorded_run"].meta["ui"]["resourceUri"]=="ui://viva-viz/flipbook.html"
            assert not (await c.call_tool("orient",{})).data["recorded_investigations_available"]
            with pytest.raises(Exception,match="No public recorded investigation|Install viva-mcp"):
                await c.call_tool("list_investigations",{})
    asyncio.run(check())


def test_reject_live_workspace(tmp_path,monkeypatch):
    (tmp_path/"workspace.yaml").write_text("name: private-workspace\n")
    (tmp_path/"recorded-import.json").write_text("{}")
    monkeypatch.setenv(recorded.ENV,str(tmp_path))
    with pytest.raises(Exception,match="Only explicitly imported"):
        recorded._workspace()
