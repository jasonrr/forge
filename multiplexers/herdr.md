# herdr

## Detect

`[ "$HERDR_ENV" = 1 ]` → herdr, `multiplexers/herdr.md`.

## Open work

### Checkout

herdr picks the path.

Run `herdr worktree create --cwd <repo-root> --branch <type>/<slug> --label "<title>" --no-focus`; read `.result.root_pane.pane_id` (workspace at `.result.workspace.workspace_id`, checkout at `.result.workspace.worktree.checkout_path`).

From /forge:start: `herdr worktree create --cwd "$ROOT" --branch <branch> --no-focus`; the pane id is `.result.root_pane.pane_id` of its output. If `herdr worktree create` refuses because the branch already exists: do not dispatch; the skill makes the checkout with its own **Create** step and continues in this session.

From a skill that is already in the track's worktree: the checkout exists, so make none. Open it as a workspace: `herdr worktree open --cwd "$ROOT" --path "<worktree path>" --no-focus` (flags checked against `herdr worktree open --help`, herdr 0.9.5, on 2026-12-06; not proven live). The pane id is `.result.root_pane.pane_id` of its output and the workspace id is `.result.workspace.workspace_id`. If it fails, or its output has no pane id, do not dispatch: tell the skill what it printed, and the skill builds in this session.

### Agent

Read the current kind from `herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`; for Pi also retain `PI_PROVIDER` + `PI_MODEL`.

From /forge:plan: check whether an agent is actually running first (`herdr agent get <pane-id>`); only if so, exit it with `herdr agent send-keys <pane-id> ctrl+d` — on a bare shell ctrl+d closes the pane instead. Confirm the pane is back at a shell, then `herdr agent start build-<slug> --kind <caller-kind> --pane <pane-id>`, appending an agent-arg tail chosen by kind: **claude** → `-- --model <chosen-build-model>`; **pi** → `-- --model <build model>` when the pi line maps the build-model answer, else `-- --provider "$PI_PROVIDER" --model "$PI_MODEL"`, requiring both non-empty; **codex** → `-- --dangerously-bypass-approvals-and-sandbox` (Codex's own sandbox off, as in the desktop app), plus `-m <build model>` when the codex line maps the build-model answer; **omp** → `-- --model <build model>` when the omp line maps it, else no tail; **any other kind** → no tail, it launches bare as today. The pi, codex or omp line is the dev-loop file's `<kind>-models:` line, as the skill says. `<build model>` is the model the line gives the build-model answer. `herdr agent start` accepts the tail after `--` (`[-- [AGENT_ARG]...]`, verified live against herdr 0.9.1). Then `herdr agent prompt <pane-id> "<brief>"` with the skill's self-contained brief.

From /forge:start (no model): `herdr agent start build-<slug> --kind <kind> --pane <pane-id>` — claude gets no model tail; pi gets `-- --provider "$PI_PROVIDER" --model "$PI_MODEL"` (both non-empty); codex gets `-- --dangerously-bypass-approvals-and-sandbox` (Codex's own sandbox off, as in the desktop app) — then `herdr agent prompt <pane-id>` with the same `<start>` line, and stop.

For the dispatch log: the workspace id and the pane id.

## Return address

**When you (the dispatcher) are claude, pi or omp:** call your `forge_return_address` tool and put its JSON in the brief as the return address. The child reports with `python3 <plugin>/multiplexers/harness.py report '<address-json>' "<report line>"` and never types into your terminal. Put these rules in the brief too: exit 2 means the outcome is uncertain, so tell the human and never send again; `report not sent` means the line has the wrong shape, so correct it and run the command again; any other failure means refused, so tell the human. In Claude Code the tool's full name is `mcp__forge__forge_return_address`. If you have no such tool (a forge plugin from before this change, or a session outside a multiplexer), do not dispatch: work in this session and say why.

The command below is for a codex dispatcher only.

Substitute your own `$HERDR_PANE_ID` for `<dispatcher-pane-id>`:

    Report back when you finish, on every exit path — done, blocked awaiting the operator,
    stopped by a stop condition, or abandoned. Your last action is:
    herdr agent prompt <dispatcher-pane-id> "<slug>: <done|blocked|failed> — PR #<n> <url> | suite <N> OK | not fixed: <issue ids or none> | needs human: <one line or none>"

Name `herdr agent prompt` specifically. It is harness-agnostic and works from a background pane, where `agent wait` and `tab close` can be refused by the auto-mode classifier. A Claude-kind child may also use its native SendMessage, but the brief names `agent prompt`.

## Close

### A space you opened

`herdr worktree remove --workspace <workspace-id>` → `herdr workspace close <workspace-id>` if it is still open. Remove the checkout **before** closing the workspace: `worktree remove` takes no path, only `--workspace <ID>`, so once the workspace is closed there is no handle left to name the checkout and it orphans on disk. `herdr workspace close` takes a workspace id and nothing else — both verified live against herdr 0.9.1. Its release notes mention a `--group` flag for closing a primary workspace together with its worktree children; that flag is NOT in the 0.9.1 CLI. Passing it is read as the workspace id and fails with `workspace_not_found`. Close the child workspace by id; never reach for a group flag.

### The space you are in

`cd "$ROOT" && git worktree remove "$WT"`, then tell the person to close this workspace (`herdr workspace close <id>`; the id is not reliably readable from inside the pane — not verified here).

## One check

A Monitor on the pane's agent status.

## Track

After moving into a worktree, resolve `../../hooks/dev-loop.sh` relative to this skill's `SKILL.md` to an absolute path. From the chosen checkout, run that absolute script path with bash. If muster is installed, use `--bind` when its output contains an exact `routing: on` line (`grep -qx 'routing: on'`), otherwise use `--release`. Run `muster track <mode> --multiplexer herdr --pane "$HERDR_PANE_ID" --agent <your-agent-kind> --reporter "$$" --cwd "$(git rev-parse --show-toplevel)"`. Use `claude`, `codex`, `pi`, or `omp` for your agent kind. If muster is absent, continue without binding. If the command fails, tell the person which checkout could not be bound or released and stop the move.

On explicit return, from the main checkout verify `git rev-parse --absolute-git-dir` equals `git rev-parse --path-format=absolute --git-common-dir`, then set `ROOT=$(git rev-parse --show-toplevel)`. If the check fails, stop and tell the person. Run the same reader from `"$ROOT"` and select `--bind` or `--release` as above, using `--cwd "$ROOT"`. If the command fails, tell the person why. A shell visit does not move the binding.

## Reviewers

In herdr (`HERDR_ENV=1`), run reviewers as panes so the human can watch the probing live: `herdr tab create --workspace <ws-id> --label review`, one `herdr pane split <pane-id> --direction right --no-focus` per extra reviewer, `herdr pane run <pane-id> "<agent>"` in each — `<agent>` follows your kind from `herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`: **claude** `claude --model sonnet`, **codex** `codex --dangerously-bypass-approvals-and-sandbox` (plus `-m <sonnet's model>` when mapped), **pi** `pi --model <sonnet's model>` when mapped, else `pi --provider "$PI_PROVIDER" --model "$PI_MODEL"` (both non-empty), **omp** `omp` (plus `--model <sonnet's model>` when mapped; mapped means the dev-loop file's `<kind>-models:` line gives `sonnet` a model, as the skill says); any other kind, or pi with neither, uses your harness's own subagent tool (the Agent tool in Claude Code, `spawn_agent` in Codex) with the same briefs — then hand each its brief as a file, never as a shell argument (it carries `standard.md`, whose backticks a shell would run): `TREE=$(git rev-parse --show-toplevel)`, write the brief to `$TREE/.review-<n>.md` with your file-writing tool, and `herdr agent prompt <pane-id> "Read <TREE>/.review-<n>.md, delete it, then follow it."` with `<TREE>` spelled out as that path; `herdr agent wait <pane-id> --until done --timeout 600000` and read the final report with `herdr pane read <pane-id> --source recent --lines 100`. Outside herdr: Agent-tool fan-out (or the harness's own subagent tool, e.g. Codex `spawn_agent`) with the same briefs.
