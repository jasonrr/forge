# Rex multiplexer adapter

> Superseded in part (2026-12-30): `rex.py close` no longer refuses every changed address. After a restart of the Rex server it closes the worker's restored block when that holds only an idle shell or an ended program (#980).

Draft for approval · 2026-12-25 · `feat/build-the-rex-multiplexer-adapter`

## Problem

Forge and muster cannot open an agent in Rex (the terminal multiplexer of Superlogical). Step 7 of [the adapter design](2026-12-18-multiplexer-adapters-2.md) names the work: verify server, execution host and block identity, start directly with `--shell=none`, and read the native Program Status Protocol alongside hooks. Jason chose the scope on 2026-12-25: the forge side and the engine. Web Home is a later track.

## Chosen approach

Copy the tmux adapter's shape, because Rex gives the same things: a direct start of an exact argv, and an identity for server, terminal and process. Only one sane approach exists, so there is no menu. Followed: the 2026-12-18 design, [no typed input](2026-12-20-agent-inbox-no-typed-input.md), and the tmux lessons in `docs/learnings.md` (one observation per answer; absent, present and unknown stay apart; never replay an uncertain start).

**Facts.** Verified here on Rex 1.0.1 (API revision 31, macOS, a private server made with `rex server run --listen unix://<path> --state-dir <dir> --restore=false`):

- `rex whoami --json` gives `endpoint`, `pid`, `instance_id` (one per server process), `host_id` and `started_at`.
- `rex new <label> --shell=none -c <dir> --json -- <argv>` and `rex run -s <session> --shell=none -c <dir> --focus=false --label <l> --json -- <argv>` print `session_id`, `window_id` and `block_ids`. The argv is the block's direct child.
- `rex block call -b <block> process` gives `child` and `foreground` with `pid`, `path`, `argv0` and `cwd`. `rex block call -b <block> program_status` gives the OSC 7501 records with `state` and `owner.pid`.
- `rex block close <block>` exits 0. A later call on that block exits 3 (not found). A block that ends closes by itself (no `--keep-open`).
- A block's environment has `REX_BLOCK` and `REX_BIN_DIR`. It had no `REX_SERVER` on the private server.

Documented by Rex (https://www.superlogical.com/rex/docs): block and session IDs are never reused; exit codes 3 (no target) and 4 (no server); `--env` is saved with the terminal and is not for secrets.

**Address.** `rex:{"server","instance_id","host_id","block_id","pid","started"}`: the endpoint, the server process, the execution host, the block, and the child process with its start time. Every action reads `whoami` and `process` again and refuses when one field changed. Exit 3 from the same `instance_id` means absent. Any other failure means unknown. A block whose `host_id` is not the server's own is refused (its process is on another machine).

**Forge side.** `multiplexers/rex.md` with the usual headings (Detect, Open work, Return address, Close, One check, Track). `multiplexers/rex.py`, standard library only, with `detect <kind> <pid>`, `launch-worker` and `close`, tested by `multiplexers/rex_test.py` against a fake `rex`. Detect: `$REX_BLOCK` is set and the agent's pid descends from that block's child; an inherited variable alone proves nothing. It goes after Orca in `multiplexers/README.md`. Reports use the existing `harness.py report`. Track uses `muster track --bind` and `--release`, as Orca does. `hooks/multiplexers.test.sh` gets `rex` in `ADAPTERS` and `rex send`, `rex send-key` and `rex block call … write` in `TYPED`.

**Engine.** `engine/muster/multiplexers/rex.py` meets the module contract the way `tmux.py` does: one Rex session `muster-<run>` for each run, the first prompt as the start argument, the environment through the same mode-0600 file that the child reads and removes, nothing typed. `agent()` fills `agent_status` and `reason` from a Program Status record whose owner is the agent's process, and leaves them empty when there is none; hooks stay the proof of a turn. `rex` joins `NAMES`, `configure.MULTIPLEXERS`, the `--multiplexer` choices and the installer's offer (`brew install --cask rex-app`). Starts open only for the `(kind, mode)` entries of a `PROVEN` set, held equal to `engine/tests/contract/launch/gate.json`. An entry is added only after its live check passed (`REX_LIVE=1`, private server, as `TMUX_LIVE`). Unproved entries refuse.

## Cut and why

- Web Home adapter: Jason's choice; later track.
- Remote hosts (`--host`, `-S`, Tailscale): step 8 of the 2026-12-18 design.
- `rex skill setup`: it edits the person's agent settings, and forge needs none of it.
- A pair gate like tmux's `PAIRS`: `harness.py report` already works from any multiplexer.
- Reviewers heading: optional; reviewers run as subagents.
- Lua scripts and `rex events` waiters: `rex block call` reads answer every check.

## Open questions

The live checks must answer these, and the gate records each answer: (1) which of claude, codex, pi and omp stay the block's direct child under `--shell=none`, plain and in a role; (2) which of them send OSC 7501 by themselves; (3) whether a block of the default server has `REX_SERVER`. The Homebrew cask installed app 1.0.2 while the bundled `rex` reports 1.0.1; the gate records the version `rex version` prints.

## Deviations

- T1 commit d4da8fe4 — deviation: rex.py imports its ownership helpers from the sibling tmux.py and harness.py; launch takes a verify callback for the second dispatcher check; the live test uses a stand-in pi found only through the caller PATH — not fixed: none
- T2 commit 8be7b80f — deviation: JSON arguments in rex.md are in single quotes (the plan had double quotes for the Track pane, which lose the inner quotes); on a refused Rex detect the file points back to the README rule, so the tmux unproved rule still applies; rex.py has no 12,000 byte refusal, the file gives it as an instruction — not fixed: none
- T3 commit 73ea0eea — deviation: verified live: a Rex block stays listed after its program ends, and its process answer has last_exit and no child, so both helpers read that as absent and close it before the sweep (the design fact "a block that ends closes by itself" is wrong); a login-shell block reports /usr/bin/login as its child, so the module reads the one child of login; the analysis session label is muster-analysis-<hex>; the take_tmux test moved to task 4 — not fixed: none
- T4 commit aaa1a935 — deviation: the sweep also closes the listed blocks of ended programs in muster sessions and runs once before a launch; a launch whose session label is still listed is refused (Rex accepts two sessions with one label); Rex compares resolved paths; an analysis record keeps the shell as pane and the Claude block as agent_pane, so Claude can start again; muster track --detect --multiplexer orca or herdr now exits 2 instead of running the tmux detection; verified live: a program that exits 0 has its block closed by Rex, one that exits non-zero stays listed — not fixed: none
- T5 commit 7a6beeed — deviation: none — not fixed: none
- T6 commit cd9f0d51 — deviation: Rex is the last entry of MULTIPLEXERS, after tmux, so a machine with both keeps tmux as the default for new work; an installed rex is preticked like every other multiplexer (the plan said never preselected, and also said to detect it the same way); a rex command of another tool is not told apart — not fixed: none
- T7 commit fb46f0d9 — deviation: all eight plain and role starts passed live on Rex 1.0.1 and PROVEN holds them; Rex returns the program_status msg as plain text, not base64 (fixed in status()); the live tests stop the private server by its process; claude plain and codex role passed on the second attempt (the first failures were faults of the new test: an untrusted scratch repository, and a stale argv check); omp updated itself from 19.8.6 to 19.8.14 during the run — not fixed: one unexplained "analysis shell ownership is not proven" refusal in the live analysis test, seen once in more than ten runs
- T7 open question 1 (direct child under --shell=none): claude, codex, pi and omp are the block's direct child in a plain start; in a role claude and codex are the direct child, and pi and omp are the one child of the sandbox wrapper, which is the block's process
- T7 open question 2 (OSC 7501 by themselves): claude, codex, pi and omp all sent it in the live run; the live test prints it and does not assert it
- T7 open question 3 (REX_SERVER in a block of the default server): not checked, no default server ran; a block of a private server has none unless the server's own environment has it, so the start script sets it
- T7 forge side (server started with PATH=/usr/bin:/bin): claude (haiku), codex (gpt-6-luna), pi and omp (openai-codex/gpt-6-luna): launch, observe live, close, no forge- session left, each replied "ready"; a claude in a folder below the checkout stops at its external CLAUDE.md imports dialog
- T8 commit b1b75d8b — deviation: the engine saves the session label, not a session ID, and ends the one session with that label; the engine reads a new instance_id or a missing or refusing socket as absent, and the forge helper reads a changed server as unknown; the pi and omp role lines of the manual now name tmux too — not fixed: none
- review commit f6a329e1 — deviation: a worker that forge starts, and the analysis Claude, get REX_SERVER through --env, so they find a server that is not the default one; a set REX_BLOCK that Rex cannot prove means work in this session, as tmux (an agent typed into a shell block is not detected); analysis-start waits out a login shell that still runs its start files (the cause of the one refusal seen in task 7, and of one failure in the full suite); a walk over all blocks skips a block of another host; Stop ends a Rex launch that saved an intent and no pane, by the one session with the intent's label, and a launch that cannot name its block closes it; an analysis session that holds a block that is not a terminal is not closed — not fixed: https://github.com/jasonrr/forge/issues/980
- review commit 628c17b2 — deviation: the sweep also closes the restored shell of a run after a restart of Rex (an idle shell started with no argument, in a muster-<hex> session), and never a block labelled shell, which is the label Rex gives a block that a person opens — not fixed: https://github.com/jasonrr/forge/issues/980
