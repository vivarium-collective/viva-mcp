import logging

import pytest

from viva_mcp import server


@pytest.fixture(autouse=True)
def _isolate_hosted_state(monkeypatch):
    """Keep hosted mode, sign-in and the server's middleware from leaking between tests.

    ``main()`` turns hosted mode on with ``os.environ.setdefault`` and installs middleware on the
    module's one ``mcp``; setting the variable here first makes monkeypatch restore it afterwards,
    and the middleware list is swapped for a copy that is restored too.
    """
    monkeypatch.setenv("VIVA_MCP_HOSTED", "0")
    monkeypatch.delenv("VIVA_MCP_AUTH", raising=False)  # each test that serves over HTTP chooses
    monkeypatch.setattr(server.mcp, "middleware", list(server.mcp.middleware))
    monkeypatch.setattr(server.mcp, "auth", server.mcp.auth)  # main() may install sign-in
    # Hosted main() quiets httpx/httpcore; restore their levels so later tests see the defaults.
    for name in ("httpx", "httpcore"):
        log = logging.getLogger(name)
        monkeypatch.setattr(log, "level", log.level)
