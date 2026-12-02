# Multiplexer adapters: Orca back, T3 Code next

Date: 2026-12-02. Status: approved by Jason on 2026-12-02 (he picked "Multiplexer adapters, Full access first", two pull requests).

## Problem

Herdr, Orca, T3 Code and others are agent multiplexers: each runs many agents at once and each has its own way to start one. What they lack is the dev practice that makes a long agent run trustworthy. That practice is forge. Jason (2026-12-02): forge should attach to multiplexers, not be an agent invoker.

Today forge is both. `skills/plan`, `start`, `build`, `review-branch` and `shelve` carry, inline, the commands of two multiplexers (the Herdr desktop app, `$HC_TERMINAL_ID`; the herdr TUI, `HERDR_ENV=1`) and, inside each, a command line per agent kind (claude, codex, pi, omp). In Orca a session falls to "plain Claude Code": `/forge:plan` cannot open a build in its own Orca worktree and nothing reports back. The engine has an Orca host (`engine/muster/hosts/orca.py`) whose mocked tests pass and which `docs/muster/setup.md` calls "untested live" (issue #104).

Facts read on 2026-12-02:
- Orca 1.4.272: `orca worktree create --name N --branch B --base-branch origin/main --agent KIND --prompt TEXT [--model M] --json` makes the checkout and starts the agent with its brief; Orca builds the agent's command line. `orca orchestration send --to <terminal handle>` messages an agent. `ORCA_TERMINAL_HANDLE` is a session's own handle. `orca worktree rm` removes a checkout and keeps the branch.
- T3 Code (pingdotgg/t3code): agents are chat threads, not terminal panes. `t3 thread start <path> "<prompt>" --worktree <base> --provider P` prints a thread id; `t3 thread send <id> "<text>"`; `t3 thread show <id> --json`. `T3CODE_THREAD_ID` is set in its terminals; not confirmed for the agent process.

Followed: `docs/surfaces.md` ("a plugin is the adapter one surface needs"), `2026-11-29-forge-muster-merge.md` point 6, `2026-11-12-orca-host.md`.

## Chosen approach

**Pull request 1 (Full access): one adapter file per multiplexer.** `multiplexers/<name>.md` at the plugin root (beside `hooks/`, read as `../../multiplexers/…` from a skill, the way `skills/setup` already reads `../../hooks/routing.md`) for `herdr-app`, `herdr` and `orca`, with an index `multiplexers/README.md` that holds the Detect order. Each file has the same five headings:

1. **Detect**: the test for "this session is in this multiplexer". Order: herdr-app, herdr, orca; first match wins. No match is plain: `EnterWorktree` or git, in this session, as today.
2. **Open work**: in: branch, agent kind, model word, brief. Out: checkout path and a handle. The file asks the multiplexer to start the agent. Where the multiplexer takes a kind (Orca `--agent`, herdr `agent start --kind`), the file passes the kind and carries no command line. Where it takes only an argv (herdr-app `space.new --argv`), the kind table lives in that file and nowhere else.
3. **Return address**: the exact command a child runs to send its one report line, and what the dispatcher puts in the brief.
4. **Close**: the gated cleanup commands for what this session opened.
5. **One check**: the single look at a child whose report never came.

One optional sixth heading, **Reviewers**: how `/forge:review-branch` runs reviewers the human can watch. A file without it (Orca, for now) means reviewers run as the harness's own subagents. Open work is two steps, Checkout then Agent, because `/forge:plan` moves the plan and design into the checkout between them; in Orca that is `orca worktree create` then `orca agent launch` (both proven live on 2026-12-02, with the report mail between two agents).

The skills keep the rules once (the dispatch contract, the gates, the questions, the levels) and say "run Detect, then that file's Open work" where they now carry commands. The two Herdr branches move into files in this same change; text moves, behaviour does not. A test (in `hooks/standards.test.sh` or beside it) fails when an adapter file lacks a heading, and when a skill outside `multiplexers/` contains a line starting a `hc`, `herdr`, `herdr-app` or `orca` command. `skills/setup` and `AGENTS.md` name the folder. Before merge, in a real Orca session: one dispatch from `/forge:plan`, one report received, one close.

**Pull request 2 (Sandboxed in Orca).** The engine's multiplexer adapter is the host contract, the docstring of `engine/muster/hosts/__init__.py`. A Sandboxed run needs one thing a multiplexer's own agent starter cannot give: the engine's exact command line (the sandbox wrapper, a clean environment, hook settings) run in a terminal. So this pull request: runs `ORCA_LIVE=1 bash scripts/test-engine.sh tests/test_orca_live.py` against Orca 1.4.272 and fixes what fails; closes #104 for Claude and Codex; fixes #87; removes "untested live" from the manual; and marks in the docstring which members need a terminal (`open_tab`, `close_tab`, `screen`, `start_agent` with an argv, the process parts of `quiet`). A comment, not a new layer.

**T3 Code is the test of the shape, not built now.** Its Full access file would be `t3 thread start … --worktree … --provider` for Open work and `t3 thread send` for the return address; no heading assumes a terminal. Sandboxed cannot run there until T3 Code can run a given command in a terminal for an agent; the docstring marks say exactly which members block it.

## Cut and why

- **A T3 Code adapter file now.** "An eye toward". Its Detect is unconfirmed and nobody runs forge there yet.
- **Rex and other multiplexers.** Not read. Each is one file when wanted.
- **Reshaping the engine host contract for chat-thread hosts.** No second such host exists to shape it against.
- **Issues #89, #91, and pi and omp roles on Orca.** p3; none stops a Claude or Codex run.
- **An Orca panel like Home; a registry or loader for adapters.** Nothing breaks without them. Adapters are markdown an agent reads.

## Open questions

- None. (`orca worktree rm` hung in every live run on 2026-12-02, so the Orca file closes with `orca terminal close --all` and git's own `worktree remove`, proven live the same day.)

## Deviations
- T1 commit 37d30af — deviation: the implementer wrote the adapter files before the test, so the first failing run was not seen; the test was run against a scratch tree at planning — parked: none
- T2 commit a23f982 — deviation: the `WT=` prefix left the file-move command (Checkout gives `WT`); after review the controller dropped a doubled "If anything is ambiguous" sentence and changed the description line — parked: none
- T3 commit 78ce1a1 — deviation: after review the controller labelled the adapter paragraphs by the skill they serve, and fixed two sentences in start that named the removed Hand off bullets — parked: none
- T4 commit 25b2b3a — deviation: the learnings heading carries the PR number, and the controller added three learnings (the `orca worktree rm` hang, shared plan rules, contract-test assertions) — parked: none
- review commit 80a4740 — deviation: the Orca file's Close does not use `orca worktree rm` (it hung in every live run); it closes the terminals and git removes the checkout — parked: none
- review commit da32bf8 — deviation: the Orca file checks the branch is free and what Orca returned; plan and start check the agent kind before any checkout; the test's forbidden pattern also matches commands outside backticks — parked: none
- review follow-up — deviation: the Orca file's Close uses `orca worktree rm` again. The hang was a CLI (1.4.272) newer than the running app (1.4.259); with both at 1.4.287 it finished in under 1 s, refused an untracked file without `--force`, and kept the branch. The human chose Orca's own command: it may do more in Orca's UI than our two steps — parked: none
