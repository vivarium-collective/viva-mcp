# Spec: compose-api study/investigation/discovery endpoints (RFC P2)

Status: proposed · 2026-12-13 · the implementable contract for
[the convergence RFC](./connector-convergence-and-hosted-parity.md) **P2**.

This is the **concrete endpoint contract** the hosted team (compose-api) implements
to give the hosted connector study/investigation/discovery parity. It is a **faithful
projection of the existing viva-local MCP tools** — each endpoint's request/response
is the same shape the local tool already returns — so viva-mcp's study tools (RFC P3)
become thin `ComposeSession` wrappers, and no tool behaviour is reinvented.

## Design rules (all reuse, no new logic)

1. **Documents = the existing schema.** A study/investigation is stored as its
   `study.yaml` / `investigation.yaml` document, validated against
   `viva-template` `.pbg/schemas/{study,investigation}.schema.json` — verbatim. Key:
   `(workspace, slug)`. The run store (`runs.db` equivalent) is per-study.
2. **Logic = the hosted `discovery_engine` library.** Each read endpoint runs the
   *existing* engine function against the document store (via the RFC-P1 store-seam:
   the engine reads a `Store`, not a `Path`). No derivation is re-implemented on the
   server; verdicts/rigor/closure come from `discovery_engine.*` exactly as viva-local
   gets them today.
3. **Shapes = the existing tool returns.** The JSON a GET returns is the dict the
   matching `mcp_study.tool_*` already returns (names below are the `lib/mcp_study.py`
   functions). This is the contract; keep it byte-identical where you can.

## Endpoints

Base: `/api/v1`. `{ws}` = workspace id, `{slug}` = study/investigation slug. All
reads are `GET`; authoring is `POST`. Auth = compose-api's existing Auth0 (same as
the run endpoints).

| Method · Path | viva-local tool it projects | Returns (shape = the tool's dict) |
|---|---|---|
| `GET /ws/{ws}/studies` | `tool_list_studies` | `{studies:[{slug,title,question,phase,execution_status,verdict,…}]}` |
| `GET /ws/{ws}/studies/{slug}` | `tool_study_detail` | narrative + `model` + `conclusions` + derived `verdict`/`key_metrics` + graded `tests` + `findings` + `provenance` |
| `GET /ws/{ws}/studies/{slug}/results` | `tool_study_results` | `{verdict,key_metrics,tests,observables,series,has_runs}` |
| `GET /ws/{ws}/studies/{slug}/audit` | `tool_study_audit` | `{rigor, reproducibility, test_sufficiency}` (each a report or `{unavailable}`) |
| `GET /ws/{ws}/studies/{slug}/figures` | `tool_study_figures` | `{figures:[{key,title,caption,interpretation,source,has_image}],count,…}` |
| `GET /ws/{ws}/study-sections` | `tool_study_sections` | `{sections:[{id,label,spa_kind,mcp_tool,…}]}` (static taxonomy) |
| `POST /ws/{ws}/studies/{slug}/run` | `tool_run_study` | `{study,variant,run_id,status,n_points?}` · body `{variant?,steps?,params?,wait?}` |
| `GET /ws/{ws}/investigations` | `tool_list_investigations` | `{investigations:[{slug,name,title,question,status,verdict}]}` |
| `GET /ws/{ws}/investigations/{slug}` | `tool_investigation_detail` | `{title,question,status,members,acceptance,executive,closure}` |
| `POST /ws/{ws}/investigations` | `tool_create_investigation` | `{created,slug,title,status,members,next}` · body `{name,overview?,parent_studies?}` · 409 exists / 400 bad slug |
| `POST /ws/{ws}/investigations/{slug}/run` | `tool_run_investigation` | per-study run summary · body `{steps?}` |
| `GET /ws/{ws}/investigations/{slug}/discovery/status` | `tool_discovery_status` | `{summary,closure,next_action,frontier,suggestions}` |
| `GET /ws/{ws}/investigations/{slug}/discovery/next` | `tool_discovery_next` | `{requests,result_contract,how_to}` · query `goal?,include_review?,limit?` |
| `GET /ws/{ws}/investigations/{slug}/discovery/drive` | `tool_discovery_drive` | `{closure,ready_to_fill,needs_human_sanction,done,how_to,…}` · query `goal?,budget?,limit?` |
| `POST /ws/{ws}/investigations/{slug}/discovery/apply` | `tool_discovery_apply` | `{ok,kind,applied}` · body `{request,result}` · **runs the engine's honesty gates server-side** (measured/derived fields protected; schema-validated) |

## Implementation order (reuse-first)

1. **RFC-P1 store-seam** (discovery-engine lane) — `discovery_engine` reads a `Store`
   not a `Path`; `LocalStore` = today's filesystem. *Gate for everything below.*
2. **Document store + validation** (compose-api) — CRUD over study/investigation docs
   keyed by `(ws,slug)`, validated against `.pbg/schemas`; a per-study run store.
3. **Routes** (compose-api) — the table above, each calling the hosted engine against
   the store. The POST routes (`/run`, `create`, `discovery/apply`) reuse the same
   run/scaffold/apply code paths viva-local already uses.
4. **Regenerate `compose_api_client`** → `ComposeSession` grows `list_studies` /
   `study_detail` / … methods.
5. **viva-mcp wrappers** (connector lane, me) — one ~10-line `@mcp.tool` per endpoint,
   the pattern viva-mcp already uses; registered + tested against `_FakeSession`.

## Non-goals (out of scope here)

- Environment *reconstruction* for reproduce (drift-detection only, as on viva-local).
- Writing study content free-form over MCP — authoring stays the gated
  `discovery_apply` seam (honesty gates) + `create_investigation` scaffold.
- MCP sampling (unsupported on claude.ai + deprecated); session-routed fills happen in
  the chat session, not via server-initiated completion.
