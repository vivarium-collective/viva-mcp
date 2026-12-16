# /// script
# requires-python = ">=3.11"
# dependencies = ["fastmcp>=4.2.8,<5"]
# ///
"""A round trip through the real viva-mcp (stdio) to the real compose-api, as the person who ran `compose-api auth login`.

It starts viva-mcp the way Claude Code does (`uvx --from <package> viva-mcp`, over stdio) and calls its tools through
an MCP client, so it checks the whole path a Claude session uses. Propositions it can falsify:

  (1) the server acts as your stored compose-api login (`whoami` reports `token_source: login`);
  (2) a composite run that names no environment runs in `registry_env`, privately, as you (`simulation_detail`);
  (3) the run completes on compose-api and `fetch_results` writes its results archive to this machine;
  (4) a composite whose classes `registry_env` lacks is refused at submit (HTTP 400), so nothing is run;
  (5) no environment appears between before and after: nothing was made or built.

No token passes through this script, and the server is started without `COMPOSE_API_TOKEN`, so the only credential
it can use is the stored login. Exit status: 0 pass, 1 a proposition failed, 2 not signed in (or the server is not
acting as your login). It runs ONE small simulation, tagged `viva-mcp` on compose-api and private to you; the
second submission is refused, so nothing runs for it.

Run:   uv run scripts/live_check.py                           # the released viva-mcp[login] on PyPI
       uv run scripts/live_check.py --package 'viva-mcp[login]==<a released version that has the login extra>'
       uv run scripts/live_check.py --package 'viva-mcp[login] @ file:///abs/path/to/checkout'   # a checkout
"""

from __future__ import annotations

import argparse
import asyncio
import os
import tempfile
import time
import zipfile
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

FIXTURES = Path(__file__).resolve().parent / "live_check_fixtures"
TERMINAL = {"completed", "failed", "cancelled", "timeout", "out_of_memory"}
POLL_SECONDS = 5
NETWORK_ENV = (
    "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "all_proxy", "no_proxy",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE",
)


def state_of(result) -> str:
    status = result.data["status"]
    return str(status.get("status") if isinstance(status, dict) else status).lower()


async def run(package: str, url: str, timeout: float) -> int:
    # The server confines downloads to its workspace (VIVA_MCP_WORKSPACE, else its cwd), so it gets this run's own
    # temp dir as the workspace: the results land there and are deleted with it, nothing in the checkout.
    with tempfile.TemporaryDirectory() as workspace:
        return await round_trip(package, url, timeout, workspace)


async def round_trip(package: str, url: str, timeout: float, workspace: str) -> int:
    # The server gets a minimal environment (no COMPOSE_API_TOKEN, no COMPOSE_API_CLI_PROFILE: the stored login is
    # its only credential), plus the network settings a proxy or a TLS-inspecting network needs. Nothing secret.
    network = {k: os.environ[k] for k in NETWORK_ENV if k in os.environ}
    transport = StdioTransport(
        command="uvx",
        args=["--from", package, "viva-mcp"],
        env={**network, "COMPOSE_API_URL": url, "VIVA_MCP_WORKSPACE": workspace},
    )
    ok = True
    async with Client(transport, timeout=timeout) as c:
        who = (await c.call_tool("whoami", {})).data
        print(f"(1) token_source: {who['token_source']}; health: {who.get('health') or who.get('health_error')}")
        if who["token_source"] != "login":
            print(f"    not acting as your login. {who.get('hint', '')}")
            print("    Run `uvx --from 'compose-api-client[cli]' compose-api auth login`, and start this with a")
            print("    `viva-mcp[login]` package, then try again.")
            return 2
        print(f"    principal: {who.get('principal') or who.get('principal_error')}")

        before = {e["name"] for e in (await c.call_tool("list_environments", {})).data["environments"]}
        print(f"    environments before: {len(before)}")

        # (2)+(3) a registry_env composite (pbsim-common's COPASI compliance case), no environment named
        omex = Path(workspace) / "copasi-phase-cycle.omex"
        with zipfile.ZipFile(omex, "w") as z:
            z.write(FIXTURES / "pbsim-common_copasi-phase-cycle_document.pbg", arcname="document.pbg")
            z.write(FIXTURES / "pbsim-common_copasi-phase-cycle_phase_cycle.sbml", arcname="phase_cycle.sbml")
        sub = (await c.call_tool("run_simulation", {"document_path": str(omex), "description": "viva-mcp live check"})).data
        sim = sub["simulation_id"]
        detail = (await c.call_tool("simulation_detail", {"simulation_id": sim})).data["detail"]
        env = (detail.get("environment_version") or {}).get("environment")
        print(f"(2) submitted simulation {sim}: environment {env!r}, visibility {detail.get('visibility')!r}, mine {detail.get('mine')!r}")
        ok &= env == "registry_env" and detail.get("visibility") == "private" and detail.get("mine") is True
        if not ok:
            print(f"    expected registry_env, private, mine; the run's detail has keys {sorted(detail)}")

        deadline = time.monotonic() + timeout
        state = state_of(await c.call_tool("simulation_status", {"simulation_id": sim}))
        while state not in TERMINAL and time.monotonic() < deadline:
            await asyncio.sleep(POLL_SECONDS)
            state = state_of(await c.call_tool("simulation_status", {"simulation_id": sim}))
        print(f"(3) final state: {state}")
        ok &= state == "completed"
        if state == "completed":
            got = (await c.call_tool("fetch_results", {"simulation_id": sim, "dest_dir": str(Path(workspace) / "results")})).data
            path = Path(got["path"])
            good = path.is_file() and path.stat().st_size > 0 and zipfile.is_zipfile(path)
            print(f"    results: {got['bytes']} bytes, a zip archive: {good} ({path.name}, deleted with this run's temp dir)")
            ok &= good

        # (4) viva-basic-processes classes (in no part of registry_env), no environment named
        try:
            run_b = (await c.call_tool("run_simulation", {"document_path": str(FIXTURES / "viva-basic-processes_time-series-replay_document.pbg"), "description": "viva-mcp live check (refused)"})).data
            print(f"(4) UNEXPECTED: accepted as simulation {run_b['simulation_id']}")
            ok = False
        except ToolError as e:
            print(f"(4) refused: {str(e).splitlines()[0]}")
            # refused as invalid (compose-api answers a document its environment cannot run with 400; accept 422 too),
            # with its reason attached
            ok &= ("HTTP 400" in str(e) or "HTTP 422" in str(e)) and "\n- " in str(e)

        after = {e["name"] for e in (await c.call_tool("list_environments", {})).data["environments"]}
        made = after - before
        print(f"(5) environments after: {len(after)}; new: {sorted(made) or 'none'} (someone else's build at the same time would show here too)")
        ok &= not made
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--package", default="viva-mcp[login]", help="what uvx runs (default: the latest viva-mcp[login] on PyPI)")
    parser.add_argument("--url", default="https://compose.cam.uchc.edu", help="compose-api (a login is only used for its own API)")
    parser.add_argument("--timeout", type=float, default=900.0, help="seconds to wait for the run (default 900)")
    args = parser.parse_args()
    return asyncio.run(run(args.package, args.url, args.timeout))


if __name__ == "__main__":
    raise SystemExit(main())
