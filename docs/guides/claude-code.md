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
downloads the results. The workspace, viva-biogears, is an arbitrary choice: compose-api happens to have
an environment that runs it. To run your own composite instead, see
[Your own workspace](#your-own-workspace).

There are two ways to do it:

- **With the `viva` plugin (recommended)**: [With the viva plugin](#with-the-viva-plugin). One install
  gives Claude both halves of the work: viva-mcp for everything on compose-api (who you are,
  environments, runs, results), and the viva-superpowers skills and `viva-local` server for the
  process-bigraph side (the workspace, its models, writing the simulation file). Nothing to build by hand.
- **With the viva-mcp connector only**: steps 1 to 7 below. You don't need the plugin: this route
  installs viva-mcp from PyPI as a connector and builds the simulation file with a command.

## Before you start

- A Mac (Linux and Windows are not tested) with [Claude Code](https://claude.com/claude-code),
  [uv](https://docs.astral.sh/uv/), git, curl, unzip and python3.
- A compose-api account.
- A folder for the example workspace, of your choice. In the commands and in the messages you paste
  into Claude, `<your-workspace-repo>` stands for its path: one that starts with `/` or `~/`, has no
  spaces and **doesn't exist yet**, for example `~/code/viva-biogears`. The commands create it and add
  a branch of your own, and [Clean up](#clean-up) deletes it, so never use a folder that holds your
  own work. Replace the whole `<your-workspace-repo>`, angle brackets included, every time it appears;
  don't type it as it is.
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

First download viva-mcp and check its version, so that Claude Code doesn't have to download it when it
first starts the connector. It can take a minute.

```bash
uvx --from "viva-mcp[login]==0.5.1" python -c 'import viva_mcp; print(viva_mcp.__version__)'
```

The last line is `0.5.1`. If it is anything else, or the command fails, stop: the command is safe to
run again. Now add the connector and check it:

```bash
claude mcp remove --scope user viva-mcp-login 2>/dev/null; claude mcp add --scope user viva-mcp-login -- uvx --from "viva-mcp[login]==0.5.1" viva-mcp
claude mcp get viva-mcp-login
```

You should see `Added stdio MCP server viva-mcp-login`, then `Status: ✔ Connected` (or `Not checked`,
which step 4 settles). If it says `Failed`, wait a minute and run `claude mcp get viva-mcp-login` again.
This adds the connector, signed in as you, to **every folder on your computer** until you remove it ([Clean up](#clean-up)). The name `viva-mcp-login` keeps it apart from the `viva-mcp`
that the `viva` plugin adds.

## 3. Get the workspace and build the simulation file

[viva-biogears](https://github.com/vivarium-collective/viva-biogears), the arbitrary example, simulates
human physiology, and compose-api already has an environment that runs it. You clone it into
`<your-workspace-repo>` and work on your own branch.

```bash
{ [ -d <your-workspace-repo> ] || git clone https://github.com/vivarium-collective/viva-biogears.git <your-workspace-repo>; } && { git -C <your-workspace-repo> switch "$USER/getting-started" 2>/dev/null || git -C <your-workspace-repo> switch -c "$USER/getting-started" 27699c723ffe05e15c06a228d83cacfc3264cc47; } && git -C <your-workspace-repo> rev-parse --short HEAD
```

The last line is `27699c7`. Now write the composite (a patient losing blood from the right leg,
over ten seconds of simulated time, saved as `hemorrhage-10s.pbg` in the workspace folder) and compare it
with compose-api's own test copy:

```bash
cd <your-workspace-repo> && uv run --exclude-newer 2026-12-17T00:05:00Z --python 3.12 python docker/make_document.py <your-workspace-repo>/hemorrhage-10s.pbg
curl -fsSL https://raw.githubusercontent.com/biosimulations/compose-api/410aa5df0c3e60770e393f23b7a0565d635aa4b3/compose_api/registry/compliance/viva-biogears/hemorrhage-10s/document.pbg | python3 -I -c 'import json,sys; a=json.load(sys.stdin); b=json.load(open(sys.argv[1])); print("same as the compose-api test copy:", a.get("state", a)==b.get("state", b))' <your-workspace-repo>/hemorrhage-10s.pbg
```

The last line should say `same as the compose-api test copy: True`. (`--exclude-newer` makes uv use the
package versions available on that date, so the file builds the same way later. With the `viva`
plugin you don't need this step: see [With the viva plugin](#with-the-viva-plugin).)

## 4. Start Claude Code and check who you are

Say yes if asked whether you trust the folder, and type `/mcp`: `viva-mcp-login` should be connected.

```bash
cd <your-workspace-repo> && claude --permission-mode manual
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
Call run_simulation on viva-mcp-login with document_path <your-workspace-repo>/hemorrhage-10s.pbg, environment viva-biogears, interval 10 and description "getting started". Then call simulation_detail on the new run and tell me its simulation_id, environment_version.environment, visibility and mine.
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
cd <your-workspace-repo> && unzip -p "$(ls -t .viva-mcp-downloads/simulation_*_results.zip | head -1)" 'results_*.pber' | python3 -I -c 'import json,sys; d=json.load(sys.stdin); r=d["emitter" if "emitter" in d else list(d)[0]]; f=("time","blood_volume_mL","total_blood_volume_lost_mL","heart_rate_bpm","mean_arterial_pressure_mmHg"); print("rows",len(r)); print("first",{x:r[0].get(x) for x in f}); print("last",{x:r[-1].get(x) for x in f})'
```

At time 10, expect a blood volume near 5500.21 mL, about 32.17 mL lost, a heart rate near 72.37 and a
mean arterial pressure near 95.80.

## 6. Optional: see a wrong run refused

With no environment named, viva-mcp uses the shared `registry_env`, which can't run this model, so
compose-api refuses the run and nothing starts.

```text
Try run_simulation on viva-mcp-login with document_path <your-workspace-repo>/hemorrhage-10s.pbg and no environment argument at all. I expect compose-api to refuse it. Show me the exact error. If it is accepted instead and you get a simulation_id, stop: show me the id and do not check or download it.
```

The error names `viva-biogears` and `registry_env`.

## 7. Look around once more

This confirms that your run is kept under your account and, if you did step 6, that the refused run
made nothing.

```text
Call list_simulations with mine=true and limit=5 on viva-mcp-login and show me the ids and states. Then call list_environments again and tell me how many environments there are now.
```

Your run from step 5 is listed as `completed`, there is no newer run, and the number of environments
hasn't changed since step 5 (unless someone else added one meanwhile). If your run is missing, or a
newer run you didn't expect is there, stop and [report it](#if-something-goes-wrong).

## Your own workspace

To use another workspace, clone it where the steps clone viva-biogears, and use its folder as
`<your-workspace-repo>`. [Step 4](#4-start-claude-code-and-check-who-you-are) and
[step 5](#5-run-it-and-get-the-results) work the same way for any composite: only the file, the environment and the numbers you check change.
Writing the file is specific to a workspace. compose-api refuses some class addresses that work in a
local workspace (for example the `local:!` form, which "imports arbitrary modules"), so a composite
may need converting first; step 3's script does that for viva-biogears, and another workspace needs its
own way. A person has run the example above end to end (on viva-mcp 0.5.0). The version check in
step 2 is new, and no other workspace has been tried yet.

1. **Get your composite as a file**: a `.pbg` file, or an `.omex` archive that bundles it with the
   files it refers to. (With the `viva` plugin, `viva-local`'s `export_composite` writes one from a workspace: see
   [With the viva plugin](#with-the-viva-plugin).)
2. **Find an environment that has every class it uses.** Ask Claude to call `list_environments` and
   `catalog` on `viva-mcp-login` ([Your own model](your-own-model.md#explore-the-classes-you-can-build-with)
   explains them). compose-api runs a composite only in an environment that already exists: no new
   environment is built for your run, and with none named viva-mcp uses `registry_env`.
3. **Start Claude Code in the folder where you want results**, with `claude --permission-mode manual`
   as in step 4. Paste the first two messages of step 4, check `token_source` as there, and check that
   every request names `viva-mcp-login` before you allow it. Downloads are saved in that folder's
   `.viva-mcp-downloads`.
4. **Run it**, with your own values in place of the angle brackets:

   ```text
   Call run_simulation on viva-mcp-login with document_path <full path to your file>, environment <environment from item 2>, interval <how long to simulate> and description "<a few words>". Then call simulation_detail on the new run and tell me its simulation_id, environment_version.environment, visibility and mine.
   ```

   Before you allow it, check that the request names `viva-mcp-login` and that its `document_path` and
   `environment` are the values you typed: `run_simulation` sends whatever file it is pointed at to
   compose-api. You should get visibility `private` and `mine` true.
5. **Follow the run and download it** with the waiting and `fetch_results` messages of step 5. There
   are no expected numbers for your own composite: look at the files in `.viva-mcp-downloads`.
6. **If compose-api refuses the run**, ask Claude to show the exact error. It lists compose-api's
   reasons, such as an unknown class or a missing field. Fix the composite and try again. Don't let
   Claude try another way, such as a public run.
7. **If the run is accepted and then ends in `failed`, `timeout` or `out_of_memory`**, it may have no
   results to download. Ask for its errors instead ([Why did it fail?](check-on-a-run.md#why-did-it-fail)).

Things to know:

- Your runs are private unless a run call asks for public. Claude is told to ask you before starting a public run. That is an instruction, not a lock, so read
  each run request before you allow it.
- Without a saved sign-in the connector has no account. See
  [Running as yourself, or in the open](../other-ways.md#running-as-yourself-or-in-the-open) before
  you run anything.

## With the viva plugin

The recommended route: the whole walkthrough with the `viva` plugin from viva-superpowers, and no
separate connector. The plugin brings two servers and its skills:

- **viva-mcp**, for everything on compose-api: who you are, environments, runs, status and results.
  It uses the same compose-api sign-in as step 1.
- **viva-local** and the `/viva` skills, for the process-bigraph side: the workspace, its models and
  writing the simulation file from them. `viva-local` starts only in a workspace folder (one with a
  `workspace.yaml`).

:::{admonition} This changes an installed viva plugin everywhere
:class: warning

If you already have the `viva` plugin, the install command also updates it for every folder on your
computer and clean-up doesn't undo that. The newer plugin uses your compose-api sign-in (older ones
did not). If you don't want that, use steps 1 to 7 instead.
:::

### P1. Sign in and get the workspace

Do [step 1](#1-sign-in-to-compose-api), then clone the workspace as in the first command of
[step 3](#3-get-the-workspace-and-build-the-simulation-file) (stop after it prints `27699c7`; you
don't build the file by hand).

### P2. Add the plugin to the workspace folder

```bash
cd <your-workspace-repo> && claude plugin marketplace add --scope local vivarium-collective/viva-superpowers && claude plugin marketplace update viva-superpowers && claude plugin install viva@viva-superpowers --scope local && { claude plugin update viva@viva-superpowers --scope user > /dev/null 2>&1; claude plugin list --json | python3 -I -c 'import json,os,sys; [print("Version:", p["version"], "("+p["scope"]+")") for p in json.load(sys.stdin) if p["id"]=="viva@viva-superpowers" and p.get("projectPath") in (None, os.getcwd())]'; }
uvx 'viva-mcp[login]>=0.5,<0.6' --help > /dev/null && uvx --with 'fastmcp>=4.0' --from 'vivarium-workbench>=0.6.34' vivarium-workbench mcp --help
```

Every `Version:` line should say 0.36.0 or higher. The second command downloads both servers, so
Claude Code doesn't have to when it first starts them.

### P3. Start Claude Code and check who you are

Say yes if asked whether you trust the folder, and type `/mcp`: the `viva` plugin's `viva-mcp` and
`viva-local` should be connected.

```bash
cd <your-workspace-repo> && claude --permission-mode manual
```

Claude Code asks before it uses a tool. Read each request and allow it once. Paste one message at a
time.

```text
For this whole session, use the viva plugin's viva-mcp server for everything on compose-api, and the viva plugin's viva-local server and /viva skills for this workspace and its models. Do not use /viva:remote-run or any other server. Do not install anything or run the workspace's tests. Only run a shell command if I ask for it. Never print a password or token. If a result is not what I say to expect, stop and tell me; do not try another way.
```

```text
Call whoami on the viva plugin's viva-mcp. Show me the result, but replace the value of principal with the word present (or absent if it is empty). Tell me token_source, hosted, base_url and the health result.
```

Expect the same as [step 4](#4-start-claude-code-and-check-who-you-are): `token_source` `login`,
`hosted` false, `base_url` `https://compose.cam.uchc.edu`. **If `token_source` is anything else, run
nothing**: see [If something goes wrong](#if-something-goes-wrong).

### P4. Write the simulation file

```text
Use viva-local to call export_composite with composite biogears_hemorrhage. Tell me the path of the file it wrote and summarize what the composite simulates. Do not run anything yet.
```

The file is `<your-workspace-repo>/.pbg/exports/biogears_hemorrhage.pbg`: the same patient losing
blood from the right leg that step 3 builds by hand. To learn more about the workspace first, ask
Claude to use `/viva:explore` (read-only).

### P5. Run it and get the results

```text
Call list_environments on the viva plugin's viva-mcp and tell me whether viva-biogears is listed. Then call run_simulation with document_path <your-workspace-repo>/.pbg/exports/biogears_hemorrhage.pbg, environment viva-biogears, interval 10 and description "getting started". Then call simulation_detail on the new run and tell me its simulation_id, environment_version.environment, visibility and mine.
```

Before you allow `run_simulation`, check that the request has only that file, the environment
`viva-biogears`, the interval 10 and the description. You should get a run ID, environment
`viva-biogears`, visibility `private` and `mine` true. Then follow it and download it with the last
two messages of [step 5](#5-run-it-and-get-the-results) (they work the same on the plugin's
`viva-mcp`; say "the viva plugin's viva-mcp" where they say `viva-mcp-login`), and read the numbers
with the command there. Expect the same numbers.

## If something goes wrong

| You see | What to do |
|---|---|
| `claude mcp get viva-mcp-login` says `Failed` | viva-mcp may still be starting. Wait a minute and run it again. If it still fails, run the version check in step 2 and report what it prints. |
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

Copy any results you want to keep. If you used the connector, remove it:

```bash
claude mcp remove --scope user viva-mcp-login
```

If you used the plugin, remove it and its catalog from the workspace folder. A `viva` plugin you had
before stays installed:

```bash
cd <your-workspace-repo> && claude plugin uninstall viva@viva-superpowers --scope local && claude plugin marketplace remove viva-superpowers --scope local
```

**Only if you weren't signed in to compose-api before**, sign out:

```bash
uvx --from 'compose-api-client[cli]>=0.7.125,<0.8' compose-api auth logout
```

Then delete the folder you created for this walkthrough, `<your-workspace-repo>`, and only that one.
