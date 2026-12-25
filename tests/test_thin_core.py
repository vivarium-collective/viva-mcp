"""Thin-core guard.

The survey's recommendation is to *keep the connector thin*: viva-mcp's only job
is to front compose-api. All real logic (composite execution, the registry,
schema-driven behaviour) lives in compose-api / the registry, NOT here. A new
runtime dependency is the canary that the connector is quietly growing a backend
of its own, so we lock the runtime dependency set to a tiny allowlist.

This guards only runtime `[project].dependencies`. Dev/test extras in
`[project.optional-dependencies]` are intentionally NOT guarded.
"""

import tomllib
from pathlib import Path

# The only runtime dependencies the connector is allowed. To add one, you must
# justify that it belongs in a *connector that merely fronts compose-api* (not
# logic that should live in compose-api or the registry), then add it here with
# a comment explaining why.
ALLOWLIST = {
    "fastmcp",            # the MCP server framework the connector is built on
    "compose-api-client", # the typed client the connector fronts
    "anyio",              # async primitives shared with fastmcp
    "viva-core",          # the shared Vivarium domain + MCP contract (recorded-evidence
                          # readers, capability report); no Workbench/browser dep. The
                          # recorded tools are feature-gated, off by default.
}

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def _package_name(requirement: str) -> str:
    """Strip a PEP 508 requirement down to its bare package name.

    Handles version specifiers, extras (``pkg[auth]``) and environment markers
    (``pkg; python_version < "3.12"``) by splitting on the first of any of the
    characters that can follow a name, then lowercasing.
    """
    name = requirement
    for sep in " ;[<>=!~(":
        name = name.split(sep, 1)[0]
    return name.strip().lower()


def test_runtime_dependencies_stay_thin():
    data = tomllib.loads(PYPROJECT.read_text())
    runtime_deps = data["project"]["dependencies"]
    names = {_package_name(req) for req in runtime_deps}

    unexpected = names - ALLOWLIST
    assert not unexpected, (
        "THIN-CORE GUARD: new runtime dependency "
        f"{sorted(unexpected)} in [project].dependencies.\n"
        "viva-mcp's only job is to front compose-api; a new runtime dependency "
        "means the connector is growing a backend of its own. Either keep that "
        "logic in compose-api / the registry, or — if it genuinely belongs in a "
        "connector that merely fronts compose-api — justify it by adding the "
        f"name to ALLOWLIST in {Path(__file__).name} (with a comment)."
    )
