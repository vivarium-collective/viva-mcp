# Run from Claude Code, on your own computer

:::{admonition} Subject to change
:class: warning

This is how viva-mcp 0.5.1 works with Claude Code. It is new: version
numbers, commands, tool behaviour and what you see will change. If something differs, check the
[releases](https://github.com/vivarium-collective/viva-mcp/releases).
:::

This route works today. viva-mcp runs on your computer and talks to compose-api at
`https://compose.cam.uchc.edu` as you, using the sign-in you save with compose-api's command-line
tool. The rest of this guide is about the hosted connector for Claude Science, which isn't live yet.

The example below builds a short simulation from a public workspace, runs it on compose-api and
downloads the results. To run your own composite instead, see
[Your own workspace](#your-own-workspace).

## Before you start

- A Mac (Linux and Windows are not tested) with [Claude Code](https://claude.com/claude-code),
  [uv](https://docs.astral.sh/uv/), git, curl, unzip and python3.
- A compose-api account.
- Keep your account ID (the `Identity:` line), passwords and tokens to yourself, also when you report
  a problem.

Check that nothing in your terminal overrides the sign-in. Every line should end in `unset`; if one
says `SET`, run `unset` with that name first.

```bash
for v in COMPOSE_API_TOKEN COMPOSE_API_URL COMPOSE_API_CLI_PROFILE VIVA_MCP_HOSTED VIVA_MCP_TRANSPORT VIVA_MCP_WORKSPACE VIVA_MCP_ALLOW_ANONYMOUS; do if printenv "$v" >/dev/null; then echo "$v: SET"; else echo "$v: unset"; fi; done
```

## 1. Sign in to compose-api

Your browser opens so you can sign in, and your Mac keeps the sign-in in its keychain. This replaces
any compose-api sign-in already saved on the computer.

```bash
uvx --from 'compose-api-client[cli]>=0.7.125,<0.8' compose-api auth login
uvx --from 'compose-api-client[cli]>=0.7.125,<0.8' compose-api auth status --verify
```

The second command should report a session that is `valid` and `renewable`, and
`API: confirmed this identity just now`.

## 2. Connect viva-mcp to Claude Code

```bash
claude mcp remove --scope user viva-mcp-login 2>/dev/null; claude mcp add --scope user viva-mcp-login -- uvx --from "viva-mcp[login]==0.5.1" viva-mcp
claude mcp get viva-mcp-login
```

You should see `Added stdio MCP server viva-mcp-login`, then `Status: ✔ Connected` (or `Not checked`,
which step 4 settles). This adds the connector, signed in as you, to **every folder on your computer**
until you remove it ([Clean up](#clean-up)). The name `viva-mcp-login` keeps it apart from the `viva-mcp`
that the `viva` plugin adds.

## 3. Get the workspace and build the simulation file

[viva-biogears](https://github.com/vivarium-collective/viva-biogears) simulates human physiology, and
compose-api already has an environment that runs it. You work on your own branch.

```bash
mkdir -p ~/viva-mcp-guide/work
{ [ -d ~/viva-mcp-guide/viva-biogears ] || git clone https://github.com/vivarium-collective/viva-biogears.git ~/viva-mcp-guide/viva-biogears; } && { git -C ~/viva-mcp-guide/viva-biogears switch "$USER/getting-started" 2>/dev/null || git -C ~/viva-mcp-guide/viva-biogears switch -c "$USER/getting-started" 27699c723ffe05e15c06a228d83cacfc3264cc47; } && git -C ~/viva-mcp-guide/viva-biogears rev-parse --short HEAD
```

The last line is `27699c7`. Now write the composite (a patient losing blood from the right leg,
over ten seconds of simulated time) and compare it with compose-api's own test copy:

```bash
cd ~/viva-mcp-guide/viva-biogears && uv run --exclude-newer 2026-12-16T21:35:00Z --python 3.12 python docker/make_document.py ~/viva-mcp-guide/work/hemorrhage-10s.pbg
curl -fsSL https://raw.githubusercontent.com/biosimulations/compose-api/410aa5df0c3e60770e393f23b7a0565d635aa4b3/compose_api/registry/compliance/viva-biogears/hemorrhage-10s/document.pbg | python3 -I -c 'import json,sys; a=json.load(sys.stdin); b=json.load(open(sys.argv[1])); print("same as the compose-api test copy:", a.get("state", a)==b.get("state", b))' ~/viva-mcp-guide/work/hemorrhage-10s.pbg
```

The last line should say `same as the compose-api test copy: True`. (The `viva` plugin can write this
file for you instead: see [With the viva plugin](#with-the-viva-plugin).)

## 4. Start Claude Code and check who you are

Say yes if asked whether you trust the folder, and type `/mcp`: `viva-mcp-login` should be connected.

```bash
cd ~/viva-mcp-guide/viva-biogears && claude --permission-mode manual
```

Claude Code then asks before it uses a tool. Read each request, check that it names
`viva-mcp-login`, and allow it once. Paste one message at a time.

```text
For this whole session, use only the tools of the viva-mcp-login server for compose-api. Do not set up this workspace, run its tests, install anything, or use /viva skills or any other viva server. Only run a shell command if I ask for it. Never print a password or token. If a result is not what I say to expect, stop and tell me; do not try another way.
```

```text
Call whoami on viva-mcp-login. Show me the result, but replace the value of principal with the word present (or absent if it is empty). Tell me token_source, hosted, base_url and the health result.
```

Expect `token_source` `login`, `hosted` false, `base_url` `https://compose.cam.uchc.edu` and a
version under health. **If `token_source` is anything else, run nothing**: see
[If something goes wrong](#if-something-goes-wrong).

## 5. Run it and get the results

```text
Call list_environments on viva-mcp-login and tell me whether viva-biogears and registry_env are listed and how many environments there are. Then call list_simulations with mine=true and limit=5 and show me my newest run ids, or tell me I have none. Do not run anything yet.
```

Before you allow `run_simulation` below, check that the request has only the file, the environment
`viva-biogears`, the interval 10 and the description.

```text
Call run_simulation on viva-mcp-login with document_path ~/viva-mcp-guide/work/hemorrhage-10s.pbg, environment viva-biogears, interval 10 and description "getting started". Then call simulation_detail on the new run and tell me its simulation_id, environment_version.environment, visibility and mine.
```

You should get a run ID, environment `viva-biogears`, visibility `private` and `mine` true. The
simulation runs on compose-api, so ask about it until it is finished:

```text
Call simulation_status once for that run and tell me its state. If it is not finished (finished means completed, failed, cancelled, timeout or out_of_memory), wait for me to say "check again". When it is finished, call simulation_detail and tell me created_at and end_time.
```

```text
Call fetch_results for that run on viva-mcp-login with only the simulation_id, and show me the path and bytes.
```

The results are saved in the workspace, under `.viva-mcp-downloads`. Read the numbers yourself, in a
second Terminal window:

```bash
cd ~/viva-mcp-guide/viva-biogears && unzip -p "$(ls -t .viva-mcp-downloads/simulation_*_results.zip | head -1)" 'results_*.pber' | python3 -I -c 'import json,sys; d=json.load(sys.stdin); r=d["emitter" if "emitter" in d else list(d)[0]]; f=("time","blood_volume_mL","total_blood_volume_lost_mL","heart_rate_bpm","mean_arterial_pressure_mmHg"); print("rows",len(r)); print("first",{x:r[0].get(x) for x in f}); print("last",{x:r[-1].get(x) for x in f})'
```

At time 10, expect a blood volume near 5500.21 mL, about 32.17 mL lost, a heart rate near 72.37 and a
mean arterial pressure near 95.80.

## 6. Optional: see a wrong run refused

With no environment named, viva-mcp uses the shared `registry_env`, which can't run this model, so
compose-api refuses the run and nothing starts.

```text
Try run_simulation on viva-mcp-login with document_path ~/viva-mcp-guide/work/hemorrhage-10s.pbg and no environment argument at all. I expect compose-api to refuse it. Show me the exact error. If it is accepted instead and you get a simulation_id, stop: show me the id and do not check or download it.
```

The error names `viva-biogears` and `registry_env`.

## Your own workspace

- Write your composite as a `.pbg` file, or as an `.omex` archive that bundles it with the files it
  refers to, and give `run_simulation` its path.
- Name an environment that provides its classes (`list_environments` and `catalog` show them). With
  none named, viva-mcp uses `registry_env`. No new environment is built for your run.
- Start Claude Code in the folder where you want results: they are saved in its
  `.viva-mcp-downloads`.
- Your runs are private unless a run call asks for public. Claude is told to ask you before starting a public run. That is an instruction, not a lock, so read
  each run request before you allow it.
- Without a saved sign-in the connector has no account. See
  [Running as yourself, or in the open](../other-ways.md#running-as-yourself-or-in-the-open) before
  you run anything.

## With the viva plugin

The `viva` plugin adds viva-mcp and a local server, `viva-local`, that can write the simulation file
from the workspace. Use a second, untouched copy of the workspace for it.

:::{admonition} This changes an installed viva plugin everywhere
:class: warning

If you already have the `viva` plugin, the second command also updates it for every folder on your
computer and, unlike step 2's connector, clean-up doesn't undo that. The newer plugin uses your
compose-api sign-in (older ones did not). If you don't want that, build the file as in step 3.
:::

```bash
mkdir -p ~/viva-mcp-guide/work && { [ -d ~/viva-mcp-guide/biogears-plugin ] || git clone https://github.com/vivarium-collective/viva-biogears.git ~/viva-mcp-guide/biogears-plugin; } && git -C ~/viva-mcp-guide/biogears-plugin checkout -q --detach 27699c723ffe05e15c06a228d83cacfc3264cc47 && git -C ~/viva-mcp-guide/biogears-plugin rev-parse --short HEAD
cd ~/viva-mcp-guide/biogears-plugin && claude plugin marketplace add --scope local vivarium-collective/viva-superpowers && claude plugin marketplace update viva-superpowers && claude plugin install viva@viva-superpowers --scope local && { claude plugin update viva@viva-superpowers --scope user > /dev/null 2>&1; claude plugin list --json | python3 -I -c 'import json,os,sys; [print("Version:", p["version"], "("+p["scope"]+")") for p in json.load(sys.stdin) if p["id"]=="viva@viva-superpowers" and p.get("projectPath") in (None, os.getcwd())]'; }
uvx 'viva-mcp[login]>=0.5,<0.6' --help > /dev/null && uvx --with 'fastmcp>=4.0' --from 'vivarium-workbench>=0.6.34' vivarium-workbench mcp --help
cd ~/viva-mcp-guide/biogears-plugin && claude --permission-mode manual
```

Every `Version:` line should say 0.36.0 or higher. In that session, allow only `export_composite` from
the plugin's `viva-local`:

```text
Use only the viva-local server of the viva plugin. Call export_composite with composite biogears_hemorrhage and show me the whole result. Do not run any simulation, set up the workspace or use a /viva skill.
```

Then type `/exit`, copy the file to where step 3 would have written it, and run the `curl` comparison
from step 3:

```bash
cp ~/viva-mcp-guide/biogears-plugin/.pbg/exports/biogears_hemorrhage.pbg ~/viva-mcp-guide/work/hemorrhage-10s.pbg
```

## If something goes wrong

| You see | What to do |
|---|---|
| `token_source` is `anonymous` | There is no saved sign-in. Do step 1 again, then restart Claude Code. |
| `token_source` is `env` | `COMPOSE_API_TOKEN` is set. Quit Claude Code, `unset` it, and start again. |
| "not signed in … this run would be ANONYMOUS" | There is no saved sign-in (first row). Nothing was submitted. Do step 1 again and restart Claude Code. Don't ask for a public run. |
| "your compose-api login on this computer has ended" | Nothing was submitted. Do step 1 again and restart Claude Code. |
| The numbers command says no matches | Claude Code wasn't started in the workspace folder. Restart it there and download again. |
| `health_error` | compose-api couldn't be reached. Check that `https://compose.cam.uchc.edu/docs` opens. |
| `principal_error`, but health is fine | compose-api didn't accept or couldn't confirm your sign-in. Do step 1 again and restart Claude Code. |

Still stuck? Open an [issue](https://github.com/vivarium-collective/viva-mcp/issues). Issues are
public: leave out your account ID, tokens and anything from your runs that isn't yours to share.

## Clean up

Copy any results you want to keep. Then remove the connector:

```bash
claude mcp remove --scope user viva-mcp-login
```

If you added the plugin, remove it and its catalog from the second folder. A `viva` plugin you had
before stays installed:

```bash
cd ~/viva-mcp-guide/biogears-plugin && claude plugin uninstall viva@viva-superpowers --scope local && claude plugin marketplace remove viva-superpowers --scope local
```

**Only if you weren't signed in to compose-api before**, sign out:

```bash
uvx --from 'compose-api-client[cli]>=0.7.125,<0.8' compose-api auth logout
```

Then delete `~/viva-mcp-guide`.
