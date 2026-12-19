"""A stdio server acts as the person who ran ``compose-api auth login`` (the ``viva-mcp[login]`` extra).

The compose-api client's own credential code runs for real here: ``signed_in_session`` reads a login out of a
``MemoryCredentialStore`` (the one stand-in for the OS keychain) and sends it over a ``MockTransport`` (the one
stand-in for the network). So each claim is checked on the wire: the ``Authorization`` header and the query
parameters of the requests viva-mcp really sends. What these tests cannot show is the real keychain, a real
Auth0 renewal, or compose-api's answer to the token: ``scripts/live_check.py`` shows those against the real service.
"""
from __future__ import annotations

import functools
import json
import sys
import threading
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from compose_api_client.auth import signed_in
from compose_api_client.auth.models import Identity, SessionRecord
from compose_api_client.auth.storage import MemoryCredentialStore
from compose_api_client.auth.sources import SyncStoredSession
from compose_api_client.ext import AuthError, ComposeSession, StorageError
from compose_api_client.auth.session import AuthSession
from compose_api_client.auth.state import SessionState
from compose_api_client.profiles import load_profile
from fastmcp import Client
from fastmcp.exceptions import ToolError
from fastmcp.utilities.tests import asgi_client
from pydantic import SecretStr

from viva_mcp import server

DOC = '{"state": {"a": {"_type": "process", "address": "local:Example"}}}'
STORED = "stored-login-token"
ENV_TOKEN = "env-var-token"


class Wire:
    """The network between viva-mcp and compose-api: records every request, answers like compose-api would."""

    def __init__(self, monkeypatch, tmp_path):
        self.monkeypatch = monkeypatch
        self.sent: list[httpx.Request] = []
        self.run_status = 400  # what compose-api answers a run: 400 "probe" (refused, so the request is what's checked)
        self.transport = httpx.MockTransport(self._answer)
        self.auth0_requests: list[httpx.Request] = []
        self.auth0_token = (403, {"error": "invalid_grant", "error_description": "Unknown or invalid refresh token."})
        # Auth0 refuses every refresh token, as it does once a login's refresh token has expired or been revoked.
        self.auth0_transport = httpx.MockTransport(self._auth0_refuses)
        # The built-in ``production`` profile: the API a stdio server talks to by default (DEFAULT_URL).
        self.profile = load_profile("production", environ={}, config_path=tmp_path / "config.toml").settings
        assert self.profile.api_base_url == server.DEFAULT_URL
        monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=self.transport))
        monkeypatch.delenv("COMPOSE_API_TOKEN", raising=False)
        monkeypatch.delenv("COMPOSE_API_URL", raising=False)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(request)
        if request.url.path == "/auth/me":
            return httpx.Response(
                200,
                json={
                    "issuer": self.profile.issuer,
                    "subject": "auth0|alex",
                    "audience": [self.profile.auth0_audience],
                    "roles": ["builder"],
                    "scopes": [],
                    "permissions": [],
                },
            )
        if request.url.path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(self.run_status, json={"detail": "probe"})

    def _auth0_refuses(self, request: httpx.Request) -> httpx.Response:
        """The tenant: a real discovery document, and a token endpoint that refuses every refresh token."""
        self.auth0_requests.append(request)
        issuer = self.profile.issuer
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "authorization_endpoint": f"{issuer}authorize",
                    "token_endpoint": f"{issuer}oauth/token",
                    "jwks_uri": f"{issuer}.well-known/jwks.json",
                },
            )
        status, body = self.auth0_token
        return httpx.Response(status, json=body)

    def runs(self) -> list[httpx.Request]:
        return [r for r in self.sent if r.url.path == "/simulation/run"]

    def keychain(self, store: MemoryCredentialStore) -> None:
        """Let the client's ``signed_in_session`` read ``store`` instead of the OS keychain."""
        real = signed_in.signed_in_session
        self.monkeypatch.setattr(
            signed_in,
            "signed_in_session",
            functools.partial(
                real,
                profile=self.profile,
                open_store=lambda _profile: store,
                transport=self.transport,
                auth0_transport=self.auth0_transport,
            ),
        )

    def stored_login(self, *, expires_in: timedelta = timedelta(hours=1)) -> MemoryCredentialStore:
        store = MemoryCredentialStore()
        key = self.profile.binding_key(persistent=True)
        now = datetime.now(UTC)
        store.save(
            key,
            SessionRecord(
                binding_key=key,
                identity=Identity(issuer=self.profile.issuer, subject="auth0|alex"),
                access_token=SecretStr(STORED),
                access_token_expires_at=now + expires_in,
                refresh_token=SecretStr("stored-refresh-token"),
                scopes=("openid", "offline_access"),
                obtained_at=now,
            ),
        )
        return store

    def stdio(self) -> None:
        """What ``main()`` does over stdio: the server may act as the stored login."""
        self.monkeypatch.setattr(server, "_LOCAL_LOGIN", True)


@pytest.fixture
def wire(monkeypatch, tmp_path) -> Wire:
    return Wire(monkeypatch, tmp_path)


async def _run(args: dict | None = None) -> None:
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="probe"):
            await c.call_tool("run_simulation", {"document": DOC, **(args or {})})


async def _whoami() -> dict:
    async with Client(server.mcp) as c:
        return (await c.call_tool("whoami", {})).data


async def test_stdio_acts_as_the_stored_login(wire):
    """Falsifies: a stdio server on a machine with a stored ``compose-api auth login`` still calls compose-api
    anonymously (its runs public, its own runs unreachable); or ``whoami`` misreports the source, or returns
    the token."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    out = await _whoami()
    [me] = [r for r in wire.sent if r.url.path == "/auth/me"]
    assert me.headers["authorization"] == f"Bearer {STORED}"
    assert out["token_source"] == "login"
    assert out["principal"]["subject"] == "auth0|alex"
    assert STORED not in json.dumps(out)


async def test_a_run_as_the_stored_login_names_registry_env(wire):
    """Falsifies: a local run as a signed-in account reaches compose-api with no environment named, where
    compose-api infers one and, for an account, makes and builds a new one for a document nothing covers
    (docs/mcp-and-builds.md): the thing the MCP's users are not to do."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    await _run()
    [request] = wire.runs()
    assert request.url.params.get("environment") == "registry_env"
    assert request.headers["authorization"] == f"Bearer {STORED}"


@pytest.mark.parametrize(
    ("args", "environment", "simulator"),
    [({"environment": "mash-034e5f30bb"}, "mash-034e5f30bb", None), ({"simulator": "viva-biogears"}, None, "viva-biogears")],
    ids=["environment-named", "simulator-named"],
)
async def test_the_default_environment_never_replaces_or_joins_what_was_named(wire, args, environment, simulator):
    """Falsifies: the default environment replaces a named one, or is added beside ``simulator`` (which
    compose-api refuses as a disagreement), for a caller acting as the stored login."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    await _run(args)
    [request] = wire.runs()
    assert request.url.params.get("environment") == environment
    assert request.url.params.get("simulator") == simulator


async def test_a_profile_that_can_sign_in_is_not_a_stored_login(wire):
    """Falsifies: a machine with the extra installed but no ``compose-api auth login`` is taken for a signed-in
    one (the client hands back a credential source for any profile that can sign in, stored login or not),
    so ``whoami`` says "login" and runs name registry_env for a caller who is in fact anonymous."""
    wire.keychain(MemoryCredentialStore())  # nothing stored
    wire.stdio()
    out = await _whoami()
    await _run({"public": True})  # anonymous on purpose: without it the run is refused
    [request] = wire.runs()
    assert out["token_source"] == "anonymous"
    assert out["principal"] is None
    assert "compose-api auth login" in out["hint"]
    assert "authorization" not in request.headers
    assert "environment" not in request.url.params  # anonymous local runs stay as they were


async def test_a_run_with_no_account_is_refused_before_anything_is_sent_unless_it_opts_in(wire):
    """Falsifies: the anonymous-run refusal (security audit, step 4) is skipped for a real session that has no
    stored login: a stdio server with the extra installed and nothing stored would make the run public without
    the caller asking. The stored-login cases above (``_run()`` with no opt-in) are the other half: a person
    with a login is not refused."""
    wire.keychain(MemoryCredentialStore())  # nothing stored
    wire.stdio()
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="ANONYMOUS and its results PUBLIC") as refused:
            await c.call_tool("run_simulation", {"document": DOC})
    assert "compose-api auth login" in str(refused.value)  # says how to run as yourself
    assert wire.runs() == []  # nothing reached compose-api


@pytest.mark.parametrize("stdio_login", [True, False], ids=["extra-and-login-stored", "plain-stdio"])
async def test_the_environment_token_wins_and_a_run_with_it_names_registry_env(wire, monkeypatch, stdio_login):
    """Falsifies: a stored login overrides an explicit ``COMPOSE_API_TOKEN``; or a run on that token, with no
    login involved at all, is left to compose-api's inference of an environment."""
    wire.keychain(wire.stored_login())
    if stdio_login:
        wire.stdio()
    monkeypatch.setenv("COMPOSE_API_TOKEN", ENV_TOKEN)
    out = await _whoami()
    await _run()
    [request] = wire.runs()
    assert out["token_source"] == "env"
    assert request.headers["authorization"] == f"Bearer {ENV_TOKEN}"
    assert request.url.params.get("environment") == "registry_env"


async def test_a_hosted_server_never_acts_as_a_stored_login(wire, monkeypatch):
    """Falsifies: a server serving others (hosted mode) sends a stored login's token for callers who sent
    none, even if the transport flag were set: anyone who can reach the port would act as that person."""
    wire.keychain(wire.stored_login())
    wire.stdio()  # the flag alone must not be enough
    monkeypatch.setenv("VIVA_MCP_HOSTED", "1")
    async with asgi_client(server.mcp) as c:
        out = (await c.call_tool("whoami", {})).data
    assert out["token_source"] == "anonymous"
    assert [r for r in wire.sent if "authorization" in r.headers] == []


@pytest.mark.parametrize(
    ("transport", "enabled"), [("stdio", True), ("http", False)], ids=["stdio-enables", "http-does-not"]
)
def test_only_stdio_enables_the_stored_login(monkeypatch, transport, enabled):
    """Falsifies: ``main()`` lets the stored login be used over HTTP (or fails to over stdio), where the
    login's owner is not the only one who can send a request."""
    monkeypatch.delenv("VIVA_MCP_HOSTED")
    monkeypatch.setenv("VIVA_MCP_AUTH", "none")
    monkeypatch.setattr(server.mcp, "run", lambda **kw: None)
    monkeypatch.setattr("sys.argv", ["viva-mcp", "--transport", transport])
    server.main()
    assert server._LOCAL_LOGIN is enabled


async def test_without_the_extra_the_server_is_anonymous_and_says_how_to_fix_it(wire, monkeypatch):
    """Falsifies: a stdio server installed without ``viva-mcp[login]`` crashes on the missing client
    extras, or is silent about why it is anonymous."""
    monkeypatch.setitem(sys.modules, "compose_api_client.auth.signed_in", None)  # import raises ImportError
    wire.stdio()
    out = await _whoami()
    await _run({"public": True})  # anonymous on purpose
    [request] = wire.runs()
    assert out["token_source"] == "anonymous"
    assert "viva-mcp[login]" in out["hint"]
    assert "authorization" not in request.headers


async def test_an_unreadable_credential_store_is_an_error_not_an_anonymous_call(wire):
    """Falsifies: a locked keychain makes a run go out anonymously, which compose-api would accept and publish
    as a public run, for someone who is signed in."""

    class Locked(MemoryCredentialStore):
        def load(self, binding_key: str):
            raise StorageError("the credential store is locked")

    wire.keychain(Locked())
    wire.stdio()
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="credential store is locked"):
            await c.call_tool("run_simulation", {"document": DOC})
    assert wire.sent == []


async def test_a_stored_login_is_not_sent_to_another_api(wire, monkeypatch):
    """Falsifies: a server pointed at a different compose-api (``COMPOSE_API_URL``) sends it the production
    login's token."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    monkeypatch.setenv("COMPOSE_API_URL", "https://compose.example.org")
    out = await _whoami()
    assert wire.sent and {r.url.host for r in wire.sent} == {"compose.example.org"}
    assert [r for r in wire.sent if "authorization" in r.headers] == []
    assert out["token_source"] == "anonymous"


# --- a login that ends is an error, never an anonymous (public) run --------------------------------------------------


async def test_a_login_that_cannot_be_renewed_is_an_error_not_an_anonymous_run(wire):
    """Falsifies: after the stored login's access token has expired and Auth0 refuses its refresh token (the
    normal end of a login), the first call fails but the next goes out with no credential, as a public run
    (the client deletes a login whose renewal failed, so "no login" is then what the store says), and the
    first error tells the person to connect with a token instead of to sign in again."""
    wire.keychain(wire.stored_login(expires_in=timedelta(seconds=-10)))
    wire.stdio()
    for _ in range(2):  # the second call is the one that used to go out anonymously
        async with Client(server.mcp) as c:
            with pytest.raises(ToolError, match="compose-api auth login") as raised:
                await c.call_tool("run_simulation", {"document": DOC})
        assert "set COMPOSE_API_TOKEN" not in str(raised.value)
    assert wire.auth0_requests, "the refresh was attempted"
    assert wire.sent == []  # nothing, anonymous or not, reached compose-api


async def test_a_login_compose_api_refuses_is_not_replaced_by_an_anonymous_run(wire):
    """Falsifies: compose-api answers 401 to the login's token, renewal fails, and the next call goes out
    anonymous (public) instead of telling the person to sign in again."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    wire.run_status = 401
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError):  # the 401 and the failed renewal, worded by the client
            await c.call_tool("run_simulation", {"document": DOC})
        sent_with_login = len(wire.runs())
        with pytest.raises(ToolError, match="compose-api auth login"):
            await c.call_tool("run_simulation", {"document": DOC})
    assert sent_with_login >= 1
    assert all(r.headers.get("authorization") == f"Bearer {STORED}" for r in wire.runs())  # never one without


async def test_a_login_that_is_signed_out_mid_session_stops_runs_until_the_person_signs_in(wire):
    """Falsifies: `compose-api auth logout` while the server runs turns the next run anonymous and public;
    and signing in again does not restore the account."""
    store = wire.stored_login()
    wire.keychain(store)
    wire.stdio()
    await _run()  # as the login
    store.clear()  # the person signs out
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="compose-api auth login"):
            await c.call_tool("run_simulation", {"document": DOC})
    assert len(wire.runs()) == 1
    wire.keychain(wire.stored_login())  # and signs in again
    await _run()
    assert wire.runs()[-1].headers["authorization"] == f"Bearer {STORED}"


# --- the default environment cannot be skipped by an empty value ------------------------------------------------------


@pytest.mark.parametrize("args", [{"environment": ""}, {"simulator": ""}, {"environment": " ", "simulator": ""}])
async def test_an_empty_environment_is_not_a_named_one(wire, args):
    """Falsifies: an empty `environment` or `simulator` (a model's way of saying "none") counts as named, so
    the default is skipped and compose-api infers, and for an account builds, an environment."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    await _run(args)
    [request] = wire.runs()
    assert request.url.params.get("environment") == "registry_env"
    assert not request.url.params.get("simulator")


# --- what the earlier tests did not reach ----------------------------------------------------------------------------


async def test_plain_http_without_hosted_mode_never_acts_as_a_stored_login(wire, monkeypatch):
    """Falsifies: the stored login is used when nothing enabled it (the transport flag is off, as over HTTP),
    even with hosted mode off, as a deployment that sets VIVA_MCP_HOSTED=0 has."""
    wire.keychain(wire.stored_login())  # the flag stays off: main() sets it for stdio only
    monkeypatch.setenv("VIVA_MCP_HOSTED", "0")
    async with asgi_client(server.mcp) as c:
        out = (await c.call_tool("whoami", {})).data
    assert out["token_source"] == "anonymous"
    assert [r for r in wire.sent if "authorization" in r.headers] == []


async def test_a_keychain_that_fails_when_read_not_when_opened_is_an_error(wire):
    """Falsifies: a keychain that opens but fails on the read (as the OS keyring does when it is locked: its
    store reads nothing until asked) becomes an anonymous call. The in-memory store fails on open; this one,
    like the real one, only afterwards."""

    class LockedWhenRead(MemoryCredentialStore):
        reads = 0

        def load(self, binding_key: str):
            type(self).reads += 1
            if type(self).reads > 1:  # the client's constructor reads once; the first real read fails
                raise StorageError("the credential store is locked")
            return super().load(binding_key)

    wire.keychain(LockedWhenRead())
    wire.stdio()
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="credential store is locked"):
            await c.call_tool("run_simulation", {"document": DOC})
    assert wire.sent == []


async def test_changing_a_runs_visibility_works_as_the_stored_login(wire):
    """Falsifies: `change_simulation_visibility` refuses the person who is signed in only by a stored login (it
    looked for a token given to the server, not for the credential the call will send), though the tool exists
    for exactly that account."""
    wire.keychain(wire.stored_login())
    wire.stdio()
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError) as raised:
            await c.call_tool("change_simulation_visibility", {"simulation_id": 6, "visibility": "public"})
    assert "needs a compose-api account" not in str(raised.value)
    [request] = [r for r in wire.sent if r.method == "PATCH"]  # PATCH /simulations/6
    assert request.headers["authorization"] == f"Bearer {STORED}"


# --- the races the stored login must survive ------------------------------------------------------------------------


async def test_a_login_deleted_between_the_check_and_the_request_is_not_sent_anonymous(wire, monkeypatch):
    """Falsifies: the login is found when the server checks and gone when the request reads it again (another
    call's failed renewal deletes it, or `compose-api auth logout`), and the client sends the request with no
    credential, a public run that carries the default environment the server added for an account."""
    store = wire.stored_login()
    wire.keychain(store)
    wire.stdio()
    real, reads = SyncStoredSession.current, []

    def current(self):
        reads.append(1)
        if len(reads) == 2:  # the request's own read, after the server's check
            store.clear()
        return real(self)

    monkeypatch.setattr(SyncStoredSession, "current", current)
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="compose-api auth login"):
            await c.call_tool("run_simulation", {"document": DOC})
    assert wire.sent == []


def test_a_call_racing_a_failed_renewal_does_not_go_anonymous(wire, monkeypatch):
    """Falsifies: while one call's renewal is being refused (which deletes the login) another call checks for the
    login, finds none, and, because the first has not yet recorded that a login existed, goes out anonymous.
    The first call is held inside its renewal until the second has had its chance to run; the lock is what
    makes the second wait, and then see that a login was there."""
    store = wire.stored_login()
    wire.keychain(store)
    wire.stdio()
    real, count, mine = SyncStoredSession.current, [0], threading.Lock()
    inside, second_done = threading.Event(), threading.Event()

    def current(self):
        with mine:
            count[0] += 1
            n = count[0]
        if n == 1:  # the first call's renewal: refused, and the client deletes the login
            inside.set()
            store.clear()
            second_done.wait(0.5)  # the second call runs here, unless the lock holds it back
            raise AuthError("the refresh token was refused")
        return real(self)

    monkeypatch.setattr(SyncStoredSession, "current", current)
    outcome: dict[str, str] = {}

    def call(name: str, first: bool) -> None:
        if not first:
            inside.wait(2)
        try:
            outcome[name] = "anonymous" if server._local_login_session() is None else "as the login"
        except ToolError as error:
            outcome[name] = "ended" if "compose-api auth login" in str(error) else str(error)
        finally:
            if not first:
                second_done.set()

    threads = [threading.Thread(target=call, args=("first", True)), threading.Thread(target=call, args=("second", False))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert outcome == {"first": "ended", "second": "ended"}


async def test_a_login_whose_renewal_failed_because_auth0_was_down_is_still_ended(wire):
    """Falsifies: only a refused refresh token marks a login as seen, though the client also deletes the login
    when Auth0 answers the renewal with a 5xx, so the next call, finding no login, goes out anonymous."""
    wire.auth0_token = (503, {"error": "temporarily_unavailable"})
    wire.keychain(wire.stored_login(expires_in=timedelta(seconds=-10)))
    wire.stdio()
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError):  # Auth0 is unavailable, as the client words it
            await c.call_tool("run_simulation", {"document": DOC})
        with pytest.raises(ToolError, match="compose-api auth login"):
            await c.call_tool("run_simulation", {"document": DOC})
    assert wire.sent == []


async def test_a_keychain_that_fails_once_does_not_mark_someone_who_never_had_a_login(wire):
    """Falsifies: one failed read of the keychain (locked, then unlocked) makes every later call say "your login
    has ended" for a person with no login at all, until the server is restarted."""

    class LockedOnce(MemoryCredentialStore):
        reads = 0

        def load(self, binding_key: str):
            type(self).reads += 1
            if type(self).reads == 2:  # the first read after the client's constructor
                raise StorageError("the credential store is locked")
            return super().load(binding_key)

    wire.keychain(LockedOnce())  # no login is stored
    wire.stdio()
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="credential store is locked"):
            await c.call_tool("run_simulation", {"document": DOC})
    await _run({"public": True})  # unlocked, nothing stored: an anonymous run (on purpose), as for anyone without a login
    [request] = wire.runs()
    assert "authorization" not in request.headers


PUBLISHED_MODEL_RUNS = [("run_biomodel", {"model_id": "BIOMD0000000012"}),
                        ("run_biosimulations_project", {"project_id": "Repressilator"})]


async def _start(tool: str, args: dict) -> str:
    """The error a published-model run ends in: compose-api's ("probe": it was sent) or this server's refusal."""
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError) as error:
            await c.call_tool(tool, args)
    return str(error.value)


@pytest.mark.parametrize(("tool", "args"), PUBLISHED_MODEL_RUNS)
@pytest.mark.parametrize("ending", ["signed out", "renewal refused"])
async def test_a_login_that_ended_before_a_restart_does_not_become_a_public_run(wire, tool, args, ending):
    """Falsifies: after a restart, a person whose login ended has published-model runs sent with no credential,
    so public and not theirs, with nothing said. ``_LOGIN_SEEN`` is in memory only; the client's mark is not."""
    wire.stdio()
    if ending == "signed out":
        store = wire.stored_login()
        await AuthSession(wire.profile, store).logout()
    else:
        store = wire.stored_login(expires_in=timedelta(hours=-1))
    wire.keychain(store)
    if ending == "renewal refused":
        assert "has ended or could not be renewed" in await _start(tool, args)  # the call that finds it out
        wire.monkeypatch.setattr(server, "_LOGIN_SEEN", False)  # the restart
    wire.sent.clear()
    assert await _start(tool, args) == server.LOGIN_ENDED_PUBLIC
    assert wire.sent == []


@pytest.mark.parametrize(("tool", "args"), PUBLISHED_MODEL_RUNS)
async def test_after_an_ended_login_a_run_the_user_agreed_to_make_public_still_runs(wire, tool, args):
    """Falsifies: signing out on purpose leaves published models unrunnable, even as an explicitly public run."""
    store = wire.stored_login()
    await AuthSession(wire.profile, store).logout()
    wire.keychain(store)
    wire.stdio()
    assert "probe" in await _start(tool, {**args, "visibility": "public"})
    assert all("authorization" not in r.headers for r in wire.sent) and wire.sent


@pytest.mark.parametrize(("tool", "args"), PUBLISHED_MODEL_RUNS)
async def test_a_machine_that_never_signed_in_still_runs_published_models(wire, tool, args):
    """Falsifies: the ended-login refusal catches people who never had a login, closing the no-account route."""
    wire.keychain(MemoryCredentialStore())
    wire.stdio()
    assert "probe" in await _start(tool, args)
    assert wire.sent


class FileBackedKeychain:
    """A keychain stand-in the client does not take for its in-memory store, so it keeps session state in files, as it
    does with the OS keychain. A new one holds nothing, like a keychain after sign-out."""

    def __init__(self):
        self.records = {}

    def load(self, binding_key):
        return self.records.get(binding_key)

    def save(self, binding_key, record):
        self.records[binding_key] = record

    def delete(self, binding_key):
        return self.records.pop(binding_key, None) is not None


@pytest.mark.parametrize(("tool", "args"), PUBLISHED_MODEL_RUNS)
async def test_the_ended_login_is_read_from_the_file_a_real_sign_out_leaves(wire, tmp_path, tool, args):
    """Falsifies: the guard works only with the in-memory state the other tests share, and misses the session file a
    real sign-out leaves for the next process; or takes a computer with a live login for one whose login ended."""
    key = wire.profile.binding_key(persistent=True)
    keychain = FileBackedKeychain()
    session = AuthSession(wire.profile, keychain)
    assert session.state.path.is_relative_to(tmp_path)  # never the developer's own session state
    keychain.save(key, wire.stored_login().load(key).model_copy(update={"generation": 1}))
    session.state.write(SessionState(generation=1, active=True))
    wire.keychain(keychain)
    wire.stdio()
    assert server._login_has_ended() is False
    await AuthSession(wire.profile, keychain).logout()
    wire.keychain(FileBackedKeychain())  # the next process: nothing is shared but the file
    assert await _start(tool, args) == server.LOGIN_ENDED_PUBLIC
    assert wire.sent == []


async def test_whoami_says_that_a_login_ended(wire):
    """Falsifies: after a restart, ``whoami`` reports only that no login applies, so neither Claude nor the person
    learns why a published-model run is now refused."""
    store = wire.stored_login()
    await AuthSession(wire.profile, store).logout()
    wire.keychain(store)
    wire.stdio()
    out = await _whoami()
    assert out["token_source"] == "anonymous"
    assert "has ended" in out["hint"] and "compose-api auth login" in out["hint"]



@pytest.mark.parametrize("value", [None, "0"], ids=["unset", "off"])
async def test_the_environment_switch_is_off_unless_the_person_turns_it_on(wire, monkeypatch, value):
    """Falsifies: a stored login's run leaves the environment to compose-api (which makes and builds a mash-up for a
    signed-in caller, compose-api simulation router D7.1/7b) while ``VIVA_MCP_ALLOW_ENVIRONMENT_BUILDS`` is unset or
    off: the default must keep naming registry_env."""
    if value is not None:
        monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, value)
    wire.keychain(wire.stored_login())
    wire.stdio()
    await _run()
    [request] = wire.runs()
    assert request.url.params.get("environment") == "registry_env"


async def test_the_switch_lets_a_stored_login_leave_the_environment_to_compose_api(wire, monkeypatch):
    """Falsifies: with the switch on, a run as the local stored login still names registry_env (the opt-in does
    nothing), or the token or the environment is changed on the way."""
    monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, "1")
    wire.keychain(wire.stored_login())
    wire.stdio()
    await _run()
    [request] = wire.runs()
    assert "environment" not in request.url.params
    assert request.headers["authorization"] == f"Bearer {STORED}"


@pytest.mark.parametrize("case", ["env-token", "no-login"])
async def test_the_switch_never_lets_a_token_or_an_anonymous_caller_make_an_environment(wire, monkeypatch, case):
    """Falsifies: the switch applies to a caller whose credential is ``COMPOSE_API_TOKEN`` (not the person's own
    stored login), or to an anonymous caller: compose-api would then make and build an environment for a credential
    nobody on this machine chose to spend."""
    monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, "1")
    wire.stdio()
    if case == "env-token":
        wire.keychain(wire.stored_login())
        monkeypatch.setenv("COMPOSE_API_TOKEN", ENV_TOKEN)
        args: dict = {}
    else:
        wire.keychain(MemoryCredentialStore())  # nothing stored
        args = {"public": True}  # anonymous on purpose: without it the run is refused
    await _run(args)
    [request] = wire.runs()
    if case == "env-token":
        assert request.url.params.get("environment") == "registry_env"
    else:  # anonymous: no environment is named, and compose-api refuses to infer one for a caller with no account
        assert "environment" not in request.url.params
        assert "authorization" not in request.headers


def test_the_switch_is_refused_for_hosted_and_signed_in_callers(monkeypatch):
    """Falsifies: a hosted server, or a signed-in (sign-in or request-token) caller, takes the switch: those callers
    are other people's credentials on a shared server, never this machine's stored login. Unit-level: the decision
    itself, with the stored login otherwise in place."""
    from types import SimpleNamespace

    monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, "1")
    monkeypatch.delenv("COMPOSE_API_TOKEN", raising=False)  # the shell's token would refuse the stored login
    stored = SimpleNamespace(tokens=object())
    monkeypatch.setattr(server, "_caller_token", lambda: None)
    monkeypatch.setattr(server, "_signed_in", lambda: False)
    monkeypatch.setattr(server, "_hosted", lambda: False)
    assert server._may_compose_environment(stored) is True
    monkeypatch.setattr(server, "_hosted", lambda: True)
    assert server._may_compose_environment(stored) is False
    monkeypatch.setattr(server, "_hosted", lambda: False)
    monkeypatch.setattr(server, "_signed_in", lambda: True)
    assert server._may_compose_environment(stored) is False
    monkeypatch.setattr(server, "_signed_in", lambda: False)
    monkeypatch.setattr(server, "_caller_token", lambda: "request-token")
    assert server._may_compose_environment(stored) is False


@pytest.mark.parametrize(
    ("value", "on"),
    [("1", True), ("true", True), ("YES", True), (" on ", True), ("0", False), ("false", False), ("", False), ("maybe", False)],
)
def test_the_switch_reads_its_value_as_documented(monkeypatch, value, on):
    """Falsifies: the switch reads a value the docs do not list (or misses one they do), so a person who sets it
    gets no effect, or one who does not gets a build. Listed: 1, true, yes, on (case-insensitive, spaces ignored)."""
    from types import SimpleNamespace

    monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, value)
    monkeypatch.delenv("COMPOSE_API_TOKEN", raising=False)
    monkeypatch.setattr(server, "_caller_token", lambda: None)
    monkeypatch.setattr(server, "_signed_in", lambda: False)
    monkeypatch.setattr(server, "_hosted", lambda: False)
    assert server._may_compose_environment(SimpleNamespace(tokens=object())) is on


@pytest.mark.parametrize(
    ("args", "environment", "simulator"),
    [({"environment": "mash-034e5f30bb"}, "mash-034e5f30bb", None), ({"simulator": "viva-biogears"}, None, "viva-biogears")],
    ids=["environment-named", "simulator-named"],
)
async def test_the_switch_passes_a_named_environment_through_unchanged(wire, monkeypatch, args, environment, simulator):
    """Falsifies: with the switch on, a run that names an environment or a simulator is changed on the way (the
    named one replaced, or registry_env added beside a simulator, which compose-api refuses as a disagreement)."""
    monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, "1")
    wire.keychain(wire.stored_login())
    wire.stdio()
    await _run(args)
    [request] = wire.runs()
    assert request.url.params.get("environment") == environment
    assert request.url.params.get("simulator") == simulator
