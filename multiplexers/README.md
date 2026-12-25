# Multiplexers

An adapter file holds everything one terminal multiplexer needs, so the skills name none of its commands. Each has the same headings. **Detect** is the test for "this session is in this multiplexer". **Open work** has **Checkout**, which makes a checkout of a new branch, and **Agent**, which starts an agent of a given kind in it with a first prompt. **Return address** is what a dispatcher puts in a child's brief so the child can send its one report line. **Close** holds the commands that close a space, after the skill's gates passed. **One check** is the single look at a child whose report never came. **Reviewers**, optional, is how review-branch runs reviewers a person can watch; a file without it means reviewers run as the harness's own subagents. **Track**, optional, tells the multiplexer which worktree a session moved into, when the multiplexer cannot see the move; a file without it means there is nothing to do. **A command for the person** holds the lines that start a command which needs a person at a terminal (a password, a login) in a terminal of its own, link to it, read its result and end it; the steps are in `skills/terminal/SKILL.md`.

## How a skill uses an adapter

```mermaid
flowchart LR
  skill[Skill in<br/>a session]
  adapter[Adapter file]
  commands[Multiplexer<br/>commands]
  child[Child agent<br/>in a new pane]
  skill -->|Detect| adapter
  adapter --> commands
  commands --> child
  child -->|harness.py report| skill
```

The diagram shows a dispatch. A skill reads this file and does **Detect**, which names the multiplexer the session is in, or none. It then runs the sections of that multiplexer's adapter file that it needs. `plan` and `start` use **Open work** to make a worktree and start a child agent in a new pane. `review-branch` uses **Reviewers** to start reviewer agents. Other skills use **Track** and **Close**. With no multiplexer, or one with no window, the skill works in its own session.

The skill puts a return address in the child's brief. When the child is done, it runs `harness.py report` with that address and one report line. The line goes to the dispatcher's session, through its inbox folder (Claude Code, pi, omp) or its app-server (Codex). Nothing is typed into its terminal.

## Adapters

The table is a summary. `## Detect` below holds the order of precedence.

| Multiplexer | File | Detected by | Has a window |
|---|---|---|---|
| Herdr desktop app | `multiplexers/herdr-app.md` | `$HC_TERMINAL_ID` is set | Yes, unless `herdr-app status` fails; a skill then opens and closes nothing |
| herdr | `multiplexers/herdr.md` | `$HERDR_ENV` is `1` | Yes |
| Orca | `multiplexers/orca.md` | `$ORCA_TERMINAL_HANDLE` is set | Yes, when `orca status --json` exits 0 |
| Rex | `multiplexers/rex.md` | `multiplexers/rex.py detect` proves ownership | Yes |
| ACP relay | `multiplexers/relay.md` | `$MUSTER_RELAY` is set | No |
| tmux | `multiplexers/tmux.md` | `multiplexers/tmux.py detect` proves ownership | Yes |

## Helpers

- `multiplexers/harness.py`: `address codex` prints a Codex dispatcher's return address (Claude Code, pi and omp get theirs from the `forge_return_address` tool). `validate` checks a Claude Code, pi or omp address. `report` sends one report line to an address. `herdr-start` starts an agent in a new herdr tab without typing.
- `multiplexers/codex-start.sh`: starts Codex with an app-server of its own in the same pane, so a report reaches it without typed input. It also ends such servers that earlier starts left running.
- `multiplexers/tmux.py`: tmux ownership proof (`detect`, `select-server`), the dispatcher and worker pair check (`pair`), worker launch, Codex address and report, and `close`.
- `multiplexers/tmux-settlement.mjs`: reads a shared Codex app-server and refuses unless the worker's checkout has no active thread; `tmux.py codex-settled` runs it before a worker's pane or checkout is removed.
- `multiplexers/rex.py`: Rex ownership proof (`detect`), worker launch (`launch-worker`), one look (`observe`) and `close`.
- `multiplexers/pairs_live.py`: live test that runs one worker and dispatcher pair on a private tmux server and records the evidence.

## Detect

Relay-owned sessions use the relay. Otherwise, if the human explicitly selects an existing tmux server for a shared-server Codex dispatcher, follow the verified conversation and explicit server checks in the tmux adapter below before choosing it. Do not infer this selection from inherited context. In all other cases, before the list below, run `python3 <plugin>/multiplexers/tmux.py detect <agent-kind> <agent-pid>` when tmux variables are present. A successful proof selects tmux. A claude, codex, pi or omp dispatcher in verified tmux may dispatch only a pair that the pair check in the tmux file passes. When `$REX_BLOCK` is set and tmux was not proved, run `python3 <plugin>/multiplexers/rex.py detect <agent-kind> <agent-pid>`. A successful proof selects Rex, also over inherited tmux, Herdr and Orca variables, because a Rex server passes its own environment to its blocks. When `$REX_BLOCK` is set and Rex is not proved, work in this session: do not go on down the list, because a Herdr or Orca variable there may be inherited from the Rex server. If tmux variables are present and neither tmux nor Rex is proved, work in this session; inherited outer multiplexer variables do not prove ownership.

1. `[ -n "$HC_TERMINAL_ID" ]` → the Herdr desktop app, `multiplexers/herdr-app.md`. This wins even when `HERDR_ENV` is also set. When `herdr-app status >/dev/null 2>&1` fails (a connected machine with no Herdr window) the multiplexer is still the Herdr desktop app, but it has **no window**: a skill then opens and closes nothing and works in this session.
2. `[ "$HERDR_ENV" = 1 ]` → herdr, `multiplexers/herdr.md`.
3. `[ -n "$ORCA_TERMINAL_HANDLE" ]` → Orca, `multiplexers/orca.md`. It has a window when `orca status --json` exits 0.
4. Verified Rex (the check above) → `multiplexers/rex.md`.
5. `[ -n "$MUSTER_RELAY" ]` → the ACP relay, `multiplexers/relay.md`. It has no window.
6. Verified tmux → `multiplexers/tmux.md`.
7. Otherwise: none. The skill's plain branch applies.

To add a multiplexer: add its file with the same headings, add its line to Detect above, and add its name to `ADAPTERS` in `hooks/multiplexers.test.sh`.

## Claude at auto or yolo

Know the mode before you start an agent: what the human said, else the `--mode` or `mode:` line you were given, else the `mode:` line that `bash <plugin>/hooks/dev-loop.sh` prints, else `ask`. At mode `auto` or `yolo`, start every Claude agent (a build agent, a reviewer, the agent of /forge:start) with `env FORGE_NEVER_ASK=1` in front of `claude`. In an argv JSON these are two elements, `"env","FORGE_NEVER_ASK=1"`, before `"claude"`. Forge's hook then denies each permission at once, so no dialog waits for the person. It does so only while Claude's own permission mode is auto, bypassPermissions or dontAsk: in another mode Claude asks for ordinary work, and those requests stay as they are. On Orca the start line also passes `--permission-mode auto` (`orca.md`), because Orca's own permission setting does not reach that start. The agent can still ask a question with AskUserQuestion. A command that matches one of the person's own `permissions.ask` rules is denied too. At mode `ask`, and for codex, pi and omp, add nothing.
