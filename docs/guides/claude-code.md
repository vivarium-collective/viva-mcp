# Run from Claude Code, on your own computer

:::{admonition} Subject to change
:class: warning

This is how viva-mcp 0.6.1 works with Claude Code. It is new: version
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

- **With the `viva` plugin (inside a workspace)**: [With the viva plugin](#with-the-viva-plugin). One install
  per workspace folder gives Claude viva-mcp for compose-api (who you are, environments, runs, results), and
  the viva-superpowers skills and `viva-local` server for the process-bigraph side (the workspace, its models,
  writing the simulation file). Nothing to build by hand.
- **With the viva-mcp connector only (from any folder)**: steps 1 to 7 below. One install at user scope
  gives compose-api in every folder, with no workspace needed. This route installs viva-mcp from PyPI as a
  connector and builds the simulation file with a command.

The same plugin also works in Claude Desktop: see [In Claude Desktop](#in-claude-desktop).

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
uvx --from "viva-mcp[login]==0.6.1" python -c 'import viva_mcp; print(viva_mcp.__version__)'
```

The last line is `0.6.1`. If it is anything else, or the command fails, stop: the command is safe to
run again. Now add the connector and check it:

```bash
claude mcp remove --scope user viva-mcp-login 2>/dev/null; claude mcp add --scope user viva-mcp-login -- uvx --from "viva-mcp[login]==0.6.1" viva-mcp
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

The `viva` plugin gives Claude both halves of the job: viva-mcp for compose-api, and the
viva-superpowers skills and `viva-local` server for the workspace. Claude writes the simulation file
itself, so there is nothing to build by hand.

Choose the route by where you work:

- The **`viva-mcp-login` connector** (the connector route, steps 1 to 7) is compose-api only. It is installed
  once at user scope and works from any folder. Use it for runs that need no local workspace, such as the
  curated BioModels and BioSimulations runs, and for a `.pbg` file you already have.
- The **`viva` plugin** (this section) bundles the same compose-api connector, under the name `viva-mcp`,
  and adds `viva-local` and the `/viva` skills. It is installed per workspace folder, and `viva-local` only
  works in a folder with a `workspace.yaml`. The two connectors are separate servers: approve each one by
  name, and `viva-mcp-login` is not the same entry as `viva-mcp`.

1. Do [step 1](#1-sign-in-to-compose-api) (sign in) and the clone command of
   [step 3](#3-get-the-workspace-and-build-the-simulation-file).
2. Add the plugin to the workspace folder and start Claude Code there. Say yes if asked whether you
   trust the folder.

   ```bash
   cd <your-workspace-repo> && claude plugin marketplace add --scope local vivarium-collective/viva-superpowers && claude plugin install viva@viva-superpowers --scope local && claude --permission-mode manual
   ```

   Type `/mcp`: the plugin's `viva-mcp` and `viva-local` should be connected (on the very first start
   they can take a minute to download; reconnect them there). If you already had the `viva` plugin, it
   must be 0.38.3 or newer: `claude plugin update viva@viva-superpowers`, then restart Claude Code.
   From 0.38.3 the plugin's connector turns on the environment-build switch (see [Your own model](your-own-model.md#building-a-new-environment-opt-in)).

   Install the plugin in the clone from step 3, not in a studies folder or any other folder without a
   simulation package. `/viva:session` stops there, and so does `viva-local`: it finds composites only in the
   workspace's `viva_<name>/` package, and the clone has `viva_biogears/`.
3. Type this, and allow each request once after reading it. `/viva:session` checks the sign-in first, then
   the workspace, and stops with the next step if either check fails:

   ```text
   /viva:session export the biogears_hemorrhage composite, run it in the viva-biogears environment with interval 10 and description "getting started", wait until it finishes, and read its results table. Tell me the run id, its visibility, and at time 10 the blood volume, blood lost, heart rate and mean arterial pressure.
   ```

Before you allow `run_simulation`, check that it names the exported file
(`.pbg/exports/biogears_hemorrhage.pbg`), the environment `viva-biogears` and the interval 10. Expect
visibility `private`, and at time 10 a blood volume near 5500.21 mL, about 32.17 mL lost, a heart rate
near 72.37 and a mean arterial pressure near 95.80. If `/viva:session` stops at the sign-in or the
workspace check, see [If something goes wrong](#if-something-goes-wrong).

The reference run (run 14422) produced a `.pber` file, not a CSV, so `read_results_table` cannot read its
results. Its values were read from the downloaded zip, which `fetch_results` saves in
`.viva-mcp-downloads/` inside the workspace.

## In Claude Desktop

Do this once, after [step 1](#1-sign-in-to-compose-api) (the sign-in). You don't add a connector in Desktop's
settings: the plugin brings it.

The install is per mode. A plugin added in **Code** does not appear when **Chat** is selected, so do steps 1 to 4
once in each mode you want to use, then step 5 in that mode.

1. In Claude Desktop, choose the mode (**Chat** or **Code**) in the mode selector.
2. Click **Plugins** in the left sidebar. Click **Add**, then **Add marketplace**, and enter
   `vivarium-collective/viva-superpowers`.
   If Desktop says *A marketplace with the same name as this repository already exists*, click **Add**, then
   **Manage marketplaces**, remove **viva-superpowers**, and do this step again.
3. In that marketplace, find **Vivarium** (by Vivarium Collective) and click **Add to this computer**.
4. Check that the **Vivarium** row shows **v0.38.3**.
5. Start a new session in that mode and ask Claude: `Call whoami on the viva:viva-mcp server. Tell me token_source, hosted and base_url.`
   Expect `token_source` `login`, `hosted` false and `base_url` `https://compose.cam.uchc.edu`.

If `token_source` is anything else, repeat step 1, then restart Claude Desktop.

This has been run end to end: in Claude Desktop, a request for a composite run was submitted under the signed-in
account, and it came back private, with progress, results and a figure. Run 14436 is an example. It ran a
vivarium-tyssue sheet relaxation at interval 100, in the environment `mash-66ce760a00`, which the session named
from `list_environments` rather than building.

What to know:

- Name the environment you want, and take it from `list_environments`. A run never builds a new one unless you
  turn on the environment-builds switch on your own login; see [Your own model](your-own-model.md#building-a-new-environment-opt-in).
- A run is private unless you ask for it to be public. Approve each tool request as Claude asks for it.
- Not tested in Desktop: `/viva:session`, the workspace export, and `viva-local`. For those, use Claude Code in
  the workspace folder, as in [With the viva plugin](#with-the-viva-plugin).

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
