"""Thin hosted adapter for viva-core's optional recorded-workspace tools.

Only an operator-approved snapshot can be exposed; no caller-supplied root.
No Workbench import or hosted execution bypass.
"""
from __future__ import annotations
import importlib.util
import os
from pathlib import Path
from fastmcp.apps import AppConfig
from fastmcp.exceptions import ToolError
from viva_mcp import viz

ENV = "VIVA_MCP_PUBLIC_RECORDED_WORKSPACE"


def installed():
    """Whether a viva-core that can serve ``viva-mcp[recorded]`` is here. One older than the extra
    asks for may already be in the environment; it lacks these modules and counts as absent."""
    try:
        return importlib.util.find_spec("viva_core.connector_capabilities") is not None
    except ModuleNotFoundError:  # no viva_core at all
        return False


def _workspace():
    from viva_core.recorded_investigation import RecordedWorkspace
    value = os.environ.get(ENV)
    if not value:
        raise ToolError("No public recorded investigation is configured on this server.")
    try:
        return RecordedWorkspace(Path(value))
    except (ValueError, OSError) as exc:
        raise ToolError(str(exc)) from exc


def configured():
    try:
        _workspace()
        return True
    except (ToolError, ImportError):
        return False


def _render(result):
    fields=result.get("fields",{})
    if len(fields)!=1:
        return {"run_id":result["run_id"],"fields":list(fields),
                "note":"Select exactly one recorded field by full path." if fields else result.get("note")}
    name, info=next(iter(fields.items()))
    ny,nx=info["shape"]
    return viz.build_payload(info["grids"],nx=nx,ny=ny,field=name,source=result["run_id"],
        demo=False,times=info["times"],note=result["note"])


def register_recorded_tools(mcp):
    from viva_core.recorded_mcp import register_recorded_tools as register
    return register(mcp, _workspace, app=AppConfig(resource_uri=viz.FLIPBOOK_URI), render=_render)
