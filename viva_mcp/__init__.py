"""viva-mcp — an MCP server that fronts compose-api.

Exposes the compose-api cosimulation service (run / status / fetch / catalog) as
MCP tools, so any MCP client — a chat session, Claude Science, or Claude Code —
can run process-bigraph composites without a local Workbench server.

See RFC-0009 in vivarium-collective/viva-superpowers for the design.
"""

__version__ = "0.1.0"

from viva_mcp.server import mcp

__all__ = ["mcp", "__version__"]
