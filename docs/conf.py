"""Sphinx configuration for the viva-mcp user guide (for people using the connector in Claude Science).

Build locally:  uv run --only-group docs sphinx-build -W --keep-going -b html docs docs/_build/html
Read the Docs builds it from .readthedocs.yaml at the repository root.
"""

project = "viva-mcp"
author = "Vivarium Collective"
copyright = "2026, Vivarium Collective"

extensions = [
    "myst_parser",
    "sphinx_copybutton",
    "sphinx_design",
]

myst_enable_extensions = ["colon_fence", "deflist", "substitution"]
myst_heading_anchors = 3
source_suffix = {".md": "markdown"}
# Maintainers' design documents share docs/ with the guide but aren't pages of it: list each one here,
# so a new one fails the -W build until someone decides where it belongs.
exclude_patterns = [
    "_build",
    "_snippets",
    "compose-api-study-endpoints-spec.md",
    "connector-convergence-and-hosted-parity.md",
    "mcp-and-builds.md",
]

html_theme = "pydata_sphinx_theme"
html_title = "viva-mcp user guide"
html_theme_options = {
    "github_url": "https://github.com/vivarium-collective/viva-mcp",
    "navigation_with_keys": False,
    "show_toc_level": 2,
    "navbar_align": "left",
    "logo": {"text": "viva-mcp", "alt_text": "viva-mcp"},
}
html_static_path = ["_static"]
html_css_files = ["viva.css"]
# Every page is a leaf (the sections are in the top bar), so the left "Section Navigation" would be empty.
html_sidebars = {"**": []}

# The date the status notes describe (index, getting-started, status-and-roadmap, your-own-model).
ASOF = "14 December 2026"

# The connector's limits as a user meets them in production: deploy/kustomize/vxrails/deployment.yaml, else the
# default in viva_mcp/server.py. Pages use them as {{ name }} (they render in text and titles, not in code or link targets),
# and tests/test_docs.py checks every value against those two sources.
# Only the limits a signed-in reader can meet (production runs VIVA_MCP_AUTH=auth0): not the shared anonymous
# request allowance (VIVA_MCP_ANON_RPS / _BURST) nor the anonymous catalog cache (VIVA_MCP_CACHE_TTL).
LIMITS = {
    "runs_per_hour": "60",  # VIVA_MCP_RUNS_PER_HOUR
    "run_burst": "10",  # VIVA_MCP_RUN_BURST
    "rate_rps": "5",  # VIVA_MCP_RATE_RPS
    "rate_burst": "30",  # VIVA_MCP_RATE_BURST
    "fetch_slots": "2",  # VIVA_MCP_FETCH_CONCURRENCY
    "fetch_wait": "10 seconds",  # server._FETCH_WAIT
    "inline": "64 KB",  # VIVA_MCP_INLINE_MAX_BYTES
    "document": "1 MB",  # VIVA_MCP_MAX_DOCUMENT_BYTES
    "dataset_max": "64 MB",  # VIVA_MCP_FETCH_MAX_BYTES
}
myst_substitutions = {"asof": ASOF, **LIMITS}
