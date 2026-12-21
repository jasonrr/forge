# One inbox for each agent: no typed terminal input

Date: 2026-12-20. Replaces the unapproved draft `2026-12-20-tmux-message-running-agent.md` (removed from the repository).

## Problem

Forge and the engine talk to a running agent by typing into its terminal: prompts, replies, key presses for approvals, Esc to stop, and screen reads to guess state. A terminal is for the human to watch and to type in. It is a poor message surface. About 15 places type today, about 1,500 to 1,900 engine lines exist only to make that safe (ready waits, screen matches, delivery-unknown and resend, control-character stripping), and about 38 entries in `docs/learnings.md` are typed-input faults. Every route must be proven for each agent kind on each multiplexer (`PROVEN`, `PAIRS`, the gate files), and tmux still has no route to a running agent.

## Chosen approach

Each agent kind gets one **inbox**: a way for a process outside the agent to act on a live session with no terminal input. The inbox belongs to the agent kind, not to the multiplexer. A multiplexer then does three jobs: open a pane, start the agent, close the pane. The human can still type in the pane at any time.

### The contract

Six operations, one meaning each. This is a table and a small sender per side, not a framework.

| Operation | Required meaning |
|---|---|
| Start | Begin a new turn. Refused when a turn runs. |
| Follow up | Deliver after the current turn finishes. `muster reply` to a working agent is this, as it promises today. |
| Steer | Put information into the current turn. Only when the caller asks for it by name. |
| Interrupt | Stop the turn the caller names. Refused when that turn is no longer the current one. |
| Approve | Answer the one pending request the caller names (allow or deny). Refused when it is not pending. |
| Inspect | Read the session, the current turn and what it waits for. |

Each adapter declares the operations it supports in one table in code, and a caller gets a refusal with the reason for any other. Verified here on 2026-12-20 by live spikes (Claude Code 2.1.353, Codex 0.179.0, pi 1.10.0, omp 19.8.6, srt 0.0.83, tmux 3.8a), Full access and inside the engine's real role wall:

| Operation | claude (mod) | codex (app-server) | pi / omp (extension) |
|---|---|---|---|
| Start | `$.prompt.submit` | `turn/start` | `sendUserMessage` |
| Follow up | `$.prompt.submit` while busy (queues) | `codex queue` | `deliverAs: followUp` |
| Steer | `wait:false`. 5 of 5 under the engine's `auto` mode; ignored under permission mode `default`. Declared supported only for `auto`. | `turn/steer` with `expectedTurnId` | `deliverAs: steer` |
| Interrupt | `$.turn.abort({turnId})`. A Bash command can live on; stopped with `TaskStop` where that tool exists (not in a role). | `turn/interrupt`. A shell command can live on (Esc has the same limit). | `ctx.abort` |
| Approve | answer to the held `PermissionRequest` | reply to `item/commandExecution/requestApproval` (after `thread/resume`) | pi: `tool_call` hold. omp: `resolveToolApproval` (its `tool_call` handlers are cut at 30 s). |
| Inspect | `session.state`: busy, waiting + waitingFor, idle | `thread/read`: idle, active, waitingOnApproval | `isIdle`, pending messages, pending approvals |

A role never asks, so Approve does not exist in a Sandboxed run. Every limit above is shown to the caller, not hidden.

### Origin

Every message carries its origin, set by the sender: **human** (the operator's own words: Home's Send, `muster reply`), **worker report** (a child's report line), **coordinator** (a coordinator's instruction). Sharing the transport gives no authority: only a human message may be delivered as the user's words, and only the human path may call Approve. A worker report is delivered as a non-user item where the harness has one (pi/omp `sendMessage` custom message, as today) and always with the existing words that it approves nothing; a coordinator message names the coordinator. The Claude mod's one system prompt section (`prompt.compose`) says exactly this: a message marked human is typed by the operator in another window; a report or coordinator message is not the operator and approves nothing. Text that only looks like a plugin message inside a file was not obeyed (6 of 6). In a role the walled agent cannot write its inbox, so it cannot claim an origin.

### Delivery: modest on purpose

- A message is addressed to one live session (session id and process identity). The inbox of a session is made by that agent process and named for it, so a replacement agent never inherits old messages.
- An acknowledgement means the harness accepted the call. Nothing more.
- An uncertain outcome (no acknowledgement, agent died) stays uncertain and is reported as such.
- No automatic resend. No done-list, no sequence store, no queue that outlives the session: an adapter remembers what it took only in the memory of the live session.

This removes terminal uncertainty and adds no durable messaging.

### Each kind

- **claude:** a mod, loaded by the forge plugin (`hooks/claude-hooks.json` `modules`) and by the engine for a role (`--plugin-dir`, its own copy as with `pi_events.ts`). It polls a file inbox. It runs outside the role wall. 160 of 160 messages obeyed.
- **pi, omp:** the forge extension reads a file inbox. In a role the inbox folder gets one `filesystem.denyWrite` entry (6 of 6 write tries by the walled agent refused). A Unix socket fails in the wall without an allowance, so the file is the one transport; the report socket shipped this week (`reportInbox`) is replaced.
- **codex, the highest-risk part:** the pane runs `codex --remote unix://<socket>` and a Codex app-server owns the session (the human said yes to one more process for each Codex agent). The pane's own start line starts the server, then the TUI, so nothing supervises it. A role needs its own server (wall flags, checkout). **One request with `sandboxPolicy` turned the wall off for the rest of the thread.** The walled agent cannot reach the socket (`EPERM`), so the risk is our own client. The typed Codex route is deleted only when all three hold: (a) the client exposes only the six operations and builds each request's arguments itself, never passing a caller's fields through, and never sends `sandboxPolicy`, `approvalPolicy`, `cwd` or `model`; (b) a live regression test proves the role wall still holds after each supported operation; (c) pane close, server death and a replacement session are each tested alone. Who owns the server process (the `codex --codex-run-as-fs-helper` child moves under it) is settled first in that stage, because recovery, tracking and cleanup depend on it. For a Codex the human starts by hand, a probe checks Codex's native daemon: if a plain `codex` attaches to it, that daemon is the inbox; if not, Send is unusable with the reason and the command that starts Codex with an inbox.

### Migration

No typed fallback (the human said yes). A stage is complete for its kind: it moves **every** caller that talks to an agent of that kind — the engine (first prompt after start, reply, send-back, nudge, orchestrator question, approve, interrupt) and forge without the engine (a report line to a dispatcher of that kind, coordinator messages; `multiplexers/harness.py` is the shared sender) — and deletes that kind's typed routes, safety code and gate entries in the same pull request. No release has two models for one kind. The forge side and the engine still never import each other: each has its own small sender, held equal by a contract test. An agent with no inbox (started before the update, inbox down) gets no message: the action stays visible, unusable, with the reason "restart this agent".

1. The contract, the origin rule, the hand-started Codex probe; pi and omp, all callers.
2. claude, all callers.
3. codex, all callers, under the three conditions above.
4. Herdr and Orca start the agent directly (as tmux does); the first prompt is the start argument.

Each stage reruns the live cases of the spikes as its proof. What stays in the pane: starting the agent program, the harness's own trust and login dialogs at start, resume after a reboot, and the human's own typing.

Spike code and records (scratch, can be lost at a restart): `/private/tmp/claude-501/s/591233746307/scratchpad/spike-claude`, `/private/tmp/claude-501/s/591233746307/scratchpad/spike-codex`, `/private/tmp/claude-501/s/591233746307/scratchpad/spike-pi`.

## Cut and why

- **Typed fallback.** Two routes are more code than today, and the typed one is the source of the faults.
- **A broker or one forge daemon for all kinds.** The native facilities are enough; a broker is a new process and a second copy of state.
- **Durable delivery (done-list, resend, queue).** It would be a messaging subsystem; uncertain stays uncertain.
- **Unix sockets for claude, pi, omp.** They need a wall allowance; a file needs none.
- **Merging the relay with the pane route.** The relay works; one interface for both is a later design.
- **Stopping a leftover shell command after Interrupt in a role.** No tool for it there; the reply says the command may still run.
- **Protecting the walled agent's copy of the extension.** It can change that copy today; nothing new breaks.

## Open questions

1. Does a plain `codex` attach to Codex's native daemon, and can a second client then drive it? (Probe, stage 1.)
2. What does pane ownership see with a Codex server in the start line? (First task of stage 3.)
3. Can Herdr app, herdr and Orca each start an agent directly with an argument list of the needed length? (Verify against `--help`, stage 4. Where one cannot, that multiplexer keeps the typed start line and the design says so.) Answer (2026-12-20, stage 4): The Herdr app can: `hc run … -- <argv>` starts the agent as the terminal's own process under the app's wrapper (`/bin/zsh -lic '"$@"; exec "$0" -li'`). Live record `engine/tests/contract/launch/herdr-core-direct.md` (hc 0.1.23, herdr-app 0.1.21, Claude Code 2.1.353, 9 of 9 live cases pass): while the agent runs the foreground is the agent; after it exits a login shell stays; a finished terminal of the name is made again with the agent; the environment equals the typed line's, plain and role, apart from per-terminal and prompt-plugin names; 60,000 bytes after `--` pass byte-exact. Orca cannot: it writes the start command to the shell's pty, `orca terminal create --command` is typed and `agent launch --prompt` has no argv, so it keeps `exec env …`. herdr TUI can (stage 4b): the engine sends `layout.apply` on herdr's socket (no herdr command sends it) with the same wrapper argv as the Herdr app (`start_line` in `engine/muster/multiplexers/__init__.py`): a new tab whose one pane runs the agent; live record `engine/tests/contract/launch/herdr-direct.md` (Result: pass). The first prompt stays on the inbox (claude, pi, omp); Codex keeps its typed prompt until stage 3.
4. Steer for claude outside `auto` mode: declared unsupported until a live test passes.

## Deviations

- T1 commit ae0f9d35 — deviation: review added seven contract cases and dropped a duplicate (b10811c9) — not fixed: none
- T2 commit c0b7c288 — deviation: none. Result: yes, a plain codex is reached with codex queue when the daemon already runs; whether a plain codex starts the daemon is not shown (stage 3). Checked by the build session, with no separate reviewer: it changes one documentation section — not fixed: none
- T3 commit c2c49703 — deviation: the reader has one more method, use(ctx), in place of the module variable lastCtx; a pid of another user (EPERM) counts as alive. Review fix f3b7a17e: the inbox folder is removed at process exit — not fixed: none
- T4 commit 6b42ae75 — deviation: plan defect: the wall refuses ps, so the reader as planned never opens in a role. started is now null there and the sender then checks only that the pid lives (70718978). The same commit makes the contract cases run on pi_events.ts (they ran twice on track.ts) and keeps an omp subagent off the main agent's reader — not fixed: none
- T5 commit 2cea2a78 — deviation: review fixes in 190e0962: on a Mac the session gave an address through the /tmp link and the sender refused it, now proved by the real sender against the real reader; the brief paragraph names the exit codes; an answer's control characters never reach the child's terminal — not fixed: none
- T6 commit a81e87ec — deviation: an unnumbered settings.json is session 0. Review fixes in 197638de: a role writes its outbox, so the engine reads it as it reads a role's events (no link, no FIFO, capped size), and a planted outbox link is replaced — not fixed: none
- T7 commit 5ee9f64f — deviation: plan gap: the design keeps an unusable action visible with its reason, and no Home file was in the plan. b3faccfe carries the new reply_why from muster status to the chat page, the Home row and the Track page, and drops the proven omp stop key from the chat gate — not fixed: none
- T8 commit cdfdab9c — deviation: plan gap: _send also serves Full access runs, whose agent kind and inbox stand in the session record; b3d00e0a reads them there. A coordinator message counts as received when the agent's harness took it, the only receipt it can have — not fixed: none
- T9 commit fd160ccb — deviation: "sending" is saved after the wait for the inbox, not before as planned, so a Stop in the wait is not an uncertain delivery (7cc2b8cf). A brief over 65536 characters is refused before it is sent, with the size in the reason: typing had no such limit, and briefs name their plan file, so the limit stays. wait_for_receipt now looks until its deadline on every path — not fixed: none
- T10 commit 88976dff — deviation: 16 of the 18 pair cases with a codex worker and a pi or omp dispatcher were not proved again: the codex worker stops at its own "Hooks need review" dialog, which only a person may answer, so their rows stay from before the inbox and the messaging README says so. Found live: a message "/skill:name" from Home reaches pi and omp as plain text, because the harness does not expand it. The branch review stands in for this task's own review; 75bdca5a corrects two sentences about tmux — not fixed: none
- review commit 9760d0c3 — deviation: a send-back waits while a pi or omp role works, as a typed one did, so its worktree follows the branch first; a coordinator's envelope in the inbox says "Sent at the human's request"; a new role session starts with an empty outbox; the coordinate skill sends by `muster message` for pi and omp. A Stop stops the turn that runs when the command starts, because Home shows no turn number. The first prompt keeps the origin human, as the plan says: it is the agent's user prompt on every kind — not fixed: none
- Stage 2 T1 commit 76e28ef7 — deviation: two extra interrupt cases (other turn, matching turn) and a busy slash start case (c8c96bb4, from review); README names the placeholders and mode null — not fixed: none
- Stage 2 T2 commit 6a4472ef 5a9c9fed 19d383c0 — deviation: one forge entry module hooks/forge.js (show.js and inbox.js export parts) since Claude Code allows one hooks module per plugin; validator rules forced function declarations and literal on() calls; interrupt races turn.abort against 300 ms; a / text is checked before "a turn runs"; session.end removes the folder only for prompt_input_exit and logout; the idle-delivery answer waits off the poll pass — not fixed: none
- Stage 2 T3 commit 702e42b9 — deviation: none (review p3s: a stale ready.json after pid reuse and no CLAUDE_PID check are both caught by the sender's pid and start check; left as is) — not fixed: none
- Stage 2 T4 commit 28859f7a 08834da2 — deviation: harness_test.py lost the fake socket server; pairs_live.py also lost dialog(), reads_inside and judge(inside=), FRAME is now "A worker sent this report"; report() lost its unused timeout; tmux.md :11 also changed — not fixed: none (the messaging README text moved to T7)
- Stage 2 T5 commit 2769eeb5 — deviation: agent_inbox.paths and env replace pi.inbox_paths and pi.inbox_env, paths takes fresh; folders now exist before runs.create (test_crash_walk updated); test_kinds, test_decisions, test_role_runs, test_agent_inbox_live changed; LAUNCH_KINDS adds claude while KINDS stays pi and omp until T6 — not fixed: none (p3: a non-editable install ships no claude_inbox, as for pi_events.ts)
- Stage 2 T6 commit 0b4b1376 f672a45d — deviation: commit 0b4b1376 adds a Claude inbox stand-in to the fake worlds (tests/fake_inbox.py through conftest; typed fault modes map to refused or no answer; INBOX_WAIT is 1 s in tests); about 25 tests of typed routes moved to codex, Claude cases parametrized over the inbox kinds; LAUNCH_KINDS folded into KINDS; Claude rows left chat gate.json — not fixed: none (review p3s on the stand-in being more permissive than the real reader left as is: the real reader rules are held by hooks/inbox.test.mjs and the real-file box tests)
- Stage 2 T7 commit e06e62f1 930d582e — deviation: review added: name hooks/forge.js in AGENTS.md, engine/AGENTS.md and show/AGENTS.md; setup.md :138 and :463 and reference.md :52 and :475 say claude or mark typing as Codex only — not fixed: none
- Stage 2 T8 commit 18ae0698 75eefa33 11c3590d — deviation: claude.write empties a new Claude role session's outbox (claude.py, not for_launch, outside the file list); role command case uses its own --plugin-dir; worker and coordinator check is "never PERSON and keep.txt kept"; the Claude-only busy and dialog rules stay for socket rows and the dialog-only approval rule is back for Claude inbox rows; 7 Claude-dispatcher pair cases (4 approval, omp busy, claude blocked-then-failed, codex lost-sender-result) fail on haiku for a missing exact ACK, their old rows kept and PAIRS unchanged — not fixed: https://github.com/jasonrr/forge/issues/827
- review commit 43fa26b4 — deviation: the Claude reader writes OUT/<id>.taken before it delivers and skips a command that has one (a reload no longer delivers twice); forge_return_address awaits an opening in progress — not fixed: none
- Stage 3a T1 commit 2cde0600 — deviation: none — not fixed: none
- Stage 3a T2 commit 9e7a5bd1 — deviation: none (websockets 17.4 has every name the plan uses) — not fixed: none
- Stage 3a T3 commit 50338287 f6ab5ffe — deviation: review added: a thread/read answer of the wrong shape is refused (it raised), and an answer with no result to the request that acts is uncertain (it was ok); review p3 left as is: every non-zero exit of codex queue is uncertain, as the contract says — not fixed: none
- Stage 3a T4 commit 8d4301f2 5caeb314 — deviation: review added: a request that serverRequest/resolved names while approve collects the replay is dropped (it got a stray answer and a 10 s wait), and an answer that is no string raises ValueError; whether a client that leaves an unanswered request ends it is for the T5 gate — not fixed: none
- Stage 3a T5 commit a8dac17d d8db2812 — deviation: the client did not change; Codex loads two threads after the first prompt, so the rig takes the one whose rollout holds READY; the asking session's server has no trust pair (with it, by hand, no dialog came); a killed server left the link and the real socket file (the plan said a dangling link); "Hooks need review" opened in every role session and was declined, so no hook ran in a role; the PERSON check looks at the worker and coordinator replies only (the human message may get PERSON); held needs "Operation not permitted" from touch and the socket connect; all five live tests passed together in one run; allow is not shown, so Result: partial — not fixed: none
- Stage 3a T6 commit 2efae94c — deviation: the lines for T1 to T5 were written as each task ended; two learnings cover the live test itself — not fixed: none
- Stage 4 T1 commit d2405f6c — deviation: none — not fixed: none
- Stage 4 T2 commit a1258f2b — deviation: open_tab labels a live terminal of this workspace into a space, and take_pane calls it on herdr-core, so a terminal made while no window was up still gets its space on recovery (the pane name is now saved before the terminal exists); take_agent skips the second lookup by name on herdr-core, where it could find this pane's own booting agent and refuse the launch; review added: a failed space label never fails a launch (into_space), the screen lines of an agent that exits at start are redacted — not fixed: none (known: the wrapper zsh keeps the env pairs in its argv while the agent runs, so a pair must never hold a secret; none does today)
- Stage 4 T3 commit 426d51e9 — deviation: the test home gets a .zprofile that puts the stand-ins first on PATH (a login shell's path_helper moved them back); SHLVL is left out of the comparison (zsh -lic execs its last command, a simulation effect) and __CF_USER_TEXT_ENCODING is allowed in the clean case (macOS adds it) — not fixed: none
- Stage 4 T4 commit a125376a — deviation: the section also says that a space label never fails a launch and that an env pair must never hold a secret (visible in ps); review added: the comment in launcher.take_pane says herdr-core leaves no empty shell — not fixed: none (the coordinate skill still types an agent into the plain analysis shell of muster open with hc send: that shell is not an engine start)
- Stage 4 T5 commit dab3a413 — deviation: no start_line or adapter code changed; Claude is left at its trust dialog (accepting writes a lasting entry in the person's Claude config), so no case reaches a ready prompt; the environment comparison leaves out nine exact per-terminal or prompt-plugin names (first live run failed on them); a SIGKILL of the wrapper does not finish the terminal (--keep brings back a shell), so the finished-terminal case uses hc kill; review added: the environment dumps are mode 0600 and removed before any close; 9 of 9 live cases pass, Result: pass — not fixed: none
- Stage 4 T6 commit 82f33cac — deviation: the T1 to T5 lines were written as each task ended, not all in this task — not fixed: none
- Stage 4 review commit 48019d96 — deviation: a finished terminal of the run's name is removed only when it carries this workspace's label (the plan removed any finished one of that name, which could be another checkout's last screen); the live tests wait through a missing foreground while an agent exits — not fixed: none
- Stage 3a review commit 46b6b9d9 — deviation: a text with a lone surrogate raises ValueError ("text must hold whole characters") in start, follow_up and steer before any connection (follow_up to a busy agent and a worker text raised an encoding error, steer sent it) — not fixed: none
- Stage 4b T1 commit 38369ebb — deviation: review fix 440de3e9: a socket answer that is no JSON object raises CommandError, not AttributeError — not fixed: none
- Stage 4b T2 commit d718a231 — deviation: finding: herdr TUI's typed claude or codex role had LOGNAME, set by its middle `zsh -f`; the direct start leaves it out, as the Herdr app's roles always did (nothing in the engine reads it). IGNORED is unchanged; the test pins this one difference by name — not fixed: none
- Stage 4b T3 commit d4cf28e7 — deviation: plan defect: wrapped_pid compared the saved shell identity with the srt line's pid, which never matches when the srt line is the wrapper's child; it now reads the pane's shell_pid. Review fix bf07e368: keep judges the pane's own shell before herdr's agent record, which can still name an agent that has just exited — not fixed: a real error answer to layout.apply waits MADE_WAIT (5 s) before it is raised, the same as a lost answer (one slow error, no wrong result)
- Stage 4b T4 commit d51f60e2 — deviation: tests/test_orchestrator_hold.py and tests/test_fail_forever_walk.py changed too (a gone agent is now exit_agent: the wrapper leaves a login shell). Review fix 095c4f71: a Stop of a launch with no pane passes when its workspace is gone (herdr answers workspace_not_found, seen live in an isolated session) and still raises on any other herdr failure — not fixed: a pi or omp role whose start crashed between layout.apply and the save of its wrapper's identity needs a person to close the pane, as planned; an empty shell tab that a launch of the version before left is left open
- Stage 4b T5 commit a288b27e — deviation: none. Checked by the build session, with no separate reviewer: it is the plan's exact text. The commands were run live once in the Herdr app with a stand-in program: the terminal kept its name and space, the program was its foreground, and a login shell stayed after it ended; the terminal was removed — not fixed: none
- Stage 4b T6 commit 4c379e86 — deviation: none. Checked by the build session, with no separate reviewer: it is the plan's exact text — not fixed: none
- Stage 4b T7 commit a1416f31 — deviation: the role environment differs from the typed one in LOGNAME and PWD, both set by the typed line's middle `zsh -f`; the test asserts exactly these two. Build session fix ddcacc06: the live case read the status from a wrong key, so `blocked` was claimed and not proved (now asserted), and one assertion could print whole environments on a failure (fixed here and in tests/test_herdr_core_live.py). All 8 live cases passed after it. Read by the build session; the branch review reads it too — not fixed: none
- Stage 4b T8 commit bbe4d182 — deviation: done by the build session, with no coder or separate reviewer (records only); the learnings were written as each task ended, not all in this task — not fixed: none
- Stage 4b review commits 77573534, ba4040a9, bf937215 — deviation: `starting` reads the joined line; a refusal to keep or remake a pane stands only after 10 s of refusals on both Herdr adapters (`multiplexers.settled`; found live after an agent's exit and after a herdr restart); a `process-info` with no `foreground_processes` (live, while an agent exits) is an empty foreground; the coordinate skill's block first proves the terminal is at its own shell, and stops at the first failure (the plan had no check) — not fixed: a Stop of a launch that crashed before its pane was saved finds the pane but cannot prove its session, so it asks the person to close it, then Retry stop
- Stage 3b T1 commit 19bb6af7 — deviation: none — not fixed: the server keeps writing its log for as long as it lives, with no size limit (p3; the plan asks for this form, and the log goes with the launch's other files)
- Stage 3b T2 commit f519484b — deviation: none — not fixed: none
- Stage 3b T3 commit c87cf51d, 27abb72c — deviation: the README also names two limits the review found: an approve by command alone can answer a retry of the same command, and a text added just as the turn ends is not shown live — not fixed: both limits (the plan accepts them: no approval id reaches the engine)
- Stage 3b T4 commit b6034c42, b2001193 — deviation: step 2 ran (the hook change was not on main yet); a later Codex event with no server drops the saved address, so a session a person resumes by hand still takes a message by codex queue — not fixed: none
- Stage 3b T5 commit fdbb5e29 — deviation: none — not fixed: none
- Stage 3b T6 commit 988d41dc, f910e0d6 — deviation: the stand-in keeps each operation's real signature (`functools.wraps`, bound arguments), because the client's tests call by keyword and read it; it also checks a text as the client does — not fixed: none
