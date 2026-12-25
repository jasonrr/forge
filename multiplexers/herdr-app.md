# Herdr desktop app

## Detect

`[ -n "$HC_TERMINAL_ID" ]` → the Herdr desktop app, `multiplexers/herdr-app.md`. This wins even when `HERDR_ENV` is also set. When `herdr-app status >/dev/null 2>&1` fails (a connected machine with no Herdr window) the multiplexer is still the Herdr desktop app, but it has **no window**: a skill then opens and closes nothing and works in this session.

## Open work

### Checkout

The caller gives the path; `ROOT` is the main checkout, set by the skill.

Main checkout: `ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`. The app has no worktree command: git makes the checkout. Run `git -C "$ROOT" fetch origin main` and `git -C "$ROOT" worktree add <path> --no-track -b <type>/<slug> origin/main`. If the path or branch already exists, stop and ask the human — never reuse or delete it.

From /forge:start: its own **Create** step already made the checkout at its own path; skip this heading.

From a skill that is already in the track's worktree: the checkout exists, so skip this heading. `<path>` under **Agent** is that worktree.

### Agent

`claude-code` is the kind the skills call claude.

Your kind: `hc ls --json | jq -r --arg t "$HC_TERMINAL_ID" '.terminals[] | select(.address==$t) | .agent'`. Model comes from the build-model answer. The pi, codex or omp line is the dev-loop file's `<kind>-models:` line, as the skill says. **claude-code** → argv `["claude","--model","<chosen-build-model>"]`; **pi** → `["pi","--model","<build model>"]` when the pi line maps the build-model answer, else `["pi","--provider","<PI_PROVIDER>","--model","<PI_MODEL>"]`, both non-empty; **codex** → `["codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox"]` with `"sh","<plugin>/multiplexers/codex-start.sh"` put in front of it, and `"--"` and the first prompt as its last two elements. The start helper gives Codex an app-server of its own, a child of the Codex in its terminal, so forge, Home and a worker's report reach it with nothing typed. The helper removes `--no-daemon` (Codex refuses it with `--remote`), and hc's rule still holds: the Codex's commands run under its own app-server, inside the hc terminal's process tree. The bypass turns off Codex's own sandbox, which blocks `gh` and commits in a worktree. Codex gets `"-m","<build model>"` after `--dangerously-bypass-approvals-and-sandbox` when the codex line maps the build-model answer, else it takes its model from its own config; **omp** → `["omp","--model","<build model>"]` when the omp line maps the build-model answer, else `["omp"]`. `<build model>` is the model the line gives the build-model answer; **any other kind** → do not dispatch; say why and offer Inline. After the claude-code argv: At mode `auto` or `yolo`, put the prefix of **Claude at auto or yolo** in `README.md` in front of it.

Write the brief to `<path>/.forge-brief.md`, with the return address and the report rules from **Return address** below. For every kind, the argv JSON ends with `"--","Read .forge-brief.md in this folder, delete it, then follow it."`, the first prompt, which the agent takes as its start argument, and the command is `herdr-app do space.new --name "<title>" --folder "<path>" --argv '<argv-json>'`, with no `--task`. Nothing is typed to it. It prints `{"space":…,"tab":…,"terminal":…}`; keep `space` and `terminal`.

From /forge:start (a short first prompt, no brief file, no model; `$P` is the skill's checkout path, and for a kind not listed the skill continues in this session): put the task in a variable with a quoted heredoc — `TASK=$(cat <<'EOF'` / `<start> <what you were given, verbatim, less any flag you dropped>` / `EOF` / `)` — then make the argv with the task last, after `"--"`, with jq, and run `herdr-app do space.new --folder "$P" --argv "$ARGV"`, with no `--task`. The argv is your own CLI, no model flag: your kind from `hc ls --json | jq -r --arg t "$HC_TERMINAL_ID" '.terminals[] | select(.address==$t) | .agent'` → **claude-code** `ARGV=$(jq -cn --arg t "$TASK" '["claude","--",$t]')`, **pi** `ARGV=$(jq -cn --arg p "<PI_PROVIDER>" --arg m "<PI_MODEL>" --arg t "$TASK" '["pi","--provider",$p,"--model",$m,"--",$t]')` (substituting the env values, both non-empty), **codex** → `ARGV=$(jq -cn --arg s "<plugin>/multiplexers/codex-start.sh" --arg t "$TASK" '["sh",$s,"codex","--no-daemon","--dangerously-bypass-approvals-and-sandbox","--",$t]')`. That is Codex's own sandbox off, as the Start work button gives it, and the task as its start argument, **omp** `ARGV=$(jq -cn --arg t "$TASK" '["omp","--",$t]')`, anything else: do not dispatch. After the claude-code argv: At mode `auto` or `yolo`, put the prefix of **Claude at auto or yolo** in `README.md` in front of it.

For the dispatch log: the space id and the terminal.

## Return address

**When you (the dispatcher) are claude, pi or omp:** call your `forge_return_address` tool and put its JSON in the brief as the return address. The child reports with `python3 <plugin>/multiplexers/harness.py report '<address-json>' "<report line>"` and never types into your terminal. Put these rules in the brief too: exit 2 means the outcome is uncertain, so tell the human and never send again; `report not sent` means the line has the wrong shape, so correct it and run the command again; any other failure means refused, so tell the human. In Claude Code the tool's full name is `mcp__forge__forge_return_address`. If you have no such tool (a forge plugin from before this change, or a session outside a multiplexer), do not dispatch: work in this session and say why.

**When you (the dispatcher) are codex:** run `python3 <plugin>/multiplexers/harness.py address codex` in your shell tool, and put the JSON it prints in the brief as the return address. The child reports with the same `harness.py report` command and the same rules as above. The report reaches you through your own app-server (`codex queue`), with nothing typed. This works only for a Codex that the start helper started (`<plugin>/multiplexers/codex-start.sh`, as **Agent** starts every Codex). When the command exits 1, it prints `address refused: <reason>`. The usual cause is a Codex that neither the start helper nor the engine started, with no app-server of its own, or a Codex whose screen has ended. Then do not dispatch: work in this session, and tell the human the reason and that a Codex started with the helper can dispatch.

Same rules for every dispatcher: the report is sent once, last; you never `hc wait` on the child or `hc read` its screen.

## Close

### A space you opened

Recompute `ROOT` first (`ROOT=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`). The check is `git -C <checkout> status --porcelain` empty, and `git -C <checkout> log origin/<type>/<slug>..HEAD` exits 0 with empty output — an error such as a missing remote branch is a fail, not a pass. Only then `herdr-app do space.close --id <space-id> --confirmed true`, using the space id from your `.claude/dispatch-log.md` line — it ends every terminal in that space, so if the human opened others there, ask first. Then `git -C "$ROOT" worktree remove "$ROOT/.claude/worktrees/<slug>"` (never `--force`), and `git -C "$ROOT" branch -d <type>/<slug>` once merged — if `-d` refuses (e.g. a squash merge), leave the branch and say so; never `-D`. Close before remove so no agent is still running in the checkout; the path is the handle, so nothing orphans.

### The space you are in

The space you are in is this worktree's; `cd "$ROOT"` first, then `git -C "$ROOT" worktree remove "$WT"` (never `--force`; if it refuses, say why and stop — steps 1 and 2 should have made it clean). On a connected machine without a Herdr window (`$HC_TERMINAL_ID` set but `herdr-app status >/dev/null 2>&1` fails), skip the close: give the skill's closing line, then tell the person to close this space from their Herdr window. Otherwise run `herdr-app do space.close --id "$(herdr-app ls | jq -r --arg t "$HC_TERMINAL_ID" --arg wt "$WT" '.spaces[] | select(.folder == $wt and any(.tabs[].terminals[]; .terminal == $t)) | .id')" --confirmed true` as your **last** command (it ends this terminal); if it prints nothing (you are in a space that is not this worktree's), skip the close and say so. Verified 2026-11-02: `hc ls --json` terminals carry no space field; `herdr-app ls` is JSON whose `spaces[].tabs[].terminals[].terminal` is the address, and that jq prints exactly one id.

## One check

`hc get <terminal>` plus `hc read --lines 40 <terminal>`, once — then tell the human what you saw. A plain shell at that terminal means the build *agent* is gone (most likely a reboot: the app brings terminals back as shells, not as the agent). The work is not: the worktree, its commits, and any uncommitted changes are still on disk. Tell the human, and give the human the line that resumes it, for them to type in that shell themselves: `claude --continue` for Claude, `codex --no-daemon --dangerously-bypass-approvals-and-sandbox resume --last` for Codex (a Codex resumed so has no app-server of its own), `pi --continue` for pi, `omp --continue` for omp (the shell's folder is the worktree, so it picks up that session; the original report-back instruction is in it). Never type it into the terminal yourself.

## Reviewers

In the Herdr desktop app (`$HC_TERMINAL_ID` set — this wins over `HERDR_ENV`), run reviewers as hc terminals the human can watch. `TREE=$(git rev-parse --show-toplevel)` (the PR branch's checkout — never the main checkout). `SPACE=$(hc get "$HC_TERMINAL_ID" --json | jq -r '.labels["herdr.space"] // empty')`. Number the reviewers 1..N and name each `rv-<you>-r<round>-<n>` (`<you>` = your `$HC_TERMINAL_ID`, e.g. `rv-t5-r1-2`) — names are unique across all live terminals, so this keeps parallel builds and later rounds apart. For each, write its brief to `$TREE/.review-<n>.md`, ending with: "Finish your last message with the line END OF REVIEW on its own line." Reviewers run in the same agent you are: your kind is `hc ls --json | jq -r --arg t "$HC_TERMINAL_ID" '.terminals[] | select(.address==$t) | .agent'`, and `<agent>` is **claude-code** `claude --model sonnet`, **codex** `sh <plugin>/multiplexers/codex-start.sh codex --no-daemon --dangerously-bypass-approvals-and-sandbox`, then `-m <sonnet's model>` when the codex line maps `sonnet`, then `--` last, so the reviewer's prompt follows it; **pi** `pi --model <sonnet's model>` when the pi line maps `sonnet`, else `pi --provider "$PI_PROVIDER" --model "$PI_MODEL"` (both non-empty); **omp** `omp --model <sonnet's model>` when the omp line maps `sonnet`, else `omp`. The pi, codex or omp line is the dev-loop file's `<kind>-models:` line, as the skill says. Any other kind, or pi with neither a mapped `sonnet` nor both values: start no terminals; use your harness's own subagent tool (the Agent tool in Claude Code, `spawn_agent` in Codex) with the same briefs. After the claude-code command: At mode `auto` or `yolo`, put the prefix of **Claude at auto or yolo** in `README.md` in front of it. Start it: `hc run --bg --no-notify --name <name> --cwd "$TREE" --label herdr.space="$SPACE" -- <agent> "Read .review-<n>.md in this folder, delete it, then follow it."` (`--no-notify` keeps the parent link `hc wait --children` needs, but stops hc typing notes into you) — drop the `--label` when `SPACE` is empty (the reviewer runs hidden; still fine). If `hc run` fails, stop and tell the human; never kill or reuse a terminal you did not start. Then `hc wait --children all --timeout 100` (under the Bash tool's 120 s default); on reason `timeout` or `message`, wait again; after 6 timeouts with a reviewer still working, `hc read` it and tell the human. If a reviewer is `blocked` (a dialog), `hc read <name>` and tell the human — don't answer it for them; wait again once it is unblocked. Read each report with `hc read --lines 400 <name>`; it counts only if a line, after trimming leading spaces and any bullet mark, is exactly END OF REVIEW and the start of the report is there (raise `--lines` if not). A reviewer that stopped without it is re-dispatched: `hc kill <name>` and `hc rm <name>` first (the name stays taken until then), then run it again. Then `hc kill <name>` and `hc rm <name>` for each.

## Track

Herdr keeps the terminal's first folder. After moving this session into a worktree, bind its canonical path to the current foreground process. Set both labels together.

```bash
forge_track_owner() {
  local current="$1" foreground="$2" parent command server=0
  for depth in 1 2 3 4 5; do
    [ "$current" = "$foreground" ] && return 0
    read -r parent command <<<"$(ps -o ppid= -o comm= -p "$current")"
    case "${command##*/}" in
      sh|bash|zsh|dash|fish) current="$parent" ;;
      codex)  # a Codex that codex-start.sh or the engine started runs its tools under its own app-server: pass that one hop
        [ "$server" = 0 ] && ps -ww -o args= -p "$current" | grep -Eqx '([^ ]*/)?codex app-server (-c .* )?--listen unix:///tmp/(fcx\.[A-Za-z0-9]+/s|muster-[0-9]+-[0-9a-f]{8}/codex-[0-9a-f]{16}\.sock)' || return 1
        server=1 current="$parent" ;;
      *) return 1 ;;
    esac
    [ -n "$current" ] && [ "$current" -gt 1 ] || return 1
  done
  [ "$current" = "$foreground" ]
}
tree=$(git rev-parse --show-toplevel) &&
tree=$(cd "$tree" && pwd -P) &&
pid=$(hc get "$HC_TERMINAL_ID" --json | jq -er '.foreground.pid | select(type == "number" and . > 1 and . == floor)') &&
forge_track_owner "$$" "$pid" &&
started=$(LC_ALL=C TZ=UTC0 ps -o lstart= -p "$pid" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//') &&
[ -n "$started" ] &&
owner=$(jq -cn --arg path "$tree" --argjson pid "$pid" --arg started "$started" '$ARGS.named') &&
hc label "$HC_TERMINAL_ID" "forge.track=$tree" "forge.track-owner=$owner"
```

**Explicit return (the clearing line in the skills).** Run the same block, replacing the first `tree` assignment with `common=$(git rev-parse --path-format=absolute --git-common-dir) && ROOT=$(dirname "$common") && tree="$ROOT" &&`. The main checkout binding releases the linked worktree, even when Herdr still reports it as the terminal's first folder.

Home and the hook require the path, PID and process start time to agree. Run the Track step again for an older label without owner proof. A shell visit leaves the binding in place. Manual label removal restores Herdr's first-folder fallback.

## A command for the person

- **Start:** `hc run --bg --no-notify --outlive-parent --name <name> --cwd <folder> -- sh -c '<command>'`. With no window (`herdr-app status` fails) it still starts: the person reaches it with the link, or with `hc attach <name>` in a terminal of their own, so say that in the question.
- **Link:** when `~/.forge/person-terminal` has a line `herdr-app <address>`: that address, then `?arg=<name>`. Else none.
- **Read:** `hc get <name> --json`: `.state` is `finished` and `.exit_code` is the code once it ended; `live` means it still waits. Then `hc read --lines 40 <name>`.
- **End:** `hc rm <name>` once it is finished. On Stop, `hc kill <name>` first.
