"""Hosted mode: the safety guards, the anonymous/account split, and the request policy.

These run over FastMCP's real HTTP stack (``asgi_client``) with the server's real middleware, so the
bearer header is read by the real ``get_http_headers(include={"authorization"})`` and reaches the
real ``_session()``. Only compose-api itself is replaced (``ComposeSession``), because the claims
under test are about this server, not the remote service.
"""
from __future__ import annotations

import io
import logging
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastmcp import Client
import time

import anyio
import httpx
from compose_api_client.ext import AuthError, NetworkError, NotFound, UncertainOutcomeError
from fastmcp.exceptions import ToolError
from fastmcp.utilities.tests import asgi_client, asgi_server

from viva_mcp import server

DOC = '{"state": {"a": {"_type": "process", "address": "local:Example"}}}'

#: A run whose results hold a SED-ML report shaped like a real one (BIOMD0000000012 on COPASI):
#: a Time column, three changing columns, and two parameters that never change. Row 301's PX is
#: the table's peak; the reduction test checks that the thinning it gets drops that row.
TABLE_RUN = 7
REPORT = "Time,PX,PY,PZ,beta,n\n" + "".join(
    f"{t / 100},{1000.123456789 if t == 301 else t * 0.5},{t * 0.25},{(t % 7) * 1.5},0.2,2.0\n" for t in range(1001)
)
#: Results archives by simulation id; any other id gets the generic archive. ``a.csv`` sorts before
#: ``reports/`` and ``results.csv`` by name, so picking the report by default is the rule, not luck.
ARCHIVES: dict[int, dict[str, str | bytes]] = {
    TABLE_RUN: {
        "a.csv": "Time,Q\n0,1\n1,2\n",
        "results.csv": "PX,PY\n1,2\n",  # no time column, like compose-api's
        "reports/model/report_for_task1.csv": REPORT,
        "task1.pbg": "{}",
    },
}


class _Compose:
    """Stands in for compose-api: records each session's token and each call."""

    sessions: list[dict] = []
    calls: list[tuple] = []

    def __init__(self, *, base_url, token):
        _Compose.sessions.append({"base_url": base_url, "token": token})
        self.base_url, self.token = base_url, token
        self.tokens = token or None  # like ComposeSession.tokens: None means anonymous

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def whoami(self):
        # GET /auth/me: compose-api answers 401 to a token it does not accept.
        _Compose.calls.append(("whoami", self.token))
        if self.token is None or self.token.startswith("made-up"):
            raise AuthError("compose-api rejected the credentials (HTTP 401)")
        return {"subject": self.token}

    def submit(self, document, **kw):
        path = Path(document)
        _Compose.calls.append(("submit", path.name, path.read_text(), kw))
        return SimpleNamespace(simulation_database_id=7)

    def run_biomodel(self, model_id, **kw):
        _Compose.calls.append(("run_biomodel", model_id, kw))
        if model_id == "MISSING":
            raise NotFound(404, "no such model")
        if model_id == "UNCERTAIN":
            # The client's answer when a non-replayable POST times out after it may have arrived.
            raise UncertainOutcomeError("the submission may have reached compose-api")
        if model_id == "SLOW3":
            time.sleep(0.4)  # compose-api takes a while; the caller gives up meanwhile
            model_id = "TASKS3"
        # One run per solver and per SED-ML task: "TASKS3" has three tasks, one solver each.
        runs = 3 if model_id == "TASKS3" else 1
        members = [SimpleNamespace(simulation_id=11 + i, solver="copasi") for i in range(runs)]
        return SimpleNamespace(comparisons=[SimpleNamespace(comparison_id=3, members=members)])

    def status(self, simulation_id):
        return {"status": "completed", "id": simulation_id}

    def run_biosimulations_project(self, project_id, **kw):
        _Compose.calls.append(("run_biosimulations_project", project_id, kw))
        return SimpleNamespace(comparisons=[])

    def catalog(self):
        _Compose.calls.append(("catalog",))
        if self.base_url.startswith("http://api.internal"):
            raise NetworkError(f"cannot reach {self.base_url}: could not connect to the API at {self.base_url}")
        return [{"entry": "viva_cobra.processes.fba.FBAStep"}]

    def results(self, simulation_id):
        _Compose.calls.append(("results", simulation_id))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            if simulation_id in ARCHIVES:
                for name, data in ARCHIVES[simulation_id].items():
                    z.writestr(name, data)
            else:
                z.writestr("simulation.pbg", '{"ok": true}')
                z.writestr("big.json", "x" * 5000)
                z.writestr("blob.bin", b"\xff\xfe\x00\x01")
        return buf.getvalue()

    def download(self, *a, **kw):
        raise AssertionError("a hosted server must not write results to its own disk")

    def simulation(self, simulation_id):
        # GET /simulations/{id}: compose-api always answers a run's visibility; run 6 is private.
        _Compose.calls.append(("simulation", simulation_id))
        return SimpleNamespace(simulation_id=simulation_id, visibility="private" if simulation_id == 6 else "public")

    def cancel_simulation(self, simulation_id):
        _Compose.calls.append(("cancel_simulation", simulation_id, self.token))
        return {"simulation_id": simulation_id, "status": "cancelled"}

    def change_simulation_visibility(self, simulation_id, visibility):
        _Compose.calls.append(("change_simulation_visibility", simulation_id, visibility, self.token))
        return {"visibility": visibility, "simulation_ids": [simulation_id, simulation_id + 1]}

    def dataset(self, dataset_id):
        # A "priv..." dataset belongs to private run 6, every other to public run 5.
        return SimpleNamespace(
            simulation_id=6 if dataset_id.startswith("priv") else 5,
            size_bytes=10**9 if dataset_id.endswith("huge") else 11,
        )

    def dataset_content(self, dataset_id):
        _Compose.calls.append(("dataset_content", dataset_id))
        return b"time,x\n0,1\n"

    def download_dataset(self, *a, **kw):
        raise AssertionError("a hosted server must not write datasets to its own disk")


@pytest.fixture(autouse=True)
def _hosted(monkeypatch):
    _Compose.sessions = []
    _Compose.calls = []
    monkeypatch.setattr(server, "ComposeSession", _Compose)
    monkeypatch.delenv("COMPOSE_API_TOKEN", raising=False)
    monkeypatch.setenv("VIVA_MCP_HOSTED", "1")
    monkeypatch.setenv("VIVA_MCP_PUBLIC_COMPOSE_URL", "https://compose.example.org")


def _calls(kind):
    return [c for c in _Compose.calls if c[0] == kind]


# --- filesystem guards ------------------------------------------------------------------------


async def test_hosted_never_reads_a_caller_named_path(tmp_path):
    """Falsifies: a hosted server uploads a file from its own disk named by the caller.

    This is the exfiltration hole in 0.1.x: run_simulation(document_path="/proc/self/environ")
    would have sent the server's environment, service token included, to compose-api as a public run.
    """
    secret = tmp_path / "secret.env"
    secret.write_text("COMPOSE_API_TOKEN=do-not-leak")
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        with pytest.raises(Exception, match="cannot read files from your machine"):
            await c.call_tool("run_simulation", {"document_path": str(secret)})
    assert _calls("submit") == []


async def test_hosted_refuses_wait():
    """Falsifies: a hosted caller can hold a server worker for the length of a run."""
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer t"}) as c:
        with pytest.raises(Exception, match="runs are detached"):
            await c.call_tool("run_simulation", {"document": DOC, "wait": True})
    assert _calls("submit") == []


async def test_hosted_fetch_results_inline_and_never_writes(monkeypatch):
    """Falsifies: hosted fetch_results writes to the server's disk or returns a server-local path."""
    monkeypatch.setenv("VIVA_MCP_INLINE_MAX_BYTES", "1000")
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("fetch_results", {"simulation_id": 5})).data
        with pytest.raises(Exception, match="cannot write to your machine"):
            await c.call_tool("fetch_results", {"simulation_id": 5, "dest_dir": "/tmp/x"})
    files = {f["name"]: f for f in res["files"]}
    assert files["simulation.pbg"]["content"] == '{"ok": true}'
    assert files["big.json"] == {"name": "big.json", "bytes": 5000, "truncated": True}
    assert files["blob.bin"]["binary"] is True
    assert "path" not in res
    assert res["download_url"] == "https://compose.example.org/results/simulation/results/file?simulation_id=5"
    assert "hint" not in res  # no truncated table, so no pointer to read_results_table


async def test_hosted_fetch_results_tags_its_content_as_data(monkeypatch):
    """Falsifies: the text a hosted server returns inline from a run's results archive (a run author's files) goes
    back without the ``_notice`` that marks it untrusted data."""
    monkeypatch.setenv("VIVA_MCP_INLINE_MAX_BYTES", "1000")
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("fetch_results", {"simulation_id": 5})).data
    assert res["_notice"] == server._DATA_NOTICE


@pytest.mark.parametrize(("tool", "args"), [("read_results_table", {"simulation_id": TABLE_RUN}),
                                            ("visualize_run", {"simulation_id": 5})])
async def test_hosted_tools_that_return_run_authored_content_tag_it_as_data(tool, args):
    """Falsifies: a table's names and values, or the file names behind a movie (both written by a run's author, who
    can be anyone), go back without the ``_notice`` that marks them untrusted data."""
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool(tool, args)).data
    assert res["_notice"] == server._DATA_NOTICE


async def test_fetch_results_inlines_smallest_first_and_picks_named_files(monkeypatch):
    """Falsifies: one large file crowds every other file out of the inline budget, or a caller
    cannot ask for a particular file."""
    monkeypatch.setenv("VIVA_MCP_INLINE_MAX_BYTES", "5100")
    async with asgi_client(server.mcp) as c:
        default = (await c.call_tool("fetch_results", {"simulation_id": 5})).data
        picked = (await c.call_tool("fetch_results", {"simulation_id": 5, "files": ["big.json"]})).data
    assert [f["name"] for f in default["files"]] == ["blob.bin", "simulation.pbg", "big.json"]
    assert "content" in {f["name"]: f for f in default["files"]}["simulation.pbg"]
    picked_by_name = {f["name"]: f for f in picked["files"]}
    assert picked_by_name["big.json"]["content"] == "x" * 5000
    assert "content" not in picked_by_name["simulation.pbg"]


async def test_whoami_anonymous_reports_no_principal_error():
    async with asgi_client(server.mcp) as c:
        who = (await c.call_tool("whoami")).data
    assert (who["hosted"], who["token_source"], who["principal"]) == (True, "anonymous", None)
    assert "principal_error" not in who


async def test_hosted_fetch_dataset_inline_and_never_writes():
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("fetch_dataset", {"dataset_id": "abc"})).data
        with pytest.raises(Exception, match="cannot write to your machine"):
            await c.call_tool("fetch_dataset", {"dataset_id": "abc", "dest_dir": "/tmp/x"})
    assert res["content"] == "time,x\n0,1\n"
    assert res["download_url"] == "https://compose.example.org/datasets/abc/content"


# --- private runs: no download link that would answer 404 -----------------------------------


async def test_private_run_results_get_a_note_not_a_dead_link(monkeypatch):
    """Falsifies: fetch_results hands a signed-in caller a download link to their private run.

    A browser link carries no sign-in, so compose-api answers it 404 for a private run (every
    signed-in run unless asked public, v0.5.0). The text inline must still come back."""
    monkeypatch.setenv("VIVA_MCP_INLINE_MAX_BYTES", "1000")
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        res = (await c.call_tool("fetch_results", {"simulation_id": 6})).data
    assert "download_url" not in res
    assert res["download_note"].startswith("run 6 is private, so there is no download link")
    assert 'change_simulation_visibility(6, "public")' in res["download_note"]
    assert {f["name"]: f for f in res["files"]}["simulation.pbg"]["content"] == '{"ok": true}'


@pytest.mark.parametrize("dataset_id", ["priv", "priv-huge"])
async def test_private_run_datasets_get_a_note_not_a_dead_link(dataset_id):
    """Falsifies: fetch_dataset links a dataset of a private run, inline or too large to inline."""
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        res = (await c.call_tool("fetch_dataset", {"dataset_id": dataset_id})).data
    assert "download_url" not in res
    assert res["download_note"].startswith("run 6 is private")
    assert ("content" in res) == (dataset_id == "priv")


async def test_public_run_dataset_too_large_keeps_its_link():
    """Falsifies: gating links on visibility drops the only way to get a public, too-large dataset."""
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("fetch_dataset", {"dataset_id": "huge"})).data
    assert res["download_url"] == "https://compose.example.org/datasets/huge/content"
    assert "download_note" not in res


@pytest.mark.parametrize(
    ("tool", "args", "kind"),
    [
        ("run_biomodel", {"model_id": "BIOMD1"}, "run_biomodel"),
        ("run_biosimulations_project", {"project_id": "P1"}, "run_biosimulations_project"),
        ("run_simulation", {"document": DOC}, "submit"),
    ],
)
@pytest.mark.parametrize("visibility", [None, "public", "private"])
async def test_run_tools_pass_the_asked_visibility(tool, args, kind, visibility):
    """Falsifies: a run tool drops ``visibility`` (a signed-in caller could never ask for a public run),
    or sends one nobody asked for (None must leave compose-api's default: private signed in)."""
    call = dict(args, **({"visibility": visibility} if visibility else {}))
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        await c.call_tool(tool, call)
    assert _calls(kind)[-1][-1]["visibility"] == visibility


async def test_run_tools_refuse_an_unknown_visibility():
    """Falsifies: a visibility compose-api doesn't know reaches it (the schema allows only two)."""
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        with pytest.raises(Exception, match="visibility"):
            await c.call_tool("run_biomodel", {"model_id": "BIOMD1", "visibility": "secret"})
    assert _calls("run_biomodel") == []


async def test_change_simulation_visibility_as_the_caller():
    """Falsifies: the change is made without the caller's own token, or its answer loses the runs
    that changed with it."""
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        res = (await c.call_tool("change_simulation_visibility", {"simulation_id": 6, "visibility": "public"})).data
    assert _calls("change_simulation_visibility") == [("change_simulation_visibility", 6, "public", "user-token")]
    assert res == {"simulation_id": 6, "visibility": "public", "simulation_ids": [6, 7]}


#: compose-api's own refusal of an anonymous private run (compose_api/authorization.py, ownership_at_submit).
PRIVATE_NEEDS_SIGN_IN = "A private run needs a signed-in submitter: sign in, or submit it public"


async def test_compose_apis_reasons_for_a_refusal_reach_the_caller_through_the_real_client(monkeypatch):
    """Falsifies, with the real compose-api client (only the HTTP transport is fake): a 404 or 409 reaches
    the caller as the route and status only, without compose-api's reason (which run or dataset; why it
    can't be cancelled or changed); a reason is shown unescaped, or a non-string detail breaks the
    error; or text compose-api didn't write (a proxy's page) or a 5xx's detail (the cluster's own error,
    from a read; a failed cancel becomes the client's uncertain-outcome error instead) is shown."""
    import functools

    from compose_api_client.ext import ComposeSession

    def answer(request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        if method == "GET" and path == "/simulations/99":
            return httpx.Response(404, json={"detail": "Simulation with id 99 not found."})
        if method == "GET" and path == "/simulations/98":
            return httpx.Response(404, text="<html>ingress: no route to <b>upstream</b></html>")
        if method == "GET" and path == "/simulations/96":
            return httpx.Response(404, json={"detail": "Simulation 96\x1b[31m not found\n- injected line"})
        if method == "GET" and path == "/datasets/0b8e2f6a-2c1d-4e7b-9a55-3f1d2c4b6a01":
            return httpx.Response(404, json={"detail": "Dataset 0b8e2f6a-2c1d-4e7b-9a55-3f1d2c4b6a01 not found."})
        if method == "PATCH" and path == "/simulations/8":
            return httpx.Response(409, json={"detail": {"message": "structured", "code": 7}})
        if method == "GET" and path == "/simulations/97":
            return httpx.Response(500, json={"detail": "database at 10.0.0.8 refused the connection"})
        if method == "DELETE" and path == "/simulations/5":
            return httpx.Response(409, json={"detail": "Simulation 5 has already finished (completed)."})
        if method == "DELETE" and path == "/simulations/4":
            return httpx.Response(502, json={"detail": "sbatch: error: slurmctld at 10.0.0.7 unreachable"})
        if method == "PATCH" and path == "/simulations/6":
            return httpx.Response(409, json={"detail": "Simulation 6 is compared with runs you may not change: 7"})
        return httpx.Response(500)

    monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=httpx.MockTransport(answer)))
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        async def refusal(tool: str, args: dict) -> str:
            with pytest.raises(ToolError) as refused:
                await c.call_tool(tool, args)
            return str(refused.value)

        absent = await refusal("simulation_detail", {"simulation_id": 99})
        absent_results = await refusal("fetch_results", {"simulation_id": 99})
        proxy_page = await refusal("simulation_detail", {"simulation_id": 98})
        finished = await refusal("cancel_simulation", {"simulation_id": 5})
        cluster = await refusal("cancel_simulation", {"simulation_id": 4})
        failed_read = await refusal("simulation_detail", {"simulation_id": 97})
        escaped = await refusal("simulation_detail", {"simulation_id": 96})
        dataset = await refusal("fetch_dataset", {"dataset_id": "0b8e2f6a-2c1d-4e7b-9a55-3f1d2c4b6a01"})
        structured = await refusal("change_simulation_visibility", {"simulation_id": 8, "visibility": "public"})
        compared = await refusal("change_simulation_visibility", {"simulation_id": 6, "visibility": "public"})

    for message in (absent, absent_results):
        assert "(HTTP 404)" in message and "- Simulation with id 99 not found." in message
    assert "(HTTP 404)" in proxy_page and "ingress" not in proxy_page and "<" not in proxy_page
    assert "HTTP 409" in finished and "- Simulation 5 has already finished (completed)." in finished
    assert "- Simulation 6 is compared with runs you may not change: 7" in compared
    assert "HTTP 502" in cluster and "slurmctld" not in cluster and "10.0.0.7" not in cluster
    assert "HTTP 500" in failed_read and "10.0.0.8" not in failed_read  # a 5xx's detail is never shown
    assert "\x1b" not in escaped and "\n- injected line" not in escaped and "Simulation 96" in escaped
    assert "- Dataset 0b8e2f6a-2c1d-4e7b-9a55-3f1d2c4b6a01 not found." in dataset
    assert "HTTP 409" in structured and "structured" not in structured  # only a string detail is shown


async def test_a_caller_without_an_account_is_told_it_needs_one(monkeypatch):
    """Falsifies, with the real compose-api client: compose-api's 401 to a caller without an account
    (cancelling; listing their own runs) reaches it as the client's advice to check a CLI profile's
    sign-in settings, which a connector caller has none of; or a caller with a token whom compose-api
    rejects is told it has no account (its token is what was rejected)."""
    import functools

    from compose_api_client.ext import ComposeSession

    def answer(request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") == "Bearer good-token":
            return httpx.Response(202, json={"simulation_id": 5, "status": "cancelled"})
        return httpx.Response(401, json={"detail": "needs a signed-in caller"}, headers={"WWW-Authenticate": "Bearer"})

    monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=httpx.MockTransport(answer)))
    refused = []
    async with asgi_client(server.mcp) as c:
        for tool, args in (("cancel_simulation", {"simulation_id": 5}), ("list_simulations", {"mine": True})):
            with pytest.raises(ToolError) as e:
                await c.call_tool(tool, args)
            refused.append(str(e.value))
    for message in refused:
        assert server.NEEDS_AN_ACCOUNT in message
        assert "credentials" not in message and "profile" not in message and "auth0_domain" not in message
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer stale-token"}) as c:
        with pytest.raises(ToolError) as e:
            await c.call_tool("list_simulations", {"mine": True})
    assert "rejected this session's credentials" in str(e.value) and server.NEEDS_AN_ACCOUNT not in str(e.value)


async def test_visibility_reaches_compose_api_through_the_real_client(monkeypatch):
    """Falsifies, with the real compose-api client in place of ``_Compose`` (only the HTTP transport is
    fake): a run tool sends a visibility nobody asked for (it must be left to compose-api) or drops an
    asked one; ``_is_public`` misreads a real run detail (a private run gets a link, a public one none);
    the visibility change is sent wrong or its real answer is lost; or an anonymous caller asking for a
    private run doesn't see compose-api's reason."""
    import functools

    from compose_api_client.ext import ComposeSession

    sent: list[httpx.Request] = []
    run_routes = {"/sources/biomodels/BIOMD1/run", "/sources/biosimulations/P1/run", "/simulation/run"}

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        path = request.url.path
        if request.method == "GET" and path in ("/simulations/5", "/simulations/6"):
            sim = int(path.rsplit("/", 1)[1])
            detail = {"simulation_id": sim, "experiment_id": "e", "simulator_id": 1, "container_def_hash": "h"}
            visibility = "private" if sim == 6 else "public"
            return httpx.Response(200, json={**detail, "status": "completed", "visibility": visibility})
        if path == "/results/simulation/results/file":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                z.writestr("simulation.pbg", "{}")
            return httpx.Response(200, content=buf.getvalue())
        if request.method == "PATCH" and path == "/simulations/6":
            return httpx.Response(200, json={"visibility": "public", "simulation_ids": [6, 7]})
        if path in run_routes and request.url.params.get("visibility") == "private" and not request.headers.get("authorization"):
            return httpx.Response(400, json={"detail": PRIVATE_NEEDS_SIGN_IN})
        return httpx.Response(400, json={"detail": "probe"})

    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=transport))
    runs = [
        ("run_biomodel", {"model_id": "BIOMD1"}),
        ("run_biosimulations_project", {"project_id": "P1"}),
        ("run_simulation", {"document": DOC}),
    ]
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        for tool, args in runs:
            for visibility in (None, "public"):
                with pytest.raises(Exception, match="probe"):
                    await c.call_tool(tool, {**args, **({"visibility": visibility} if visibility else {})})
        private = (await c.call_tool("fetch_results", {"simulation_id": 6})).data
        public = (await c.call_tool("fetch_results", {"simulation_id": 5})).data
        changed = (await c.call_tool("change_simulation_visibility", {"simulation_id": 6, "visibility": "public"})).data
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match=PRIVATE_NEEDS_SIGN_IN):
            await c.call_tool("run_biomodel", {"model_id": "BIOMD1", "visibility": "private"})

    asked = [(r.url.path, r.url.params.get("visibility")) for r in sent if r.url.path in run_routes]
    assert asked == [
        ("/sources/biomodels/BIOMD1/run", None),
        ("/sources/biomodels/BIOMD1/run", "public"),
        ("/sources/biosimulations/P1/run", None),
        ("/sources/biosimulations/P1/run", "public"),
        ("/simulation/run", None),
        ("/simulation/run", "public"),
        ("/sources/biomodels/BIOMD1/run", "private"),
    ]
    assert "download_url" not in private and private["download_note"].startswith("run 6 is private")
    assert public["download_url"] == "https://compose.example.org/results/simulation/results/file?simulation_id=5"
    assert "download_note" not in public
    patch = [r for r in sent if r.method == "PATCH"]
    assert [(r.url.path, json.loads(r.content)) for r in patch] == [("/simulations/6", {"visibility": "public"})]
    assert changed == {"simulation_id": 6, "visibility": "public", "simulation_ids": [6, 7]}


def _submits_through_the_real_client(monkeypatch) -> list[httpx.Request]:
    """Put the real compose-api client in place of ``_Compose`` (only the HTTP transport is fake) and
    return the list each ``POST /simulation/run`` it sends is appended to (answered 400 "probe")."""
    import functools

    from compose_api_client.ext import ComposeSession

    sent: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/simulation/run":
            sent.append(request)
        return httpx.Response(400, json={"detail": "probe"})

    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=transport))
    return sent


@pytest.mark.parametrize(
    ("args", "environment", "simulator"),
    [
        ({}, "registry_env", None),
        ({"environment": "mash-034e5f30bb"}, "mash-034e5f30bb", None),
        ({"simulator": "viva-biogears"}, None, "viva-biogears"),
    ],
    ids=["none-named", "environment-named", "simulator-named"],
)
async def test_a_hosted_run_always_names_its_environment(monkeypatch, args, environment, simulator):
    """Falsifies: a hosted ``run_simulation`` reaches compose-api with no environment named, which lets
    compose-api infer one, and for a signed-in caller make and build a new environment for a document no
    environment covers (docs/mcp-and-builds.md); or a named environment is replaced; or the default is
    added beside ``simulator``, which compose-api refuses as a disagreement. Checked on the real client's
    request, so it also fails if the client stops sending ``environment``."""
    sent = _submits_through_the_real_client(monkeypatch)
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        with pytest.raises(ToolError, match="probe"):
            await c.call_tool("run_simulation", {"document": DOC, **args})
    [request] = sent
    assert request.url.params.get("environment") == environment
    assert request.url.params.get("simulator") == simulator


async def test_the_switch_never_applies_to_a_hosted_bearer_run(monkeypatch):
    """Falsifies: with the environment-builds switch on, a hosted run by a caller's bearer token is left to compose-api's
    inference, which for a signed-in caller makes and builds a mash-up: the switch is for a person's own stored login
    on their own computer, never another person's credential on a shared server."""
    monkeypatch.setenv(server.ENVIRONMENT_BUILDS_VAR, "1")
    sent = _submits_through_the_real_client(monkeypatch)
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        with pytest.raises(ToolError, match="probe"):
            await c.call_tool("run_simulation", {"document": DOC})
    [request] = sent
    assert request.url.params.get("environment") == "registry_env"


async def test_a_signed_in_run_names_its_environment_with_hosted_mode_off(monkeypatch, tmp_path):
    """Falsifies: turning hosted mode off (``VIVA_MCP_HOSTED=0``) on a server whose callers sign in lets
    their runs reach compose-api with no environment named, where inference can build one for them.
    Sign-in itself is stood in for (``mcp.auth`` set, the caller's token given); tests/test_sign_in.py runs
    the real one."""
    monkeypatch.setenv("VIVA_MCP_HOSTED", "0")
    monkeypatch.setattr(server.mcp, "auth", object())
    monkeypatch.setattr(server, "_signed_in_token", lambda: SimpleNamespace(token="signed-in-token"))
    sent = _submits_through_the_real_client(monkeypatch)
    doc = tmp_path / "model.pbg"
    doc.write_text(DOC)
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="probe"):
            await c.call_tool("run_simulation", {"document_path": str(doc)})
    [request] = sent
    assert request.url.params.get("environment") == "registry_env"
    assert request.headers["authorization"] == "Bearer signed-in-token"


async def test_a_local_run_leaves_the_environment_to_compose_api(monkeypatch, tmp_path):
    """Falsifies: the default environment reaches an anonymous local (stdio) run, which compose-api leaves
    to infer from the document's classes as before. The run is anonymous on purpose (``public=True``: without
    that the connector refuses it, tests/test_security.py). A local run with an account (a token, or a stored
    ``compose-api auth login``) does name one: tests/test_login.py."""
    monkeypatch.setenv("VIVA_MCP_HOSTED", "0")
    sent = _submits_through_the_real_client(monkeypatch)
    doc = tmp_path / "model.pbg"
    doc.write_text(DOC)
    async with Client(server.mcp) as c:
        with pytest.raises(ToolError, match="probe"):
            await c.call_tool("run_simulation", {"document_path": str(doc), "public": True})
    [request] = sent
    assert "environment" not in request.url.params


#: Production compose-api's answer to GET /registry/environments/registry_env/manifest (0.7.131, 2026-12-15).
REGISTRY_ENV_MANIFEST = json.loads((Path(__file__).parent / "fixtures" / "registry_env_manifest.json").read_text())


def _manifests_through_the_real_client(monkeypatch) -> list[httpx.Request]:
    """The real compose-api client in place of ``_Compose`` (only the HTTP transport is fake): registry_env's
    manifest is production's recorded answer; any other name gets compose-api's 404."""
    import functools

    from compose_api_client.ext import ComposeSession

    sent: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if request.url.raw_path == b"/registry/environments/registry_env/manifest":
            return httpx.Response(200, json=REGISTRY_ENV_MANIFEST)
        name = request.url.path.removeprefix("/registry/environments/").removesuffix("/manifest")
        return httpx.Response(404, json={"detail": f"no environment {name!r}"})

    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=transport))
    return sent


async def test_environment_manifest_gives_each_class_its_schema_and_ports(monkeypatch):
    """Falsifies: the tool asks the wrong route, or the real client's parsing of a real compose-api answer
    loses what a composite is written from (each class's module, name, config schema, ports, description)."""
    sent = _manifests_through_the_real_client(monkeypatch)
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("environment_manifest", {"name": "registry_env"})).structured_content
    assert [r.url.raw_path for r in sent] == [b"/registry/environments/registry_env/manifest"]
    assert res["environment"] == "registry_env"
    assert res["manifest"] == REGISTRY_ENV_MANIFEST  # every field, nested schemas and `errors` included
    copasi = next(k for k in res["manifest"]["components"] if k["name"] == "CopasiUTCStep")
    assert copasi["config_schema"] and copasi["inputs"] and copasi["outputs"]  # not an empty shell


async def test_environment_manifest_passes_on_compose_apis_not_found_and_stays_on_its_route(monkeypatch):
    """Falsifies: an unknown (or hidden) environment's 404 loses compose-api's reason."""
    sent = _manifests_through_the_real_client(monkeypatch)
    async with asgi_client(server.mcp) as c:
        with pytest.raises(ToolError, match="no environment 'nope'"):
            await c.call_tool("environment_manifest", {"name": "nope"})
    assert [r.url.raw_path for r in sent] == [b"/registry/environments/nope/manifest"]


@pytest.mark.parametrize("name", ["", "a/b", "x" * 129, ".", ".."])
async def test_environment_manifest_refuses_a_name_that_is_not_one_path_segment(monkeypatch, name):
    """Falsifies: an empty, slashed, overlong, or dot-only name is sent on (or comes back as the client's
    misleading "refused to send a request" instead of a bad-argument error). The schema must refuse it first."""
    sent = _manifests_through_the_real_client(monkeypatch)
    async with asgi_client(server.mcp) as c:
        with pytest.raises(ToolError) as refused:
            await c.call_tool("environment_manifest", {"name": name})
    assert sent == [] and "refused to send" not in str(refused.value)


async def test_a_tokens_catalog_answer_never_reaches_the_anonymous_cache(monkeypatch):
    """Falsifies: a role holder's answer is stored for everyone when compose-api has not (yet) accepted
    the token: its check still running, or failed on a 5xx or a timeout (stood in for here). compose-api
    shows a private repository's environment only to its role holders and answers 404 to anyone else.
    Also falsifies: the cache stops serving requests without a token, or keys a manifest by tool alone."""
    import functools

    from compose_api_client.ext import ComposeSession

    sent: list[tuple[str, str | None]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        name = request.url.path.removeprefix("/registry/environments/").removesuffix("/manifest")
        sent.append((name, request.headers.get("authorization")))
        if name == "registry_env" or (name == "private-env" and request.headers.get("authorization") == "Bearer holder"):
            return httpx.Response(200, json={**REGISTRY_ENV_MANIFEST, "environment": {"name": name}})
        return httpx.Response(404, json={"detail": f"no environment {name!r}"})

    monkeypatch.setattr(server, "ComposeSession", functools.partial(ComposeSession, transport=httpx.MockTransport(answer)))
    monkeypatch.setattr(server, "_token_accepted", lambda: False)
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer holder"}) as holder:
        res = (await holder.call_tool("environment_manifest", {"name": "private-env"})).structured_content
        assert res["manifest"]["environment"]["name"] == "private-env"
    async with asgi_client(server.mcp) as anonymous:
        with pytest.raises(ToolError, match="no environment 'private-env'"):
            await anonymous.call_tool("environment_manifest", {"name": "private-env"})
        for _ in range(2):
            await anonymous.call_tool("environment_manifest", {"name": "registry_env"})
    assert sent == [("private-env", "Bearer holder"), ("private-env", None), ("registry_env", None)]


async def test_change_simulation_visibility_needs_an_account():
    """Falsifies: an anonymous caller's visibility change reaches compose-api, whose 401 the client words
    as a problem with this session's credentials (none were sent)."""
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match="needs a compose-api account"):
            await c.call_tool("change_simulation_visibility", {"simulation_id": 6, "visibility": "public"})
    assert _calls("change_simulation_visibility") == []


async def test_making_a_run_public_is_marked_destructive_and_the_note_says_ask_first(monkeypatch):
    """Falsifies: a client that confirms destructive calls lets a model make a run world-readable
    unasked, or the private-run note invites it to without asking the user."""
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        tool = next(t for t in await c.list_tools() if t.name == "change_simulation_visibility")
        note = (await c.call_tool("fetch_results", {"simulation_id": 6})).data["download_note"]
    assert tool.annotations.destructive_hint is True
    assert "ask the user first" in note


# --- anonymous vs account -------------------------------------------------------------------


async def test_anonymous_upload_refused_but_curated_runs_allowed():
    """Falsifies: an anonymous hosted caller can upload an arbitrary composite."""
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match="needs a compose-api account"):
            await c.call_tool("run_simulation", {"document": DOC})
        res = (await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})).data
    assert _calls("submit") == []
    assert res["simulation_ids"] == [11]
    assert _calls("run_biomodel")[0][2]["tags"] == ("viva-mcp",)


async def test_bearer_header_uploads_content_as_that_user():
    """Falsifies: the request's bearer token is not what reaches compose-api (e.g. if the
    ``include={"authorization"}`` opt-in were dropped, FastMCP would strip the header and the
    upload would be refused as anonymous). Also checks the content travels as a .pbg file the
    server owns, tagged viva-mcp."""
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        res = (await c.call_tool("run_simulation", {"document": DOC})).data
    assert res["simulation_id"] == 7
    [(_, name, text, kw)] = _calls("submit")
    assert (name, text, kw["tags"]) == ("composite.pbg", DOC, ("viva-mcp",))
    assert _Compose.sessions[-1]["token"] == "user-token"


async def test_a_bearer_header_is_an_account_on_a_non_hosted_http_server(monkeypatch):
    """Falsifies: the anonymous-run refusal (security audit, step 4) reads a signal that leaves out the request's
    bearer token, so a person who sends one to a private HTTP deployment with hosted mode off (so the hosted rule
    that refuses anonymous uploads does not apply) is refused as anonymous."""
    monkeypatch.setenv("VIVA_MCP_HOSTED", "0")
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer user-token"}) as c:
        res = (await c.call_tool("run_simulation", {"document": DOC})).data
    assert res["simulation_id"] == 7
    assert _Compose.sessions[-1]["token"] == "user-token"


# --- without sign-in (VIVA_MCP_AUTH=none): only one well-formed bearer token is taken ----------

#: Authorization values that are not one well-formed bearer token: another kind of credential, a bare
#: token, two tokens, and a token over the length cap.
BAD_AUTHORIZATION = ["Basic dXNlcjpwYXNz", "raw-token", "Bearer a b", "Bearer " + "a" * (server.MAX_BEARER_LENGTH + 1)]


def _without_sign_in():
    """The HTTP app as ``main`` serves it with ``VIVA_MCP_AUTH=none``."""
    return asgi_server(server.mcp, middleware=server._http_middleware("none"))


@pytest.mark.parametrize("header", BAD_AUTHORIZATION)
async def test_without_sign_in_a_malformed_authorization_header_is_refused(header):
    """Falsifies: without sign-in, an Authorization header that is not one well-formed bearer token
    is quietly dropped (the caller then acts anonymously, whose runs are public) or reaches compose-api."""
    async with _without_sign_in() as app:
        async with app.http_client() as http:
            r = await http.post("/mcp", headers={"Authorization": header}, json={})
        assert r.status_code == 400
        assert r.headers["www-authenticate"] == 'Bearer error="invalid_request"'
        assert r.json() == {"error": "invalid_request", "error_description": server.BEARER_REFUSAL}
        with pytest.raises(Exception, match="Server returned an error response"):  # the MCP client's words for it
            async with app.client(headers={"Authorization": header}) as c:
                await c.call_tool("whoami", {})
    assert _Compose.sessions == []


@pytest.mark.parametrize("raw", [b"Bearer abc\xa0", b"\x85Bearer abc", b"Bearer\tabc"])
async def test_without_sign_in_bytes_a_real_server_passes_through_are_refused(raw):
    """Falsifies: a header the HTTP server hands on byte for byte (h11 keeps latin-1 bytes such as NBSP,
    and a tab) is trimmed into a token and sent on. Driven at the ASGI layer, because an HTTP client
    won't send these bytes."""
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    async def app(scope, receive, send):  # what the check lets through reaches here
        sent.append({"type": "passed"})

    scope = {"type": "http", "method": "POST", "path": "/mcp", "headers": [(b"authorization", raw)]}
    await server._BearerOnly(app)(scope, receive, send)
    assert sent[0]["type"] == "http.response.start" and sent[0]["status"] == 400


async def test_without_sign_in_two_authorization_headers_are_refused():
    """Falsifies: with two Authorization headers, one of them is picked silently."""
    async with _without_sign_in() as app:
        async with app.http_client() as http:
            r = await http.post("/mcp", headers=[("Authorization", "Bearer a"), ("Authorization", "Bearer b")], json={})
    assert r.status_code == 400 and r.json()["error"] == "invalid_request"


@pytest.mark.parametrize("header", ["Bearer user-token", "bearer user-token"])
async def test_without_sign_in_a_bearer_token_still_reaches_compose_api(header):
    """The positive control for the refusals above: the check lets a good token (any scheme case) through."""
    async with _without_sign_in() as app:
        async with app.client(headers={"Authorization": header}) as c:
            res = (await c.call_tool("run_simulation", {"document": DOC})).data
    assert res["simulation_id"] == 7
    assert _Compose.sessions[-1]["token"] == "user-token"


async def test_without_sign_in_no_header_is_still_anonymous():
    async with _without_sign_in() as app:
        async with app.client() as c:
            me = (await c.call_tool("whoami", {})).structured_content
    assert me["token_source"] == "anonymous"


async def test_document_must_be_json():
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer t"}) as c:
        with pytest.raises(Exception, match="not valid JSON"):
            await c.call_tool("run_simulation", {"document": "not json"})


async def test_stdio_mode_keeps_local_paths(monkeypatch, tmp_path):
    """Falsifies: the hosted guards changed local (stdio) behaviour."""
    monkeypatch.setenv("VIVA_MCP_HOSTED", "0")
    doc = tmp_path / "model.pbg"
    doc.write_text(DOC)
    async with Client(server.mcp) as c:
        # public=True: an anonymous local run is now an explicit choice (step 4), not silent.
        res = (await c.call_tool("run_simulation", {"document_path": str(doc), "public": True})).data
    assert res["simulation_id"] == 7
    assert _calls("submit")[0][1] == "model.pbg"


# --- request policy (the real middleware, installed as main() installs it) --------------------


async def test_rate_limit_anonymous_shared_and_only_accepted_tokens_get_their_own(monkeypatch):
    """Falsifies: anonymous traffic is unlimited; a made-up bearer string buys a fresh allowance
    (review finding 3); or an anonymous flood blocks a caller whose token compose-api accepted."""
    monkeypatch.setenv("VIVA_MCP_ANON_RPS", "0.001")
    monkeypatch.setenv("VIVA_MCP_ANON_BURST", "8")
    monkeypatch.setenv("VIVA_MCP_RATE_RPS", "0.001")
    monkeypatch.setenv("VIVA_MCP_RATE_BURST", "30")
    server._install_hosted_middleware(server.mcp)
    # A real account verifies once (a call to compose-api's /auth/me), then has its own bucket.
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer someone"}) as c:
        await c.call_tool("catalog")
    assert _calls("whoami") == [("whoami", "someone")]
    with pytest.raises(Exception, match="Rate limit exceeded for anonymous callers"):
        async with asgi_client(server.mcp) as c:
            for _ in range(10):
                await c.call_tool("catalog")
    # A token compose-api rejects counts as anonymous: the shared bucket is empty, so it is refused.
    with pytest.raises(Exception, match="Rate limit exceeded for anonymous callers"):
        async with asgi_client(server.mcp, headers={"Authorization": "Bearer made-up-1"}) as c:
            await c.call_tool("catalog")
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer someone"}) as c:
        await c.call_tool("catalog")
    assert _calls("whoami") == [("whoami", "someone")]  # accepted once, remembered


async def test_verified_token_has_its_own_limit(monkeypatch):
    """Falsifies: an accepted token is never limited once it leaves the anonymous bucket."""
    monkeypatch.setenv("VIVA_MCP_RATE_RPS", "0.001")
    monkeypatch.setenv("VIVA_MCP_RATE_BURST", "4")
    server._install_hosted_middleware(server.mcp)
    with pytest.raises(Exception, match="Rate limit exceeded for this token"):
        async with asgi_client(server.mcp, headers={"Authorization": "Bearer someone"}) as c:
            for _ in range(10):
                await c.call_tool("catalog")


async def test_run_budget_charges_every_run_a_call_starts(monkeypatch):
    """Falsifies: the budget counts calls, not runs (review finding 1). A curated model runs once
    per solver and SED-ML task; one call that starts three runs spends three."""
    monkeypatch.setenv("VIVA_MCP_RUNS_PER_HOUR", "0.001")
    monkeypatch.setenv("VIVA_MCP_RUN_BURST", "3")
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("run_biomodel", {"model_id": "TASKS3"})).data
        assert len(res["simulation_ids"]) == 3
        with pytest.raises(Exception, match="simulation budget is used up"):
            await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})
    assert [c[1] for c in _calls("run_biomodel")] == ["TASKS3"]


async def test_run_budget_refunds_calls_that_start_nothing(monkeypatch):
    """Falsifies: failed run calls spend the budget (review finding 2), so a trickle of bad calls
    holds the whole server at zero while leaving no tagged runs behind."""
    monkeypatch.setenv("VIVA_MCP_RUNS_PER_HOUR", "0.001")
    monkeypatch.setenv("VIVA_MCP_RUN_BURST", "1")
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        for _ in range(3):
            with pytest.raises(Exception, match="nothing was found|404|no such model"):
                await c.call_tool("run_biomodel", {"model_id": "MISSING"})
        await c.call_tool("run_biosimulations_project", {"project_id": "no-comparisons"})  # 0 runs
        await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})
        with pytest.raises(Exception, match="simulation budget is used up"):
            await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})


def _policy():
    [policy] = [m for m in server.mcp.middleware if isinstance(m, server._HostedPolicy)]
    return policy


async def test_run_budget_charges_runs_of_a_cancelled_call(monkeypatch):
    """Falsifies: a caller who cancels a run call mid-flight pays one run for many (second review,
    finding 1). The tool's thread finishes and starts its runs whatever the caller does."""
    monkeypatch.setenv("VIVA_MCP_RUNS_PER_HOUR", "0.001")
    monkeypatch.setenv("VIVA_MCP_RUN_BURST", "5")
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        with anyio.move_on_after(0.1):
            await c.call_tool("run_biomodel", {"model_id": "SLOW3"})
        await anyio.sleep(0.6)  # the tool's thread completes: three runs started
    assert _policy().budget.tokens <= 2.01


async def test_run_budget_keeps_the_charge_when_the_outcome_is_uncertain(monkeypatch):
    """Falsifies: a submission that may have started runs is refunded (second review, finding 2)."""
    monkeypatch.setenv("VIVA_MCP_RUNS_PER_HOUR", "0.001")
    monkeypatch.setenv("VIVA_MCP_RUN_BURST", "1")
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match="may have reached"):
            await c.call_tool("run_biomodel", {"model_id": "UNCERTAIN"})
        with pytest.raises(Exception, match="simulation budget is used up"):
            await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})


async def test_waiting_fetches_do_not_hold_worker_threads(monkeypatch):
    """Falsifies: fetches queued for a download slot occupy the shared worker-thread pool, so
    unrelated tools stall (second review, finding 3)."""
    monkeypatch.setenv("VIVA_MCP_FETCH_CONCURRENCY", "1")
    monkeypatch.setattr(server, "_FETCH_WAIT", 2.0)
    server._install_hosted_middleware(server.mcp)
    limiter = anyio.to_thread.current_default_thread_limiter()
    monkeypatch.setattr(limiter, "total_tokens", 4)
    release = anyio.Event()
    original = _Compose.results

    def slow_results(self, simulation_id):
        anyio.from_thread.run(release.wait)  # holds the only download slot until released
        return original(self, simulation_id)

    monkeypatch.setattr(_Compose, "results", slow_results)
    async with asgi_client(server.mcp) as c:
        async with anyio.create_task_group() as tg:
            for i in range(6):
                tg.start_soon(_ignore_errors, c.call_tool("fetch_results", {"simulation_id": i}))
            await anyio.sleep(0.2)
            try:
                with anyio.fail_after(1.0):  # not starved by the fetches waiting for a slot
                    await c.call_tool("simulation_status", {"simulation_id": 1})
            finally:
                release.set()


async def _ignore_errors(awaitable):
    try:
        await awaitable
    except Exception:
        pass


async def test_rejected_token_is_checked_once_not_per_request(monkeypatch):
    """Falsifies: every request carrying a made-up token makes compose-api check it again
    (second review, finding 4)."""
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer made-up-2"}) as c:
        for _ in range(5):
            await c.call_tool("catalog")
    assert len(_calls("whoami")) == 1


async def test_hosted_fetch_dataset_too_large_is_not_downloaded():
    """Falsifies: a hosted server pulls an advertised-huge dataset into memory (review finding 4)."""
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("fetch_dataset", {"dataset_id": "huge"})).data
    assert (res["bytes"], res["truncated"]) == (10**9, True)
    assert "content" not in res and _calls("dataset_content") == []


@pytest.mark.parametrize("tool", ["fetch_results", "read_results_table"])  # each pulls an archive into memory
async def test_hosted_fetches_refuse_when_every_slot_is_busy(monkeypatch, tool):
    """Falsifies: concurrent hosted downloads are unbounded (review finding 4), for every tool
    that pulls a results archive into memory."""
    monkeypatch.setattr(server, "_FETCH_WAIT", 0.05)
    server._install_hosted_middleware(server.mcp)
    slots = _policy().fetch_slots
    for _ in range(2):  # VIVA_MCP_FETCH_CONCURRENCY defaults to 2
        await slots.acquire()
    try:
        async with asgi_client(server.mcp) as c:
            with pytest.raises(Exception, match="busy fetching other results"):
                await c.call_tool(tool, {"simulation_id": 5})
    finally:
        for _ in range(2):
            slots.release()
    assert _calls("results") == []


async def test_internal_compose_address_never_reaches_the_caller(monkeypatch):
    """Falsifies: an in-cluster compose-api address leaks in whoami or an error (review finding 11)."""
    monkeypatch.setenv("COMPOSE_API_URL", "http://api.internal:8000")
    async with asgi_client(server.mcp) as c:
        who = (await c.call_tool("whoami")).data
        with pytest.raises(Exception) as info:
            await c.call_tool("catalog")
    assert who["base_url"] == "https://compose.example.org"
    assert "api.internal" not in str(info.value)
    assert "cannot reach https://compose.example.org" in str(info.value)


async def test_tool_call_log_escapes_caller_supplied_names(caplog):
    """Falsifies: a caller can forge log lines through the tool name (review finding 10)."""
    server._install_hosted_middleware(server.mcp)
    caplog.set_level("INFO", logger="viva_mcp")
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception):
            await c.call_tool("catalog\ntool_call tool=forged caller=token")
    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("tool_call")]
    assert "\n" not in line and "\\n" in line


def test_main_warns_when_a_server_token_is_set_in_hosted_mode(monkeypatch, caplog):
    """Falsifies: a hosted server silently lets every anonymous caller act as its own account (finding 5)."""
    monkeypatch.delenv("VIVA_MCP_HOSTED")
    monkeypatch.setenv("VIVA_MCP_AUTH", "none")
    monkeypatch.setenv("COMPOSE_API_TOKEN", "service-token")
    monkeypatch.setattr(server.mcp, "run", lambda **kw: None)
    monkeypatch.setattr("sys.argv", ["viva-mcp", "--transport", "http"])
    caplog.set_level("WARNING", logger="viva_mcp")
    server.main()
    assert any("COMPOSE_API_TOKEN is set on a hosted server" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("transport, warned", [("http", True), ("stdio", False)])
def test_main_warns_when_callers_do_not_sign_in(monkeypatch, caplog, transport, warned):
    """Falsifies: a server reachable over HTTP without sign-in starts silently, though anyone who can
    reach it may call it and callers' tokens are sent on to compose-api."""
    monkeypatch.delenv("VIVA_MCP_HOSTED")
    monkeypatch.setenv("VIVA_MCP_AUTH", "none")
    monkeypatch.setattr(server.mcp, "run", lambda **kw: None)
    monkeypatch.setattr("sys.argv", ["viva-mcp", "--transport", transport])
    caplog.set_level("WARNING", logger="viva_mcp")
    server.main()
    assert any("VIVA_MCP_AUTH=none" in r.getMessage() for r in caplog.records) is warned


async def test_run_budget_is_global_and_not_drained_by_refused_uploads(monkeypatch):
    """Falsifies: run tools have no server-wide cap, or refused anonymous uploads spend it."""
    monkeypatch.setenv("VIVA_MCP_RUNS_PER_HOUR", "0.001")
    monkeypatch.setenv("VIVA_MCP_RUN_BURST", "1")
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        for _ in range(3):
            with pytest.raises(Exception, match="needs a compose-api account"):
                await c.call_tool("run_simulation", {"document": DOC})
        await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer other"}) as c:
        with pytest.raises(Exception, match="simulation budget is used up"):
            await c.call_tool("run_biosimulations_project", {"project_id": "Lotka-Volterra-Andrews"})
    assert len(_calls("run_biomodel")) == 1
    assert _calls("run_biosimulations_project") == []


async def test_kill_switch_stops_runs_not_browsing(monkeypatch):
    monkeypatch.setenv("VIVA_MCP_COMPUTE", "off")
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match="switched off"):
            await c.call_tool("run_biomodel", {"model_id": "BIOMD0000000012"})
        await c.call_tool("catalog")
    assert _calls("run_biomodel") == []


async def test_catalog_cached_for_anonymous_only():
    """Falsifies: catalog responses are shared across tokens (compose-api filters by role), or
    anonymous catalog calls all reach compose-api."""
    server._install_hosted_middleware(server.mcp)
    async with asgi_client(server.mcp) as c:
        await c.call_tool("catalog")
        await c.call_tool("catalog")
    assert len(_calls("catalog")) == 1
    async with asgi_client(server.mcp, headers={"Authorization": "Bearer t"}) as c:
        await c.call_tool("catalog")
        await c.call_tool("catalog")
    assert len(_calls("catalog")) == 3


def test_main_http_turns_on_hosted_mode_and_installs_policy_once(monkeypatch):
    monkeypatch.delenv("VIVA_MCP_HOSTED")
    monkeypatch.setenv("VIVA_MCP_AUTH", "none")
    monkeypatch.setattr(server.mcp, "run", lambda **kw: None)
    monkeypatch.setattr("sys.argv", ["viva-mcp", "--transport", "http"])
    server.main()
    server.main()
    assert server._hosted()
    assert sum(isinstance(m, server._HostedPolicy) for m in server.mcp.middleware) == 1
    import logging

    assert logging.getLogger("httpx").level == logging.WARNING  # main() configures hosted logging


def test_main_stdio_installs_no_policy(monkeypatch):
    monkeypatch.delenv("VIVA_MCP_HOSTED")
    monkeypatch.delenv("VIVA_MCP_TRANSPORT", raising=False)
    monkeypatch.setattr(server.mcp, "run", lambda **kw: None)
    monkeypatch.setattr("sys.argv", ["viva-mcp"])
    server.main()
    assert not server._hosted()
    assert not any(isinstance(m, server._HostedPolicy) for m in server.mcp.middleware)


# ---- logging: what a caller asked for stays out of the hosted server's logs ----


async def test_access_log_keeps_paths_but_not_query_strings(monkeypatch):
    """Falsifies: uvicorn's access log records the sign-in callback's authorization code and state.

    Starts a real uvicorn server the way production does (FastMCP passes uvicorn its default logging
    config, applied when the server's Config is built, after ``_configure_hosted_logging``) and sends
    it the request Auth0's redirect makes."""
    import socket

    import uvicorn

    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(root, "level", logging.WARNING)
    access = logging.getLogger("uvicorn.access")
    monkeypatch.setattr(access, "filters", [])
    server._configure_hosted_logging()

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    config = uvicorn.Config(server.mcp.http_app(path="/mcp"), log_level="info", lifespan="off")
    records: list[logging.LogRecord] = []
    capture = logging.Handler()
    capture.emit = records.append
    access.addHandler(capture)  # after Config applied uvicorn's own logging config, as in production
    uvicorn_server = uvicorn.Server(config)
    async with anyio.create_task_group() as tg:
        tg.start_soon(uvicorn_server.serve, [sock])
        while not uvicorn_server.started:
            await anyio.sleep(0.01)
        port = sock.getsockname()[1]
        async with httpx.AsyncClient() as client:
            await client.get(f"http://127.0.0.1:{port}/auth/callback?code=SECRET-CODE&state=SECRET-STATE")
        uvicorn_server.should_exit = True
    access.removeHandler(capture)

    lines = [record.getMessage() for record in records]
    assert any("/auth/callback" in line for line in lines), lines  # the request was logged
    assert not any("SECRET" in line for line in lines), lines


def test_hosted_logging_keeps_request_addresses_out(monkeypatch):
    """A compose-api request address (search words, ids) is never logged; the server's own records are.

    Reproduces a production start: the root logger has no handlers until ``_configure_hosted_logging``
    runs, so its ``basicConfig`` takes effect (under pytest root already has handlers, which would make
    it a no-op). The request goes through a real ``ComposeSession`` over httpx, so this fails if httpx's
    INFO line ("HTTP Request: GET <url>") gets through, as it did under plain ``basicConfig(INFO)``, and
    fails if the configuration stops letting the server's INFO records through.
    """
    import logging

    from compose_api_client.ext import ComposeSession

    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(root, "level", logging.WARNING)
    server._configure_hosted_logging()
    records: list[logging.LogRecord] = []
    capture = logging.Handler()
    capture.emit = records.append
    root.addHandler(capture)

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=[]))
    with ComposeSession(base_url="https://compose.example", transport=transport) as s:
        s.biomodels_search("secret-search-words", limit=3)
    server.logger.info("tool_call tool=%r caller=%s", "search_biomodels", "anonymous")

    logged = "\n".join(record.getMessage() for record in records)
    assert "secret-search-words" not in logged
    assert "tool_call tool='search_biomodels'" in logged


# ---- read_results_table: a large table's numbers reach the caller, reduced to fit ----


async def test_read_results_table_returns_a_large_report_reduced_to_fit(monkeypatch):
    """Falsifies: a results table over the inline budget never reaches the caller (walkthrough 0:
    fetch_results marked the 285 KB report truncated, and Claude could neither plot nor summarize it);
    or the reduction loses the table's true extremes, its first or last row, or its time column."""
    monkeypatch.setenv("VIVA_MCP_INLINE_MAX_BYTES", "8000")
    async with asgi_client(server.mcp) as c:
        listed = (await c.call_tool("fetch_results", {"simulation_id": TABLE_RUN})).data
        res = (await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN})).data
    report = {f["name"]: f for f in listed["files"]}["reports/model/report_for_task1.csv"]
    assert report.get("truncated") is True and "content" not in report  # the gap this tool closes
    assert "read_results_table" in listed["hint"]  # and fetch_results points the caller to it

    assert res["file"] == "reports/model/report_for_task1.csv"  # the report, not results.csv
    assert [t["name"] for t in res["tables"]] == ["reports/model/report_for_task1.csv", "results.csv", "a.csv"]
    assert res["constants"] == {"beta": "0.2", "n": "2.0"}
    lines = res["content"].splitlines()
    assert lines[0] == "Time,PX,PY,PZ"
    assert len(json.dumps(res).encode()) <= 8000  # the whole answer, not only the table, fits
    assert res["rows_total"] == 1001 and res["every_nth"] > 1
    assert 301 % res["every_nth"] != 0  # row 301 is not one of the rows it kept
    assert res["rows_returned"] == len(lines) - 1 < 1001
    assert lines[1].startswith("0.0,") and lines[-1].startswith("10.0,")
    assert "1000.123456789" not in res["content"]  # the peak row was thinned out of the rows...
    assert res["stats"]["PX"]["max"] == 1000.123456789  # ...but the stats come from every row
    assert res["stats"]["PX"]["max_at"] == 3.01
    assert res["stats"]["PY"]["last"] == 250.0


async def test_read_results_table_named_columns_and_files(monkeypatch):
    """Falsifies: a caller can't narrow the table to the columns they asked for (in their order,
    with time kept) and get every row back, or can't pick another table."""
    async with asgi_client(server.mcp) as c:
        res = (await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN, "columns": ["PZ", "PX"]})).data
        other = (await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN, "file": "results.csv"})).data
        few = (await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN, "max_rows": 11})).data
    assert res["content"].splitlines()[0] == "Time,PZ,PX"
    assert (res["rows_returned"], res["every_nth"]) == (1001, 1)
    assert "1000.123456789" in res["content"]
    assert other["content"] == "row,PX,PY\n0,1,2\n" and other["stats"]["PX"]["max"] == 1.0
    assert "columns" not in res and other["columns"] == ["PX", "PY"]
    assert (few["rows_returned"], few["every_nth"]) == (11, 100)


async def test_read_results_table_refusals_name_what_exists(monkeypatch):
    """Falsifies: a wrong table or column name fails without saying what the caller could ask for."""
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match=r"no table named 'x.csv'.*'results.csv'"):
            await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN, "file": "x.csv"})
        with pytest.raises(Exception, match=r"no column named \['QQ'\].*'PX'"):
            await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN, "columns": ["QQ"]})
        with pytest.raises(Exception, match="have no CSV table"):
            await c.call_tool("read_results_table", {"simulation_id": 5})
    monkeypatch.setenv("VIVA_MCP_INLINE_MAX_BYTES", "20")
    async with asgi_client(server.mcp) as c:
        with pytest.raises(Exception, match="too many to show in one answer"):
            await c.call_tool("read_results_table", {"simulation_id": TABLE_RUN})


def _table(monkeypatch, csv_text, sid=8, name="reports/m/r.csv"):
    monkeypatch.setitem(ARCHIVES, sid, {name: csv_text})
    return sid


async def _read(sid, **kw):
    async with asgi_client(server.mcp) as c:
        return (await c.call_tool("read_results_table", {"simulation_id": sid, **kw})).data


async def test_read_results_table_survives_nan_inf_blank_and_a_non_numeric_time(monkeypatch):
    """Falsifies: one NaN, infinity or blank cell fails the whole call (JSON can't carry NaN), or a
    time column that isn't numbers crashes the stats (review findings 2 and 3)."""
    sid = _table(monkeypatch, "Time,A,B\nt0,5,nan\nt1,-inf,2\nt2,,3\nt3,1,inf\n")
    res = await _read(sid)
    assert res["stats"]["A"] == {"min": 1.0, "max": 5.0, "first": 5.0, "last": 1.0,
                                 "min_row": 3, "max_row": 0, "left_out": 2}
    assert res["stats"]["B"]["min"] == 2.0 and res["stats"]["B"]["left_out"] == 2
    assert "min_at" not in res["stats"]["A"]  # "t3" is not a time it can report


async def test_read_results_table_keeps_repeated_column_names_apart(monkeypatch):
    """Falsifies: a repeated header name hides a column, silently losing its data (finding 4)."""
    res = await _read(_table(monkeypatch, "Time,A,A\n0,1,7\n1,1,8\n2,1,9\n"))
    assert res["columns"] == ["Time", "A", "A#2"]
    assert res["constants"] == {"A": "1"} and res["content"].splitlines()[0] == "Time,A#2"
    assert res["stats"]["A#2"]["max"] == 9.0


async def test_read_results_table_counts_malformed_rows(monkeypatch):
    """Falsifies: rows with the wrong number of fields vanish unreported, or a table of nothing but
    such rows crashes instead of saying so (finding 5)."""
    res = await _read(_table(monkeypatch, "Time,A\n0,1\n1,999,extra\n2,3\n"))
    assert (res["rows_total"], res["rows_skipped"], res["stats"]["A"]["max"]) == (2, 1, 3.0)
    with pytest.raises(Exception, match="has no rows of data"):
        await _read(_table(monkeypatch, "Time,A\n0,1,2\n", sid=9))


async def test_read_results_table_places_rows_without_a_time_column(monkeypatch):
    """Falsifies: a thinned table with no time column can't be put on an axis, or a byte-order mark
    hides the time column (finding 6)."""
    rows = "".join(f"{(k - 600) ** 2}\n" for k in range(1001))
    res = await _read(_table(monkeypatch, "A\n" + rows), max_rows=11)
    lines = res["content"].splitlines()
    assert lines[0] == "row,A" and lines[1] == "0,360000" and lines[-1] == "1000,160000"
    assert res["stats"]["A"]["min_row"] == 600 and "min_at" not in res["stats"]["A"]
    bom = await _read(_table(monkeypatch, "\ufeffTime,A\n0,4\n1,2\n2,4\n", sid=9))
    assert bom["columns"][0] == "Time" and bom["stats"]["A"]["min_at"] == 1.0


async def test_read_results_table_refuses_what_it_cannot_read(monkeypatch):
    """Falsifies: max_rows below 2, a table over the size cap, or a table that isn't UTF-8 text gets
    a crash or a silently mangled answer instead of a refusal (findings 1, 8, 9)."""
    sid = _table(monkeypatch, "Time,A\n0,1\n1,2\n")
    with pytest.raises(Exception, match="greater than or equal to 2"):
        await _read(sid, max_rows=1)
    monkeypatch.setenv("VIVA_MCP_FETCH_MAX_BYTES", "10")
    with pytest.raises(Exception, match="too large for this server to read .*download link when the run is public"):
        await _read(sid)
    monkeypatch.delenv("VIVA_MCP_FETCH_MAX_BYTES")
    with pytest.raises(Exception, match="is not UTF-8 text"):
        await _read(_table(monkeypatch, "Time,\xb5M\n0,1\n".encode("latin-1"), sid=9))


def test_read_results_table_memory_does_not_grow_with_the_table(monkeypatch):
    """Falsifies: the tool holds the whole table in memory (review finding 1: ~9x the CSV, so two
    calls on a large public table could exceed the pod's 1 GiB). Streaming keeps the peak well under
    the table's own size."""
    import tracemalloc

    text = "Time," + ",".join(f"c{j}" for j in range(20)) + "\n" + "".join(
        f"{k}," + ",".join(f"{k * (j + 1) * 1.000001}" for j in range(20)) + "\n" for k in range(25000)
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("reports/m/r.csv", text)
    blob = buf.getvalue()

    class _OneArchive:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def results(self, simulation_id):
            return blob

    monkeypatch.setattr(server, "_session", lambda: _OneArchive())
    tracemalloc.start()
    try:
        res = server.read_results_table(1)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert res["rows_total"] == 25000 and res["stats"]["c19"]["max"] == 24999 * 20 * 1.000001
    assert peak < len(text) / 4, (peak, len(text))


async def test_read_results_table_never_sets_every_column_aside(monkeypatch):
    """Falsifies: a table with no time column whose values never change comes back as row numbers
    alone, every column set aside as a constant."""
    res = await _read(_table(monkeypatch, "A,B\n1,2\n1,2\n"))
    assert res["constants"] == {} and res["content"] == "row,A,B\n0,1,2\n1,1,2\n"
