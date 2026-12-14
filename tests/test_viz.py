"""Offline tests for the MCP Apps schema-driven viz prototype — no network.

Covers: the tool returns a well-formed frame payload; schema->renderer dispatch
picks the flipbook for a 2D lattice-field port and the fallback for others; the
``ui://`` resource is registered and returns HTML with the MCP Apps mimeType; and
the viz tool carries the ``_meta.ui.resourceUri`` link (FastMCP's native MCP Apps
passthrough). Tools run through FastMCP's in-memory ``Client`` like the rest of
the suite; ``_session`` is swapped for a fake so the real-results path never hits
the network.
"""
from __future__ import annotations

import base64
import io
import json
import struct
import zipfile

import pytest
from fastmcp import Client

from viva_mcp import server, viz


# ---- schema-driven dispatch -------------------------------------------------

def test_dispatch_picks_flipbook_for_2d_lattice_field_dict_schema():
    schema = {"fields": {"glucose": {"_type": "array", "_shape": [20, 30], "_data": "float"}}}
    d = viz.dispatch_view(schema)
    assert d["view"] == viz.FLIPBOOK
    assert d["implemented"] is True
    assert d["widget"] == viz.FLIPBOOK_URI
    assert any(f["path"].endswith("glucose") and f["shape"] == [20, 30] for f in d["fields"])


def test_dispatch_picks_flipbook_for_string_array_type():
    schema = {"fields": {"oxygen": "array[(16,16),float]"}}
    d = viz.dispatch_view(schema)
    assert d["view"] == viz.FLIPBOOK
    assert d["fields"][0]["shape"] == [16, 16]


def test_dispatch_falls_back_for_non_lattice_schema():
    # scalars + a 1D array: no 2D lattice field -> timeseries fallback (a declared seam)
    schema = {"mass": "float", "volume": "float", "trace": "array[(100,),float]"}
    d = viz.dispatch_view(schema)
    assert d["view"] == viz.TIMESERIES
    assert d["implemented"] is False
    assert d["fields"] == []


def test_detect_ignores_3d_arrays():
    schema = {"voxels": {"_type": "array", "_shape": [8, 8, 8], "_data": "float"}}
    assert viz.detect_lattice_fields(schema) == []


# ---- payload shape ----------------------------------------------------------

def _decode_frame_f32(b64, n):
    raw = base64.b64decode(b64)
    return list(struct.unpack("<%df" % n, raw))


def test_demo_payload_is_well_formed_and_labeled():
    p = viz.demo_payload(nx=12, ny=10, n_frames=6)
    assert p["kind"] == "lattice_field_flipbook"
    assert p["demo"] is True and p["source"] == "demo"
    assert p["nx"] == 12 and p["ny"] == 10
    assert p["n_frames"] == 6 and len(p["frames"]) == 6
    assert p["encoding"] == "base64" and p["dtype"] == "float32"
    assert p["widget"] == viz.FLIPBOOK_URI
    # a demo must be unmistakably labeled, never passed off as a real run
    assert "synthetic" in p["note"].lower()
    # schema_dispatch rides along and resolves to the flipbook
    assert p["schema_dispatch"]["view"] == viz.FLIPBOOK
    # frames decode to nx*ny floats in range
    vals = _decode_frame_f32(p["frames"][0]["data"], 12 * 10)
    assert len(vals) == 120
    assert all(0.0 <= v <= 1.0001 for v in vals)


def test_build_payload_computes_value_range():
    frames = [[[0.0, 2.0], [4.0, 6.0]]]
    p = viz.build_payload(frames, nx=2, ny=2, field="f", source="x", demo=False)
    assert p["value_range"] == [0.0, 6.0]


# ---- real-results extraction (offline, synthetic archive) -------------------

def _zip_with(members: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in members.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_payload_from_archive_extracts_field_series():
    # field -> list of 2D grids, plus a composite schema member
    results = {"glucose": [[[0, 1], [2, 3]], [[1, 2], [3, 4]], [[2, 3], [4, 5]]]}
    schema = {"composition": {"fields": {"glucose": {"_type": "array", "_shape": [2, 2]}}}}
    blob = _zip_with({"results/history.json": json.dumps(results),
                      "composite.json": json.dumps(schema)})
    p = viz.payload_from_results_archive(blob, simulation_id=7, max_frames=24)
    assert p["demo"] is False and p["source"] == "run:7"
    assert p["n_frames"] == 3 and p["nx"] == 2 and p["ny"] == 2
    assert p["field"] == "glucose"
    assert p["schema_dispatch"]["view"] == viz.FLIPBOOK
    assert "not yet validated" in p["note"].lower()


def test_payload_from_archive_no_field_returns_empty_not_fabricated():
    blob = _zip_with({"reports/summary.json": json.dumps({"mass": [1, 2, 3]})})
    p = viz.payload_from_results_archive(blob, simulation_id=9)
    assert p["frames"] == [] and p["n_frames"] == 0
    assert p["demo"] is False
    assert "no 2d lattice-field" in p["note"].lower()
    assert "reports/summary.json" in p["archive_members"]


def test_payload_from_archive_subsamples_to_max_frames():
    series = {"f": [[[float(i)]] for i in range(50)]}  # 50 frames, 1x1 grids
    blob = _zip_with({"h.json": json.dumps(series)})
    p = viz.payload_from_results_archive(blob, simulation_id=1, max_frames=10)
    assert p["n_frames"] == 10


def test_frames_from_field_series_list_of_states():
    states = [{"u": [[1, 2], [3, 4]]}, {"u": [[5, 6], [7, 8]]}]
    hit = viz.frames_from_field_series(states, "u")
    assert hit is not None
    frames, name = hit
    assert name == "u" and len(frames) == 2 and frames[1] == [[5.0, 6.0], [7.0, 8.0]]


# ---- MCP wiring: resource + tool _meta via the in-memory client -------------

class _FakeSession:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def results(self, simulation_id):
        # a minimal real-shaped archive so visualize_run(simulation_id=...) works offline
        series = {"glucose": [[[0, 1], [2, 3]], [[1, 2], [3, 4]]]}
        return _zip_with({"history.json": json.dumps(series)})


@pytest.fixture(autouse=True)
def _patch_session(monkeypatch):
    monkeypatch.setattr(server, "_session", lambda: _FakeSession())


async def _call(name, args=None):
    async with Client(server.mcp) as c:
        return await c.call_tool(name, args or {})


@pytest.mark.asyncio
async def test_visualize_run_registered_and_in_orient():
    async with Client(server.mcp) as c:
        names = {t.name for t in await c.list_tools()}
    assert "visualize_run" in names
    res = await _call("orient")
    assert "visualize_run" in res.data["tools"]


@pytest.mark.asyncio
async def test_visualize_run_demo_returns_payload():
    res = await _call("visualize_run", {"demo": True})
    assert res.data["demo"] is True
    assert res.data["kind"] == "lattice_field_flipbook"
    assert res.data["n_frames"] > 0


@pytest.mark.asyncio
async def test_visualize_run_requires_id_or_demo():
    with pytest.raises(Exception):
        await _call("visualize_run", {})


@pytest.mark.asyncio
async def test_visualize_run_real_path_through_results():
    res = await _call("visualize_run", {"simulation_id": 42})
    assert res.data["demo"] is False
    assert res.data["source"] == "run:42"
    assert res.data["field"] == "glucose"
    assert res.data["n_frames"] == 2


@pytest.mark.asyncio
async def test_flipbook_resource_registered_with_mcp_app_mimetype():
    async with Client(server.mcp) as c:
        resources = await c.list_resources()
        uris = {str(r.uri) for r in resources}
        assert viz.FLIPBOOK_URI in uris
        read = await c.read_resource(viz.FLIPBOOK_URI)
    html = read[0].text
    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert "flipbook" in html.lower()
    # MCP Apps spec: ui:// resources MUST be text/html;profile=mcp-app
    assert read[0].mime_type == "text/html;profile=mcp-app"


@pytest.mark.asyncio
async def test_visualize_run_tool_carries_ui_resource_link_meta():
    # FastMCP 4.2.8 passes the AppConfig through as _meta.ui (camelCase wire format).
    async with Client(server.mcp) as c:
        tools = {t.name: t for t in await c.list_tools()}
    meta = tools["visualize_run"].meta
    assert meta is not None
    assert meta["ui"]["resourceUri"] == viz.FLIPBOOK_URI
    assert "model" in meta["ui"]["visibility"]


def test_flipbook_html_is_self_contained_no_external_cdn():
    html = viz.flipbook_html()
    # inlined everything -> no external script/style/import pulls (CSP-friendly)
    assert "http://" not in html and "https://" not in html
    assert "importmap" not in html          # no ES-module CDN import map (the three.js viewer used one)
    assert "src=" not in html               # no external <script src=> / <img src=>
    assert ' href=' not in html             # no external stylesheet/link


def test_flipbook_does_the_mcp_apps_initialize_handshake():
    # MCP Apps spec (io.modelcontextprotocol/ui): the View must send a
    # ui/initialize request, await the response, then send
    # ui/notifications/initialized. The host sends NOTHING (incl. the tool
    # result) until it gets `initialized`, so the widget must drive this —
    # a `ui/ready`-only widget (the old MCP-UI pattern) never renders once hosted.
    html = viz.flipbook_html()
    assert '"ui/initialize"' in html                      # opens the handshake
    assert "appCapabilities" in html                      # spec-required field on ui/initialize
    assert '"ui/notifications/initialized"' in html       # completes it on the host response
    assert '"ui/notifications/tool-result"' in html       # consumes the result the host then sends
    # The obsolete MCP-UI readiness signal must not be the handshake.
    assert "ui/ready" not in html
