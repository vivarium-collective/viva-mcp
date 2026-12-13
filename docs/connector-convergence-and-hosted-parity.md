# RFC: Connector convergence + hosted parity (viva-local ↔ viva-mcp ↔ compose-api)

Status: proposed · 2026-12-13 · author: Claude Science / MCP-connector lane

## Problem

There are **two** Vivarium MCP connectors, and they neither share code nor cover
the same surface:

| Connector | Transport | Backend | Surface |
|---|---|---|---|
| **viva-local** (`vivarium-workbench`, `lib/mcp_server.py` + `lib/mcp_study.py`) | stdio FastMCP | local workspace files + `discovery_engine` **in-process** | **full** — composite-run **and** study / investigation / discovery (`study_detail`, `study_audit`, `study_figures`, `list_investigations`, `create_investigation`, `discovery_status`/`next`/`drive`/`apply`, …) |
| **viva-mcp** (`viva-mcp`, `viva_mcp/server.py`) | hosted FastMCP (claude.ai connector) | compose-api over HTTP (`compose_api_client.ext.ComposeSession`) | **composite-run only** — `run_simulation`, `simulation_status`, `fetch_results`, `catalog`, `list_simulators`, … |

So a user on **claude.ai** (hosted connector) can run composites but **cannot**
drive studies, investigations, or the discovery engine. That surface is
**local-only** today.

**Why:** compose-api is **composite/simulation-only.** Its REST surface (mirrored
by the generated `compose_api_client`) is `authentication · registry · curated ·
simulation(s) · compute · results · datasets · sed_ml · sources · suites` — **no**
study / investigation / discovery / verdict / rigor / audit. The rich nouns
(`study.yaml`, `investigation.yaml`, discovery closure, rigor scorecard, report-card
verdicts, L0–L5 reproducibility) exist **only** on viva-local, as workspace files +
`discovery_engine` logic. compose-api has never seen them.

Adding study tools to viva-mcp is therefore **not** blocked by the connector (its
adapter is trivially extensible — each tool is ~10 lines wrapping one
`ComposeSession` method); it's blocked because **there is no backend method to
wrap.**

## Guiding principle: consolidate onto what already exists — don't add a layer

This convergence **adds as little new code as possible**. There is already a single
source of truth for the hard parts, and the design reuses it rather than wrapping it:

- **The logic** — study audit / verdict / status, rigor, report-linter, the
  discovery cycle — is already **one library**, `discovery_engine.*`, consumed
  in-process by viva-local. We do **not** reimplement it per backend; we *host the
  same library* so both connectors delegate to it.
- **The study shape** is already **one schema**, `viva-template`'s
  `.pbg/schemas/{study,investigation}.schema.json`. The hosted document store reuses
  it verbatim; "studies-as-documents" is the *same* `study.yaml` document, stored
  server-side instead of on disk.
- **The tool registry** already exists on viva-local — `mcp_server.TOOLS`
  (`name → (impl, description)`) + `call_tool` + `build_mcp`, with a uniform
  `tool_<name>(backend, **params) -> dict` convention. We *extend* that, not replace it.
- **Parameter schemas** already *project* from the type system (`to_json_schema`,
  shipped for composite params + component cards), so they are generated, not
  hand-written — no second copy to maintain.

So the only genuinely new code is at the one place a backend **lacks** a capability
(compose-api has no study storage/routes today), and even there the *logic* is reused.

## The target architecture: one engine, delegated two ways

The end state is **not** two hand-maintained tool surfaces, and **not** a new
abstraction package. It is both connectors **delegating to the one existing
`discovery_engine` + the one existing study schema**, differing only in *where the
engine reads from*:

```
            discovery_engine (ONE library) · .pbg/schemas (ONE study shape)
                        ▲                                 ▲
          in-process    │                                 │   over HTTP
          (reads a      │                                 │   (reads the compose-api
           workspace    │                                 │    document store)
           on disk)     │                                 │
                  viva-local  ─── same tool names/shapes ───  viva-mcp
```

- **viva-local** calls `discovery_engine` in-process against workspace files (today).
- **viva-mcp** calls the *same* `discovery_engine`, hosted behind compose-api, over
  HTTP (the parity goal).

The seam **half-exists already** on viva-local (the `TOOLS` registry + the uniform
`tool_<name>(backend, **params) -> dict` convention). What's missing is only (a) the
hosted *backend* for the engine to read from (compose-api's document store, below),
and (b) a thin *store* seam so the engine functions accept a store rather than a
`Path`. A shared tool-metadata module, *if* it earns its keep, is a few lines of data
extracted from the existing `TOOLS` registry — not a new framework.

## Two tiers — different readiness

### Tier 1 — composite-run (low-value dedup; do only if it pays for itself)

`whoami · catalog · list_simulators · run_simulation · simulation_status ·
fetch_results · list_simulations · …` are implemented by **both** backends already
(viva-local via `explorer_data`/`composite_runs`; viva-mcp via `ComposeSession`).

The overlap is ~10 *thin* tool functions whose bodies are genuinely different (local
libs vs `ComposeSession`) — only the **names + descriptions + param schemas** are
duplicated. Consolidating that shared metadata means **extracting a few lines of data
from viva-local's existing `TOOLS` registry** into a place viva-mcp can read — not a
new framework. **Weigh it honestly:** the duplication is small and the two bodies must
stay backend-specific regardless, so this is a *minor* dedup, not the prize. Do it only
if the metadata genuinely drifts in practice; otherwise leave the thin wrappers alone
and spend the effort on tier 2. **The prize is reuse, not a new abstraction.**

### Tier 2 — studies-as-documents (backend-FIRST, compose-api lane)

This is the long pole, and it is **compose-api backend work**, not connector work:

1. **Document store** — studies / investigations as documents on compose-api. The
   schema is *already defined* by `viva-template`'s `.pbg/schemas/{study,investigation}.schema.json`;
   reuse it verbatim (studies-as-documents = the same `study.yaml` document, stored
   server-side instead of on disk).
2. **Host `discovery_engine` server-side** — the crucial reuse insight: the study
   audit / verdict / status, rigor, report-linter, and discovery-cycle logic is a
   **library** (`discovery_engine.*`), already consumed in-process by viva-local.
   The *logic is not duplicated* — only the I/O differs. Today the engine functions
   read a workspace **path**; server-side they read the **document store** (or
   materialize a workspace from documents, run the engine, write back). The one real
   refactor is an **I/O seam in `discovery_engine`**: `load_cycle_inputs`,
   `_load_study_yaml`, the runs store, and `apply_result` must accept a store, not a
   `Path`.
3. **REST routes** mirroring the viva-local tool contracts — study CRUD +
   investigation roll-up/closure + discovery status/next/apply/drive +
   rigor/audit/figures derivation.
4. **Regenerate `compose_api_client`** → `ComposeSession` grows the study methods.
5. **viva-mcp tools** become thin `ComposeAdapter` wrappers over those methods,
   bound to the **same shared contract** as viva-local's `LocalAdapter`. (~10 lines
   each.)

## Phasing + ownership

The parity path is P1→P2→P3 — all **reuse** of the existing engine + schema. The
composite-run dedup is an *optional* aside, not on the critical path.

| Phase | What | New code? | Lane |
|---|---|---|---|
| **P1** | `discovery_engine` **store seam** — the cycle/load/apply functions accept a *store* interface, not a `Path`. (Refactor of existing code; the local filesystem becomes one `LocalStore` impl.) | small (a seam over existing logic) | engine (discovery-engine lane) |
| **P2** | compose-api **studies-as-documents**: a document store keyed by the *existing* `.pbg/schemas` shape + REST routes that run the *hosted* `discovery_engine` against it | the real work, but *logic reused* | **compose-api backend** (hosted team / Alex Patrie) — the long pole |
| **P3** | Regenerate `compose_api_client`; viva-mcp study tools = thin `ComposeSession` wrappers (the pattern viva-mcp already uses) | minimal (~10 lines/tool) | connector (this lane) |
| **(opt)** | Consolidate the duplicated composite-run tool *metadata* out of viva-local's `TOOLS` registry, if it drifts in practice | a few lines of data | connector (this lane) |

## Why this is tractable — because it's reuse, not new building

- The **engine logic already exists** as a reusable library — **P2** is "stand up a
  document store + REST routes + wire the *existing* engine," not reinvention.
- The **study schema already exists** (`viva-template` `.pbg/schemas/`) — the
  document store reuses it verbatim.
- The **connector seam already half-exists** (viva-local's `TOOLS` registry + the
  uniform `tool_<name>(backend, **params) -> dict` convention) — **P1/P3** extend it;
  viva-mcp's study tools (P3) are the thin `ComposeSession` wrapper it already uses.
- The **projection discipline** (`to_json_schema`) means parameter schemas are
  *generated from the type system*, so both connectors stay in step with **no second
  copy to hand-maintain**.

The decisive dependency: **P2 (the compose-api substrate) is the gate** for hosted
study/investigation/discovery parity. Until it lands, the hosted connector stays
composite-run only. The connector is ready and the engine is reusable; the backend is
the long pole. **No new framework is introduced along the way — the convergence is
both connectors consolidating onto the one engine + the one schema that already
exist.**
