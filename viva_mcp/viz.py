"""Schema-driven visualization for viva-mcp (MCP Apps prototype).

This module turns a run's spatial output into a compact, self-describing
*frame payload* that the ``ui://viva-viz/flipbook.html`` MCP App plays as a
spatial-field movie (a flipbook), and picks the renderer **from the composite's
typed ports** rather than hardcoding one model.

Two pieces:

* :func:`dispatch_view` — reads a bigraph-schema (the composite's typed ports)
  and decides which view a run wants. A port that is a **2D lattice field**
  (``array`` with a 2-element shape, e.g. a diffusing ``fields`` map) selects the
  ``flipbook`` renderer; anything else falls back to ``timeseries``. The dispatch
  is a small registry (:data:`VIEW_RENDERERS`) so other view types (line plot,
  particle scatter) slot in without touching the flipbook path. Only the flipbook
  renderer is implemented in this prototype; the rest are declared seams.

* :func:`build_payload` / :func:`demo_payload` / :func:`frames_from_field_series`
  — assemble the frame payload. Each frame's 2D grid is base64-encoded raw bytes
  (``float32`` or ``uint8``, row-major, little-endian) so the widget decodes it
  with ``atob`` and a typed array — no zlib/numpy in the browser.

The player rendering (canvas draw of a 2D array per frame + play/pause/scrub
transport + a perceptual heat ramp) is adapted from viva-cpm's spatial viewer
(``viva-cpm/viewer/viewer.js`` and ``_capture_spatial.py``'s compressed-grid
frame model). We reuse that *approach*, re-expressed as a dependency-free canvas
2D player in :mod:`~viva_mcp` package data (``flipbook.html``).

Nothing here fabricates scientific output: the synthetic demo frames are an
explicit, labeled reaction-diffusion stand-in (``source="demo"``, ``demo=True``)
for proving the architecture, never presented as a real simulation.
"""
from __future__ import annotations

import base64
import io
import json
import math
import struct
import zipfile
from pathlib import Path
from typing import Any, Sequence

#: The ``ui://`` resource URI of the flipbook MCP App. Shared by the tool's
#: ``_meta.ui.resourceUri`` link and the resource registration.
FLIPBOOK_URI = "ui://viva-viz/flipbook.html"

#: View kinds the dispatcher can pick. Only FLIPBOOK is implemented here.
FLIPBOOK = "flipbook"
TIMESERIES = "timeseries"
UNKNOWN = "unknown"

#: Renderer registry: view kind -> whether the prototype implements it. The
#: dispatch is schema-based (see ``dispatch_view``); this records which renderers
#: actually exist so a caller can tell a real view from a declared seam.
VIEW_RENDERERS: dict[str, dict[str, Any]] = {
    FLIPBOOK: {"implemented": True, "widget": FLIPBOOK_URI,
               "handles": "a 2D lattice field (scalar grid) over time"},
    TIMESERIES: {"implemented": False, "widget": None,
                 "handles": "scalar/1D observables over time (line plot) — seam, not built"},
    UNKNOWN: {"implemented": False, "widget": None, "handles": "no recognized spatial/temporal view"},
}


# --------------------------------------------------------------------------- #
# Schema-driven dispatch: read the composite's typed ports.                   #
# --------------------------------------------------------------------------- #

def _shape_of(type_repr: Any) -> tuple[int, ...] | None:
    """The shape of a bigraph-schema ``array`` type, or ``None`` if it isn't one.

    Accepts both the dict form (``{"_type": "array", "_shape": [N, M], ...}``)
    and the shorthand string form (``"array[(N,M),float]"`` / ``"positive_array[(N,M),int]"``).
    Only the structure is read; no bigraph_schema import, so this stays offline
    and dependency-free.
    """
    if isinstance(type_repr, dict):
        t = str(type_repr.get("_type", "")).lower()
        if "array" not in t:
            return None
        shape = type_repr.get("_shape", type_repr.get("shape"))
        if isinstance(shape, (list, tuple)) and all(isinstance(d, int) for d in shape):
            return tuple(shape)
        return None
    if isinstance(type_repr, str):
        s = type_repr.strip().lower()
        if not (s.startswith("array") or s.startswith("positive_array")):
            return None
        # pull the "(n,m,...)" group
        lo, hi = s.find("("), s.find(")")
        if lo == -1 or hi == -1 or hi < lo:
            return None
        dims = []
        for part in s[lo + 1:hi].split(","):
            part = part.strip()
            if not part:
                continue
            try:
                dims.append(int(part))
            except ValueError:
                return None
        return tuple(dims) if dims else None
    return None


def _type_of(node: Any) -> Any:
    """The type annotation of a schema node: its ``_type`` key, or the node itself
    if the node *is* a type (a string, or a dict that already looks like a type)."""
    if isinstance(node, dict):
        if "_type" in node or "_shape" in node:
            return node
        return None
    return node  # a bare string type


def detect_lattice_fields(schema: Any, _path: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Every 2D-lattice-field port in a composite schema, as ``{name, path, shape}``.

    Walks the schema tree. A node selects the flipbook when its type is an
    ``array`` with a **2-element shape** (a scalar grid). This matches a diffusing
    ``fields`` map (``{"glucose": array[(N,M),float], ...}``) in viva-cpm / spatial
    composites and generalizes to any composite that exposes a 2D field port; it
    is the single, documented extension point other models reuse.
    """
    found: list[dict[str, Any]] = []
    # Is this node itself an array type? (dict type-node, or a bare string type like
    # "array[(N,M),float]" — a field port is often just a string annotation.)
    shape = _shape_of(_type_of(schema)) if isinstance(schema, dict) else _shape_of(schema)
    if shape is not None:
        if len(shape) == 2:
            name = _path[-1] if _path else "(root)"
            found.append({"name": name, "path": ".".join(_path) or "(root)", "shape": list(shape)})
        return found  # a typed leaf: do not recurse into its type internals
    if not isinstance(schema, dict):
        return found
    # Otherwise recurse into child ports (skip schema keywords like _type/_apply).
    for key, child in schema.items():
        if isinstance(key, str) and key.startswith("_"):
            continue
        found.extend(detect_lattice_fields(child, _path + (str(key),)))
    return found


def dispatch_view(schema: Any) -> dict[str, Any]:
    """Pick a view for a run **from its typed ports** (schema-driven, not hardcoded).

    Returns ``{"view", "implemented", "widget", "fields", "reason"}``. A 2D lattice
    field selects :data:`FLIPBOOK`; otherwise :data:`TIMESERIES` is the fallback.
    The choice is driven entirely by the schema so the same tool generalizes across
    models (viva-cpm lattice, spatial reaction-diffusion, vivarium-tyssue, ...).
    """
    fields = detect_lattice_fields(schema)
    if fields:
        view = FLIPBOOK
        reason = (f"found {len(fields)} 2D lattice-field port(s): "
                  + ", ".join(f"{f['path']} {f['shape']}" for f in fields))
    else:
        view = TIMESERIES
        reason = "no 2D lattice-field port in the schema; falling back to the timeseries view (seam)"
    spec = VIEW_RENDERERS[view]
    return {"view": view, "implemented": spec["implemented"], "widget": spec["widget"],
            "fields": fields, "reason": reason}


# --------------------------------------------------------------------------- #
# Frame payload: compact, browser-decodable, self-describing.                 #
# --------------------------------------------------------------------------- #

def _encode_grid(grid: Sequence[Sequence[float]], dtype: str) -> str:
    """Base64 of a 2D grid's raw bytes, row-major little-endian (decoded in the widget)."""
    flat: list[float] = [v for row in grid for v in row]
    if dtype == "uint8":
        raw = bytes(max(0, min(255, int(round(v)))) for v in flat)
    elif dtype == "float32":
        raw = struct.pack("<%df" % len(flat), *(float(v) for v in flat))
    else:  # pragma: no cover - guarded by callers
        raise ValueError(f"unsupported dtype: {dtype}")
    return base64.b64encode(raw).decode("ascii")


def build_payload(
    frames: Sequence[Sequence[Sequence[float]]],
    *,
    nx: int,
    ny: int,
    field: str,
    source: str,
    demo: bool,
    dtype: str = "float32",
    times: Sequence[float] | None = None,
    colormap: str = "viridis",
    value_range: tuple[float, float] | None = None,
    schema: Any = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Assemble the flipbook frame payload the MCP App plays.

    ``frames`` is a sequence of 2D grids (``ny`` rows x ``nx`` cols). The payload
    is JSON-able and self-describing; the widget needs no server round-trip to
    render it. ``value_range`` is computed from the data when not given.
    """
    if value_range is None:
        lo = math.inf
        hi = -math.inf
        for g in frames:
            for row in g:
                for v in row:
                    lo = min(lo, v)
                    hi = max(hi, v)
        if not math.isfinite(lo):
            lo, hi = 0.0, 1.0
        value_range = (lo, hi)
    enc = [{"t": (times[i] if times is not None and i < len(times) else float(i)),
            "data": _encode_grid(g, dtype)} for i, g in enumerate(frames)]
    payload: dict[str, Any] = {
        "kind": "lattice_field_flipbook",
        "view": FLIPBOOK,
        "widget": FLIPBOOK_URI,
        "source": source,
        "demo": bool(demo),
        "field": field,
        "nx": int(nx),
        "ny": int(ny),
        "dtype": dtype,
        "encoding": "base64",
        "colormap": colormap,
        "value_range": [float(value_range[0]), float(value_range[1])],
        "n_frames": len(enc),
        "frames": enc,
    }
    if schema is not None:
        payload["schema_dispatch"] = dispatch_view(schema)
    if note:
        payload["note"] = note
    return payload


def demo_payload(nx: int = 40, ny: int = 40, n_frames: int = 24) -> dict[str, Any]:
    """A clearly-labeled synthetic lattice-field movie for proving the player.

    A reaction-diffusion-like Gaussian blob that spreads and decays — NOT a real
    simulation. Marked ``source="demo"``, ``demo=True`` so no caller can mistake
    it for scientific output.
    """
    cx, cy = nx / 2.0, ny / 2.0
    frames: list[list[list[float]]] = []
    for f in range(n_frames):
        sigma = 2.0 + 0.9 * f           # widens over time (diffusion-like)
        amp = math.exp(-0.06 * f)       # decays over time
        drift = 0.4 * f                 # blob drifts across the lattice
        grid: list[list[float]] = []
        for y in range(ny):
            row: list[float] = []
            for x in range(nx):
                dx = x - (cx + drift)
                dy = y - (cy - 0.25 * drift)
                row.append(amp * math.exp(-(dx * dx + dy * dy) / (2.0 * sigma * sigma)))
            grid.append(row)
        frames.append(grid)
    # A representative schema so the demo also exercises schema-driven dispatch.
    schema = {"fields": {"morphogen": {"_type": "array", "_shape": [ny, nx], "_data": "float"}}}
    return build_payload(
        frames, nx=nx, ny=ny, field="morphogen", source="demo", demo=True,
        dtype="float32", colormap="viridis", value_range=(0.0, 1.0), schema=schema,
        note=("SYNTHETIC demo frames (a reaction-diffusion-like Gaussian), not a real "
              "simulation — for proving the MCP App player only."),
    )


def frames_from_field_series(
    series: Any,
    field_name: str | None = None,
) -> tuple[list[list[list[float]]], str] | None:
    """Best-effort: pull a 2D-field timeseries out of a run's emitted results.

    Accepts the two shapes a field emitter commonly takes:

    * a dict ``{field_name: [grid0, grid1, ...]}`` (field -> list of 2D grids), or
    * a list of per-timestep states ``[{field_name: grid}, ...]``.

    Returns ``(frames, field_name)`` or ``None`` if no 2D field is found. This is
    the *real* data path wired as far as it can go offline; it is NOT validated
    against compose-api's live emitter archive format (see the PR's live-pending
    list), so callers must treat a non-None result from live data as unverified.
    """
    def _is_2d(grid: Any) -> bool:
        return (isinstance(grid, (list, tuple)) and len(grid) > 0
                and all(isinstance(r, (list, tuple)) for r in grid)
                and len({len(r) for r in grid}) == 1)

    # shape 1: field -> list of grids
    if isinstance(series, dict):
        candidates = [field_name] if field_name else list(series.keys())
        for name in candidates:
            val = series.get(name)
            if isinstance(val, (list, tuple)) and val and _is_2d(val[0]):
                return [[list(map(float, r)) for r in g] for g in val], str(name)
        return None

    # shape 2: list of per-timestep states
    if isinstance(series, (list, tuple)) and series and isinstance(series[0], dict):
        first = series[0]
        name = field_name
        if name is None:
            for k, v in first.items():
                if _is_2d(v):
                    name = k
                    break
        if name is None or not _is_2d(first.get(name)):
            return None
        return [[list(map(float, r)) for r in state[name]] for state in series], str(name)

    return None


def payload_from_results_archive(
    blob: bytes,
    *,
    simulation_id: int | str,
    field: str | None = None,
    max_frames: int = 24,
) -> dict[str, Any]:
    """Best-effort flipbook payload from a run's downloaded results archive (a zip).

    Scans the archive's JSON members for (a) a composite schema (any object with a
    ``_type`` / ``composition`` — used for schema-driven dispatch) and (b) a 2D
    lattice-field timeseries (via :func:`frames_from_field_series`). Builds a real
    payload (``source="run:<id>"``, ``demo=False``) when a field is found; otherwise
    returns an **empty-frames** payload carrying a ``note`` and the archive's file
    listing — it never invents frames.

    This is the real data path wired as far as it goes offline. The archive's
    internal layout is NOT validated against compose-api's live emitter output
    (see the PR's live-pending list); treat a populated result from live data as
    unverified until a live run confirms the member/field shape.
    """
    members: list[str] = []
    schema: Any = None
    frames: list[list[list[float]]] | None = None
    field_name = field
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                members.append(info.filename)
            for name in [m for m in members if m.lower().endswith(".json")]:
                try:
                    obj = json.loads(archive.read(name).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    continue
                if schema is None and isinstance(obj, dict) and (
                    "_type" in obj or "composition" in obj or detect_lattice_fields(obj)
                ):
                    schema = obj.get("composition", obj)
                if frames is None:
                    for candidate in (obj, obj.get("state") if isinstance(obj, dict) else None,
                                      obj.get("results") if isinstance(obj, dict) else None):
                        if candidate is None:
                            continue
                        hit = frames_from_field_series(candidate, field_name)
                        if hit is not None:
                            frames, field_name = hit[0], hit[1]
                            break
                if frames is not None and schema is not None:
                    break
    except zipfile.BadZipFile:
        return {"kind": "lattice_field_flipbook", "view": FLIPBOOK, "widget": FLIPBOOK_URI,
                "source": f"run:{simulation_id}", "demo": False, "frames": [], "n_frames": 0,
                "note": "results archive is not a readable zip; cannot extract a lattice field."}

    if frames is None:
        return {"kind": "lattice_field_flipbook", "view": FLIPBOOK, "widget": FLIPBOOK_URI,
                "source": f"run:{simulation_id}", "demo": False, "frames": [], "n_frames": 0,
                "schema_dispatch": dispatch_view(schema) if schema is not None else None,
                "archive_members": members,
                "note": ("no 2D lattice-field timeseries found in this run's results archive. "
                         "Pass demo=True to preview the player, or check this is a spatial-field run.")}

    if len(frames) > max_frames:  # evenly subsample, keeping first and last
        n = len(frames)
        idx = sorted({round(i * (n - 1) / (max_frames - 1)) for i in range(max_frames)})
        frames = [frames[i] for i in idx]
    ny = len(frames[0])
    nx = len(frames[0][0]) if ny else 0
    return build_payload(
        frames, nx=nx, ny=ny, field=field_name or "field", source=f"run:{simulation_id}",
        demo=False, dtype="float32", colormap="viridis",
        schema=schema if schema is not None else {"fields": {field_name or "field":
            {"_type": "array", "_shape": [ny, nx], "_data": "float"}}},
        note="Real run output. NOTE: extracted offline; the archive/field shape is not yet "
             "validated against compose-api's live emitter format.",
    )


# --------------------------------------------------------------------------- #
# The MCP App widget HTML.                                                     #
# --------------------------------------------------------------------------- #

def flipbook_html() -> str:
    """The self-contained flipbook widget HTML served at :data:`FLIPBOOK_URI`."""
    return (Path(__file__).parent / "flipbook.html").read_text(encoding="utf-8")
