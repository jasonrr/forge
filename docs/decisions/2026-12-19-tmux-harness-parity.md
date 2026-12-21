# Automatic tmux reports and engine launches for all four harnesses

> Superseded in part (2026-12-21): the private Unix socket for pi and omp reports. A file inbox replaces it. Nothing is typed into an agent's terminal now: `docs/decisions/2026-12-20-agent-inbox-no-typed-input.md`.

Draft for review · 2026-12-19 · `feat/tmux-harness-parity` · baseline [#804](https://github.com/jasonrr/forge/pull/804) at `564ca496`

## Problem

A dispatcher hands work to another terminal, returns control to the user and must wake automatically when the worker reports. Arrows run from worker to dispatcher. Only shared-server Codex → Codex has passed the complete standalone flow. [#808](https://github.com/jasonrr/forge/pull/808) proved some pi and omp sends to Codex separately. All four launch commands exist. Engine prompts and sandboxed roles still refuse on tmux.

## Chosen approach

Follow [multiplexer ownership](2026-12-18-multiplexer-adapters-2.md), [harness messaging](2026-12-19-harness-messaging.md) and [lessons from #804 and #808](../learnings.md). Build in three independently reviewable steps.

**1. Separate worker launch from report delivery.** In `multiplexers/tmux.py`, retain tmux server selection, direct child identity and guarded close. Select the worker command by worker kind. Select the return address and send operation by dispatcher kind. Capture the address in the originating session, revalidate before launch, and pass only nonsecret addressing data and the exact [plan report](../../skills/plan/SKILL.md) in the brief. Check the directed pair before creating a checkout. If unproved, stay in-session. Keep standalone use independent of muster.

| Dispatcher | Return path and evidence needed |
|---|---|
| Codex | Preserve #804’s pinned endpoint and thread across pane replacement. Only this mode permits explicit tmux server selection without dispatcher pane proof. |
| Claude Code | Prove the [native session inbox](https://code.claude.com/docs/en/cross-session-messaging) with a separate tmux worker on macOS. Verify the session and socket owner. Respect inbound permissions. [Hardline’s Windows test](https://github.com/sushiHex/hardline-mcp/blob/main/docs/claude-inbox-wake.md) used a child process. |
| pi and omp | First check installed native addressing. Otherwise prototype a private Unix socket in the existing `pi/extensions/track.ts` interactive extension. Expose the address through a session-local tool. Accept only the expected dispatch and report shape. Queue a follow-up and wake idle sessions. Revoke on switch, reload or exit. Test each harness separately against [Pi Intercom](https://github.com/nicobailon/pi-intercom) and [omp’s live example](https://github.com/trebizondoculpepper/agent-inbox/issues/65#issuecomment-6098338859). |

Keep the current Codex helper commands compatible. For other dispatchers require verified pane ownership and refuse stale recipients. A Codex worker under another dispatcher needs its own verified launch endpoint, cwd, policy, thread and settlement proof. Never borrow a default endpoint. Preserve #804’s before/after close checks. Keep blocked workers until final disposition.

**2. Prove all 16 worker → dispatcher pairs.** Start with Claude → Codex and Claude → Claude, then pi and omp. Record versioned results in [the messaging matrix](../../engine/tests/contract/messaging/README.md). Use disposable real sessions and a peer. After yield require exact receipt, distinct acknowledgement and completion once for done, failed, blocked and both permitted final updates. A blocked report may be followed once by done or failed at the merge gate. Check busy ordering, untouched approval until human resolution, replacement, lost sender result, zero peer delivery and safe cleanup. Never resend on uncertainty. Enable only passing pairs in `multiplexers/tmux.md` and document fallback in setup.

**3. Enable engine operations separately.** In `engine/muster/`, gate `multiplexers/tmux.py` prompt and queue, `launcher.py` recovery and `roles.py` by kind and mode. Preserve refusals for every unproved kind, including Claude and Codex. Keep sandboxed pi and omp on the engine’s own `pi_events.ts`. Require original identity, exact prompt receipt, matching Stop, no replay after restart and sandbox read/write boundaries in `engine/tests/test_tmux_live.py`. Record [launch evidence](../../engine/tests/contract/launch/gate.json) before enabling each route. Run `bash hooks/multiplexers.test.sh`, `node --experimental-strip-types --test pi/extensions/*.test.mjs` and `bash scripts/test-engine.sh` from the worktree root.

## Cut and why

Terminal input can answer a dialog. A tmux signal wakes only a waiter. A broker adds installation and lifecycle work. Keep harness delivery reusable for Rex without changing existing adapters or Web Home.

## Open questions

The first probes must establish Claude’s non-child inbound policy, pi and omp wake behavior during dialogs, and independent Codex worker addressing. Record failures per pair. Seek approval before adding a process, credential step or duplicate state.

## Deviations

- T1 commit 8e4363bd — deviation: idle passed; busy, dialog and bypass-recipient recorded as fail. The stand-in operator declined Claude dialogs, because an agent may not approve them, so delivery after an approval is untested. An empty folder in a trusted checkout replaced the scratch clone, because the clone raised the folder trust dialog — not fixed: none
- T11 commit db921fdc — deviation: the tmux start is in take_tmux, not take_agent; the brief goes through the private start file because tmux refuses a long command; a message to a running agent needs a stopped session and is always refused for claude — not fixed: none
- T2 commit 8852b81d, 7ca5979e and 04853c15 — deviation: omp dialog failed (a running clock changes the pane; on the second try the model misspelled the ACK); omp revoke failed because /reload keeps the same session and address. Turn starts came from a small logger extension. omp updated itself to 19.8.6 during the probe — not fixed: none
- T3 commit 536d1bc5 and fa99ca07 — deviation: validate makes one empty connection for the peer PID check, so a report is one write, not one connection; a failed or timed-out Codex queue command counts as uncertain, which the plan did not name — not fixed: none
- T4 commit 0c559a73 — deviation: none — not fixed: none
- T5 commit 4a1b47f6 and e78105bf — deviation: a short-lived startup child and the caffeinate child of Claude made launch and close refuse, so tmux.py waits up to 5 seconds at launch and ignores that child (b6276643); the Codex smoke never passed, because the strict endpoint check refuses a server with a -c setting — not fixed: none
- T6 commit 1f40d1af — deviation: not run, all 36 cases: the only way to test needs a wider codex_endpoint check, which is the human's choice; asked, no answer — not fixed: none
- T7 commit 1f40d1af — deviation: no pair enabled; busy and approval fail for every worker that reached them; a failed case got one second attempt with a new slug — not fixed: none
- T8 commit 1f40d1af — deviation: none; codex lost-sender-result passed on the second attempt — not fixed: none
- T9 commit 1f40d1af — deviation: none; codex lost-sender-result passed on the second attempt — not fixed: none
- T12 commit 9e09bc4b and 9de0b1e0 — deviation: all four plain kinds pass; take_tmux now waits out a short-lived startup child (b6276643); no live queue test, because the dialog reader needs a tracked Full access session, so the queue stays shut for every kind; the installed login was used in place, not staged — not fixed: none
- T13 commit 3e2b77a8 — deviation: claude, pi and omp open; codex failed twice (no single owner after its turn, cause unknown) and stays refused; the sandbox wrapper check moved from orca.py to a shared function that tmux uses for pi and omp roles — not fixed: none
- T10 commit 9b5b2a6c — deviation: none — not fixed: none
- T14 commit ac954de5 — deviation: the AGENTS.md sentence was already replaced in Task 10 — not fixed: none
- review commit 2600454b — deviation: the suite field of the report line takes any words (a worker with failing tests could not report), control characters are refused, pi and omp put a label line above the report, and an uncertain tmux start with the brief is `delivery-unknown`. The pi and omp pair cases ran again with the label: seven of eight pairs pass, and a codex worker with a pi dispatcher is off again, because its lost-sender-result case failed twice (one mistyped command, one miss of the test reader) — not fixed: https://github.com/jasonrr/forge/issues/816
- review commit, CI — deviation: muster analysis-start on tmux (from #804) also sampled the new owner once and failed on CI; it now polls the same check for up to 5 seconds — not fixed: none
- #817, after T6 — deviation: the owner approved `-c key=value` before `--listen` in `codex_endpoint`; the 36 cases with a Codex dispatcher ran and 35 passed (pi worker, lost-sender-result: no exact ACK, twice) — not fixed: none
- #817, after T7 — deviation: the owner chose "Fit the tests to Claude" for a Claude dispatcher only: busy passes when the running turn reads the report once, and approval compares the dialog, not the pane. Codex and omp workers pass 9 of 9 and are enabled; claude and pi workers stay off, because their approval case got no exact ACK twice — not fixed: none
- rerun of 2026-12-20, after #817 — deviation: the human allowed one new run of the four failed cases with a stronger dispatcher model. All four passed on the first attempt, with no changed pass rule, so every worker kind is enabled with a claude, pi or omp dispatcher, and a pi worker passes 9 of 9 with a Codex dispatcher — not fixed: none
