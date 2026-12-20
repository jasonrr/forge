# Run Forge and muster in tmux with verified pane ownership

**Design:** `docs/decisions/2026-12-18-multiplexer-adapters-2.md`

Resume draft #804 at T3. T1 and T2 are completed history. The original T3 commit 66865a3d is partial work for T4. Read the historical T3/T4 delivery references as T6. Branch `feat/tmux-adapter`. PR 5. Whole verification `bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && bash hooks/back-out.test.sh && bash hooks/standards.test.sh && python3 scripts/install.test.py && node --experimental-strip-types --no-warnings --test pi/extensions/*.test.mjs && bash scripts/test-engine.sh && (cd engine && uv run ruff check muster tests)`.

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
**Observe each pane in one native query and handle exits deterministically**

**Exists because:** A pane can disappear between display-message calls. A blank identity then turns a normal exit into a protocol error.

**Model:** sonnet

**Files:** engine/muster/multiplexers/tmux.py, engine/muster/launcher.py, engine/tests/{test_tmux,test_tmux_live,test_launch_tmux,test_cleanup_tmux}.py.

**Interfaces:** Keep observe, pane, agent, key and terminal_identity compatible with T1. Correct pane_ids absence checks while retaining the Unknown and LaunchFailure contract. A missing socket alone or start_time returning None cannot establish loss. Require a successful empty query on the original server or affirmative evidence the process exited or changed. Test an unlinked live socket and failed ps, including analysis_gone and quiet. Restore the socket in the isolated fixture for teardown. T1 and T2 are completed history. This task supersedes their repeated reads. Include the two pending edits in launcher and test_tmux_live, preserving Python fixtures and restricted PATH coverage.

**Steps, test first:** Have a Python agent signal ready and wait for release. Trigger exit at an observed startup boundary, wait for confirmed disappearance with a bounded test timeout and assert immediate refusal on the next observation by call sequence. No sleep-based exit or elapsed-time assertion. Test one native call per observation, dead and empty results, linked duplicates, malformed output, missing process start, socket errors, respawn and server replacement. Use list-panes -a with a filter on a validated numeric %id and one format for server PID, pane ID, pane PID, dead flag, tty, start and current paths and pane metadata including @muster-origin as row["origin"]. Use fixed field count and reject embedded tab or newline ambiguity. Preserve empty fields and path whitespace, reject ambiguous framing and conflicting rows. Deduplicate identical linked rows. Keep OS process start checks. If process evidence vanishes in observe or kind, allow one fresh complete observation to distinguish confirmed loss from uncertainty. Never merge samples. Reuse that row within a read, including agent and origin checks. Keep independent checks at action boundaries. Remove redundant startup probes. Confirmed loss refuses promptly, unknown preserves resources and cannot authorize an action.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux.py tests/test_tmux_live.py tests/test_launch_tmux.py tests/test_cleanup_tmux.py`

## Task 4
**Validate native addresses and bind moved sessions**

**Exists because:** A pane's cwd and command name cannot prove the chosen track or whether a turn started or finished.

**Model:** sonnet

**Files:** hooks/track.sh and hooks/track.test.sh, engine/muster/{launcher,track,events,cli,status,chat}.py, engine/muster/multiplexers/tmux.py, engine/tests/{test_track,test_track_sessions,test_track_sweep,test_status,test_tmux,test_tmux_live}.py, pi/extensions/track.ts and its tests if needed.

**Interfaces:** Reuse the #801 owner lookup, muster track bind and resolve, session_owns_track and existing hook session records. Keep one authoritative binding. Use native options for metadata without duplicating the binding.

**Steps, test first:** Review existing commit 66865a3d as part of this task. Test the actual exec child with missing and stale parent addresses. In take_tmux preserve the fresh child TMUX and TMUX_PANE across exec for Full access, overriding stale values. Keep clean roles isolated. For hooks preserve relay priority, then verified tmux, then independently proven Herdr desktop, TUI or Orca. Capture reporter ancestry before forking. Run detection in report so a blocked detector never holds ordinary hooks. Test that with a controlled detector. With either native variable present try the validated pair then bounded ancestor discovery on incomplete or stale evidence. With neither, skip tmux unless explicitly detecting it. Missing lsof cannot establish fallback ownership. In discover validate the fast path against the server, foreground process, reporter ancestry and start time before binding. Only discover alternate sockets for missing or stale context, refuse ambiguity. Test explicit A to B move, shell visit, main return, PID reuse, respawn, delayed child hook, Codex ancestry, pi/omp reporters, missing muster and routing off. Resolve TMUX and TMUX_PANE from the actual owning server and agent, including nested terminals with stale inherited outer variables. Preserve relay and existing terminal behavior. Match standalone detection in task 7. Ensure engine role hooks still work with clean environment. Use existing events for status and turn evidence, keeping unknown distinct from idle or gone. Verify existing status consumers expose only the owning session and stale sessions lose controls.

**Verify:** `bash hooks/track.test.sh && bash scripts/test-engine.sh tests/test_track.py tests/test_track_sessions.py tests/test_track_sweep.py tests/test_status.py tests/test_tmux.py tests/test_tmux_live.py tests/test_launch_tmux.py`

## Task 5
**Prepare once and recover only a proven direct launch**

**Exists because:** Preparing twice can rotate settings beneath the running agent. A lost launch response can leave a live agent with no saved pane.

**Model:** opus

**Files:** engine/muster/{launcher,adhoc,pipeline,runs,stopping,cleanup}.py, engine/muster/multiplexers/tmux.py, engine/tests/{test_launch_tmux,test_cleanup_tmux,test_tmux_live,test_tmux}.py and engine/tests/{test_launch,test_pipeline_runs,test_role_launch_state}.py.

**Interfaces:** Follow launcher.ensure and the save and prepare callbacks in adhoc and pipeline. Reuse tmux_intent, pane, terminal and identity on the existing record. Keep T2 direct argv and restricted environment behavior.

**Steps, test first:** Count prepare and native launch calls across success and restart. Test interruption before creation, after creation before reply or save, after pane save and before identity save. Include mismatched cwd, duplicate session, same-ID respawn retaining options, replaced server and missing environment file. Save fixed rec["text"] and sha256 after preparation before the intent and native launch. Reuse them on retry. An interruption before intent can resume creation. Save pane links through the existing callbacks without regenerating credentials or briefs. Test interruption between pipeline top-level and session writes. Persist tmux launch fields together via runs.save_steps or reconcile only identical intents on resume. Preserve owned-field protections. Prepare settings once for the launch and persist the returned native identity as early as possible. Preserve the actual saved hook and settings on retry. Verify original server and process starts, origin, checkout, intent, foreground agent and kind before adoption. Complete missing identity checks for saved panes. Use recover_direct(rec) to return the verified live row for a saved pane and terminal proof. Refuse intent alone without original start evidence. If creation is uncertain and original identity cannot be established, refuse with actionable context, retain the intent and preserve the pane. Never relaunch on uncertain outcome. Clean only the owned temporary environment file and keep secrets out of argv. Verify cleanup and stop on resumed runs.

**Verify:** `bash scripts/test-engine.sh tests/test_launch_tmux.py tests/test_cleanup_tmux.py tests/test_tmux_live.py tests/test_tmux.py tests/test_launch.py tests/test_pipeline_runs.py tests/test_role_launch_state.py`

## Task 6
**Deliver prompts and replies to the original agent only**

**Exists because:** tmux sends terminal input without confirming who reads it or whether a turn began.

**Model:** sonnet

**Files:** engine/muster/multiplexers/tmux.py, engine/muster/{launcher,track,decisions,chat,roles,pi,omp}.py, engine/tests/{test_tmux,test_tmux_live,test_launch_tmux,test_track_reply,test_launch_gate,test_chat_gate,test_kinds,test_runs}.py, engine/tests/contract/{launch,chat}/gate.json.

**Interfaces:** Follow multiplexers/orca.py prompt and queue with expected_agent, launcher.send_prompt and delivered, track.reply and message. Follow #797 guarded prompt, queue and receipt handling, #799 launch evidence, existing hook and terminal chat gates. Preserve all existing supported pairs. No inference from tmux command success alone. No configured role hook proves initial prompt readiness; evaluate native screen or provider evidence before enabling initial delivery, and retain unknown when it cannot be proven.

**Steps, test first:** Test exit, same-ID replacement and server restart at the write boundary, wrong agent, unsafe nested shell, synchronized panes, user input with quotes, newlines and shell metacharacters, blocked dialog and unknown outcome. Persist the terminal in the prompt before writing. Require direct execution and a native conditional write matching the server, pane and process with synchronization off, including at submit. Force replacement after Python checks and before native execution. If that write cannot be guarded, refuse. For Claude, Codex, pi and omp separately run the native command and launcher.ensure plain and role probes in test_tmux_live.py on isolated sockets. Require a verified provider-ready event or tested idle screen with no dialog before first input. Require an owning post-send prompt hash receipt or equivalent matching hook turn start for working, distinguish blocked, require positive queue acceptance for queue success, and treat post-write uncertainty as delivery-unknown. Failed or untested modes cannot enable delivery or role support. Keep independent observation and native launch capabilities. Avoid leaking data into shared buffers or clipboard, interpreting input as commands, sending to synchronized panes or replaying uncertain prompts. Use the existing owning session hooks for activity and turn start. A live pane alone means unknown activity. Require hook-proven delivery for synchronous turns. Preserve queue semantics. Support interrupts, approvals or multiline features only where proven. Run isolated live agent and sandbox probes, record sanitized evidence by kind and mode including failed and untested cases. Enforce role support from actual proof and keep ordinary Full access useful. Report limits clearly.

**Verify:** `bash scripts/test-engine.sh tests/test_tmux.py tests/test_launch_tmux.py tests/test_tmux_live.py tests/test_track_reply.py tests/test_launch_gate.py tests/test_chat_gate.py tests/test_kinds.py tests/test_runs.py`

## Task 7
**Make tmux selectable and usable from standalone Forge skills**

**Exists because:** Engine support alone leaves skill dispatch, return reports, setup and coordinator actions unavailable.

**Model:** sonnet

**Files:** multiplexers/{README,tmux}.md, hooks/{multiplexers,back-out,track}.test.sh, scripts/install.py and scripts/install.test.py, engine/muster/{configure,config,roles,track,cli}.py, engine/tests/{test_config,test_configure,test_cli,test_multiplexers}.py, engine/skills/coordinate/{SKILL,design,standard}.md and matching skills/coordinate copies, engine/muster/{cleanup,multiplexers/tmux}.py, engine/tests/{test_cleanup_tmux,test_tmux_live,test_track}.py, AGENTS.md, engine/AGENTS.md, docs/muster/{setup,reference}.md, docs/learnings.md and existing setup guidance.

**Interfaces:** Follow multiplexers/README.md required headings, the existing Track and explicit return convention, installer Part and Machine, configured multiplexer lists and coordinator safe message path. Keep skills independent of muster. Verify native commands with installed help and tmux list-commands.

**Steps, test first:** Add shell checks for commands staying in adapters, detection, already-created worktrees, safe reports and cleanup. Offer installation only on explicit tmux selection when missing. Keep defaults. Retain existing Detect order outside verified tmux. Honor relay for relay-owned runs. Before dispatch, use native formats and ps to prove this agent directly owns the pane and foreground process, using the same ancestry and address rules as hooks without requiring muster. Otherwise work in-session. Return the absolute socket, server PID/start, %id and pane PID/start. Outside tmux use the recorded socket for existing work and tmux.socket_path for new launches. Implement tmux dispatch from new or existing checkouts for Claude, Codex, pi and omp with model mapping. Keep explicit socket and pane addresses in return and close instructions. Deliver reports only to the original agent. When automatic return cannot be safe in a shell-backed dispatcher, choose in-session execution before creating work or use a proven native safe return mechanism. Do not type into a shell. Keep exact one-check and no-force back-out semantics. Use the generated session name as the filename-safe terminal for cleanup.open_one and store full identity in pane. Exercise real open_one through track.analysis_start and cleanup. Verify stored ownership before starting Claude, record the new direct process and refuse replacement or a busy shell. Keep Orca intact. Exercise the complete standalone scratch dispatch, report, close and engine flow, including use without muster and from outside tmux. Document tested versions, supported behavior and gaps. No production release.

**Verify:** `bash hooks/multiplexers.test.sh && bash hooks/track.test.sh && bash hooks/back-out.test.sh && bash hooks/standards.test.sh && python3 scripts/install.test.py && bash scripts/test-engine.sh tests/test_config.py tests/test_configure.py tests/test_cli.py tests/test_multiplexers.py tests/test_cleanup_tmux.py tests/test_tmux_live.py tests/test_track.py`

## Approved branch-review amendment (2026-12-19)

For shared-server Codex report returns, address the exact originating conversation on its verified shared Unix endpoint; pane replacement does not invalidate that conversation. No terminal input, automatic resume, archive, shutdown, retarget or retry on uncertainty. The dispatcher can explicitly select an existing verified tmux server for a new worker if the exact Codex conversation and endpoint are established, even when native tool execution is remote from the TUI. Keep ordinary auto-detection strict and do not bind or operate on an unverified dispatcher pane. Capture distinct server and conversation addresses, validate them at the appropriate native action, verify the original child identity for observation and close, and fall back in-session before checkout or dispatch on any missing or ambiguous proof. Mock both paths and failure cases offline, including multiple servers, inherited/stale hints, wrong thread, explicit selection and refusal of unverified physical operations. Document setup and the risk of selecting the wrong server. The prior #808 evidence remains historical; do not rerun stopped controls. No additional live proof, credential setup or infrastructure authorized in this step. The complete standalone report-receipt gate remains required before merge.

Live review at f9a4f363: the authorized single isolated control stopped on the original native tool context’s `codex-address` refusal, before server selection or worker launch. Cleanup verified. Remaining receipt, busy/dialog, outcome sequence, isolation and close scenarios are unrun; retain the merge gate. See the decision record for the sanitized result and offline refusal diagnostics.

Instrumented live review at 4f6c91ef: real native context, original app-server ancestry and argv matched the exact private endpoint; the listener ownership predicate refused because socket inspection did not return that name. Second internal address-capture failure, stop condition reached. All child/receipt/dialog/sequence/isolation/close gates remain unrun, cleanup verified. See decision record for the narrow remaining diagnostic decision.

Separate credential-free listener diagnostic reproduced the exact literal-name refusal: the native app-server publishes the requested endpoint as a symbolic link to its bound socket. Resolved name and inode matched the original process, while literal name did not; native peer PID was independently verified. Keep the end-to-end control stopped pending the narrow socket-identity decision. See decision record.

Approved Codex-only identity fix implemented and reviewed: pin resolved path/device/inode, validate alias and original native process/peer at capture and send, queue once to pinned target. Offline 27 helper tests passed. The native CLI reconnect interval remains, and live gate requires actual dispatch and receipt.

Renewed live gate at 0859c44e passed original socket capture and selected server validation, with native creation/origin metadata observed, but refused direct worker ownership. Credential-free launch-only diagnosis confirmed multiple foreground descendants, and the strict single-process control reached its two-failure stop. No report delivery or downstream scenario credited. Pending explicit decision on a native remote worker with unchanged physical ownership checks.

Separate credential-free remote foreground/close proof: actual direct `--remote` argv and local worker checkout matched; first check still refused temporary extra foreground member, later unchanged strict ownership passed. Stabilized guarded close removed worker pane and left original client and endpoint intact. No thread or model turn created. Pending explicit approval of bounded same-incarnation startup proof and shared-server worker conversation/lifetime tradeoff before implementation and authenticated test.

Approved selected-Codex remote launch and bounded same-incarnation startup check implemented in fbd7a52a, 31 helper tests and scoped review clean. Authenticated remote context and settled native thread gates remain required before close and checkout cleanup.

Authenticated remote candidate: native child ownership and requested model/full access policy passed, but remote cwd inherited the original checkout at 2c7ef259. Reviewed explicit --cd fix 0a191a71 then reached normal native trust dialog on the worker checkout, before any worker turn. Trust left untouched, both fixtures cleaned. Await explicit ordinary trust decision and authenticated context/receipt/settlement evidence.

Authorized native trust fixture stopped twice on its own screen classifier. Actual second observation had exact selected `Trust and continue`, exact scratch target and Enter instruction, but an extraneous alternate-label predicate refused. Neither trust choice nor report was sent. Cleanup verified; await approval to resume corrected classifier after its stop.

Corrected isolated trust and authenticated gate passed seven real selected remote-worker cases (done, blocked, failed, both blocked-to-final sequences, busy and original-pane replacement), with exact receipt/ACK, correct native cwd/policy/model/thread, settled worker and native zero active checkout work, guarded close, original/successor and server survival. Eighth approval case refused because no genuine held dialog was established before send, with no report release; identified orphan native target cleaned. Keep draft until approval and production cleanup evidence path gates are resolved.

Separate held approval-only fixture proved actual read-only original pending benign touch, exact Full access worker queue acceptance, byte-identical prompt and no action/receipt/ACK while held, and settled worker. Operator notified and bounded window elapsed without normal resolution, so post-resolution receipt remains unrun. Conditional standalone native settlement reader verified authenticated snapshot and offline pagination/alias/refusal regressions; missing/ambiguous evidence preserves worker/checkout, no blocked close.

Final explicitly authorized approval completion fixture at 1533011f passed native held dialog plus normal operator resolution, exact post-completion original receipt/ACK/order and no peer/duplicate. Native direct worker read proved idle/completed and no active checkout work, but conditional standalone settlement helper refused before guarded close. Private cleanup verified; no further live runs authorized, keep draft pending resolution of the cleanup gate.

Final offline review reproduced descendant activity and checkout alias retarget gaps in native settlement, fixed in 65701c8f and 0de45c85 and re-reviewed clean. The final fixture’s generic settlement refusal remains unexplained; keep plan and draft for explicit cleanup gate decision. No further live runs.

Offline settlement diagnosis compared the earlier successful native shape and latest narrower snapshot, reproduced multiple safe refusal shapes, and added allowlisted fixed stage diagnostics without changing the native read or cleanup gate. Exact latest failing predicate remains unknown. No live work authorized; keep draft pending a separately approved minimal read-only settlement observation.

Authorized single cleanup-only live fixture at 51f7006e proved real selected worker terminal outcome, native idle/no active checkout, then actual first `codex-settled` refused on additional exact-checkout idle loaded thread absent both saved-thread lists. Same-invocation shape retained, no close/removal while server live, private cleanup verified. Narrow offline fix requires complete native paginated turn history and exact idle reread for that unlisted thread. Reviewed tests pass; actual extra-thread RPC and guarded-close/second-snapshot removal behavior remain unverified; no retry authorized.

Jason approved the ephemeral-only readiness rule after the focused fixture proved the extra native ephemeral idle conversation rejects both history and queue reads. Two exact live ID/cwd/ephemeral/idle reads are required for that additional unlisted thread only; worker history and all other safety checks remain. Snapshot cannot fence later work. One scoped live cleanup verification remains.
