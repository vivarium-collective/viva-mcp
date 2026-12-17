"""The user guide (docs/) against the code and the production manifests it describes.

Each test names the claim in the docs it would catch going false:

* the tool reference lists exactly the tools the server registers;
* every message the docs quote as the connector's (a ``viva-message`` block) is one the server sends,
  and every literal message the server raises for a caller (``ToolError`` / ``RateLimitError``) is
  quoted somewhere; messages that come from compose-api's client are described in prose, not checked;
* the limits the pages state (``LIMITS`` in docs/conf.py, used as substitutions) are production's,
  and no page carries a hard-coded copy of one.
"""
from __future__ import annotations

import ast
import re
import runpy
import tomllib
from pathlib import Path

from fastmcp import FastMCP

from viva_mcp import server

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SERVER_SRC = (ROOT / "viva_mcp" / "server.py").read_text(encoding="utf-8")
DEPLOYMENT = (ROOT / "deploy" / "kustomize" / "vxrails" / "deployment.yaml").read_text(encoding="utf-8")
LIMITS: dict[str, str] = runpy.run_path(str(DOCS / "conf.py"))["LIMITS"]

#: A quoted connector message: a ``text`` code block whose only option is the ``viva-message`` class.
MESSAGE_BLOCK = re.compile(r"```\{code-block\} text\n:class: viva-message\n\n(.*?)\n```", re.S)


def _pages() -> dict[Path, str]:
    return {page: page.read_text(encoding="utf-8") for page in sorted(DOCS.rglob("*.md")) if "_build" not in page.parts}


def _doc_messages() -> list[str]:
    return [m for text in _pages().values() for m in MESSAGE_BLOCK.findall(text)]


def _module_names() -> dict[str, ast.AST]:
    """server.py's module-level assignments (``NAME = ...`` and ``NAME: T = ...``), name to value."""
    found: dict[str, ast.AST] = {}
    for node in ast.parse(SERVER_SRC).body:
        if isinstance(node, ast.Assign):
            found.update({t.id: node.value for t in node.targets if isinstance(t, ast.Name)})
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            found[node.target.id] = node.value
    return found


def _placeholder(value: ast.AST, names: dict[str, ast.AST]) -> str:
    """A plain string constant from server.py's module level is the text it stands for; any other value is ``.+``."""
    if isinstance(value, ast.Constant):
        return re.escape(str(value.value))
    if isinstance(value, ast.FormattedValue) and isinstance(value.value, ast.Name) and value.value.id in names:
        name, bound = value.value.id, names[value.value.id]
        assert isinstance(bound, ast.Constant) and isinstance(bound.value, str), (
            f"a message uses the module-level {name}, which isn't a plain string; teach _placeholder its exact text"
            " rather than letting it match anything"
        )
        assert value.conversion == -1 and value.format_spec is None, (
            f"a message formats the module-level {name} ({{{name}!…}} or {{{name}:…}}); teach _placeholder that form"
        )
        return re.escape(bound.value)
    return ".+"


def _pattern(node: ast.AST) -> re.Pattern[str] | None:
    """A string literal as an exact pattern; an f-string with a module string constant as its text and any
    other placeholder as ``.+``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return re.compile(re.escape(node.value))
    if isinstance(node, ast.JoinedStr):
        names = _module_names()
        return re.compile("".join(_placeholder(v, names) for v in node.values))
    return None


def _caller_errors() -> list[re.Pattern[str]]:
    """The message of every ``raise ToolError(...)`` / ``raise RateLimitError(...)`` with a literal message, or
    with a module-level string constant as the message."""
    found, names = [], _module_names()
    for node in ast.walk(ast.parse(SERVER_SRC)):
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
            func = node.exc.func
            if isinstance(func, ast.Name) and func.id in {"ToolError", "RateLimitError"} and node.exc.args:
                message = node.exc.args[0]
                if isinstance(message, ast.Name):
                    message = names.get(message.id, message)
                pattern = _pattern(message)
                if pattern is not None:
                    found.append(pattern)
    return found


def test_tool_reference_lists_exactly_the_registered_tools():
    page = (DOCS / "reference" / "tools.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"^### `([a-z_]+)`$", page, re.M))
    registered = {fn.__name__ for fn in server._TOOLS}
    assert documented == registered, (
        f"undocumented: {sorted(registered - documented)}; documented but not a tool: {sorted(documented - registered)}"
    )


def test_every_message_block_is_parsed():
    # A block in another shape (an extra option, a different language) would escape the checks below.
    for page, text in _pages().items():
        assert text.count(":class: viva-message") == len(MESSAGE_BLOCK.findall(text)), (
            f"{page.relative_to(ROOT)}: a viva-message block is not in the form ```{{code-block}} text / :class: "
            "viva-message / blank line / message / ```"
        )


def test_quoted_messages_are_ones_the_server_sends():
    messages = _doc_messages()
    assert len(messages) >= 10, "the docs quote the connector's messages in viva-message blocks"
    errors = _caller_errors()
    for message in messages:
        assert any(p.fullmatch(message) for p in errors), f"the server never sends this message: {message!r}"


def test_every_caller_facing_message_is_documented():
    messages = _doc_messages()
    for pattern in _caller_errors():
        assert any(pattern.fullmatch(m) for m in messages), (
            f"no page quotes the server message {pattern.pattern!r} (add it to docs/troubleshooting.md)"
        )


def _limit(name: str) -> float:
    """``name``'s value in production: the Deployment's env value, else the default in the code."""
    m = re.search(r'\{name: ' + name + r', value: "([^"]+)"\}', DEPLOYMENT)
    if m:
        return float(m.group(1))
    for node in ast.walk(ast.parse(SERVER_SRC)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"_int_env", "_float_env"}
            and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == name
        ):
            # The default is a literal or literal arithmetic (e.g. 64 * 1024): evaluate it with no names.
            return float(eval(compile(ast.Expression(node.args[1]), "<default>", "eval"), {"__builtins__": {}}))
    raise AssertionError(f"{name} is neither set in deployment.yaml nor read in server.py")


def _signed_in_in_production() -> bool:
    return re.search(r'\{name: VIVA_MCP_AUTH, value: "auth0"\}', DEPLOYMENT) is not None


def _unreachable_when_signed_in() -> set[str]:
    """The limits no caller meets on a server where everyone signs in.

    The anonymous request allowance: a request without a sign-in is refused before any tool
    (test_sign_in.py::test_no_token_and_foreign_tokens_get_401), so the anonymous bucket is never used.
    The catalog cache: read from what the hosted policy installs when callers sign in.
    """
    probe = FastMCP("probe")
    saved, server.mcp.auth = server.mcp.auth, object()  # _signed_in() reads the module's server
    try:
        server._install_hosted_middleware(probe)
    finally:
        server.mcp.auth = saved
    cached = any(isinstance(m, server._AnonymousCatalogCache) for m in probe.middleware)
    return {"anon_rps", "anon_burst"} | (set() if cached else {"cache"})


def _expected_limits() -> dict[str, str]:
    """The limits a reader of the guide can meet on the production connector, as the pages state them."""
    limits = _server_limits()
    if _signed_in_in_production():
        limits = {k: v for k, v in limits.items() if k not in _unreachable_when_signed_in()}
    return limits


def _server_limits() -> dict[str, str]:
    n = lambda name: f"{_limit(name):g}"  # noqa: E731 - 20.0 -> "20"
    return {
        "runs_per_hour": n("VIVA_MCP_RUNS_PER_HOUR"),
        "run_burst": n("VIVA_MCP_RUN_BURST"),
        "anon_rps": n("VIVA_MCP_ANON_RPS"),
        "anon_burst": n("VIVA_MCP_ANON_BURST"),
        "rate_rps": n("VIVA_MCP_RATE_RPS"),
        "rate_burst": n("VIVA_MCP_RATE_BURST"),
        "fetch_slots": n("VIVA_MCP_FETCH_CONCURRENCY"),
        "fetch_wait": f"{server._FETCH_WAIT:g} seconds",
        "inline": f"{_limit('VIVA_MCP_INLINE_MAX_BYTES') / 1024:g} KB",
        "document": f"{_limit('VIVA_MCP_MAX_DOCUMENT_BYTES') / 1024**2:g} MB",
        "dataset_max": f"{_limit('VIVA_MCP_FETCH_MAX_BYTES') / 1024**2:g} MB",
        "cache": f"{_limit('VIVA_MCP_CACHE_TTL') / 60:g} minutes",
    }


def test_limits_are_production_values():
    assert LIMITS == _expected_limits()


def test_no_page_hard_codes_a_limit():
    # Limits reach the pages only as {{ name }} substitutions, so the check above covers every mention.
    # Spaces are ignored, so "64KB" is caught as well as "64 KB".
    copies = {v for v in LIMITS.values() if not v.isdigit()} | {f"{LIMITS['runs_per_hour']} runs per hour"}
    for page, text in _pages().items():
        squeezed = re.sub(r"\s+", "", text)
        for value in copies:
            assert value.replace(" ", "") not in squeezed, (
                f"{page.relative_to(ROOT)} hard-codes {value!r}: use the conf.py substitution"
            )


def test_limits_table_states_every_limit_by_substitution():
    page = (DOCS / "reference" / "limits.md").read_text(encoding="utf-8")
    rows = [line for line in page.splitlines() if line.startswith("| ") and not line.startswith("| Limit ")]
    missing = [key for key in LIMITS if not any("{{ " + key + " }}" in row for row in rows)]
    assert not missing, f"the table in docs/reference/limits.md doesn't state: {missing}"
    for row in rows:
        value = row.split("|")[2]
        assert not re.search(r"\d", re.sub(r"\{\{ \w+ \}\}", "", value)), (
            f"a number is written into the limits table instead of a substitution: {row!r}"
        )


def test_run_refill_rate_matches_the_run_budget():
    # "about one run a minute" is the run budget per hour, restated: it must change with it.
    text = "\n".join(_pages().values())
    if "one run a minute" in text:
        assert LIMITS["runs_per_hour"] == "60", "pages say the budget refills one run a minute"


def test_quoted_document_limit_is_production_value():
    # The size-limit message is quoted inside a code block, where substitutions don't render.
    quoted = re.findall(r"larger than this server accepts \((\d+) bytes\)", "\n".join(_doc_messages()))
    assert quoted and all(int(q) == _limit("VIVA_MCP_MAX_DOCUMENT_BYTES") for q in quoted)


def test_the_claude_code_page_pins_the_release_it_describes():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    page = (DOCS / "guides" / "claude-code.md").read_text(encoding="utf-8")
    pins = re.findall(r"viva-mcp\[login\]==([0-9]+\.[0-9]+\.[0-9]+)", page)
    assert pins and set(pins) == {version}
    assert f"viva-mcp {version}" in page


def test_the_claude_code_page_expects_the_version_it_pins():
    # Step 2 prints viva_mcp.__version__ and says what the last line is: a release that moves the
    # pin but not that line would send a reader who did everything right to "stop".
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    page = (DOCS / "guides" / "claude-code.md").read_text(encoding="utf-8")
    assert "print(viva_mcp.__version__)" in page
    expected = re.findall(r"The last line is `([0-9]+\.[0-9]+\.[0-9]+)`", page)
    assert expected == [version]
    # ... and that sentence is the one that follows the command, not a stray one elsewhere.
    assert page.index("print(viva_mcp.__version__)") < page.index(f"The last line is `{version}`")
    assert page.index(f"The last line is `{version}`") < page.index("claude mcp add --scope user viva-mcp-login")
