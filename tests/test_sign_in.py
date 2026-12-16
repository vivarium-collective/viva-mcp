"""Sign-in (``VIVA_MCP_AUTH=auth0``): every caller signs in to compose-api's Auth0 tenant through this
server and must hold the ``viva-mcp-user`` role.

The end-to-end tests run the real sign-in: FastMCP's real ``Auth0Provider`` (an OAuth proxy) and the
server's real middleware, served on a loopback socket, against a stand-in for Auth0 on another loopback
socket that signs real RS256 tokens. FastMCP's real OAuth client signs in, approving the consent screen
the way a person would. Only Auth0 and compose-api (``ComposeSession``) are replaced. Each test names the
claim it would catch going false.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import secrets
import socket
from types import SimpleNamespace
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import anyio
import fastmcp
import httpx
import pytest
import uvicorn
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.server.auth.providers.auth0 import Auth0Provider
from fastmcp.server.auth.providers.jwt import RSAKeyPair
from fastmcp.server.middleware import AuthMiddleware, Middleware
from fastmcp.utilities.tests import HeadlessOAuth
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import Route

from viva_mcp import server

AUDIENCE = "https://api.compose.test"
CLIENT_ID = "viva-mcp-test-client"
CLIENT_SECRET = "test-client-secret"  # the stand-in Auth0's, not a real secret
ALICE = "auth0|alice"
#: What a caller without the role is told when it calls a tool anyway (FastMCP's AuthMiddleware).
REFUSED = "insufficient permissions"


def _b64url(n: int) -> str:
    return base64.urlsafe_b64encode(n.to_bytes((n.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()


class FakeAuth0:
    """Auth0's part of a sign-in: discovery, signing keys, the authorize redirect and the token endpoint.

    Every user who signs in is ``ALICE`` with ``roles``. Like Auth0 it grants the scopes asked for and
    issues a refresh token only when ``offline_access`` is one of them. Records what it was asked and
    the access tokens it issued.
    """

    def __init__(self, roles: list[str] | None, lifetime: int = 3600) -> None:
        self.roles = roles
        self.lifetime = lifetime
        self.keys = RSAKeyPair.generate()
        self.issued: list[str] = []
        self.authorize_requests: list[dict] = []
        self.token_requests: list[dict] = []
        self.codes: dict[str, str] = {}  # code -> scope asked for
        self.refresh_tokens: dict[str, str] = {}  # refresh token -> scope
        self.issuer = ""  # set once the socket is bound

    def _token(self, audience, claims=None) -> str:
        return self.keys.create_token(
            subject=ALICE, issuer=self.issuer, audience=audience, kid="k1",
            expires_in_seconds=self.lifetime, additional_claims=claims or {},
        )

    def app(self) -> Starlette:
        async def discovery(request: Request):
            return JSONResponse({
                "issuer": self.issuer,
                "authorization_endpoint": self.issuer + "authorize",
                "token_endpoint": self.issuer + "oauth/token",
                "jwks_uri": self.issuer + ".well-known/jwks.json",
                "response_types_supported": ["code"],
                "subject_types_supported": ["public"],
                "id_token_signing_alg_values_supported": ["RS256"],
            })

        async def jwks(request: Request):
            numbers = load_pem_public_key(self.keys.public_key.encode()).public_numbers()
            key = {"kty": "RSA", "kid": "k1", "use": "sig", "alg": "RS256",
                   "n": _b64url(numbers.n), "e": _b64url(numbers.e)}
            return JSONResponse({"keys": [key]})

        async def authorize(request: Request):
            q = dict(request.query_params)
            self.authorize_requests.append(q)
            assert q["client_id"] == CLIENT_ID and q["audience"] == AUDIENCE
            code = secrets.token_urlsafe(8)
            self.codes[code] = q.get("scope", "")
            return RedirectResponse(f"{q['redirect_uri']}?{urlencode({'code': code, 'state': q['state']})}")

        async def token(request: Request):
            form = dict(await request.form())
            self.token_requests.append(form)
            if form["grant_type"] == "authorization_code":
                scope = self.codes.pop(form["code"])
            elif form["grant_type"] == "refresh_token" and form.get("refresh_token") in self.refresh_tokens:
                scope = self.refresh_tokens[form["refresh_token"]]
            else:
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            claims = {"azp": CLIENT_ID, "scope": scope}
            if self.roles is not None:
                claims[server.ROLES_CLAIM] = self.roles
            access = self._token([AUDIENCE, self.issuer + "userinfo"], claims)
            self.issued.append(access)
            answer = {"access_token": access, "id_token": self._token(CLIENT_ID), "token_type": "Bearer",
                      "expires_in": self.lifetime, "scope": scope}
            if "offline_access" in scope.split():
                answer["refresh_token"] = secrets.token_urlsafe(16)
                self.refresh_tokens[answer["refresh_token"]] = scope
            return JSONResponse(answer)

        return Starlette(routes=[
            Route("/.well-known/openid-configuration", discovery),
            Route("/.well-known/jwks.json", jwks),
            Route("/authorize", authorize),
            Route("/oauth/token", token, methods=["POST"]),
        ])


@contextlib.asynccontextmanager
async def _serve(app, sock: socket.socket, lifespan: str):
    """Serve ``app`` on the already-bound loopback ``sock`` in this event loop."""
    srv = uvicorn.Server(uvicorn.Config(app, lifespan=lifespan, log_config=None, log_level="warning"))
    task = asyncio.create_task(srv.serve(sockets=[sock]))
    try:
        with anyio.fail_after(10):
            while not srv.started:
                await asyncio.sleep(0.01)
        yield
    finally:
        srv.should_exit = True
        await task
        sock.close()


def _loopback_socket() -> socket.socket:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    return sock


class _Compose:
    """Stands in for compose-api: records the token of each session."""

    tokens: list[str | None] = []

    def __init__(self, *, base_url, token):
        _Compose.tokens.append(token)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def whoami(self):
        return {"subject": ALICE}

    def health(self):
        return {"status": "ok"}

    def status(self, simulation_id):
        return {"simulation_id": simulation_id, "status": "completed"}


class _HeaderLog(Middleware):
    """Records the Authorization header each MCP request arrived with."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def on_request(self, context, call_next):
        from fastmcp.server.dependencies import get_http_headers

        self.seen.append(get_http_headers(include={"authorization"}).get("authorization", ""))
        return await call_next(context)


class _SignIn(HeadlessOAuth):
    """FastMCP's OAuth client, signing in as a person would: follows each redirect and allows access."""

    consented = 0  # consent pages approved

    async def redirect_handler(self, authorization_url: str) -> None:
        async with httpx.AsyncClient() as http:
            response = await http.get(authorization_url)
            for _ in range(10):
                if response.status_code == 200 and 'name="csrf_token"' in response.text:
                    self.consented += 1
                    form = {name: _field(response.text, name) for name in ("txn_id", "csrf_token")}
                    response = await http.post(str(response.url), data={**form, "submit": "true", "action": "approve"})
                    continue
                if response.is_redirect:
                    target = urljoin(str(response.url), response.headers["location"])
                    if urlsplit(target).path.endswith("/callback") and "code" in parse_qs(urlsplit(target).query) \
                            and urlsplit(target).netloc.startswith("localhost"):
                        self._stored_response = response  # the redirect back to this client
                        return
                    response = await http.get(target)
                    continue
                raise AssertionError(f"sign-in stopped at {response.status_code} {response.url}: {response.text[:300]}")
        raise AssertionError("sign-in never redirected back to the client")


def _field(html: str, name: str) -> str:
    start = html.index(f'name="{name}" value="') + len(f'name="{name}" value="')
    return html[start:html.index('"', start)]


@pytest.fixture
async def signed_in_server(monkeypatch, tmp_path):
    """Starts the stand-in Auth0 and viva-mcp with sign-in; yields ``start(roles) -> (auth0, url, headers)``."""
    # The proxy's encrypted store goes under FastMCP's home, which fastmcp reads once at import: point it here.
    monkeypatch.setattr(fastmcp.settings, "home", tmp_path)
    monkeypatch.setattr(server, "ComposeSession", _Compose)
    _Compose.tokens = []
    stack = contextlib.AsyncExitStack()

    async def start(roles, lifetime=3600):
        auth0 = FakeAuth0(roles, lifetime)
        auth0_sock = _loopback_socket()
        auth0.issuer = f"http://127.0.0.1:{auth0_sock.getsockname()[1]}/"
        await stack.enter_async_context(_serve(auth0.app(), auth0_sock, lifespan="off"))

        mcp_sock = _loopback_socket()
        base_url = f"http://127.0.0.1:{mcp_sock.getsockname()[1]}"
        # Discovery is a blocking request to the stand-in Auth0, which serves on this event loop.
        provider = await anyio.to_thread.run_sync(lambda: Auth0Provider(
            config_url=auth0.issuer + ".well-known/openid-configuration",
            client_id=CLIENT_ID,
            client_secret=CLIENT_SECRET,
            audience=AUDIENCE,
            base_url=base_url,
            jwt_signing_key=secrets.token_urlsafe(32),
            **server.AUTH0_PROVIDER_OPTIONS,  # as production asks Auth0
        ))
        server._install_sign_in(server.mcp, provider, server.DEFAULT_REQUIRED_ROLE)
        monkeypatch.setenv("VIVA_MCP_HOSTED", "1")
        server._install_hosted_middleware(server.mcp)
        headers = _HeaderLog()
        server.mcp.add_middleware(headers)
        await stack.enter_async_context(_serve(server.mcp.http_app(path="/mcp"), mcp_sock, lifespan="on"))
        return auth0, base_url + "/mcp", headers

    async with stack:
        yield start


def _client(url: str) -> tuple[Client, _SignIn]:
    sign_in = _SignIn(url)
    return Client(StreamableHttpTransport(url, auth=sign_in), timeout=30), sign_in


async def test_a_role_holder_reaches_compose_api_with_the_token_viva_mcp_obtained(signed_in_server):
    """Falsifies: viva-mcp passes the caller's own token to compose-api (token passthrough, which the MCP spec
    forbids), or a signed-in role holder cannot use the tools."""
    auth0, url, headers = await signed_in_server(["user", server.DEFAULT_REQUIRED_ROLE])
    client, sign_in = _client(url)
    async with client:
        tools = {t.name for t in await client.list_tools()}
        me = (await client.call_tool("whoami", {})).structured_content
        status = (await client.call_tool("simulation_status", {"simulation_id": 5})).structured_content
    assert tools == {fn.__name__ for fn in server._TOOLS}  # the positive control for the role tests below
    assert sign_in.consented == 1  # the consent page came before Auth0
    assert "resource" not in auth0.authorize_requests[0]  # Auth0 picks the audience from `audience` alone
    assert set(auth0.authorize_requests[0]["scope"].split()) == {"openid", "offline_access"}
    assert me["token_source"] == "sign-in"
    assert status["simulation_id"] == 5
    client_tokens = {h.removeprefix("Bearer ") for h in headers.seen if h}
    assert client_tokens, "the client never sent a token"
    assert _Compose.tokens and set(_Compose.tokens) <= set(auth0.issued)  # Auth0's token, for compose-api
    assert not client_tokens & set(_Compose.tokens)  # the caller's token never reaches compose-api
    assert not client_tokens & set(auth0.issued)  # the caller holds this server's token, not Auth0's
    assert auth0.token_requests[0]["grant_type"] == "authorization_code"


async def test_a_signed_in_user_without_the_role_sees_no_tools_and_may_call_none(signed_in_server):
    """Falsifies: the viva-mcp-user role is not enforced, so any account in compose-api's tenant gets in."""
    _, url, _ = await signed_in_server(["user"])
    client, _ = _client(url)
    async with client:
        assert await client.list_tools() == []
        with pytest.raises(Exception, match=REFUSED):
            await client.call_tool("simulation_status", {"simulation_id": 5})
    assert _Compose.tokens == []  # compose-api was never asked anything


async def test_a_token_without_compose_apis_roles_claim_is_refused(signed_in_server):
    """Falsifies: a token missing the roles claim altogether (e.g. a machine token) slips through the gate."""
    _, url, _ = await signed_in_server(None)
    client, _ = _client(url)
    async with client:
        assert await client.list_tools() == []
    assert _Compose.tokens == []


async def test_a_session_outlives_its_auth0_token(signed_in_server):
    """Falsifies: when Auth0's token expires the person must sign in again (no refresh token was asked for),
    or compose-api keeps getting the expired token."""
    auth0, url, _ = await signed_in_server([server.DEFAULT_REQUIRED_ROLE], lifetime=2)
    client, sign_in = _client(url)
    async with client:
        await client.call_tool("simulation_status", {"simulation_id": 5})
        await asyncio.sleep(3)  # past both tokens' expiry: Auth0's and the one this server issued
        await client.call_tool("simulation_status", {"simulation_id": 6})
    grants = [r["grant_type"] for r in auth0.token_requests]
    assert grants.count("authorization_code") == 1 and sign_in.consented == 1  # signed in once
    assert "refresh_token" in grants
    assert _Compose.tokens[-1] != _Compose.tokens[0] and _Compose.tokens[-1] == auth0.issued[-1]


@pytest.mark.parametrize(("redirect_uri", "allowed"), [
    ("https://claude.ai/api/mcp/auth_callback", True),  # Claude's connector
    ("http://localhost:33418/callback", True),  # Claude Code and other desktop clients
    ("http://127.0.0.1:33418/callback", True),
    ("https://attacker.example/callback", False),
    ("https://claude.ai.attacker.example/api/mcp/auth_callback", False),
    ("https://claude.ai/api/mcp/other", False),
])
async def test_only_claude_and_loopback_may_receive_a_sign_in(signed_in_server, redirect_uri, allowed):
    """Falsifies: another web client registers a redirect URI and has viva-mcp send a person's sign-in to it."""
    _, url, _ = await signed_in_server([server.DEFAULT_REQUIRED_ROLE])
    registration = {"redirect_uris": [redirect_uri], "client_name": "t", "token_endpoint_auth_method": "none",
                    "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]}
    async with httpx.AsyncClient() as http:
        answer = await http.post(url.removesuffix("/mcp") + "/register", json=registration)
    assert (answer.status_code == 201) is allowed, answer.text
    if not allowed:
        assert answer.json()["error"] == "invalid_redirect_uri"


@pytest.mark.parametrize(("redirect_uri", "allowed"), [
    ("https://claude.ai/api/mcp/auth_callback", True),
    ("http://localhost:33418/callback", True),
    ("https://attacker.example/callback", False),
    ("https://claude.ai/api/mcp/auth_callback/", False),
    ("https://claude.ai/api/mcp/auth_callback?next=https://attacker.example", False),
    ("http://claude.ai/api/mcp/auth_callback", False),
])
async def test_the_auth0_client_id_cannot_send_a_sign_in_elsewhere(signed_in_server, redirect_uri, allowed):
    """Falsifies: a client that skips registration and sends viva-mcp's (public) Auth0 client_id has a
    person's sign-in sent to a redirect URI outside Claude's callback and loopback.

    FastMCP builds such a client on the spot and accepts redirect URIs it never registered, so the
    allowed patterns are the only check (besides the consent page) on where the code goes."""
    _, url, _ = await signed_in_server([server.DEFAULT_REQUIRED_ROLE])
    query = {"client_id": CLIENT_ID, "redirect_uri": redirect_uri, "response_type": "code", "state": "s",
             "code_challenge": "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM", "code_challenge_method": "S256"}
    async with httpx.AsyncClient() as http:
        answer = await http.get(url.removesuffix("/mcp") + "/authorize", params=query)
    location = answer.headers.get("location", "")
    if allowed:
        assert answer.is_redirect and not location.startswith(redirect_uri), (answer.status_code, location)
    else:
        assert answer.status_code == 400 and not location, (answer.status_code, location, answer.text)


async def test_no_token_and_foreign_tokens_get_401(signed_in_server):
    """Falsifies: anonymous callers, forged tokens, or Auth0's own token sent directly can reach the tools."""
    auth0, url, _ = await signed_in_server([server.DEFAULT_REQUIRED_ROLE])
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    accept = {"accept": "application/json, text/event-stream"}
    auth0_token = auth0._token([AUDIENCE], {server.ROLES_CLAIM: [server.DEFAULT_REQUIRED_ROLE]})
    forged = RSAKeyPair.generate().create_token(subject=ALICE, issuer=url, audience=url)
    async with httpx.AsyncClient() as http:
        anonymous = await http.post(url, json=body, headers=accept)
        for token in (auth0_token, forged):
            refused = await http.post(url, json=body, headers={**accept, "authorization": f"Bearer {token}"})
            assert refused.status_code == 401
    assert anonymous.status_code == 401
    assert "resource_metadata=" in anonymous.headers["www-authenticate"]  # how a client finds the sign-in
    assert _Compose.tokens == []


# ---- startup: the choice is explicit, and sign-in is configured from the environment ----


def _http_main(monkeypatch, **env):
    for name in ("VIVA_MCP_AUTH", "COMPOSE_API_TOKEN", *server.AUTH0_SETTINGS, "VIVA_MCP_REQUIRED_ROLE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("VIVA_MCP_HOSTED")
    ran = []
    monkeypatch.setattr(server.mcp, "run", lambda **kw: ran.append(kw))
    monkeypatch.setattr("sys.argv", ["viva-mcp", "--transport", "http"])
    return ran


@pytest.mark.parametrize("auth", [None, "", "yes", "oauth"])
def test_over_http_the_server_will_not_start_until_told_who_may_call(monkeypatch, auth):
    """Falsifies: a server reachable over HTTP starts open to anyone because nobody configured sign-in."""
    ran = _http_main(monkeypatch, **({} if auth is None else {"VIVA_MCP_AUTH": auth}))
    with pytest.raises(SystemExit, match="VIVA_MCP_AUTH=auth0"):
        server.main()
    assert ran == [] and server.mcp.auth is None


SIGN_IN_ENV = {
    "VIVA_MCP_AUTH": "auth0",
    "VIVA_MCP_AUTH0_DOMAIN": "tenant.example.auth0.com",
    "VIVA_MCP_AUTH0_AUDIENCE": AUDIENCE,
    "VIVA_MCP_AUTH0_CLIENT_ID": CLIENT_ID,
    "VIVA_MCP_AUTH0_CLIENT_SECRET": CLIENT_SECRET,
    "VIVA_MCP_BASE_URL": "https://mcp.compose.test",
    "VIVA_MCP_JWT_SIGNING_KEY": "a-signing-key-for-tests",
}


@pytest.mark.parametrize("missing", server.AUTH0_SETTINGS)
def test_sign_in_will_not_start_with_a_setting_missing(monkeypatch, missing):
    """Falsifies: sign-in starts half-configured (e.g. without a signing key of its own)."""
    ran = _http_main(monkeypatch, **{k: v for k, v in SIGN_IN_ENV.items() if k != missing})
    with pytest.raises(SystemExit, match=missing):
        server.main()
    assert ran == [] and server.mcp.auth is None


def test_sign_in_refuses_a_server_token(monkeypatch):
    """Falsifies: COMPOSE_API_TOKEN quietly becomes the identity of callers who signed in as someone else."""
    ran = _http_main(monkeypatch, **SIGN_IN_ENV, COMPOSE_API_TOKEN="service-token")
    with pytest.raises(SystemExit, match="COMPOSE_API_TOKEN"):
        server.main()
    assert ran == [] and server.mcp.auth is None


@pytest.mark.parametrize("role", [None, "trial-user"])
def test_sign_in_is_configured_from_the_environment(monkeypatch, role):
    """Falsifies: a setting reaches the wrong Auth0Provider argument, the role gate is missing or runs after the policy,
    or anonymous answers are cached on a server where everyone signs in."""
    made = []

    class Recorded(SimpleNamespace):
        def __init__(self, **kw):
            super().__init__(**kw)
            made.append(kw)

    monkeypatch.setattr("fastmcp.server.auth.providers.auth0.Auth0Provider", Recorded)
    _http_main(monkeypatch, **SIGN_IN_ENV, **({} if role is None else {"VIVA_MCP_REQUIRED_ROLE": role}))
    server.main()
    assert made == [{
        "config_url": "https://tenant.example.auth0.com/.well-known/openid-configuration",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "audience": AUDIENCE,
        "base_url": "https://mcp.compose.test",
        "jwt_signing_key": "a-signing-key-for-tests",
        "required_scopes": ["openid", "offline_access"],  # a refresh token, so sessions outlive one token
        "forward_resource": False,  # Auth0 must take the audience from `audience`, compose-api's API
        "allowed_client_redirect_uris": [
            "https://claude.ai/api/mcp/auth_callback", "http://localhost:*", "http://127.0.0.1:*",
        ],
    }]
    assert isinstance(server.mcp.auth, Recorded)
    kinds = [type(m) for m in server.mcp.middleware]
    gate = server.mcp.middleware[kinds.index(AuthMiddleware)]
    assert gate.auth.required_roles == {role or "viva-mcp-user"}
    assert kinds.index(AuthMiddleware) < kinds.index(server._CallerRateLimit)  # refused before the policy runs
    assert not any(isinstance(m, server._AnonymousCatalogCache) for m in server.mcp.middleware)
    assert any(isinstance(m, server._HostedPolicy) for m in server.mcp.middleware)
