# Orca

Checked against Orca CLI 1.4.272 on 2026-12-02. Orca starts the agent itself: this file passes a kind and holds no command line for any agent.

## Detect

`[ -n "$ORCA_TERMINAL_HANDLE" ]`: Orca sets it in every terminal it opens, and it is this session's own handle. An agent Orca runs as a chat has no handle: that session has no multiplexer. No window: `orca status --json >/dev/null 2>&1` fails.

## Open work

### Checkout

Orca picks the path. `ROOT` is the main checkout. The repository must be one Orca knows: `orca repo show --repo "path:$ROOT" --json` exits 0. If it does not, do not add it: say so and work in this session.

    orca worktree create --repo "path:$ROOT" --name <slug> --branch <branch> --base-branch origin/main --setup inherit --json

The checkout is `.result.worktree.path`. Start no agent here: the skill may have files to move in first. If the command fails because the branch or the name exists, stop and ask the human; never reuse or remove it.

### Agent

Your kind is the agent you are: `claude`, `codex`, `pi` or `omp`. It must be an `id` in `orca agent installed --json` (`.result.agents[].id`); any other kind: do not dispatch, say why and offer to work in this session. Write the first prompt (the brief) to `<checkout>/.forge-brief.md`, then:

    orca agent launch --agent <kind> --worktree "path:<checkout>" --surface terminal --prompt "Read .forge-brief.md in this folder, delete it, then follow it." --json

`--surface terminal` is needed: an agent Orca opens as a chat has no handle and cannot send its report. For `claude` with a model word from the skill, add `--model <word>` (`haiku` was accepted on 2026-12-02); for another kind, or with no model, add nothing. If the launch is refused for the model, say what Orca said and offer to work in this session. A short first prompt with no backtick, quote or dollar sign may go in `--prompt` directly. The child's handle is `.result.outcome.handle`. If the reply is an error with `operationId`, run the same command again with `--retry-launch <operationId>`, once; never start a second launch. For the dispatch log: the checkout path, the branch and the child's handle.

From /forge:start: the same two steps with the skill's `<branch>`. When that branch already exists (a shelved track), do not dispatch.

## Return address

Your address is your `$ORCA_TERMINAL_HANDLE`. Put this block in the brief with it filled in:

    Report back when you finish, on every exit path — done, blocked awaiting the operator,
    stopped by a stop condition, or abandoned. Your last action is:
    orca orchestration send --to <dispatcher-handle> --subject "<slug>" --body "<report line>" --json
    If it fails, do only what its message says, once, then tell the human the report could not be delivered. Never type into the dispatcher's terminal instead.

The report reaches you as a line Orca types: "You have 1 orchestration message. Run orca orchestration check." Run that command to read it. The warning that the address "is a live terminal-only mailbox" is expected.

## Close

### A space you opened

    orca worktree rm --worktree "path:<checkout>" --json

It ends the terminals in that checkout and keeps the branch. `ROOT` is the main checkout (`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`) and `<branch>` is in your dispatch-log line. Run it with your shell tool's timeout set to 300 seconds. On `worktree_removal_in_progress`, run `orca worktree show --worktree "path:<checkout>" --json` once and tell the human what it shows; do not run `rm` again and never pass `--force`. Then `git -C "$ROOT" branch -d <branch>` once merged; if `-d` refuses, leave the branch and say so.

### The space you are in

`orca worktree rm` refuses the workspace it is run from by `current`, and removing it by path ends this terminal. Run `cd "$ROOT"`, give the human your last line first, then `orca worktree rm --worktree "path:$WT" --json` as your last command.

## One check

`orca terminal read --terminal <child-handle> --screen --json` once (`.result.terminal.tail` is the screen's lines), then tell the human what you saw. Never send it input.
