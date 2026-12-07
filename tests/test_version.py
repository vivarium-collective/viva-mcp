"""The package version must not drift from the distribution metadata (pyproject).

``viva_mcp.__version__`` is derived from ``importlib.metadata`` precisely so it
tracks pyproject automatically; this guards that wiring against a regression to a
hardcoded literal.
"""
from __future__ import annotations

from importlib.metadata import version

import viva_mcp


def test_version_tracks_installed_distribution():
    assert viva_mcp.__version__ == version("viva-mcp")
