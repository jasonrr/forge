# Set up Muster

Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.

This guide installs Muster, connects it to your repositories and checks the setup. For what
Muster does, start with the [README](../../engine/README.md).

## Requirements

- herdr TUI >= 0.9.3, Orca (its runtime reachable whenever your timer ticks: `orca serve service install`), **or** the Herdr desktop app (`herdr-core`, `hc` >= 0.1.20), `git`, `gh` (logged in) and a coding agent, signed
  in: Claude Code (`claude`), Codex (`codex`), pi (`pi`) or omp (`omp`).
- macOS or Linux.
- Local clones of the repositories Muster will work in.

## Standalone

There is one install: the `muster` command. It keeps its settings, runs and requests in files, and any harness that can run a shell command can use it.

On a Mac, `bash scripts/install.sh` from a checkout does every step below and installs what is missing (see [Install and update](../install.md)). The steps are the same work by hand.

1. Install it from a checkout:

   ```bash
   uv tool install --editable <checkout>/engine
   ```

   Prompts are found only through an editable install.

2. Run `muster configure` (an older install lacks what it needs: reinstall with `uv tool install --editable <checkout>/engine --reinstall`), or write `~/.muster/config.toml` by hand. The command asks for the approver, the repositories, the multiplexer, the agent, its model and the models of Codex, pi and omp (`model_names`). Each question shows the current value; Enter keeps it (the repositories question takes several lines: Esc then Enter finishes it). It checks the answers as muster would, writes only what changed, keeps the file's comments and saves the old file as `config.toml.bak-<date>-<time>`. It also asks for the release code: web Home asks for it before a Release or a roll back, and running `muster configure` again changes it. Every other key is edited by hand. The file takes the keys of [Configuration](#configuration). A key that is not one of them is refused:

   ```toml
   repos = ["you/app", "you/lib=/Users/you/Code/lib"]
   approver_login = "you"
   approver_id = 1234567
   multiplexer = "herdr"
   ```

   Set `MUSTER_HOME` to use another directory than `~/.muster`. Data lives in `$MUSTER_HOME/data`.

3. Time three commands yourself, with cron or launchd: `muster tick` and `muster flush` each minute, and `muster cleanup` each five minutes. `tick` starts newly approved issues. `flush` delivers events a pane could not deliver itself and moves runs on. `cleanup` removes finished workspaces. Cron's `PATH` is bare, so the first line must include the directory of `muster` (`which muster`):

   ```crontab
   PATH=/Users/<you>/.local/bin:/opt/homebrew/bin:/usr/bin:/bin
   * * * * * muster tick
   * * * * * muster flush
   */5 * * * * muster cleanup
   ```

4. Check the setup without launching anything:

   ```bash
   muster tick --dry-run
   ```

5. The coordinator skill is `coordinate`, shipped with the forge plugin: install forge in the harness. Nothing is
   copied into `~/.claude/skills`. Remove any `escalation`, `dispatch` or `review-standard` folder you linked there by
   hand. For OpenMausBot bots run
   `scripts/install-openmausbot-skill.sh --pack --into <bot folder>/.claude/skills` (see `docs/surfaces.md`).

You answer a request in Home, in web Home, or with `muster decisions list` and `muster decisions answer` (see the
[reference](reference.md#decisions)). Anyone with a shell as you can answer requests, the coordinator
agent included, so the skill rule that it never merges, approves or allows unless you asked in the conversation is the
control.

## Configuration

Settings are keys of `~/.muster/config.toml` (`$MUSTER_HOME` moves it), written by `muster configure` or by hand. A key that is not listed here is refused. Three are required: `approver_login`, `approver_id`
and `repos`. Commands that launch, recover, recommend or clean up refuse to run while a setting is missing
or malformed.

### Who approves and which repositories

| Key | Default | Meaning |
|---|---|---|
| `approver_login` | (required) | The GitHub login allowed to approve work. Compared case-insensitively; `approver_id` is what authorizes. |
| `approver_id` | (required) | That account's numeric GitHub id (`gh api user --jq .id`), unquoted. A login can be renamed; an id cannot. |
| `label` | `agent-ready` | The label that authorizes work when the approver applies it. |
| `bug_label` | `bug` | A labelled issue with this label starts a bug run; any other labelled issue gets a "design needed" row. |
| `auto_approvers` | `[]` | Bots allowed to start work on their own issues. See [automatic approvals](#automatic-approvals). |
| `repos` | (required) | A list of `owner/name` (cloned at `clone_root/<name>`) or `owner/name=/abs/clone/path`. Add `@base` to name the base branch (`you/app@develop`, `you/site=/srv/site@master`). See [base branch](#base-branch). |
| `clone_root` | `~/Code` | Where clones live when an entry gives no path. |
| `worktrees` | `~/.forge/worktrees` | Where runs' worktrees go, on every multiplexer except Orca, which uses its own `~/orca/workspaces`. A change applies to new worktrees; a run keeps the checkout it has. |
| `branch_prefix` | `muster/` | Issue branches are named `<prefix><issue number>`. Must be non-empty and used only by Muster, because cleanup treats worktrees on those branches as its own. |

With an agent kind that has roles on your multiplexer (Claude Code or Codex; pi and omp on herdr, herdr-core, Orca, tmux or Rex), a labelled bug starts a debugger run and any
other labelled issue waits for a design you write with the coordinator; see
[labelled issues](reference.md#labelled-issues). Both need `srt` (see [roles](#roles)). When the agent kind cannot be shut
in on your multiplexer, nothing starts and the issue gets a "start needed" row. When `srt` is missing, the run
does not start and the issue gets a `blocked` row with the reason.

### The agent

| Key | Default | Meaning |
|---|---|---|
| `agent_kind` | `claude` | The coding agent for new runs: `claude`, `codex`, `pi` or `omp`. A run keeps the kind it started with; `muster launch --agent <kind>` picks another for one run. Roles (`--role`, `--plan`, `--design`, `--bug`) run on every kind; `pi` and `omp` roles run on herdr, herdr-core, Orca, tmux or Rex (see [Codex, pi and omp](#codex-pi-and-omp)). |
| `multiplexer` | `herdr` | Multiplexer for new runs: `herdr` (the herdr TUI), `orca`, `herdr-core`, `tmux`, `rex` (see [Using Rex](#using-rex)) or `relay` (Full access sessions only; see The relay below). A run keeps the multiplexer it started on, so changing this never moves a running job. |
| `agent_model` | empty | The model passed to the `agent_kind` agent's CLI (`--model`; Codex `-m`). Empty: that agent's own default (Claude Code: `opus`). A run on another kind (`--agent`) gets `--model` if given, else its own default. |
| `coordinator_name` | `Coordinator` | The name Muster's messages give your coordinator agent ("Ella is reviewing design v2"). |
| `gh_config_dir` | `""` | Empty: the pane uses your own `gh` login. Set it to a `GH_CONFIG_DIR` holding another login, such as a bot's, and the pane's `gh` and `git push` act as that login. The directory must contain `hosts.yml`. That login must be able to push to every repository muster publishes to: a plan, design or coder launch is refused when it cannot. It must also be able to open issues and comment on them: findings not fixed at a task's round limit go into an issue. |
| `notes_dir` | `""` | Where [production notes](#production-notes) live. Empty means `<data dir>/repos`. |

### Codex, pi and omp

- **Start.** Codex gets muster's hooks as `-c hooks.…` flags on top of your own config, plus `--dangerously-bypass-hook-trust` and `--dangerously-bypass-approvals-and-sandbox`. It also gets the run's worktree marked trusted on its command line (`-c projects={"<worktree>"={trust_level="trusted"}}`), because Codex otherwise shows a "Trust this folder?" dialog in a new worktree. pi and omp get `-e <checkout>/muster/pi_events.ts` (a role gets a copy in its session's folder), so muster must be an editable install, as for prompts.
- **Trust.** Starting Codex with the worktree trusted lets the repository's own Codex settings and hooks apply to that run.
- **Hooks.** Because of `--dangerously-bypass-hook-trust`, hooks checked into the repository (`.codex/` in the worktree) also run without Codex asking you to trust them. Muster's `-c` hooks replace your own Codex hooks for UserPromptSubmit, PostToolUse and Stop for that run; your hooks for other events still run.
- **Your setup.** On a plain run, your own config, extensions and login load, as Claude Code's do. A Codex role turns plugins, apps, web search and MCP servers off (below).
- **Unconfined.** A plain run on these kinds is unconfined (Codex's own sandbox would stop a commit and a push). Your review of the pull request is the control.
- **Codex roles.**
  - The wall is Codex's own permission profile, compiled from the role's contract (`muster/roles.py`) and given on the command line (`-c default_permissions="muster" -c permissions.muster={...} -c approval_policy="never"`). Denied: your home, muster's folders and your Codex home. The role's reads are re-opened; its writes and its run's cache are writable; locked paths are read-only. A hidden, read or locked path is ruled as given and by its real path; a writable path by its real path only. Network: off, or only the contract's domains through Codex's proxy, with loopback only for the reviewer. Never `--sandbox`, `--profile` or the bypass.
  - A writable path reached through a symlink is ruled by its real path, and a link inside the worktree that leaves it refuses the role (it would otherwise grant a write outside the worktree).
  - A writable path that is itself a link (the run's cache, scratch, or a `tmp` folder in one) refuses the role's next start, because agent-written code could otherwise point it at any folder; a link in a parent folder outside the worktree is allowed and ruled by its real path.
  - The Codex home is fixed at launch for the whole run: the run saves it, and every later session, recover and MCP list uses that one, whatever `CODEX_HOME` the process has then.
  - It runs on your real `CODEX_HOME` (your login and `config.toml`), and muster passes that path to the pane as `CODEX_HOME`. `TMPDIR` is the run's `cache/tmp`. Nothing else of your environment reaches it (the clean pane, as for Claude roles).
  - Turned off for a role: plugins (and their hooks), apps (connectors), computer use, browser use, the in-app browser, web search, and every MCP server in your Codex `config.toml`, in one `-c mcp_servers={...}` flag. A config that does not parse refuses the role. Image generation and `view_image` stay.
  - Your own Codex hooks still run in a role, outside the wall: they are your own programs, and Codex cannot turn them off without turning off muster's.
  - A repository with a `.codex` entry at its root, on the base branch or in the checkout, refuses a Codex role, because a trusted folder's `.codex/config.toml` can widen the wall. Run such a role with `--agent claude`. Measured on Codex 0.180.0: with the folder trusted, such a file opened a write outside the worktree and a read of a hidden file; with it untrusted the wall held, but Codex did not read `AGENTS.md`. The untrusted start is tracked in https://github.com/jasonrr/forge/issues/112.
  - There is no per-tool list (Codex has none): the role's tool list is ignored, and the profile is the wall.
  - The agent's shell does not put the worktree's `.venv/bin` and `node_modules/.bin` first on `PATH`, so the brief tells the agent to run them by path.
  - The verify command and `role_prepare` still run in `srt`, so a Codex role needs the same `srt` setup as a Claude one.
- **pi and omp roles** (`--role`, `--plan`, `--design`, `--bug`): on herdr, herdr-core, Orca, tmux or Rex. Herdr TUI wrapped role startup and identity recovery passed live checks; omp native prompt wait can stall even after matching sandbox hook evidence confirms delivery (https://github.com/jasonrr/forge/issues/105).
  - The agent runs whole inside `srt`: `srt --settings <run>/settings-N.srt.json -- <pi or omp, as found on PATH> …`. The settings are the role's contract, plus: the session's own agent directory (writable; muster copies its `pi_events.ts` there and the agent loads that copy), the harness's install (readable; for omp also `~/.omp/natives`), a terminal (`allowPty`), the session's inbox folder `<run>/inbox-N` (readable, never writable: the agent cannot create, rename or replace it), and `role_agent_domains` as the only hosts. The session's outbox `<run>/cache/outbox-N` is inside its cache, so the agent can write it: muster reads what is there as the agent's own claim. A message, a send-back, a Stop and the first prompt reach a pi or omp role as a command file in that inbox, never as typed text.
  - `role_agent_domains` (default empty) names the model API hosts, for example `api.openai.com`, `api.anthropic.com` or `openrouter.ai`, with no wildcards. With it empty, a pi or omp role is refused before any card.
  - The role's model must be `provider/model` (`--model`, `agent_model`, `reviewer_model` or `model_names`, for example `sonnet=openai/gpt-5.4-mini`), because your own pi or omp settings do not load in a role. A claude or codex role refuses such a name when it comes from `reviewer_model` or `model_names`; one typed with `--model` (a Bedrock ARN, say) is used as typed. A `--bug` or `--design` run needs all three model names mapped.
  - pi runs on `node`. If your `node` lives under your home (nvm, `~/.local`), add its install folder to `sandbox_reads`, or a pi role is refused.
  - Each session gets a new agent directory: `<run>/pi-agent-N` (`PI_CODING_AGENT_DIR`) or `<run>/omp-N` (`PI_CONFIG_DIR`, agent directory `agent/`). It is removed when the session ends or the run is retired. Your own config, extensions, skills, rules and sessions never load. An agent that could write your harness's config would get out of its lock the next time you start it.
  - Credentials: only the one for the session's model's provider goes in, and the start is refused before the run's id when there is none.
    - omp with a login for that provider (`/login` to a subscription): at each session start, outside the lock, muster runs `omp token <provider>` (so omp renews the access token in your own store when it has run out), takes the login with the latest expiry from `omp auth export` (refused when it has less than 10 minutes left: run `omp` and log in again), rebuilds it from a fixed list of fields with an empty refresh token, and imports it into the session's own store (`omp auth import` with `PI_CONFIG_DIR` and `PI_CODING_AGENT_DIR` set to the session's folders, never your own). The session store is unencrypted so it remains readable inside the lock without OS vault access. The operator store keeps its own encryption settings. The role gets an access token that expires (seen: anthropic 8 hours, openai-codex about 9 days, cursor about 59 days) and no refresh token, so it can never renew it, and your own login keeps its refresh token. A turn that outlives its token fails, and nothing renews it in that session: only a new session gets a new token. In a pipeline run, a stop's Retry starts one (after "publishing failed", type a note instead: Retry alone may start no agent). Send back and `muster recover` start none, so a single `--role` run, or a finished pipeline's standby coder, cannot get a new token: finish the work in its worktree yourself, or archive the run (`muster archive <run>`) and launch again.
    - omp with only an API key for that provider: the same import, of an entry holding only the key (`{"type": "api_key", "key": …}`).
    - pi with a login for that provider (`pi auth login <provider>`): at each session start, outside the lock, muster runs `pi auth print-bearer-token --provider <provider> --min-expiry 60m` (so pi renews the access token in your own `~/.pi/agent/auth.json` when it has less than 60 minutes left), reads the entry again (refused when it still has less than 60 minutes left: run `pi auth login <provider>` again), and rebuilds it from a fixed list of fields with an empty refresh token as the session's own `auth.json`. The refresh token never goes into a role, so a role cannot renew the login or sign you out. pi stops using the access token 5 minutes before it runs out, and the role's requests fail from then on.
    - pi with an API key for that provider: the `api_key` entry of pi's `~/.pi/agent/auth.json` (a `!command` key or an env-var name does not count).
  - A pi or omp role can read the credential it runs on: the harness needs it in its process. For an API key, use one scoped for this (its own provider project, a spending cap).
  - Tools: a coder and a planner get pi's `read,bash,edit,write,grep,find,ls` or omp's `read,bash,edit,write,grep,glob`; a debugger and a reviewer the same without `edit`. Off: extension discovery, MCP, skills (pi `-ne --no-mcp -ns`), the repository's own `.pi/` files (`-na`), omp's rules, LSP and project MCP files (`mcp.enableProjectConfig: false`), and omp's approval prompts (`--auto-approve`). The repository's `AGENTS.md` still loads.
  - Inside the lock `muster hook` cannot run. The extension writes each prompt, turn end and session end as a file in `<run>/cache/events`, and muster takes them at each flush and while it waits for a prompt's evidence.
  - On pi and omp, typing in the pane does not end a stop question muster asked: tap one of its buttons.
  - A writable path or agent directory that is a link refuses the start.
  - After an omp upgrade, start omp once outside a role, so it unpacks `~/.omp/natives/<version>`, which a role can only read.
- **Questions.** Codex has a question UI of its own that muster cannot see or answer, so a Codex, pi or omp agent in a plain run asks by running `hook notification` (a role never asks: it writes `BLOCKED.md`, and a blocked coder's note opens a question with the whole note that Home or `muster decisions answer` answers: the answer goes to its inbox (claude, pi, omp) or its own app-server (codex), and `Stop the run` archives it) with the question as a here-document. The question shows as a `blocked` row (a wait), and the answer reaches the agent by its inbox or, for Codex, its own app-server, from Home or from the coordinator agent when you ask it to send it. A design approval or revision that you answer in Home or with `muster decisions answer` reaches the agent by its inbox or, for Codex, its own app-server; if the agent is busy, the request says so and offers the same choice again.
- **Session end.** Codex reports no session end muster can tell from `/new` or `/clear`, so muster registers none: a Codex run whose pane no longer runs Codex is ended by the next flush.
- **No permission bridge** for these kinds.
- **Multiplexers.** herdr TUI, herdr-core and Orca can hold plain runs (Orca: Claude checkout, start, state and removal and Codex plain and role startup, recovery, hooks and sandbox writes were proved live; pi and omp role delivery and write boundaries also passed live checks; the Codex startup file and bounded receipt wait passed all four normal and interrupted-recovery live cases with one send each; earlier intermittent native tab Unknown before sends did not recur in the instrumented gate and its cause remains unresolved; pi plain startup timing remains open, https://github.com/jasonrr/forge/issues/104); pi and omp roles run on herdr, herdr-core, Orca, tmux or Rex. For tmux and Rex, see [Using tmux](#using-tmux) and [Using Rex](#using-rex).
- **Orca Codex startup probe.** With an existing clean trusted disposable scratch clone, run `ORCA_LIVE=1 bash scripts/test-engine.sh -s tests/test_orca_live.py::test_orca_codex_startup_file` with `KINDS_LIVE_MODEL_CODEX` set to a supported installed model. Resolve actual startup trust or login dialogs if needed. Never manually submit buffered startup text or retry uncertain delivery. The test runs the plain and the role mode: the start argument names the private startup file, the hook sees one receipt and the turn ends; nothing is typed after Orca's start line. Keep the change draft if either mode fails the automatic proof.
- **macOS permission dialog.** The first time Codex runs in a new place, macOS may show a permission dialog that blocks every Codex process until a person answers it (seen 2026-11-29: all Codex commands hung for 15 minutes). If Codex runs hang, look for the dialog and answer it.

### The relay

The relay holds a Full access agent over ACP with no terminal, and web Home's Chat tab shows it. It needs one adapter for each agent kind, at the version forge was tested with:

```
npm i -g @agentclientprotocol/claude-agent-acp@0.117.1
npm i -g @agentclientprotocol/codex-acp@2.15.0
npm i -g pi-acp@0.0.36
```

omp needs none: the relay runs `omp --mode acp --auto-approve`, so omp asks for no approval, also when your omp config sets a stricter approval mode (`tools.approvalMode`). A `prompt` or `deny` rule for one tool in your omp config still applies. The relay starts codex-acp with Codex's hook trust check off (`bypass_hook_trust` in `CODEX_CONFIG`; your own `CODEX_CONFIG` is kept beside it), as forge does for a Codex in a terminal. Without it, forge's hooks stop after each update of the plugin and Home loses sight of the agent. It means that hooks checked into the repository (`.codex/`) also run without Codex asking you to trust them.

On a machine with no Herdr and no Orca, set `multiplexer = "relay"`; Sandboxed runs are then refused, because the relay holds Full access sessions only. Run `scripts/install-home.sh --multiplexer relay` so web Home's Start work opens agents on the relay.

A relay starts bound to its Git checkout, including when Start work opened it from a subfolder. To move its Chat and hook reporting, run `muster relay track <id> --cwd <checkout>`. To return to the main checkout, run the same command with the main checkout path. A shell visit leaves the binding in place. Restart still opens the adapter in its original launch folder and preserves the binding. After upgrading, use Restart on an older relay that has already exited. For an older relay still running, end it and start a new one in an existing checkout. If the original checkout cannot be identified, end that relay before starting a new one in the intended checkout.

In Herdr desktop terminals, the Track step sets both `forge.track` and `forge.track-owner`. Run that step again for an older label without owner proof. On explicit return, run the same setter with the main checkout as its target. This releases the linked worktree even when Herdr still reports it as the terminal’s first folder. Manual label removal restores the first-folder fallback.

### Using Orca

The herdr TUI stays the default. Set `multiplexer: orca` to run new work in Orca instead.

- Muster needs an Orca runtime whenever your timer ticks. Run `orca serve service install` once: it adds a LaunchAgent
  that runs `orca serve --supervise` for your profile. It waits while the desktop app is open and takes over when
  you quit it, so quitting the app no longer stalls runs. Open a window on it with the Orca app or `orca open`.
  Remove it with `orca serve service uninstall`. Muster finds `orca` at `/Applications/Orca.app/Contents/Resources/bin`.
- Quitting Orca normally (Cmd-Q) leaves agents running: Orca's terminal daemon owns them. "Quit Completely",
  "Kill all sessions" and a reboot end them.
- A configured clone is added to Orca on its first run.
- A branch with commits of its own is checked out by git, because Orca would rename it. Muster sets each repo it
  opens a terminal in to show external worktrees, so Orca can see such a checkout.
- After Orca restarts, a run's terminal is "detached" until its workspace is open in Orca again. Muster reads it
  as unknown and waits. It never ends or removes the run meanwhile, and it sends nothing to a detached
  terminal or one with no agent.
- Muster replaces the verified launch shell with the agent. The start requires the exact terminal incarnation; agents
  nested under an interactive shell and legacy encoded pane addresses without saved incarnation proof are refused. Use
  the agent's terminal in that case. After the start line nothing is typed: a message goes by the agent's inbox or, for
  Codex, its own app-server.
- Orca's CLI cannot remove a folder project, so a `muster open` folder stays listed in Orca. Closing the
  workspace closes only its muster terminal.
- After an Orca upgrade, restart Orca's background service (`launchctl kickstart -k gui/$(id -u)/com.stablyai.orca.serve`;
  it ends Orca's terminals) and check that `orca --version` equals `.result.runtime.appVersion` of `orca status --json`.
  With a newer CLI than the running app, `orca worktree rm` did not finish (1.4.272 against 1.4.259), so no run's checkout was removed.

### Using herdr-core

The Herdr desktop app's core (`hc`) is a third multiplexer. Set `multiplexer: herdr-core` to run new work there.

- Worktrees go where the `worktrees` setting says (default `~/.forge/worktrees`).
- With no window open, Muster opens Herdr in the background. A run that still finds no window runs hidden.
- Find a hidden run with `hc ls --label muster.path=<path>`. Give it a tab with
  `herdr-app do terminal.keep --terminal <name>`, or watch it with `hc attach <name>` (Ctrl+\ detaches).
- Quitting the app (Cmd-Q) leaves terminals running. A core restart (`hc server restart`, a reboot) leaves each
  run's terminal as a bare shell, so the run then reads as agent-gone. Recover it with
  `muster recover <card> --resend`.
- `hc` starts its core on demand (hc's manual); confirm with one tick.

### Base branch

Worktrees are cut from, and pull requests target, the repository's base branch. Without an `@base` suffix,
Muster reads `origin/HEAD` in the clone, runs `git remote set-head origin -a` once if it is unset, and
falls back to `main`.

An `@` right after `/` belongs to the path (`node_modules/@scope`); any other `@` in a path is read as the
suffix, so give such a path an explicit `@base`. Two clones may not share a directory name, because herdr, Orca and herdr-core
name worktrees `<worktrees>/<clone dir name>/<branch>`; give one an explicit path.

### Roles

`muster launch --role coder|debugger` starts an agent walled into a contract (`muster/roles.py`). It needs macOS
and Anthropic's sandbox runtime, pinned:

    npm install -g @anthropic-ai/sandbox-runtime@0.0.83

- `srt_bin` (default `srt`): the runtime's command, if it is not on `PATH`.
- `sandbox_reads`: extra paths every role may read. A role cannot read your home folder, muster's data folder,
  its settings or the bot's `gh` login, so list a toolchain that lives under home (for example
  `~/.local/share/uv`, `~/.nvm`). `/opt/homebrew` and `/usr/local` need no entry.
- `role_prepare`: `owner/name=command` entries. The command installs the repo's dependencies. It runs once per
  worktree, inside the wall, before the role starts, and may reach only `role_prepare_domains`. A role has no
  network, so what it needs must be installed here. Whatever is untracked when it finishes (a `.venv`,
  `node_modules`) is never published.
- `role_prepare_domains` (default `pypi.org`, `files.pythonhosted.org`, `registry.npmjs.org`).
- `role_agent_domains`: the model API hosts a pi or omp role may reach ([above](#codex-pi-and-omp)).
- Pipelines (`muster launch --plan`) need the same `srt` setup, `sandbox_reads` and `role_prepare` as roles.
- `reviewer_model`: `owner/name=model` entries. The model the reviewer role (pipeline runs only) uses for that repo;
  default `sonnet`.
- `model_names`: `[agent:]name=model` entries (`sonnet=gpt-6.2-sol`). An entry may start with an agent, `codex:`, `pi:` or `omp:` (`omp:sonnet=openai/gpt-5.4`). For a run of that agent it wins over an entry with no agent, so one list can serve several agents. The same name twice for one agent is refused. Plans, the pipeline and `reviewer_model`'s default say `haiku`, `sonnet`, `opus`. For a role or pipeline on another kind each is replaced by its entry here, and a launch that would need a missing one is refused before any card. A design run needs all three. A name that is not a model name passes as written. Ignored for `claude`; plain runs never use it.

A role pane's Claude starts with a clean environment too, on every multiplexer: `PATH`, `HOME`, `TERM` and `LANG` come
from the pane's shell and nothing else is inherited (the full list is in the reference, under Roles). Its shell
commands on Claude Code get the worktree's `.venv/bin` and `node_modules/.bin` in front of that `PATH`, as the verify command
has them. A tool the agent needs must be on that `PATH`; a setting it needs from an exported variable is not there.

Turn off Claude Code's LSP plugin recommendations once. The next time the "LSP plugin recommendation" dialog opens
in any session, answer "Disable all LSP recommendations". That sets `"lspRecommendationDisabled": true` in
`~/.claude.json`, which you can also add by hand while no Claude is running
([Claude Code docs](https://code.claude.com/docs/en/plugins/code-intelligence)). Otherwise the dialog can open in
a role pane once it reads a `.py` file. A role cannot answer it, and a plugin would run outside the wall. Claude
Code has no setting that limits this to role panes, so it turns recommendations off in your own sessions too.

The verify command and `role_prepare` run with a clean environment: `HOME` is a folder inside the run, and `PATH`
is the worktree's `.venv/bin` and `node_modules/.bin`, the folders holding `srt` and `node`, then
`/opt/homebrew/bin`, `/usr/local/bin` and the system folders. A tool anywhere else is not found.

After changing Claude Code, the runtime or `muster/roles.py`, run the attack test:
`ROLES_LIVE=1 bash scripts/test-engine.sh tests/test_roles_live.py`.
After changing Codex or `muster/codex.py`, run `KINDS_LIVE=1 bash scripts/test-engine.sh tests/test_kinds_live.py -k walled_codex`.
After changing pi, omp, `muster/pi.py` or `muster/omp.py`, run `KINDS_LIVE=1 KINDS_LIVE_MODEL_PI=<provider/model> KINDS_LIVE_MODEL_OMP=<provider/model> bash scripts/test-engine.sh tests/test_kinds_live.py::test_a_walled_pi_or_omp_role_writes_its_worktree_and_nothing_else`.

## Merge, release and the live check

Every rule here is off by default. A repo that sets nothing behaves as before: you tap Merge, and muster does nothing
after the merge but hand you the [activation](reference.md#activation-after-merge) steps.

Each setting is a list of `owner/name=value` entries for repositories in `repos`. The rules live in your settings, not
in the repository, so a change cannot rewrite the rule that gates it.

| Setting | Values | Not set |
|---|---|---|
| `merge_rule` | `ask-me`, `by-itself` | Ask me |
| `merge_paths` | The folders (`src/`) and files (`README.md`) a change must stay inside to merge by itself, comma-separated | `by-itself` is refused when muster starts |
| `review_rule` | `never`, `on-tap` | Never: a base branch that requires a review refuses the tap until someone approves |
| `deploy_branch` | The branch that deploys, for example `production`. It may be the base branch | No release step. No deploy is followed |
| `release_rule` | `ask-me`, `by-itself`, `never` | Ask me |
| `live_check` | One command that exits 0 when the release is live | The deploy run is followed. Nothing is called live |
| `rollback_rule` | `ask-me`, `by-itself` | Ask me |

`release_rule` and `live_check` need a `deploy_branch` for the same repo. `rollback_rule` set to `by-itself` needs a
`live_check`. `review_rule` set to `on-tap` needs `gh_config_dir`: with one login nothing can approve.

In `~/.muster/config.toml`:

```toml
merge_rule    = ["jasonrr/site=by-itself"]
merge_paths   = ["jasonrr/site=src/,docs/decisions/,README.md"]
deploy_branch = ["jasonrr/site=production"]
release_rule  = ["jasonrr/site=ask-me"]
live_check    = ["jasonrr/site=curl -fsS https://site.example/health"]
review_rule   = ["jasonrr/site=on-tap"]
```

Muster acts on these rules in `flush`, once a minute.

### Merging by itself

With `ask-me`, the coordinator reviews and you tap Merge. With `by-itself`, code merges without a tap when all four
hold:

1. A clean verdict from a branch review that ran every lens. The run is a pipeline run, the review reported no p1 and
   no p2, nothing was skipped, and the pull request is still at the commit the pipeline finished at. A sent-back
   revision, and a small job are never clean. A run with findings not fixed at a task's round
   limit is not clean either: it waits for a tap.
2. Green checks. GitHub's merge state is clean and every check on the head has passed. Branch protection is never
   bypassed.
3. The coordinator's merge recommendation at that head.
4. Every changed path inside `merge_paths`. A rename counts both its old and its new path, and a file list GitHub cut
   short means no.

Otherwise the request waits for your tap and says which condition failed. A merge that is waiting for checks falls back
to your tap after an hour. A merge by itself is the same squash, pinned to the reviewed commit, that your tap makes,
and the request's outcome then starts `✅ Merged by itself`. Once you chose Leave PR open or sent the work back, no later recommendation for that
commit merges without your tap.

Cautions:

- List `docs/decisions/` when runs start from a design, because the run carries its design file.
- Do not list `.github/`. A change there can alter what the checks and the deploy do.
- A repo with no checks is "green" with none.

### Approving on the tap

Some repositories require an approving review on the base branch, from a login that did not write the pull request.
With `review_rule` set to `on-tap`, your Merge tap gives that review first:

- It acts only on your own tap, never for a merge by itself. A repository with `merge_rule` set to `by-itself` that
  requires a review waits for your tap.
- It acts only when GitHub says a review is required (`reviewDecision` is `REVIEW_REQUIRED`) and nothing else is
  known to block the merge. A repository that requires no review is not approved.
- The review is your own login's, unless you wrote the pull request; then it is the bot login's (`gh_config_dir`).
  It is pinned to the reviewed commit, and its text says it came from your Merge tap.
- It approves only when the base branch's ruleset dismisses stale approvals on a push. Without that, an approval
  for one commit would let later commits merge with no tap, so the tap stops and says to turn it on.
- It does not approve while auto-merge is on for the pull request, or when an agent answered the request. Muster
  knows an agent only by its pane or relay: one in a plain terminal that runs `muster decisions answer` looks like
  you.
- It approves one commit once. If GitHub still asks for a review after that, the Merge button stays off.
- When GitHub still blocks the merge after the review (changes were requested, a required check is missing, two
  reviews are needed), the tap stops and says so. The review stays on the pull request.

Branch protection is still never bypassed: the rule adds a real review by a second login on your decision. It sets
no bypass and changes no rule of the repository. It does not give you a second person.

### Releasing

The deploy branch is the branch your repository deploys from. When it is not the base branch, merged work reaches it
by a release:

- The branch must exist. Muster does not create it.
- Your own `gh` login must be allowed to update it directly. A branch that takes only pull requests refuses the move:
  the changes are held, and the next request says why. Set `release_rule` to `never` for such a repo.
- A release is a fast-forward to a commit of the base branch. It never cherry-picks and never forces, so it releases
  everything merged before that commit too. Each request lists those changes.
- The commit's CI must have passed. Muster reads every GitHub Actions run that the push to the base branch started for
  that commit, of any workflow. It moves nothing when one failed or was cancelled, or when there is no run. The changes
  are held, and the next request says why, with a link to the run. Run it again on GitHub, then tap `Release now` again.
  To release in spite of it, move the deploy branch to that commit yourself, then tap: muster records the release.
- While CI still runs, a tap on `Release now` is refused at once with `CI still runs on <commit>`. A release by itself
  waits, and muster looks again about once a minute. It goes on waiting, and no row says how long
  it has waited ([issue #563](https://github.com/jasonrr/forge/issues/563)). A roll back also waits, for up to an hour, and then
  it stops.

`release_rule` decides what happens after a merge. `by-itself` releases each merged change
when its CI has passed, and `never` stops at the merge. With `ask-me` there are two requests:

- **One change.** A merged piece of work asks `Release now` or `Don't release`. While CI has no passed result for the merge commit, `Release now` cannot be tapped and the request says why. Its request lists every change it
  would release. Only one release request is open at a time for a repository and its deploy branch. When work merges
  while a request is open, the new request lists the older changes too. The older requests close as `Out of date`,
  and those changes wait as held. A tap on a closed request releases nothing.
- **Release what is waiting.** When a release is refused, its changes wait as held. They collect into one standing
  request that lists them, with the same two choices. Muster replaces it when the list changes. While a newer change's request is open,
  there is no standing request: that request lists the held changes too. A tap on "Release what is waiting" releases
  exactly the change it named, and what was merged before it, never anything newer.

`Don't release` means the same on both. It closes the request for every change it lists, and no other request follows.
A listed change whose run ends after your answer is not asked about either. The next merge's request lists those changes
too, and a later release carries them.

Only work merged after the rules were first read is asked about. Work merged outside the engine gets no request of
its own: it rides along with the next release and is named in its list.

When the deploy branch is the base branch, the merge is the release. There is no release request.

### The live check

After a release, or after a merge when the base branch deploys, muster first follows your repository's own deploy: it
never runs one. The deploy is the GitHub Actions runs GitHub starts for that commit on the deploy branch from
the push. Then it runs `live_check`.

A release made while an earlier deploy is still followed takes it over, and the earlier commit's runs are still
followed. A newer run of the same workflow stands for an older one; a workflow the newer commit did not run, or
skipped, is still judged by the older run.

When you release a commit the deploy branch already holds under a newer one (someone pushed the branch by hand), muster
follows and checks the newer commit: that is the one deployed. A roll back still reverts only what the release carried.

The check is your command. It runs in `/bin/sh`, in an empty folder, not in a checkout, with `LIVE_SHA` (the commit to
find live), `LIVE_BRANCH` and `LIVE_REPO` set, and has 300 seconds. It runs outside any sandbox with your `gh` login.
Exit 0 means live. Its stdout is discarded, so it should print why it fails on stderr. Name a command that does not
run files from the repository: a merged change could otherwise rewrite what checks it.

- Five minutes are given for a deploy run to appear. With none, the check runs anyway and keeps trying for up to an
  hour from the release.
- A deploy run that fails, or does not end within an hour, means not live.
- After the runs pass, three failed checks in a row over at least five minutes mean not live. So does a check that
  still fails an hour after the release.
- A repo with no `live_check` is never called live. It ends "released, not checked live".

A live check does not record the activation: the handoff carries steps a person does.

### When a release is not live

The run's row says `Not live` with the reason, and the debugger looks for the root cause. It gets the deploy log and the check's output as quoted
data and has no network. Then one request offers three choices:

- `Roll back`: revert what that release carried.
- `Fix it`: the root cause becomes the design, and the fix is planned, built, merged and released by the same rules.
  You can also type a note to fix it with that note.
- `Leave it`: end there. The run stays "not live".

When no debugger can start, or it finds no cause, the request shows the end of the failure and offers `Roll back` and
`Leave it`.

`Roll back` is code, and your one tap covers all of it:

1. It opens one pull request that reverts every commit the release carried, newest first. The bot login
   (`gh_config_dir`) opens it, or your own when none is set.
2. It merges that pull request with your `gh` login once its checks pass, only at the commit it pushed.
3. It releases the revert by the same fast-forward. When the deploy branch is the base branch, the merge is the
   release.
4. It follows the deploy and runs the live check again.

It stops when code cannot go on: the revert conflicts, its checks fail or do not pass within an hour,
or releasing it would also release other commits of the base branch.

With `rollback_rule` set to `by-itself`, the roll back starts when the release fails, without waiting, and the
root cause request that follows offers `Fix it` and `Leave it`. A roll back is never rolled back. If it is not live
either, it stops. After a roll back that stopped the run's row still says `Not live` with the first reason: no row
says why the roll back stopped ([issue #563](https://github.com/jasonrr/forge/issues/563)).

What happens to other changes while a roll back is in flight depends on the deploy branch:

- **It is not the base branch.** No release moves it. A change that you or the rule would release is held, and the
  next release request says why.
- **It is the base branch.** Muster cannot hold a release, because the merge is the release. It does not stop a
  merge, by your tap or by `merge_rule`, and your repository's pipeline deploys what is merged. The change stays
  `merged` until the roll back ends: nothing is held and no request says why. Do not tap Merge until then, and expect
  that a repo with `merge_rule` set to `by-itself` can still merge.

## Production notes

Each repository can have a note at `<notes_dir>/<owner>__<repo>.md`, for example `you__app.md`. No brief carries
it. Only the coordinator agent reads it, when it reviews a build, to say what a merge triggers. Cover
where production runs, how to read its config and logs, what a merge triggers (often nothing), how a merged change
is installed or deployed, how to check it is live, and how to roll it back. Without a note, the coordinator says the
consequence of a merge is unknown. You (or your agent) edit the note. See
[activation after merge](reference.md#activation-after-merge).

## Automatic approvals

A bot such as an error tracker can start work on the issues it opens. Add it to `auto_approvers`:

```toml
[[auto_approvers]]
login = "sentry[bot]"
id = 39604003
repos = ["you/app"]
# label = "automatic-approval"   # optional; must differ from `label`
```

Put the `[[auto_approvers]]` tables after the plain keys of the file.

`login`, `id` and `repos` are required, and `repos` must be a subset of `repos` above. An issue is approved
automatically when the bot opened it in one of those repositories and the bot made the newest event for
both `label` and the entry's own label. Entries are tried in order. These runs are briefed as bugs.


After **Don't release**, a later ship request can reopen the ordinary question with
`muster release <owner/repo>`. It prints the request id and moves no branch. Repeating it
reuses the open request; answer **Release now** through Home or `muster decisions answer`.
Releasing must be enabled for the repo, and an in-progress rollback must finish first.

`muster status --json` includes CI wait details (`release.ci`, with its start and reason),
a stopped rollback's state and reason (`release.rollback`), and a rollback superseded by a
newer landed release (`release.rollback_stopped`). The top-level `releases` list preserves
release outcomes for archived runs or runs whose local record is gone; it creates no active run row.

### Using tmux

Select tmux explicitly in the installer to install it when missing, or set `multiplexer = "tmux"` in muster configuration. The default remains herdr. Engine prompt delivery and sandboxed roles are enabled on tmux for claude, codex, pi and omp. Messages to a running tmux agent stay off. For a kind or mode that is not enabled, use herdr, Orca or herdr-core.

A claude, codex, pi or omp dispatcher in tmux can start a worker only for an enabled pair. All of these pairs are enabled: each of the four can start a claude, codex, pi or omp worker. This holds for a Codex that forge started, with its own app-server. A Codex with a shared app-server has the shared-server path below.

The dispatcher checks with `multiplexers/tmux.py pair`. When the check fails, it makes no checkout and works in the session. A pi or omp dispatcher needs the forge pi package, because its track extension holds the agent inbox that a worker's report goes into. A Claude dispatcher needs the forge plugin, because its hooks module `hooks/inbox.js` holds the agent inbox that a worker's report goes into; a report never answers a dialog.

For a standalone dispatcher already running with an explicit shared Codex Unix app-server endpoint, the approved return candidate captures the native conversation from the originating tool context. The worker's tmux server is a separate address. Ordinary proven tmux detection still works. When the Codex tool process cannot prove its dispatcher pane, explicitly choose the existing server where the new worker should run.

For example, assume two existing tmux servers at `/tmp/a` and `/tmp/b`. If the intended worker server is `/tmp/b`, run these checks from the original Codex conversation, substituting the installed plugin's absolute path for `forge`.

```bash
helper="$forge/multiplexers/tmux.py"
server=$(python3 "$helper" select-server /tmp/b)
return_address=$(python3 "$helper" codex-address)
```

The offline selection regression supplies inherited tmux context for `/tmp/a` and explicitly selects `/tmp/b`. Only `/tmp/b` is queried, with no server creation. The server JSON contains the tmux socket, server PID and start time. The return JSON contains the original Codex Unix endpoint, conversation UUID, server process proof and resolved socket path, device and inode. The native endpoint may be a symbolic link. The helper verifies the actual listener, including the kernel peer PID, and submits once through the captured resolved path. A changed or unavailable endpoint refuses before dispatch or report. The native CLI opens a separate connection, so this validation and delivery cannot be atomic. They are distinct. Neither a default daemon, inherited tmux variables nor a guessed conversation can establish this route. If either check fails or the server selection changes, work in-session before creating the checkout or dispatching. Explicitly choosing a different valid tmux server will launch the worker there, so verify the intended socket before proceeding.

Follow the standalone adapter for starting and monitoring the new worker. Selected Codex uses the verified pinned shared endpoint to start a fresh conversation. Before returning a child address, the helper waits briefly for unchanged strict foreground ownership. For this remote worker, require a terminal report, a settled native thread and no active work against its checkout before guarded close and cleanup. The authenticated fixtures used read-only native `thread/list` filtered by exact checkout and `thread/read` for the exact worker with turns included. The installed Codex byte proxy did not answer newline RPC in a private listener-only test. The conditional standalone `codex-settled` reader uses an explicitly supplied, already-installed Node ws package and independently identified worker UUID; the helper returned an authenticated idle worker settlement snapshot during the held-approval fixture; its checkout-alias refusal is checked offline. Preserve the pane and checkout if the exact worker or complete native evidence is unavailable, and preserve a blocked worker until its permitted terminal update or explicit abandonment. See `multiplexers/tmux.md` for the complete read evidence required. Terminal exit alone cannot establish remote turn settlement. An unverified dispatcher pane must not be tracked, observed or closed. The worker reports once via the captured conversation address even if the original pane is replaced. The helper uses Codex's native queue without resuming the thread. A queue acknowledgement is acceptance only. Selected remote Codex launch and exact automatic receipt passed the idle, sequence, busy and replacement scratch cases. Held tool-approval safety and exact receipt after normal operator resolution passed in a disposable fixture. The cleanup-only fixture identified an additional exact-checkout idle loaded thread absent both saved lists. That extra thread was native ephemeral; its history and queue RPCs refuse by design. The approved reader requires two exact idle ephemeral metadata reads for additional unlisted ephemeral threads, and retains complete native turn history for other unlisted threads and the worker. Actual conditional settlement passed before and after guarded close on that shape, followed by ordinary checkout and branch removal while the original client and shared server survived. Preserve work on refusal. Other harness return paths remain in-session until proven.

### Using Rex

Select Rex in the installer, which installs it when it is missing (`brew install --cask rex-app`), or set `multiplexer = "rex"` in muster configuration. The default remains herdr. Engine starts and sandboxed roles open for claude, codex, pi and omp. The first prompt is the agent's start argument, and nothing is typed into a block (Rex's word for one terminal). A launch starts your Rex server when none answers.

Not supported: a block whose process is on a remote host is refused, and Web Home's Start work does not open Rex.
