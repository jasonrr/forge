# Multiplexers

An adapter file holds everything one terminal multiplexer needs, so the skills name none of its commands. Each has the same headings. **Detect** is the test for "this session is in this multiplexer". **Open work** has **Checkout**, which makes a checkout of a new branch, and **Agent**, which starts an agent of a given kind in it with a first prompt. **Return address** is what a dispatcher puts in a child's brief so the child can send its one report line. **Close** holds the commands that close a space, after the skill's gates passed. **One check** is the single look at a child whose report never came. **Reviewers**, optional, is how review-branch runs reviewers a person can watch; a file without it means reviewers run as the harness's own subagents. **Track**, optional, tells the multiplexer which worktree a session moved into, when the multiplexer cannot see the move; a file without it means there is nothing to do.

## Detect

Relay-owned sessions use the relay. Otherwise, if the human explicitly selects an existing tmux server for a shared-server Codex dispatcher, follow the verified conversation and explicit server checks in the tmux adapter below before choosing it. Do not infer this selection from inherited context. In all other cases, before the list below, run `python3 <plugin>/multiplexers/tmux.py detect <agent-kind> <agent-pid>` when tmux variables are present. A successful proof selects tmux. A claude, codex, pi or omp dispatcher in verified tmux may dispatch only a pair that the pair check in the tmux file passes. If tmux variables are present and tmux ownership cannot be proved, work in this session; inherited outer multiplexer variables do not prove ownership.

1. `[ -n "$HC_TERMINAL_ID" ]` → the Herdr desktop app, `multiplexers/herdr-app.md`. This wins even when `HERDR_ENV` is also set. When `herdr-app status >/dev/null 2>&1` fails (a connected machine with no Herdr window) the multiplexer is still the Herdr desktop app, but it has **no window**: a skill then opens and closes nothing and works in this session.
2. `[ "$HERDR_ENV" = 1 ]` → herdr, `multiplexers/herdr.md`.
3. `[ -n "$ORCA_TERMINAL_HANDLE" ]` → Orca, `multiplexers/orca.md`. It has a window when `orca status --json` exits 0.
4. `[ -n "$MUSTER_RELAY" ]` → the ACP relay, `multiplexers/relay.md`. It has no window.
5. Verified tmux → `multiplexers/tmux.md`.
6. Otherwise: none. The skill's plain branch applies.

To add a multiplexer: add its file with the same headings, add its line to Detect above, and add its name to `ADAPTERS` in `hooks/multiplexers.test.sh`.
