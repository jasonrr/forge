# Orca

Checked against Orca CLI 1.4.272 on 2026-12-02: an agent in an Orca terminal followed this file to open a checkout, start a child, get its report and look at it once. Close was checked by hand on 1.4.287 the same day (all but "The space you are in"). Orca starts claude, pi and omp itself: this file passes their kind. A Codex starts with forge's start helper (**Agent**), because Orca's own launch gives it no app-server of its own.

## Detect

`[ -n "$ORCA_TERMINAL_HANDLE" ]`: Orca sets it in every terminal it opens, and it is this session's own handle. An agent Orca runs as a chat has no handle: that session has no multiplexer. It has no window when `orca status --json >/dev/null 2>&1` fails; run that test too.

## Open work

### Checkout

Orca picks the path. `ROOT` is the main checkout (`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`). The repository must be one Orca knows: `orca repo show --repo "path:$ROOT" --json` exits 0. If it does not, do not add it: say so and work in this session.

The branch must be free, because Orca gives a taken name a number suffix and does not stop: `git -C "$ROOT" show-ref --verify --quiet refs/heads/<branch>` must exit 1 and `git -C "$ROOT" ls-remote --exit-code --heads origin refs/heads/<branch>` must exit 2. If either exits 0, make nothing: stop and ask the human (from /forge:start, see below). Then `git -C "$ROOT" fetch origin main`, and:

    orca worktree create --repo "path:$ROOT" --name <slug> --branch <branch> --base-branch origin/main --setup inherit --json

The checkout is `.result.worktree.path`. Start no agent here: the skill may have files to move in first. `.result.worktree.branch` must be `refs/heads/<branch>`; if it is another name, or the command fails, stop and tell the human what Orca made; never reuse or remove it.

From /forge:start: when the skill's `<branch>` is not free (a paused track, or a taken name), do not dispatch: the skill makes the checkout with its own **Create** step and continues in this session. Otherwise the command above with the skill's `<branch>`.

From a skill that is already in the track's worktree: the checkout exists, so make none; `<checkout>` under **Agent** is that worktree. Not proven live for a worktree that git made and Orca did not: if the launch under **Agent** is refused, do not launch again: tell the skill what Orca said, and the skill builds in this session.

### Agent

Your kind is the agent you are: `claude`, `codex`, `pi` or `omp`. It must be an `id` in `orca agent installed --json` (`.result.agents[].id`); any other kind: do not dispatch, say why and offer to work in this session. A `codex` start is the one below, not `orca agent launch`, and so is a Claude at `auto` or `yolo` (**Claude at auto or yolo** in `README.md`). For pi, omp or a Claude at `ask`, write the first prompt (the brief) to `<checkout>/.forge-brief.md`, then:

    orca agent launch --agent <kind> --worktree "path:<checkout>" --surface terminal --prompt "Read .forge-brief.md in this folder, delete it, then follow it." --json

`--surface terminal` is needed: an agent Orca opens as a chat has no handle and cannot send its report. The resolved model is the skill's chosen model name for Claude and the value mapped to that name by the dev-loop file's `<kind>-models:` line for Codex, pi or omp, as the skill says. With a resolved model, add `--model <resolved-model>` for claude, pi or omp; for pi use the provider/id from the mapping, as listed by `orca agent models --agent pi --worktree "path:<checkout>" --json`. With no selection (or no mapped value for Codex, pi or omp), there is no resolved model; with no resolved model, omit `--model` and use the agent's own default. If the launch is refused for the model, say what Orca said and offer to work in this session; never launch without the selected model as a fallback. A short first prompt with no backtick, quote or dollar sign may go in `--prompt` directly. The child's handle is `.result.outcome.handle`. If the reply is an error with `operationId`, run the same command again with the same model (if selected) and `--retry-launch <operationId>`, once; never start a second launch. For the skill's dispatch log: the checkout path, the branch and the child's handle. Orca starts the agent in the permission mode the human set in Orca for new agents.

If the launch fails after the checkout exists, the checkout stays: tell the human its path and offer to go on there in this session.

From /forge:start: the same command, with the skill's first prompt and no model.

**Claude at `auto` or `yolo`:** `orca agent launch` takes no environment and no agent arguments (`--help`, Orca 1.4.316), so write the brief to `<checkout>/.forge-brief.md`, then:

    orca terminal create --worktree "path:<checkout>" --command 'env FORGE_NEVER_ASK=1 claude --permission-mode auto -- "Read .forge-brief.md in this folder, delete it, then follow it."' --json

With a resolved model, add `--model <resolved-model>` after `--permission-mode auto`, before `--`; with none, Claude uses its own default. The child's handle is `.result.terminal.handle`. Orca types this one start line into the new terminal's shell, and nothing else is typed. Orca's setting for new agents does not apply to this start, so the line itself gives Claude its permission mode: `--permission-mode auto` wins over the `defaultMode` of the person's own Claude settings. Never leave it out: in mode `default` or `acceptEdits` Claude asks for ordinary work, and forge's hook does not deny there. Where Claude cannot use auto mode (`disableAutoMode` in its settings), it starts in its asking mode and can still stop at a dialog. If the command fails, do not run it again: tell the human what Orca said. From /forge:start: as the codex paragraph below does with `.forge-start.txt`, with no model.

**codex:** write the brief to `<checkout>/.forge-brief.md`, then:

    orca terminal create --worktree "path:<checkout>" --command 'sh "<plugin>/multiplexers/codex-start.sh" codex --dangerously-bypass-approvals-and-sandbox -- "Read .forge-brief.md in this folder, delete it, then follow it."' --json

With a resolved model, add `-m <resolved-model>` after the bypass flag, before `--`; with none, Codex uses its own default. The child's handle is `.result.terminal.handle`. Orca types this one start line into the new terminal's shell: Orca has no start by argument list, and nothing else is typed. The bypass turns off Codex's own sandbox, as in the other multiplexers; Orca's setting for new agents does not apply to this start. If the command fails, do not run it again: tell the human what Orca said.

From /forge:start, for codex: write the start line to `<checkout>/.forge-start.txt`, and use `"$(cat .forge-start.txt)"` in place of the quoted prompt, after the same `--`. Once `orca terminal read --terminal <handle> --screen --json` shows the Codex screen, remove `<checkout>/.forge-start.txt`.

## Return address

**When you (the dispatcher) are claude, pi or omp:** call your `forge_return_address` tool and put its JSON in the brief as the return address. The child reports with `python3 <plugin>/multiplexers/harness.py report '<address-json>' "<report line>"` and never types into your terminal. Put these rules in the brief too: exit 2 means the outcome is uncertain, so tell the human and never send again; `report not sent` means the line has the wrong shape, so correct it and run the command again; any other failure means refused, so tell the human. In Claude Code the tool's full name is `mcp__forge__forge_return_address`. If you have no such tool (a forge plugin from before this change, or a session outside a multiplexer), do not dispatch: work in this session and say why.

**When you (the dispatcher) are codex:** run `python3 <plugin>/multiplexers/harness.py address codex` in your shell tool, and put the JSON it prints in the brief as the return address. The child reports with the same `harness.py report` command and the same rules as above. The report reaches you through your own app-server (`codex queue`), with nothing typed. This works only for a Codex that the start helper started (`<plugin>/multiplexers/codex-start.sh`, as **Agent** starts every Codex). When the command exits 1, it prints `address refused: <reason>`. The usual cause is a Codex that neither the start helper nor the engine started, with no app-server of its own, or a Codex whose screen has ended. Then do not dispatch: work in this session, and tell the human the reason and that a Codex started with the helper can dispatch.

## Close

### A space you opened

`ROOT` is the main checkout (`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`); the checkout and `<branch>` are in your dispatch-log line.

    orca worktree rm --worktree "path:<checkout>" --json

Orca's own removal: it ends every terminal in that checkout, removes the checkout and keeps the branch (checked on 2026-12-02, CLI and app 1.4.287). So if the human opened other terminals there, ask first. Never `--force`: if it refuses (`Failed to delete worktree … ?? <file>`: a changed or untracked file), say why and stop. Then `git -C "$ROOT" branch -d <branch>` once the pull request is merged; if `-d` refuses, leave the branch and say so. If the command does not finish, the CLI is newer than the running app (`orca --version` against `.result.runtime.appVersion` of `orca status --json`; seen with 1.4.272 against 1.4.259): stop it, tell the human to restart Orca, and remove nothing another way.

### The space you are in

Not proven live. Run `cd "$ROOT"` and give the human your last line. Then run `orca worktree rm --worktree "path:$WT" --json` as your last command (never `--force`): it ends this terminal with the checkout. If it refuses, say why and stop. With no window, tell the person to remove this workspace in Orca.

## One check

`orca terminal read --terminal <child-handle> --screen --json` once (`.result.terminal.tail` is the screen's lines), then tell the human what you saw. Never send it input.

## Track

After moving into a worktree, resolve `../../hooks/tracking.sh` relative to this skill's `SKILL.md` to an absolute path. From the chosen checkout, run that absolute script path with bash. If muster is installed, use `--bind` when it succeeds, otherwise use `--release`. Run `muster track <mode> --multiplexer orca --pane "$ORCA_TERMINAL_HANDLE" --agent <your-agent-kind> --reporter "$$" --cwd "$(git rev-parse --show-toplevel)"`. Use `claude`, `codex`, `pi`, or `omp` for your agent kind. If muster is absent, continue without binding. If the command fails, tell the person which checkout could not be bound or released and stop the move.

On explicit return, from the main checkout verify `git rev-parse --absolute-git-dir` equals `git rev-parse --path-format=absolute --git-common-dir`, then set `ROOT=$(git rev-parse --show-toplevel)`. If the check fails, stop and tell the person. Run the same reader from `"$ROOT"` and select `--bind` or `--release` as above, using `--cwd "$ROOT"`. If the command fails, tell the person why. A shell visit does not move the binding.

## A command for the person

Not proven live. There is no Link line: the person finishes the command in the Orca app, in the terminal titled `<name>`.

**Start:**

    orca terminal create --worktree "path:<folder>" --title <name> --command "sh -c 'trap : INT; <command>; echo exit=\$?'" --json

`<folder>` must be a checkout that Orca knows: for a command in another folder, give your own checkout and put the `cd` in the command. The handle is `.result.terminal.handle`. Orca types this one line into the new terminal's own shell, which is no agent's, and nothing else is typed. The `trap` keeps the `exit=` line after ctrl+c.

- **Read:** `orca terminal read --terminal <handle> --screen --json`: `.result.terminal.tail` is the screen's lines, with `exit=<code>` at the end of a line once it ended. Without it the command still waits.
- **End:** `orca terminal close --terminal <handle> --json`.
