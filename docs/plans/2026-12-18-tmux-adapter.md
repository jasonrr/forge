# Run Forge and muster in tmux with verified pane ownership

**Design:** `docs/decisions/2026-12-18-multiplexer-adapters-2.md`

Branch `feat/tmux-adapter`. PR 5. Whole verification `bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && bash hooks/back-out.test.sh && bash hooks/standards.test.sh && python3 scripts/install.test.py && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`.

Follow the 2026-12-02 multiplexer adapters, 2026-12-17 relay chat wrong agent and terminal chat decisions, docs/learnings.md for #797, #799 and #801. No new service, dependency for non-users, or parallel run store. On tmux 3.8a an isolated respawn kept both %0 and its pane option but changed pane_pid. Live tests must use disposable Git clones and unique tmux -S sockets with -f /dev/null, never a user's real sessions. Register teardown before launch. Keep secrets out of command output, fixtures and tracebacks. Each task covers directly affected callers, fixtures, tests and documentation. Web Home adapter composition belongs to PR 6.

## Task 1
**Identify exact tmux processes and checkouts**

**Exists because:** Pane numbers collide across servers, and pane metadata persists across respawn.

**Model:** sonnet

**Files:** engine/muster/multiplexers/{tmux,__init__}.py, engine/tests/{test_tmux,test_tmux_live,test_multiplexers}.py and fixtures.

**Interfaces:** Follow the module contract, herdr_core Git worktree helpers, process_identity, runs, Unknown and Refused. Register the name with module lookup. Use Git paths for checkout identity and existing Git helpers. No tmux server contact on import.

**Steps, test first:** Define fixture and isolated server tests before implementing. Use native formats to resolve socket, server PID/start, exact pane ID, process PID/start, terminal and checkout. Carry the necessary address to allow subsequent operations from outside tmux. Use pane-scoped user options for launch metadata. Validate all native targets, avoid best-match resolution or untrusted format expansion. Exercise paths with spaces and punctuation, two sockets with %0, server restart at the same socket, dead panes, rename and respawn. Prove absent vs unreachable. Reuse existing Git creation/open and discovery behavior, preserving adopted worktrees and original branches. Keep shared code free of unrelated tmux-specific branches.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux.py tests/test_multiplexers.py tests/test_tmux_live.py`

## Task 2
**Launch and recover direct agent processes and clean up only owned resources**

**Exists because:** A shell that outlives an agent may execute late input. A guessed recovery or removal can damage another pane.

**Model:** sonnet

**Files:** engine/muster/multiplexers/tmux.py, engine/muster/{launcher,cleanup,conflicts,stopping}.py as needed, engine/tests/{test_tmux,test_tmux_live,test_launch_tmux,test_cleanup_tmux}.py.

**Interfaces:** Follow launcher.take_pane, take_agent, is_ours and #797 terminal incarnation checks, herdr_core analysis and Git cleanup behavior, session evidence for Stop. Keep exact argv, env and clean role semantics.

**Steps, test first:** Test successful direct launch, interrupted creation and adoption, repeated titles, mismatched checkout, busy or unrelated pane, orphaned analysis, server loss and replacement. Prefer native new-window/new-session with multiple command arguments to run the agent directly. Account for single-argument commands that tmux otherwise passes through the shell. Fit the existing two-phase protocol without typing into a shell. If a staging pane is necessary use only a disposable Forge-owned one and never replace an unverified process. Use explicit cwd and correct per-pane environment. Preserve clean_env guarantees, sandbox wrapper and hook address. Verify startup, process identity, readiness and safe crash recovery without duplicate launch. Implement quiet, close, remove and analysis operations with the existing Git and preservation checks. Test refusal on identity change, stale evidence and active work. Leave unrelated panes and sessions intact.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux.py tests/test_tmux_live.py tests/test_launch_tmux.py tests/test_cleanup_tmux.py`

## Task 3
**Bind moved sessions and observe real turns**

**Exists because:** A pane's cwd and command name cannot prove the chosen track or whether a turn started or finished.

**Model:** sonnet

**Files:** hooks/track.sh and hooks/track.test.sh, engine/muster/{track,events,cli,status,chat}.py, engine/muster/multiplexers/tmux.py, engine/tests/{test_track,test_track_sessions,test_track_sweep,test_status,test_tmux,test_tmux_live}.py, pi/extensions/track.ts and its tests if needed.

**Interfaces:** Reuse the #801 owner lookup, muster track bind and resolve, session_owns_track and existing hook session records. Keep one authoritative binding. Use native options for metadata without duplicating the binding.

**Steps, test first:** Test explicit A to B move, shell visit, main return, PID reuse, respawn, delayed child hook, Codex ancestry, pi/omp reporters, missing muster and routing off. Resolve TMUX and TMUX_PANE from the actual owning server and agent, including nested terminals with stale inherited outer variables. Preserve relay and existing terminal behavior. Match standalone detection in task 5. Ensure engine role hooks still work with clean environment. Use existing events for status and turn evidence, keeping unknown distinct from idle or gone. Verify existing status consumers expose only the owning session and stale sessions lose controls.

**Verify:** `bash hooks/track.test.sh && bash scripts/test-engine.sh tests/test_track.py tests/test_track_sessions.py tests/test_track_sweep.py tests/test_status.py tests/test_tmux.py`

## Task 4
**Deliver prompts and replies to the original agent only**

**Exists because:** tmux sends terminal input without confirming who reads it or whether a turn began.

**Model:** sonnet

**Files:** engine/muster/multiplexers/tmux.py, engine/muster/{launcher,track,decisions,chat,roles,pi,omp}.py, engine/tests/{test_tmux,test_tmux_live,test_launch_tmux,test_track_reply,test_launch_gate,test_chat_gate,test_kinds,test_runs}.py, engine/tests/contract/{launch,chat}/.

**Interfaces:** Follow #797 guarded prompt, queue and receipt handling, #799 launch evidence, existing hook and terminal chat gates. Preserve all existing supported pairs. No inference from tmux command success alone. No configured role hook proves initial prompt readiness; evaluate native screen or provider evidence before enabling initial delivery, and retain unknown when it cannot be proven.

**Steps, test first:** Test exit, same-ID replacement and server restart at the write boundary, wrong agent, unsafe nested shell, synchronized panes, user input with quotes, newlines and shell metacharacters, blocked dialog and unknown outcome. Require agent ownership and native target checks at delivery. Avoid leaking data into shared buffers or clipboard, interpreting input as commands, sending to synchronized panes or replaying uncertain prompts. Require hook-proven delivery for synchronous turns. Preserve queue semantics. Support interrupts, approvals or multiline features only where proven. Run isolated live agent and sandbox probes, record sanitized evidence by kind and mode including failed and untested cases. Enforce role support from actual proof and keep ordinary Full access useful. Report limits clearly.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux.py tests/test_launch_tmux.py tests/test_track_reply.py tests/test_launch_gate.py tests/test_chat_gate.py tests/test_kinds.py tests/test_runs.py`

## Task 5
**Make tmux selectable and usable from standalone Forge skills**

**Exists because:** Engine support alone leaves skill dispatch, return reports, setup and coordinator actions unavailable.

**Model:** sonnet

**Files:** multiplexers/{README,tmux}.md, hooks/{multiplexers,back-out,track}.test.sh, scripts/install.py and scripts/install.test.py, engine/muster/{configure,config,roles,track,cli}.py, engine/tests/{test_config,test_configure,test_cli,test_multiplexers}.py, engine/skills/coordinate and matching skills/coordinate copies, AGENTS.md, engine/AGENTS.md, docs/muster, docs/learnings.md and existing setup guidance.

**Interfaces:** Follow multiplexers/README.md required headings, the existing Track and explicit return convention, installer Part and Machine, configured multiplexer lists and coordinator safe message path. Keep skills independent of muster. Verify native commands with installed help and tmux list-commands.

**Steps, test first:** Add shell checks for commands staying in adapters, detection, already-created worktrees, safe reports and cleanup. Include setup, chooser and installer tests without changing defaults. Implement tmux dispatch from new or existing checkouts for Claude, Codex, pi and omp with model mapping. Keep explicit socket and pane addresses in return and close instructions. Deliver reports only to the original agent. When automatic return cannot be safe in a shell-backed dispatcher, choose in-session execution before creating work or use a proven native safe return mechanism. Do not type into a shell. Keep exact one-check and no-force back-out semantics. Exercise the complete standalone scratch dispatch, report, close and engine flow, including use without muster and from outside tmux. Document tested versions, supported behavior and gaps. No production release.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && bash hooks/back-out.test.sh && bash hooks/standards.test.sh && python3 scripts/install.test.py && bash scripts/test-engine.sh tests/test_config.py tests/test_configure.py tests/test_cli.py tests/test_multiplexers.py`
