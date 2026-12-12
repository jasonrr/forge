# Set up Muster

Code paths in this file (`muster/`, `prompts/`, `tests/`, `scripts/`) are relative to `engine/` in `jasonrr/forge`.

This guide installs Muster, connects it to your repositories and chat, and checks the setup. For what
Muster does, start with the [README](../../engine/README.md).

## Requirements

- Hermes >= 0.23.1, with its gateway running and connected to Telegram or Slack.
- herdr TUI >= 0.9.3, Orca (its runtime reachable whenever cron ticks: `orca serve service install`), **or** the Herdr desktop app (`herdr-core`, `hc` >= 0.1.20), `git`, `gh` (logged in) and a coding agent, signed
  in: Claude Code (`claude`), Codex (`codex`), pi (`pi`) or omp (`omp`).
- macOS or Linux.
- Local clones of the repositories Muster will work in.

## Install

1. Install the plugin:

   ```bash
   hermes plugins install jasonrr/forge#engine
   ```

2. Enable it and add its settings in `$HERMES_HOME/config.yaml`. Hermes loads the plugin only if it is in
   `plugins.enabled`:

   ```yaml
   plugins:
     enabled: [muster]
     entries:
       muster:
         settings:
           approver_login: your-github-login
           approver_id: 123456      # gh api user --jq .id
           repos: ["you/app", "you/site=/srv/site"]
           board: muster
   ```

   For Slack, also set the [Slack settings](channels.md#slack-setup).

3. Create Muster's kanban board. The slug is your `board` setting:

   ```bash
   hermes kanban boards create muster
   ```

   Then add `"human_notices": true` to the board's `board.json`
   (`${HERMES_HOME:-$HOME/.hermes}/kanban/boards/muster/board.json`). This is Hermes's own setting. With it,
   a status ping reads "✔ <task>" followed by Muster's text. Without it, the ping reads
   "✔ [muster] Kanban t_… done — <task>", which says "done" while review is still under way.

4. Copy the cron scripts and schedule them:

   ```bash
   cp engine/scripts/*.sh "${HERMES_HOME:-$HOME/.hermes}/scripts/"   # from a checkout of jasonrr/forge
   hermes cron create "every 1m" --no-agent --script muster-tick.sh --name muster-tick
   hermes cron create "every 5m" --no-agent --script muster-cleanup.sh --name muster-cleanup
   hermes cron create "every 1m" --no-agent --script muster-flush.sh --name muster-flush
   ```

   `tick` starts newly approved issues. `cleanup` removes finished workspaces. `flush` delivers events a
   pane could not deliver itself.

5. Restart the Hermes gateway. It registers Muster's chat handlers only when it starts, so restart it
   after every install or update. The gateway and the panes must use the same `HERMES_HOME`.

   The plugin gives your Hermes agent three skills, `coordinate`, `review` and `design`. No skill is copied by hand.

6. Check the setup without launching anything:

   ```bash
   hermes muster tick --dry-run
   ```

The `hermes muster` commands do not exist under `plugins.isolation: host`, because Hermes then skips
plugin CLI commands.

### Before installing an update

Run the acceptance gate against the checkout you are about to install, and install only on `PASS`:

```bash
(cd engine && HERMES_AGENT_DIR=~/.hermes/hermes-agent ~/.cache/muster-acceptance/venv/bin/python tests/acceptance/gate.py)
```

`tests/acceptance/README.md` builds that interpreter once. `FAIL`, `BLOCKED` (a skip, xfail or xpass) and
`CONFIG MISMATCH` all stop the install; the gate prints the reason or the differing key names. It reads only
the display and Muster keys it checks from `config.yaml`.

The gate expects Hermes to clean up the coordinator's tool-progress bubbles in Slack once a turn succeeds.
That is one line in `config.yaml`, for you to add (it applies to every Slack turn, your own chats with your
Hermes agent included):

```yaml
display:
  platforms:
    slack:
      cleanup_progress: true
```

## Configuration

Settings go under `plugins.entries.muster.settings`. Three are required: `approver_login`, `approver_id`
and `repos`. Commands that launch, recover, recommend or clean up refuse to run while a setting is missing
or malformed.

### Who approves and which repositories

| Key | Default | Meaning |
|---|---|---|
| `approver_login` | (required) | The GitHub login allowed to approve work. Compared case-insensitively; `approver_id` is what authorizes. |
| `approver_id` | (required) | That account's numeric GitHub id (`gh api user --jq .id`), unquoted. A login can be renamed; an id cannot. |
| `label` | `agent-ready` | The label that authorizes work when the approver applies it. |
| `bug_label` | `bug` | Issues with this label are briefed as bugs; all others as features. |
| `auto_approvers` | `[]` | Bots allowed to start work on their own issues. See [automatic approvals](#automatic-approvals). |
| `repos` | (required) | A list of `owner/name` (cloned at `clone_root/<name>`) or `owner/name=/abs/clone/path`. Add `@base` to name the base branch (`you/app@develop`, `you/site=/srv/site@master`). See [base branch](#base-branch). |
| `clone_root` | `~/Code` | Where clones live when an entry gives no path. |
| `worktrees` | `~/.herdr/worktrees` | herdr's worktree directory, which herdr-core shares. Orca uses its own, `~/orca/workspaces`. |
| `branch_prefix` | `muster/` | Issue branches are named `<prefix><issue number>`. Must be non-empty and used only by Muster, because cleanup treats worktrees on those branches as its own. |

With an agent kind that has roles on your multiplexer (Claude Code or Codex; pi or omp on herdr-core), a labelled bug starts a debugger run and any
other labelled issue waits for a design you write with the coordinator; see
[issue runs](reference.md#issue-runs). Both need `srt` (see [roles](#roles)). Without it the issue's card is
blocked and says so.

### The agent and the board

| Key | Default | Meaning |
|---|---|---|
| `agent_kind` | `claude` | The coding agent for new runs: `claude`, `codex`, `pi` or `omp`. A run keeps the kind it started with; `muster launch --agent <kind>` picks another for one run. Roles (`--role`, `--plan`, `--design`, `--bug`) run on every kind; `pi` and `omp` roles need `multiplexer: herdr-core` (see [Codex, pi and omp](#codex-pi-and-omp)). |
| `multiplexer` | `herdr` | Multiplexer for new runs: `herdr` (the herdr TUI), `orca` or `herdr-core`. A run keeps the multiplexer it started on, so changing this never moves a running job. |
| `agent_model` | empty | The model passed to the `agent_kind` agent's CLI (`--model`; Codex `-m`). Empty: that agent's own default (Claude Code: `opus`). A run on another kind (`--agent`) gets `--model` if given, else its own default. |
| `board` | `muster` | The Hermes kanban board. Give Muster its own board, and create it before the first tick. |
| `operating_profile` | `""` | The Hermes profile Muster runs as. Empty: the profile it is enabled in. See [Operating profile](#operating-profile). |
| `coordinator_name` | `Coordinator` | The name Muster's messages give your Hermes agent ("Ella is reviewing design v2"). |
| `button_hints` | `true` | `false` drops the "What each button does" list and the input hints from decision cards. The recommendation, the feedback, the reason and the deploy line always stay. |
| `gh_config_dir` | `""` | Empty: the pane uses your own `gh` login. Set it to a `GH_CONFIG_DIR` holding another login, such as a bot's, and the pane's `gh` and `git push` act as that login. The directory must contain `hosts.yml`. That login must be able to push to every repository muster publishes to: a plan, design or coder launch is refused when it cannot. It must also be able to open issues and comment on them: findings not fixed at a task's round limit go into an issue. |
| `notes_dir` | `""` | Where [production notes](#production-notes) live. Empty means `$HERMES_HOME/plugin-data/muster/repos`. |
| `workflow_prompt_file` | `""` | A non-empty file that replaces [`prompts/builder-workflow.md`](../../engine/prompts/builder-workflow.md) in every brief. |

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
  - A repository with a `.codex` entry at its root, on the base branch or in the checkout, refuses a Codex role, because a trusted folder's `.codex/config.toml` can widen the wall. Run such a role with `--agent claude`. A walled alternative is tracked in https://github.com/jasonrr/hermes-muster/issues/119.
  - There is no per-tool list (Codex has none): the role's tool list is ignored, and the profile is the wall.
  - The agent's shell does not put the worktree's `.venv/bin` and `node_modules/.bin` first on `PATH`, so the brief tells the agent to run them by path.
  - The verify command and `role_prepare` still run in `srt`, so a Codex role needs the same `srt` setup as a Claude one.
- **pi and omp roles** (`--role`, `--plan`, `--design`, `--bug`): on herdr-core only. The herdr TUI starts the agent itself and cannot wrap it (https://github.com/jasonrr/forge/issues/105). Orca's view of an agent under srt is not measured yet (https://github.com/jasonrr/forge/issues/104). Both refuse these roles before any card, and a labelled issue on those multiplexers goes to the old builder.
  - The agent runs whole inside `srt`: `srt --settings <run>/settings-N.srt.json -- <pi or omp, as found on PATH> …`. The settings are the role's contract, plus: the session's own agent directory (writable; muster copies its `pi_events.ts` there and the agent loads that copy), the harness's install (readable; for omp also `~/.omp/natives`), a terminal (`allowPty`), and `role_agent_domains` as the only hosts.
  - `role_agent_domains` (default empty) names the model API hosts, for example `api.openai.com`, `api.anthropic.com` or `openrouter.ai`, with no wildcards. With it empty, a pi or omp role is refused before any card.
  - The role's model must be `provider/model` (`--model`, `agent_model`, `reviewer_model` or `model_names`, for example `sonnet=openai/gpt-5.4-mini`), because your own pi or omp settings do not load in a role. A claude or codex role refuses such a name when it comes from `reviewer_model` or `model_names`; one typed with `--model` (a Bedrock ARN, say) is used as typed. A `--bug` or `--design` run needs all three model names mapped.
  - pi runs on `node`. If your `node` lives under your home (nvm, `~/.local`), add its install folder to `sandbox_reads`, or a pi role is refused.
  - Each session gets a new agent directory: `<run>/pi-agent-N` (`PI_CODING_AGENT_DIR`) or `<run>/omp-N` (`PI_CONFIG_DIR`, agent directory `agent/`). It is removed when the session ends or the run is retired. Your own config, extensions, skills, rules and sessions never load. An agent that could write your harness's config would get out of its lock the next time you start it.
  - Credentials: only the one for the session's model's provider goes in, and the start is refused before any card when there is none.
    - omp with a login for that provider (`/login` to a subscription): at each session start, outside the lock, muster runs `omp token <provider>` (so omp renews the access token in your own store when it has run out), takes the login with the latest expiry from `omp auth export` (refused when it has less than 10 minutes left: run `omp` and log in again), rebuilds it from a fixed list of fields with an empty refresh token, and imports it into the session's own store (`omp auth import` with `PI_CONFIG_DIR` and `PI_CODING_AGENT_DIR` set to the session's folders, never your own). The role gets an access token that expires (seen: anthropic 8 hours, openai-codex about 9 days, cursor about 59 days) and no refresh token, so it can never renew it, and your own login keeps its refresh token. A turn that outlives its token fails, and nothing renews it in that session: only a new session gets a new token. In a pipeline run, a stop's Retry starts one (after "publishing failed", type a note instead: Retry alone may start no agent). Send back and `muster recover` start none, so a single `--role` run, or a finished pipeline's standby coder, cannot get a new token: finish the work in its worktree yourself, or archive the run's card and launch again.
    - omp with only an API key for that provider: the same import, of an entry holding only the key (`{"type": "api_key", "key": …}`).
    - pi: an `api_key` entry of pi's `~/.pi/agent/auth.json` (a `!command` key or an env-var name does not count). A pi login is not carried into a role yet (https://github.com/jasonrr/forge/issues/146): add an API key with pi's `/login`, or run the role on omp.
  - A pi or omp role can read the credential it runs on: the harness needs it in its process. For an API key, use one scoped for this (its own provider project, a spending cap).
  - Tools: a coder and a planner get pi's `read,bash,edit,write,grep,find,ls` or omp's `read,bash,edit,write,grep,glob`; a debugger and a reviewer the same without `edit`. Off: extension discovery, MCP, skills (pi `-ne --no-mcp -ns`), the repository's own `.pi/` files (`-na`), omp's rules, LSP and project MCP files (`mcp.enableProjectConfig: false`), and omp's approval prompts (`--auto-approve`). The repository's `AGENTS.md` still loads.
  - Inside the lock `muster hook` cannot run. The extension writes each prompt, turn end and session end as a file in `<run>/cache/events`, and muster takes them at each flush and while it waits for a prompt's evidence.
  - On pi and omp, typing in the pane does not end a stop question muster asked: tap one of its buttons.
  - A writable path or agent directory that is a link refuses the start.
  - After an omp upgrade, start omp once outside a role, so it unpacks `~/.omp/natives/<version>`, which a role can only read.
- **Questions.** Codex has a question UI of its own that muster cannot see or answer, so a Codex, pi or omp agent in a plain run asks by running `hook notification` (a role never asks: it writes `BLOCKED.md`, and a blocked coder's note opens a question with the whole note that Home or `muster decisions answer` answers: the answer is typed into its pane, and `Stop the run` archives it) with the question as a here-document. The question shows as a waiting card, and the answer is typed into the pane, by you or by your Hermes agent when you ask it to send it. A design approval or revision from the channel is typed into the pane by muster; if the agent is busy, the card says so and offers the same choice again.
- **Session end.** Codex reports no session end muster can tell from `/new` or `/clear`, so muster registers none: a Codex run whose pane no longer runs Codex is ended by the next flush.
- **No permission bridge** for these kinds.
- **Multiplexers.** herdr TUI, herdr-core and Orca can hold plain runs (Orca: a Claude run's checkout, start, state and removal, and a Codex start, were proven live on 2026-12-02; pi and omp are not, https://github.com/jasonrr/forge/issues/104); pi and omp roles need herdr-core.
- **macOS permission dialog.** The first time Codex runs in a new place, macOS may show a permission dialog that blocks every Codex process until a person answers it (seen 2026-11-29: all Codex commands hung for 15 minutes). If Codex runs hang, look for the dialog and answer it.

### Operating profile

Hermes loads Muster, its settings and its state (`plugin-data/muster`) separately in each profile. Muster runs
as the profile it is enabled in. That profile:

- is pinned in every hook command it writes (`hermes -p <profile> muster hook`, none for `default`);
- owns its notifier subscriptions (`--notifier-profile`), so that profile's gateway delivers the pings and
  wakes its agent;
- gives the pane its `HERMES_HOME`.

In a multiplexed gateway this is the served profile, not the host's. A shared transport, such as the host's
Slack adapter, is only the transport and does not change it.

Set `operating_profile` in the Hermes desktop app: Settings, pick the profile, Plugins, muster,
"Operating profile". You can also set it under `plugins.entries.muster.settings` in that profile's
`config.yaml`. It is a text field, because Hermes's plugin settings form has no list of profiles to choose from.

- **Empty** (the default): Muster uses the profile Hermes resolves. A single-profile install behaves as before.
- **A profile name** confirms it. Any other name, or an unknown one, stops Muster before it does anything, and
  the error names both profiles. That covers every `hermes muster` command and hook, and in the gateway the
  connect hook, every tap and every typed reply.
  - Hook events a running agent fires while the setting is wrong are lost, not queued. Its `done`,
    `propose` and `duplicate` commands fail visibly.
  - Fix the setting promptly. Clearing it brings nothing back.

The setting checks the profile that already runs Muster. **It never moves Muster to another profile.** Saving it
does not re-home anything. It rewrites no card, subscription, notifier cursor, decision, receipt or ACK, and
it does not start or stop a gateway scan. Runs already under way keep the hook commands they were launched
with. Moving Muster to another profile needs its own state-preserving handoff, planned and approved
separately. Enabling it in a second profile is not such a move: each profile has its own state.

- **When a change takes effect:** commands, hooks and cron ticks read it on their next run. The gateway
  reads it when it starts, so restart the gateway after changing it.
- **Rollback:** clear the field, or remove the key.

### Chat

| Key | Default | Meaning |
|---|---|---|
| `notify_platform` | `telegram` | `telegram` or `slack`. |
| `notify_chat_id` | `""` | Telegram: empty sends DMs to `TELEGRAM_HOME_CHANNEL` from `$HERMES_HOME/.env`; a group id needs `notify_user_id` too. Slack: the channel id (`C…`), required. |
| `notify_user_id` | `""` | Who may answer Muster's prompts: one id, or several separated by commas (`"42,43"`). The first is the user card subscriptions are made for. |
| `notify_chat_type` | `group` | The chat type of `notify_chat_id`. The Telegram DM fallback uses `dm`. Slack needs `group`. |
| `notify_topics` | `false` | One Telegram forum topic or Slack thread per run. Needs `notify_chat_id` and `notify_user_id`. See [run topics](channels.md#run-topics). |

### Using Orca

The herdr TUI stays the default. Set `multiplexer: orca` to run new work in Orca instead.

- Muster needs an Orca runtime whenever cron ticks. Run `orca serve service install` once: it adds a LaunchAgent
  that runs `orca serve --supervise` for your profile. It waits while the desktop app is open and takes over when
  you quit it, so quitting the app no longer stalls runs. Open a window on it with the Orca app or `orca open`.
  Remove it with `orca serve service uninstall`. Muster finds `orca` at `/Applications/Orca.app/Contents/Resources/bin`.
- Quitting Orca normally (Cmd-Q) leaves agents running: Orca's terminal daemon owns them. "Quit Completely",
  "Kill all sessions" and a reboot end them.
- A configured clone is added to Orca on its first run.
- A branch with commits of its own is checked out by git, because Orca would rename it. Muster sets each repo it
  opens a terminal in to show external worktrees, so Orca can see such a checkout.
- After Orca restarts, a run's terminal is "detached" until its workspace is open in Orca again. Muster reads it
  as unknown and waits. It never ends or removes the run meanwhile, and it types nothing into a detached
  terminal or one with no agent.
- Orca's CLI cannot remove a folder project, so a `hermes muster open` folder stays listed in Orca. Closing the
  workspace closes only its muster terminal.
- After an Orca upgrade, restart Orca's background service (`launchctl kickstart -k gui/$(id -u)/com.stablyai.orca.serve`;
  it ends Orca's terminals) and check that `orca --version` equals `.result.runtime.appVersion` of `orca status --json`.
  With a newer CLI than the running app, `orca worktree rm` did not finish (1.4.272 against 1.4.259), so no run's checkout was removed.

### Using herdr-core

The Herdr desktop app's core (`hc`) is a third multiplexer. Set `multiplexer: herdr-core` to run new work there.

- Worktrees go where the `worktrees` setting says (default `~/.herdr/worktrees`, the app's own layout).
- With no window open, Muster opens Herdr in the background. A run that still finds no window runs hidden.
- Find a hidden run with `hc ls --label muster.path=<path>`. Give it a tab with
  `herdr-app do terminal.keep --terminal <name>`, or watch it with `hc attach <name>` (Ctrl+\ detaches).
- Quitting the app (Cmd-Q) leaves terminals running. A core restart (`hc server restart`, a reboot) leaves each
  run's terminal as a bare shell, so the run then reads as agent-gone. Recover it with
  `hermes muster recover <card> --resend`.
- `hc` starts its core on demand (hc's manual); confirm with one cron tick.

### Base branch

Worktrees are cut from, and pull requests target, the repository's base branch. Without an `@base` suffix,
Muster reads `origin/HEAD` in the clone, runs `git remote set-head origin -a` once if it is unset, and
falls back to `main` with a note on the card.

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
After changing `muster/files_backend.py`, `core.kanban` or the Hermes version, run the real-Hermes kanban contract:
`KANBAN_LIVE=1 bash scripts/test-engine.sh tests/test_kanban_contract.py` (`publish.sh` sets it only when `files_backend.py`, `core.py` or that test changed since the last release).

## Merge, release and the live check

Every rule here is off by default. A repo that sets nothing behaves as before: you tap Merge, and muster does nothing
after the merge but hand you the [activation](reference.md#activation-after-merge) steps.

Each setting is a list of `owner/name=value` entries for repositories in `repos`. The rules live in your settings, not
in the repository, so a change cannot rewrite the rule that gates it.

| Setting | Values | Not set |
|---|---|---|
| `merge_rule` | `ask-me`, `by-itself` | Ask me |
| `merge_paths` | The folders (`src/`) and files (`README.md`) a change must stay inside to merge by itself, comma-separated | `by-itself` is refused when muster starts |
| `deploy_branch` | The branch that deploys, for example `production`. It may be the base branch | No release step. No deploy is followed |
| `release_rule` | `ask-me`, `by-itself`, `never` | Ask me |
| `live_check` | One command that exits 0 when the release is live | The deploy run is followed. Nothing is called live |
| `rollback_rule` | `ask-me`, `by-itself` | Ask me |

`release_rule` and `live_check` need a `deploy_branch` for the same repo. `rollback_rule` set to `by-itself` needs a
`live_check`.

In the standalone `~/.muster/config.toml`:

```toml
merge_rule    = ["jasonrr/site=by-itself"]
merge_paths   = ["jasonrr/site=src/,docs/decisions/,README.md"]
deploy_branch = ["jasonrr/site=production"]
release_rule  = ["jasonrr/site=ask-me"]
live_check    = ["jasonrr/site=curl -fsS https://site.example/health"]
```

In Hermes's `config.yaml`:

```yaml
plugins:
  entries:
    muster:
      settings:
        merge_rule: ["jasonrr/site=by-itself"]
        merge_paths: ["jasonrr/site=src/,docs/decisions/,README.md"]
        deploy_branch: ["jasonrr/site=production"]
        release_rule: ["jasonrr/site=ask-me"]
        live_check: ["jasonrr/site=curl -fsS https://site.example/health"]
```

Muster acts on these rules in `flush`, once a minute.

### Merging by itself

With `ask-me`, the coordinator reviews and you tap Merge. With `by-itself`, code merges without a tap when all four
hold:

1. A clean verdict from a branch review that ran every lens. The run is a pipeline run, the review reported no p1 and
   no p2, nothing was skipped, and the pull request is still at the commit the pipeline finished at. A sent-back
   revision, a small job and a run of the old builder are never clean. A run with findings not fixed at a task's round
   limit is not clean either: it waits for a tap.
2. Green checks. GitHub's merge state is clean and every check on the head has passed. Branch protection is never
   bypassed.
3. The coordinator's merge recommendation at that head.
4. Every changed path inside `merge_paths`. A rename counts both its old and its new path, and a file list GitHub cut
   short means no.

Otherwise the card waits for your tap and says which condition failed. A merge that is waiting for checks falls back
to your tap after an hour. A merge by itself is the same squash, pinned to the reviewed commit, that your tap makes,
and you are told in one line. Once you chose Leave PR open or sent the work back, no later recommendation for that
commit merges without your tap.

Cautions:

- List `docs/decisions/` when runs start from a design, because the run carries its design file.
- Do not list `.github/`. A change there can alter what the checks and the deploy do.
- A repo with no checks is "green" with none.

### Releasing

The deploy branch is the branch your repository deploys from. When it is not the base branch, merged work reaches it
by a release:

- The branch must exist. Muster does not create it.
- Your own `gh` login must be allowed to update it directly. A branch that takes only pull requests refuses the move:
  you are told and the changes are held. Set `release_rule` to `never` for such a repo.
- A release is a fast-forward to a commit of the base branch. It never cherry-picks and never forces, so it releases
  everything merged before that commit too. Each request lists those changes.
- The commit's CI must have passed. Muster reads every GitHub Actions run that the push to the base branch started for
  that commit, of any workflow. It moves nothing when one failed or was cancelled, or when there is no run. The changes
  are held, and the next request says why, with a link to the run. Run it again on GitHub, then tap `Release now` again.
  To release in spite of it, move the deploy branch to that commit yourself, then tap: muster records the release.
- While CI still runs, a tap on `Release now` is refused at once with `CI still runs on <commit>`. A release by itself
  waits, and muster looks again about once a minute. After an hour it tells you once, and goes on waiting. A roll back
  also waits, for up to an hour, and then it stops and you are told.

`release_rule` decides what happens after a merge. `by-itself` releases each merged change
when its CI has passed, and `never` stops at the merge. With `ask-me` there are two requests:

- **One change.** A merged piece of work asks `Release now` or `Don't release`. Its request lists every change it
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

A live check does not complete the Activate card, which carries steps a person does.

### When a release is not live

You are told, and the debugger looks for the root cause. It gets the deploy log and the check's output as quoted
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

It stops and tells you when code cannot go on: the revert conflicts, its checks fail or do not pass within an hour,
or releasing it would also release other commits of the base branch.

With `rollback_rule` set to `by-itself`, the roll back starts when the release fails, without waiting, and the
root cause request that follows offers `Fix it` and `Leave it`. A roll back is never rolled back. If it is not live
either, it stops and tells you.

What happens to other changes while a roll back is in flight depends on the deploy branch:

- **It is not the base branch.** No release moves it. A change that you or the rule would release is held, and the
  next release request says why.
- **It is the base branch.** Muster cannot hold a release, because the merge is the release. It does not stop a
  merge, by your tap or by `merge_rule`, and your repository's pipeline deploys what is merged. The change stays
  `merged` until the roll back ends: nothing is held and no request says why. Do not tap Merge until then, and expect
  that a repo with `merge_rule` set to `by-itself` can still merge.

## Standalone

Muster also runs with no Hermes installed, as the `muster` command. It keeps its settings, cards and decisions in
files, and any harness that can run a shell command can use it.

1. Install it from a checkout:

   ```bash
   uv tool install --editable <checkout>/engine
   ```

   Prompts are found only through an editable install.

2. Run `muster configure` (an older install lacks what it needs: reinstall with `uv tool install --editable <checkout>/engine --reinstall`), or write `~/.muster/config.toml` by hand. The command asks for the approver, the repositories, the multiplexer, the agent, its model and the models of Codex, pi and omp (`model_names`). Each question shows the current value; Enter keeps it (the repositories question takes several lines: Esc then Enter finishes it). It checks the answers as muster would, writes only what changed, keeps the file's comments and saves the old file as `config.toml.bak-<date>-<time>`. Every other key is edited by hand. Under Hermes, edit the same settings in Hermes's Plugins hub. The file takes the same keys as the plugin settings above:

   ```toml
   repos = ["you/app", "you/lib=/Users/you/Code/lib"]
   approver_login = "you"
   approver_id = 1234567
   multiplexer = "herdr"
   ```

   Set `MUSTER_HOME` to use another directory than `~/.muster`. Data lives in `$MUSTER_HOME/data`.

3. Run the three timers from one crontab. Cron's `PATH` is bare, so the first line must include the directory of
   `muster` (`which muster`):

   ```crontab
   PATH=/Users/<you>/.local/bin:/opt/homebrew/bin:/usr/bin:/bin
   * * * * * muster tick
   * * * * * muster flush
   */5 * * * * muster cleanup
   ```

4. The coordinator skill is `coordinate`, shipped with the forge plugin: install forge in the harness. Nothing is
   copied into `~/.claude/skills`. Remove any `escalation`, `dispatch` or `review-standard` folder you linked there by
   hand. For OpenMausBot bots run
   `scripts/install-openmausbot-skill.sh --pack --into <bot folder>/.claude/skills` (see `docs/surfaces.md`).

Decisions go through the calling harness: it runs `muster decisions list` and `muster decisions answer` (see the
[reference](reference.md#decisions-standalone)). Anyone with a shell as you can answer decisions, the coordinator
agent included, so the skill rule that it never merges, approves or allows unless you asked in the conversation is the
control.

Not available standalone:

- Telegram and Slack, and run topics. `notify_topics` is ignored.
- The duplicate check. Every run launches without it, including an `auto_approvers` launch.

## Production notes

Each repository can have a note at `<notes_dir>/<owner>__<repo>.md`, for example `you__app.md`. It goes
into every brief for that repository, issue or ad-hoc, and your Hermes agent reads it to say what a merge
triggers. Cover where production runs, how to read its config and logs, the tools and read-only credentials
the work needs, and what the builder must not touch. Also cover activation, which the builder's handoff and
your agent's check build on: what a merge triggers (often nothing), how a merged change is installed or
deployed, how to check it is live, and how to roll it back. Without a note, the brief tells the builder to
ask. You (or your agent) edit the note; the builder only reads it. See
[activation after merge](reference.md#activation-after-merge).

## Automatic approvals

A bot such as an error tracker can start work on the issues it opens. Add it to `auto_approvers`:

```yaml
auto_approvers:
  - login: "sentry[bot]"
    id: 39604003
    repos: ["you/app"]
    # label: automatic-approval   # optional; must differ from `label`
```

`login`, `id` and `repos` are required, and `repos` must be a subset of `repos` above. An issue is approved
automatically when the bot opened it in one of those repositories and the bot made the newest event for
both `label` and the entry's own label. Entries are tried in order. These runs are briefed as bugs, and
the brief and card say the bot approved them, not you.

Before an automatic approval launches, Muster asks a model whether it duplicates a live run (see
[duplicate reports](reference.md#duplicate-reports)). Muster does not pick that model. To use a cheap one:

```yaml
auxiliary:
  muster_dedupe:
    model: <a cheap model your provider offers>
```

Next: [connect your chat](channels.md).
