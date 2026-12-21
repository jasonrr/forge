# Multiplexers

An adapter file holds everything one terminal multiplexer needs, so the skills name none of its commands. Each has the same headings. **Detect** is the test for "this session is in this multiplexer". **Open work** has **Checkout**, which makes a checkout of a new branch, and **Agent**, which starts an agent of a given kind in it with a first prompt. **Return address** is what a dispatcher puts in a child's brief so the child can send its one report line. **Close** holds the commands that close a space, after the skill's gates passed. **One check** is the single look at a child whose report never came. **Reviewers**, optional, is how review-branch runs reviewers a person can watch; a file without it means reviewers run as the harness's own subagents. **Track**, optional, tells the multiplexer which worktree a session moved into, when the multiplexer cannot see the move; a file without it means there is nothing to do.

## How a skill uses an adapter

```mermaid
flowchart LR
  S[Skill in a session] --> D[Detect]
  D --> A[Adapter file]
  A --> M[Multiplexer commands]
  M --> W[Worktree and agent<br/>in a new pane]
  W --> H[harness.py report]
  H --> I[Dispatcher inbox]
```

A skill that dispatches work (plan, start, brainstorm, debug, pause, review-branch) reads this file and does **Detect**. Detect names the multiplexer the session is in, or none, and that multiplexer's adapter file. The skill then runs that file's commands to make a checkout and start an agent in a new pane. The skill puts a return address in the child's brief. When the child is done it runs `harness.py report` with that address and one report line, and the line reaches the dispatcher's inbox, or the dispatcher's own app-server for a Codex, with nothing typed into its terminal.

## Adapters

The table is a summary. `## Detect` below holds the order of precedence.

| Multiplexer | File | Detected by | Has a window |
|---|---|---|---|
| Herdr desktop app | `multiplexers/herdr-app.md` | `$HC_TERMINAL_ID` is set | Not when `herdr-app status` fails; a skill then opens and closes nothing |
| herdr | `multiplexers/herdr.md` | `$HERDR_ENV` is `1` | Its Detect does not test |
| Orca | `multiplexers/orca.md` | `$ORCA_TERMINAL_HANDLE` is set | When `orca status --json` exits 0 |
| ACP relay | `multiplexers/relay.md` | `$MUSTER_RELAY` is set | No |
| tmux | `multiplexers/tmux.md` | `multiplexers/tmux.py detect` proves ownership | Its Detect does not test |

## Helpers

- `multiplexers/harness.py`: `address` prints a return address for a dispatcher, `validate` checks one, `report` sends one report line to it, `herdr-start` starts an agent in a new herdr tab without typing.
- `multiplexers/codex-start.sh`: starts Codex with an app-server of its own in the same pane, so a report reaches it without typed input.
- `multiplexers/tmux.py`: tmux ownership proof (`detect`, `select-server`), the dispatcher and worker pair check (`pair`), worker launch, Codex address and report, and `close`.
- `multiplexers/tmux-settlement.mjs`: reads a shared Codex app-server and refuses unless the worker's checkout has no active thread; `tmux.py codex-settled` runs it before a worker's pane or checkout is removed.
- `multiplexers/pairs_live.py`: live test that runs one worker and dispatcher pair on a private tmux server and records the evidence.

## Detect

Relay-owned sessions use the relay. Otherwise, if the human explicitly selects an existing tmux server for a shared-server Codex dispatcher, follow the verified conversation and explicit server checks in the tmux adapter below before choosing it. Do not infer this selection from inherited context. In all other cases, before the list below, run `python3 <plugin>/multiplexers/tmux.py detect <agent-kind> <agent-pid>` when tmux variables are present. A successful proof selects tmux. A claude, codex, pi or omp dispatcher in verified tmux may dispatch only a pair that the pair check in the tmux file passes. If tmux variables are present and tmux ownership cannot be proved, work in this session; inherited outer multiplexer variables do not prove ownership.

1. `[ -n "$HC_TERMINAL_ID" ]` → the Herdr desktop app, `multiplexers/herdr-app.md`. This wins even when `HERDR_ENV` is also set. When `herdr-app status >/dev/null 2>&1` fails (a connected machine with no Herdr window) the multiplexer is still the Herdr desktop app, but it has **no window**: a skill then opens and closes nothing and works in this session.
2. `[ "$HERDR_ENV" = 1 ]` → herdr, `multiplexers/herdr.md`.
3. `[ -n "$ORCA_TERMINAL_HANDLE" ]` → Orca, `multiplexers/orca.md`. It has a window when `orca status --json` exits 0.
4. `[ -n "$MUSTER_RELAY" ]` → the ACP relay, `multiplexers/relay.md`. It has no window.
5. Verified tmux → `multiplexers/tmux.md`.
6. Otherwise: none. The skill's plain branch applies.

To add a multiplexer: add its file with the same headings, add its line to Detect above, and add its name to `ADAPTERS` in `hooks/multiplexers.test.sh`.
