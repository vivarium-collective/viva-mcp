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

## The target architecture: one contract, two adapters

The end state is **not** two hand-maintained tool surfaces. It is:

```
                 ┌──────────────────────────────┐
                 │  tool CONTRACT (declared once)│   name · params (JSON Schema,
                 │  — a light, backend-free pkg  │   projected via to_json_schema)
                 └───────────────┬──────────────┘   · description · return shape
                        ┌────────┴────────┐
                        ▼                 ▼
               LocalAdapter        ComposeAdapter
          (workspace files +      (compose-api over
           discovery_engine        HTTP; ComposeSession)
           in-process)
                        ▼                 ▼
                  viva-local          viva-mcp
```

- **Contract** = the tool's *name, parameters, description, and return shape*,
  declared once in a **light, dependency-free package** both connectors import.
  Parameter schemas are the `to_json_schema` projection of the type system — the
  same projection discipline already shipped for composite params and component
  cards (so tool schemas are *generated*, not hand-written, on both connectors).
- **Adapter** = the binding of a contract to a backend. `LocalAdapter` reads
  workspace files + calls `discovery_engine` in-process (today's viva-local).
  `ComposeAdapter` calls compose-api (today's viva-mcp).

The seam **half-exists already** on viva-local: `mcp_server.TOOLS`
(`name → (impl, description)`) + `call_tool` + `build_mcp` is a transport-agnostic
registry with a uniform `tool_<name>(backend, **params) -> dict` convention. What's
missing is (a) a *shared* home for the contract metadata (viva-mcp re-declares its
tools from scratch, sharing none of it), and (b) a *backend protocol* the
implementations can swap (today viva-local's first arg *is* a local path — there is
no abstraction).

## Two tiers — different readiness

### Tier 1 — composite-run (convergeable NOW, connector lane)

`whoami · catalog · list_simulators · run_simulation · simulation_status ·
fetch_results · list_simulations · …` are implemented by **both** backends already
(viva-local via `explorer_data`/`composite_runs`; viva-mcp via `ComposeSession`).

**Work:** factor a shared contract module for these tools; bind it to each backend.
No backend change. This removes the real duplication on the shared half **and
establishes the contract pattern** that tier 2 plugs into. ~1 new light package +
a refactor of viva-mcp to consume it (viva-local follows).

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

| Phase | What | Lane |
|---|---|---|
| **P1** | Shared tool-contract package (tier-1 composite-run); viva-mcp consumes it | connector (this lane) |
| **P2** | `discovery_engine` **I/O seam** — the functions take a *store*, not a `Path` | engine (discovery-engine lane) |
| **P3** | compose-api **studies-as-documents** store + REST routes + hosted engine | **compose-api backend** (hosted team / Alex Patrie) — the long pole |
| **P4** | Regenerate `compose_api_client`; viva-mcp study tools as `ComposeAdapter` wrappers on the shared contract | connector (this lane) |

## Why this is tractable

- The **engine logic already exists** as a reusable library — P3 is "stand up a
  document store + REST routes + wire the existing engine," not reinvention.
- The **study schema already exists** (`viva-template` `.pbg/schemas/`) — the
  document store reuses it.
- The **connector seam already half-exists** (viva-local's `TOOLS` registry + the
  uniform `tool_<name>(backend, **params) -> dict` convention) — P1/P4 extend it.
- The **projection discipline** (`to_json_schema`) means the shared contract's
  parameter schemas are *generated from the type system*, so both connectors stay in
  step without hand-maintenance.

The decisive dependency: **P3 (the compose-api substrate) is the gate** for hosted
study/investigation/discovery parity. Until it lands, the hosted connector can only
converge the composite-run tier (P1). The connector is ready; the backend is the
long pole.
