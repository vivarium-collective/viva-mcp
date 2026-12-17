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
    # main() over stdio lets a server act as the stored compose-api login; a login seen by one test must not
    # make the next one fail closed.
    monkeypatch.setattr(server, "_LOCAL_LOGIN", False)
    monkeypatch.setattr(server, "_LOGIN_SEEN", False)
    # Hosted main() quiets httpx/httpcore; restore their levels so later tests see the defaults.
    for name in ("httpx", "httpcore"):
        log = logging.getLogger(name)
        monkeypatch.setattr(log, "level", log.level)


@pytest.fixture(autouse=True)
def _no_real_credential_store(monkeypatch, tmp_path):
    """No test may read the OS keychain: the client opens it through ``open_persistent_store`` unless a test
    injects a store (``open_store=``, tests/test_login.py), so make the unguarded path fail loudly."""
    from compose_api_client.auth import storage

    def refuse(*args, **kwargs):
        raise AssertionError("a test reached the real credential store: inject one with open_store=")

    monkeypatch.setattr(storage, "open_persistent_store", refuse)
    # The client also keeps session state in files under the home directory; a test that signs out must never
    # reach the developer's own, which would end their login.
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "home" / "state"))
