# herdr

## Detect

`[ "$HERDR_ENV" = 1 ]` → herdr, `multiplexers/herdr.md`.

## Open work

### Checkout

herdr makes the checkout, at the path the command names. `<repo-root>` is the main checkout, never a linked worktree: `$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`.

Run `herdr worktree create --cwd <repo-root> --branch <type>/<slug> --path "$HOME/.forge/worktrees/$(basename "<repo-root>")/<type>-<slug>" --label "<title>" --no-focus`; read `.result.root_pane.pane_id` (workspace at `.result.workspace.workspace_id`, checkout at `.result.workspace.worktree.checkout_path`).

From /forge:start: `herdr worktree create --cwd "$ROOT" --branch <branch> --path "$P" --no-focus`; the pane id is `.result.root_pane.pane_id` of its output. If `herdr worktree create` refuses because the branch already exists: do not dispatch; the skill makes the checkout with its own **Create** step and continues in this session.

From a skill that is already in the track's worktree: the checkout exists, so make none. Open it as a workspace: `herdr worktree open --cwd "$ROOT" --path "<worktree path>" --no-focus` (flags checked against `herdr worktree open --help`, herdr 0.9.5, on 2026-12-06; not proven live). The pane id is `.result.root_pane.pane_id` of its output and the workspace id is `.result.workspace.workspace_id`. If it fails, or its output has no pane id, do not dispatch: tell the skill what it printed, and the skill builds in this session.

### Agent

Read the current kind from `herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`; for Pi also retain `PI_PROVIDER` + `PI_MODEL`.

Every agent starts in a new tab of the workspace with `python3 <plugin>/multiplexers/harness.py herdr-start <workspace-id> <checkout> build-<slug> -- <agent> -- "<first prompt>"`. The agent is the pane's own program (herdr's `layout.apply`), and its first prompt is its start argument: nothing is typed into a shell or to the agent. It prints the pane id. Exit 1 prints `start refused: <reason>`: nothing was made, so tell the human. Exit 2 prints `start uncertain: …`: the tab may exist, so look with `herdr pane list --workspace <workspace-id>` and never start again on a guess. The new tab stays unfocused: the agent is in the tab labelled `build-<slug>`, and the shell pane that `herdr worktree create` made stays as it is and closes with the workspace.

`<agent>` by kind:
- **claude** → `claude --model <chosen-build-model>`. At mode `auto` or `yolo`, put the prefix of **Claude at auto or yolo** in `README.md` in front of it.
- **pi** → `pi --model <build model>` when the pi line maps the build-model answer, else `pi --provider "$PI_PROVIDER" --model "$PI_MODEL"`, requiring both non-empty.
- **codex** → `sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox`: Codex's own sandbox off, as in the desktop app, and an app-server of its own, so a message reaches it with nothing typed. Add `-m <build model>` when the codex line maps the build-model answer.
- **omp** → `omp --model <build model>` when the omp line maps it, else `omp`.
- **Any other kind** → do not dispatch; say why and offer to work in this session.

The pi, codex or omp line is the dev-loop file's `<kind>-models:` line, as the skill says. `<build model>` is the model the line gives the build-model answer.

From /forge:plan: write the brief to `<checkout>/.forge-brief.md`. The first prompt is `Read .forge-brief.md in this folder, delete it, then follow it.`

From /forge:start (no model): write the `<start>` line to `$P/.forge-start.txt` with your file tool. `<agent>` gets no model flag (pi always takes its `--provider "$PI_PROVIDER" --model "$PI_MODEL"`, both non-empty), and the first prompt is `"$(cat "$P/.forge-start.txt")"`. Once `herdr agent get <pane-id>` names the agent, remove `$P/.forge-start.txt`.

For the dispatch log: the workspace id and the pane id.

## Return address

**When you (the dispatcher) are claude, pi or omp:** call your `forge_return_address` tool and put its JSON in the brief as the return address. The child reports with `python3 <plugin>/multiplexers/harness.py report '<address-json>' "<report line>"` and never types into your terminal. Put these rules in the brief too: exit 2 means the outcome is uncertain, so tell the human and never send again; `report not sent` means the line has the wrong shape, so correct it and run the command again; any other failure means refused, so tell the human. In Claude Code the tool's full name is `mcp__forge__forge_return_address`. If you have no such tool (a forge plugin from before this change, or a session outside a multiplexer), do not dispatch: work in this session and say why.

**When you (the dispatcher) are codex:** run `python3 <plugin>/multiplexers/harness.py address codex` in your shell tool, and put the JSON it prints in the brief as the return address. The child reports with the same `harness.py report` command and the same rules as above. The report reaches you through your own app-server (`codex queue`), with nothing typed. This works only for a Codex that the start helper started (`<plugin>/multiplexers/codex-start.sh`, as **Agent** starts every Codex). When the command exits 1, it prints `address refused: <reason>`. The usual cause is a Codex that neither the start helper nor the engine started, with no app-server of its own, or a Codex whose screen has ended. Then do not dispatch: work in this session, and tell the human the reason and that a Codex started with the helper can dispatch.

## Close

### A space you opened

`herdr worktree remove --workspace <workspace-id>` → `herdr workspace close <workspace-id>` if it is still open. Remove the checkout **before** closing the workspace: `worktree remove` takes no path, only `--workspace <ID>`, so once the workspace is closed there is no handle left to name the checkout and it orphans on disk. `herdr workspace close` takes a workspace id and nothing else — both verified live against herdr 0.9.1. Its release notes mention a `--group` flag for closing a primary workspace together with its worktree children; that flag is NOT in the 0.9.1 CLI. Passing it is read as the workspace id and fails with `workspace_not_found`. Close the child workspace by id; never reach for a group flag.

### The space you are in

`cd "$ROOT" && git worktree remove "$WT"`, then tell the person to close this workspace (`herdr workspace close <id>`; the id is not reliably readable from inside the pane — not verified here).

## One check

A Monitor on the pane's agent status.

## Track

After moving into a worktree, resolve `../../hooks/tracking.sh` relative to this skill's `SKILL.md` to an absolute path. From the chosen checkout, run that absolute script path with bash. If muster is installed, use `--bind` when it succeeds, otherwise use `--release`. Run `muster track <mode> --multiplexer herdr --pane "$HERDR_PANE_ID" --agent <your-agent-kind> --reporter "$$" --cwd "$(git rev-parse --show-toplevel)"`. Use `claude`, `codex`, `pi`, or `omp` for your agent kind. If muster is absent, continue without binding. If the command fails, tell the person which checkout could not be bound or released and stop the move.

On explicit return, from the main checkout verify `git rev-parse --absolute-git-dir` equals `git rev-parse --path-format=absolute --git-common-dir`, then set `ROOT=$(git rev-parse --show-toplevel)`. If the check fails, stop and tell the person. Run the same reader from `"$ROOT"` and select `--bind` or `--release` as above, using `--cwd "$ROOT"`. If the command fails, tell the person why. A shell visit does not move the binding.

## Reviewers

In herdr (`HERDR_ENV=1`), run reviewers as tabs so the human can watch the probing live. `TREE=$(git rev-parse --show-toplevel)`. For each reviewer `<n>`, write its brief to `$TREE/.review-<n>.md` with your file-writing tool (never as a shell argument: it carries `standard.md`, whose backticks a shell would run), then start it with `python3 <plugin>/multiplexers/harness.py herdr-start <ws-id> "$TREE" review-<n> -- <agent> -- "Read .review-<n>.md in this folder, delete it, then follow it."`: its first prompt is its start argument, one unfocused tab each, labelled `review-<n>`, and nothing is typed into a shell. While it runs, keep its tab id, `.result.agent.tab_id` of `herdr agent get <pane-id>`. Exit 1 or 2: as for the build agent above. `<agent>` follows your kind from `herdr agent get "$HERDR_PANE_ID"` at `.result.agent.agent`: **claude** `claude --model sonnet`, **codex** `sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox` (plus `-m <sonnet's model>` when mapped), **pi** `pi --model <sonnet's model>` when mapped, else `pi --provider "$PI_PROVIDER" --model "$PI_MODEL"` (both non-empty), **omp** `omp` (plus `--model <sonnet's model>` when mapped; mapped means the dev-loop file's `<kind>-models:` line gives `sonnet` a model, as the skill says); any other kind, or pi with neither, uses your harness's own subagent tool (the Agent tool in Claude Code, `spawn_agent` in Codex) with the same briefs. After the claude command: At mode `auto` or `yolo`, put the prefix of **Claude at auto or yolo** in `README.md` in front of it.

Then `herdr agent wait <pane-id> --until done --timeout 600000`, and read the final report with `herdr pane read <pane-id> --source recent --lines 100`. Once a reviewer's whole report is read, close its tab with `herdr tab close <tab-id>` (only a tab you started; one that is blocked or stopped with no report stays open: tell the human). Outside herdr: Agent-tool fan-out (or the harness's own subagent tool, e.g. Codex `spawn_agent`) with the same briefs.

## A command for the person

Not proven live.

- **Start:** `python3 <plugin>/multiplexers/harness.py herdr-start "$HERDR_WORKSPACE_ID" <folder> <name> -- sh -c 'trap : INT; <command>; echo "exit=$?"'`. The `trap` keeps the `exit=` line after ctrl+c. The command is the pane's own program in a new tab labelled `<name>`, and nothing is typed. It prints the pane id. Exit 1: nothing was made, a failed Start. Exit 2: the tab may exist, so look with `herdr pane list --workspace "$HERDR_WORKSPACE_ID"` and never start again on a guess; with no such tab it is a failed Start.
- **Link:** when `~/.forge/person-terminal` has a line `herdr <address>`: that address, with nothing added. It opens herdr, and the person picks the tab `<name>`. Else none.
- **Read:** `herdr pane read <pane-id> --source recent --lines 40`: the output, then `exit=<code>` at the end of a line. Without it the command still waits.
- **End:** `herdr pane close <pane-id>`. Only this pane.
