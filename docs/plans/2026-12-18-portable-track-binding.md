# Keep Full access runs attached to the agent's chosen checkout in Orca and Herdr TUI (#671)

**Design:** `docs/decisions/2026-12-18-multiplexer-adapters-2.md`

Branch `feat/portable-track-binding`. PR 4. Whole verification `bash hooks/track.test.sh && bash hooks/multiplexers.test.sh && bash hooks/back-out.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests) && node --test home/*.test.js`.

Follow docs/decisions/2026-12-06-worktree-from-the-start.md and 2026-12-17-relay-chat-wrong-agent.md, docs/learnings.md on #668, explicit return, routing and Orca diagnostics. PR #799 left pi/omp Sandboxed gates closed. This change concerns Full access only. Keep the relay and Herdr desktop paths intact. Each task includes directly affected callers and tests. No second copy of ownership, service or independent database. Use only disposable scratch resources for live checks.

## Task 1
**Identify the owning agent behind a native terminal**

**Exists because:** A pane address can be inherited by another agent or survive replacement. Orca's login PID alone cannot identify the current agent.

**Model:** sonnet

**Files:** engine/muster/multiplexers/{__init__,herdr,orca}.py, engine/muster/track.py, engine/tests/{fake_orca,fake_herdr,test_orca,test_track_sessions,test_orca_live,test_herdr_live}.py.

**Interfaces:** Follow herdr_core.track_address, herdr.foreground_processes, orca.terminal_processes and track.start_time. Expose the smallest shared optional owner lookup for explicit binding and revalidation. Preserve #797's stricter message checks.

**Steps, test first:** Capture sanitized native evidence from isolated named Herdr and Orca scratch terminals. Check actual pi, omp and Codex process layouts including Codex hook wrappers. Test matching and changed foreground, reused PID, different start time, ambiguous processes, stale handle, disconnected terminal, child agent, forged inherited address and a mere shell visit. Resolve native pane or exact handle, PTY and process evidence with caller ancestry where needed. Match the actual agent invocation and reject ambiguous identity. Keep normal command execution inside a turn from releasing the binding. No inference from display names, titles or mere presence.

**Verify:** `bash scripts/test-engine.sh tests/test_orca.py tests/test_track_sessions.py tests/test_orca_live.py tests/test_herdr_live.py`

## Task 2
**Bind and explicitly release the track using existing Full access records**

**Exists because:** The initial checkout can remain main after the agent moves or remain linked after explicit return. Using the latest observed cwd mistakes a tool visit for a move.

**Model:** sonnet

**Files:** engine/muster/{cli,track,runs}.py, engine/tests/{test_cli,test_track,test_track_sessions,test_track_sweep}.py.

**Interfaces:** Extend muster track with explicit bind and hook resolution, retaining the existing --cwd form. Follow make, owns_link, own_run, hooked and relay.route. Herdr metadata is display-only and Orca exposes no terminal labels. Prefer one binding stored in the existing Full access records with native address and process proof. No extra run for main.

**Steps, test first:** Test main to linked A, visit B, move to B, explicit return, linked start then main with later hooks still naming the linked folder, session reset, two agents on one checkout, delayed events and replacement. Verify worktree identity with canonical path, existing Git nonce and opt-in. Ignore child events. Use existing record locks and avoid unbounded history scans on each hook. On return release the old owner even if the initial folder was linked. Handle absence of prior records and distinguish unavailable proof from an ordinary unbound session. Refuse mismatched owner or non-Full access records. Preserve unbound behavior and the existing no-op for missing muster. Resolve the bound repository before evaluating routing and never write into an opted-out repo. Verify no delayed hook restores a previous binding.

**Verify:** `bash scripts/test-engine.sh tests/test_cli.py tests/test_track.py tests/test_track_sessions.py tests/test_track_sweep.py`

## Task 3
**Route hooks and skill moves through the binding**

**Exists because:** hooks/track.sh currently drops the main-checkout event before tracking the worktree that pi, omp or Codex entered.

**Model:** sonnet

**Files:** hooks/{track.sh,track.test.sh,multiplexers.test.sh,back-out.test.sh}, multiplexers/{herdr,orca,README}.md, pi/extensions/{track.ts,track.test.mjs}, AGENTS.md and docs/muster/reference.md.

**Interfaces:** Follow relay's Track heading and explicit return, desktop foreground_reporter checks, pi's existing process.pid and the hook's native_track signal. Keep CLI details out of skills. Verify flags with --help or --skill before editing adapters.

**Steps, test first:** Add hook tests for both adapters, mismatched hook cwd, routing boundaries, damaged link repair, stale and inherited addresses and held permissions. Cover the Track paragraphs and return to the canonical main root in both adapters. Verify Codex reporter ancestry before backgrounding if necessary. Resolve binding before the linked checkout filter. Preserve precedence, Claude behavior, no-muster operation, MUSTER_PANE skip, bounded lookup, silent background behavior and held answers. Keep shell snippets portable to zsh and bash, avoiding zsh's special path variable. Exercise extension event PID propagation and verify worktree back-out. Update instructions and manual for moves and failure handling.

**Verify:** `bash hooks/track.test.sh && bash hooks/multiplexers.test.sh && bash hooks/back-out.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs`

## Task 4
**Make Home and actions follow only the current owner**

**Exists because:** session_owns_track currently accepts every Orca and Herdr TUI session even after a move, exposing old chat and controls.

**Model:** sonnet

**Files:** engine/muster/{track,status,chat,bridge}.py, engine/tests/{test_track_sessions,test_track_reply,test_track_approve,test_track_interrupt,test_chat_watch,test_status,test_track_sweep,test_track_walk}.py, docs/learnings.md. Check home/load.js and home/server.js with their tests only if existing engine status projection requires a change. Read home/AGENTS.md first.

**Interfaces:** Use session_owns_track and delivery_sessions as shared checks. Follow test_track_reply moved native terminal, test_chat_watch native move and test_status phase ownership. Home uses engine run status here. Native adapter discovery is PR 6.

**Steps, test first:** Show the right run and phase in muster status after an actual moved-session event. Verify a previous run loses chat, reply, approvals, interrupt and held answer eligibility on move, return or replacement. Exercise a move between action selection and execution. Preserve unsupported capability gates, unknown vs absent and old unbound sessions. Verify old runs cannot reclaim ownership on stale sweep or delayed session end. Run live scratch walks with installed agents on Orca and an isolated named Herdr TUI server, recording versions and evidence for each combination including explicit return. Keep gaps visible and avoid claiming a pass from mocked behavior.

**Verify:** `bash scripts/test-engine.sh tests/test_track_sessions.py tests/test_track_reply.py tests/test_track_approve.py tests/test_track_interrupt.py tests/test_chat_watch.py tests/test_status.py tests/test_track_sweep.py tests/test_track_walk.py`
