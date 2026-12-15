# viva-mcp and compose-api builds

Status: design note, 2026-12-15. Sources: compose-api `main` at `20c97d88` (release 0.7.131, the version in
production), compose-api-client 0.7.126 (viva-mcp's installed client), and production's live answers on
2026-12-14/15. Line numbers are at `20c97d88`.

## The scope

The hosted MCP runs **JSON composites (parameters and wiring) of processes that an existing environment
already provides**, plus the curated BioModels/BioSimulations runs. It never creates or builds an environment.
New code (student and builder versions, user builds, mash-ups of new entry sets) reaches compose-api through
the workbench and compose-api's own paths, under a separate secure-build design, not
through the MCP.

This is the project's agreed scope (2026-12-14): prebuilt environments, JSON configurations with
parameters and wiring, and no remote builds through the MCP.

"The BioSimulators/CRBM bundle" is compose-api's shared environment `registry_env` (`SERVICE_BUNDLE`,
`compose_api/registry/manifest.py:37`). In production it holds:
- pbsim-common: the COPASI, Tellurium and VCell steps and processes, with comparison and statistics tools;
- pb-multiscale-actin (ReaDDy);
- biosim-toolkit: SED-ML data generators, plots and reports;
- the process-bigraph emitters.

That is 20 components (`GET /registry/environments/registry_env/manifest`). Production also offers two prebuilt
environments (viva-pde-particle, viva-biogears) and 11 mash-ups (of viva-tellurium, viva-copasi, viva-cobra,
viva-maboss, viva-nfsim, viva-fenics, vivarium-tyssue, …). A mash-up is named after a hash of its
entries (`mash-034e5f30bb` holds viva-tellurium), so a caller finds one by the entries `list_environments` shows.

## Three kinds of "build" in compose-api

The word covers three different things, and only the first two are in question here:

| Kind | What happens | Code it runs |
|---|---|---|
| **A. A new environment** | a mash-up of an entry set no environment covers, or a new version of an environment, is defined, resolved and built | registry entries (tested), or an administrator's commits |
| **B. A new builder or user version** | a version built from someone's commits on GitHub's runners (builder) or by an environment's own CI (user build), then pulled | the caller's own commits |
| **C. An existing version's image made ready** | a run's preparation pulls the image of the version it runs in, and builds the *same* definition only if the pull fails | nothing new: the version's existing definition |

## Every route that builds, who may call it, and whether viva-mcp reaches it

| Route (compose-api) | Kind | Who may call it | Client 0.7.126 method | Reached by viva-mcp |
|---|---|---|---|---|
| `POST /simulation/run` with no environment named: `_inferred` makes a mash-up (`simulation.py:252`) and builds it in the background (`:256`) | A | any **signed-in** caller; anonymous gets 401 "sign in to have one made" (`:246`) | `submit()` without `environment` | **yes**: `run_simulation`, whenever the caller is signed in (v0.5.0 sign-in, or a forwarded bearer token with `VIVA_MCP_AUTH=none`) |
| `POST /registry/environments/{name}/versions` (`registry.py:505`) | A, or B for a user version | environment administrator; builder role (`environment_builder_role`) for an environment with `user_builds` (`_may_make_versions`, `:466`) | `create_environment_version()` | no |
| `POST /registry/mash-ups/versions` (`registry.py:684`) | A (administrator: built by compose-api itself from unreviewed commits), B (builder: built on GitHub, pulled) | environment administrator, or builder (`_may_make_mash_up_versions`, `:652`) | not in 0.7.126 | no |
| `POST /builder/report` (`builder.py:163`) | B (pulls a builder run's image) | only a trusted job of the approved builder workflow (`_trusted_job`, `:37`), not a user | none | no |
| a run's preparation: `ensure_image` (`submission_worker.py:318` → `handlers.py:180`; build fallback `:267`; a builder version's image is pull-only, `:263`) | C | every run, anonymous curated runs included | `submit()`, `run_biomodel()`, `run_biosimulations_project()` | yes, as every run does |
| `POST /registry/environments/{name}/build` (`registry.py:301`), `POST /registry/simulators/{id}/build` (`:970`) | C | anyone who may submit a run ("a run of the environment would start it") | `build_environment()`, `build_simulator()` | no |

viva-mcp's own calls (`grep -oE "\bs\.[a-z_]+\(" viva_mcp/server.py`) are read-only lookups plus `submit`,
`run_biomodel`, `run_biosimulations_project`, `cancel_simulation`, `change_simulation_visibility` and `wait`.
None of them is a build route. The curated runs never infer an environment: neither `sources.py`, `curated.py`,
`comparisons.py` nor `compose_api/sedml/` calls `_inferred` or `mash_up_for`.

**So the one way the MCP can start an A or B build is `run_simulation` with no environment named, by a signed-in
caller.** v0.5.0 signs every hosted caller in, which is what opens it.

## The policy

| Kind | Through the MCP | Why |
|---|---|---|
| A, new environment | **never** | outside the agreed scope; on the hosted server viva-mcp holds the caller's upstream token (OAuth proxy), so the MCP would be the only way that caller could start one |
| B, builder or user version | **never** | already unreachable (builder and administrator roles, no viva-mcp tool); keep it so |
| C, existing image made ready | allowed | the same definition, pulled first; every run (anonymous curated ones included) already does it, and no tool can avoid it short of refusing to run |

How A is closed: on a hosted server, `run_simulation` always names an environment. A named environment never
builds: `_named_environment` (`simulation.py:78`) resolves a declared environment or an existing mash-up, or answers
400 "No environment X is offered here.", and the run skips inference because `named` is true (`:356`). With nothing
named, viva-mcp names `registry_env` on a hosted server, and whenever any compose-api credential is in effect, hosted
or not: sign-in, a bearer token, `COMPOSE_API_TOKEN`, or (stdio, `viva-mcp[login]`) the login the compose-api CLI
stored (`_hosted() or _signed_in()` or the session that submits carries a credential). A caller may name any environment that exists
(`list_environments`).

A local anonymous run is left as it was: compose-api infers its environment from the document's classes, and it
makes and builds one only for a signed-in caller. A local run with an account is not: it names `registry_env` like
any other, so the MCP cannot be used to start a build that the compose-api CLI could (the agreed scope: prebuilt environments only).

What would have to be true before the MCP ever exposed a build of kind A or B:
the secure remote-build design (sandboxing, who may build, what is reviewed, a quota) is done and running for the
workbench, and the project's owners agree the MCP should have it.

## Edge cases

- **`simulator=` (the older name for a prebuilt environment).** `_named_environment` answers 400 "… disagree" when
  `environment` and `simulator` name different environments. So viva-mcp adds the `registry_env` default only when
  neither is given.
- **`environment_version`.** viva-mcp does not expose it. Runs use the named environment's default version, which
  exists and is ready or being made ready (kind C).
- **A named mash-up whose image is not ready yet.** The run's preparation makes the existing version's image ready
  (kind C, `ensure_image`). No new environment is made.
- **`VIVA_MCP_AUTH=none` with a forwarded bearer token.** compose-api sees a signed-in caller, so inference could
  build there too. The rule therefore keys on `_hosted()` and on any credential the submitting session carries, not only on
  `_signed_in()`.
- **Hosted mode turned off over HTTP (`VIVA_MCP_HOSTED=0`).** With sign-in on, the rule still holds (`_signed_in()`).
  With `VIVA_MCP_AUTH=none` it holds for a caller who sends a token; an anonymous caller's run is
  left to compose-api, as under stdio (`deploy/DEPLOY.md`, "Hosted policy"), and compose-api builds nothing for it.
- **A composite of classes `registry_env` lacks.** With `registry_env` named by default, compose-api validates the
  document against that environment (`validate_submission(..., environment=...)`, `registry/validation.py:327`).
  Under its default `enforce` address policy (`config.py:164`) it refuses the run with a 400 and its violations,
  and `_CallerFacingErrors` passes that reason on. The caller
  names the environment that provides them. Before this change such a run was inferred into an existing mash-up
  without being asked, so for processes outside `registry_env` this is the one cost of the change: the caller must
  pick the environment.

## Gaps for writing JSON without builds (later items, not this change)

1. **What an environment provides (done: the `environment_manifest` tool).** `GET
   /registry/environments/{name}/manifest` (`registry.py:125`; client `environment_manifest(name)`) returns every
   component's `module`, `name`, `config_schema`, `inputs`, `outputs` and `description`: what a caller writes the
   parameters and wiring from. Its `address` is in the `local:!` form, which compose-api never accepts in a
   document (`validation.py:144`); a document writes `local:<module>.<name>`, and the tool's description says so.
2. **`list_processes` and `list_steps` misled (done: removed, Alex 2026-12-15).** In production they returned
   compose-api's old `/core` lists: one process and three steps, all legacy `bspil_basico`, and none of the four
   is in any of the 14 environments' manifests, so a composite written from them is refused. compose-api marks
   both routes deprecated (`compute.py`, since 814c2975, 2026-10-12, which added the catalog). compose-api's
   contract test lists both tools (`tests/viva_mcp/test_catalog.py`); it pins `viva-mcp<0.4`, so the two entries
   come out in the PR that moves that pin. `list_simulators` stays for now (its name is shared with the
   workbench's `vwb mcp`), with a description that says what it is: its route is deprecated too, and it returns
   225 container recipes known only by hash, none of them a name `run_simulation`'s `simulator` accepts (that is
   a prebuilt environment's name, from `list_environments`).
3. **Entries no environment holds.** In production 42 of the 65 registry entries (`catalog`) are in no
   environment (2026-12-15: viva-amici, viva-chaste, viva-readdy, viva-openmm, viva-compucell3d, spatio-flux,
   …). Before this change a signed-in caller's run had a mash-up made for them; now a hosted run that uses one is
   refused. That is the scope, but `catalog` still lists them beside the runnable ones.
4. **Picking the environment.** With the default named, a composite of a mash-up's processes needs that mash-up's
   name (`mash-…`). compose-api could offer inference that never makes a new environment (a submit option). That
   would end the picking, but it is a compose-api change, and viva-mcp doesn't depend on one for now (2026-12-14).
