"""viva-mcp — an MCP server that fronts compose-api.

Exposes the compose-api cosimulation service (run / status / fetch / catalog) as
MCP tools, so any MCP client — a chat session, Claude Science, or Claude Code —
can run process-bigraph composites without a local Workbench server.

See RFC-0009 in vivarium-collective/viva-superpowers for the design.
"""

from importlib.metadata import PackageNotFoundError, version as _version

try:
    # Single source of truth: the installed distribution's version (pyproject).
    # Deriving it here keeps __version__ from drifting out of step with pyproject.
    __version__ = _version("viva-mcp")
except PackageNotFoundError:  # running from a source tree with no installed dist
    __version__ = "0.0.0+unknown"

from viva_mcp.server import mcp

__all__ = ["mcp", "__version__"]
