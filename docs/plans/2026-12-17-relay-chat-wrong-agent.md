# Explicit track ownership and safe delivery

**Design:** `docs/decisions/2026-12-17-relay-chat-wrong-agent.md`
Branch: `fix/relay-chat-wrong-agent`
Whole verification: engine full suite and ruff; Home suite; hook track, multiplexer, standards and glossary tests.
Research follows existing relay RPC/registry/folder locks, native forge.track label, nonce recovery, Home #603 stream lifecycle; learnings on branch-independent presence and inherited relay environment.

## Task 1
**Keep Home links and streams on their owner**
- **Exists because:** #753 links an old row to a moved agent and keeps streaming its new conversation.
- **Model:** sonnet
- **Files:** home/server.js, home/chat.test.js, home/server.test.js, home/AGENTS.md.
- **Interfaces:** existing trackOf/chatOf, adapter look and stream lifecycle.
- **Steps, test first:** reproduce matching cwd despite a different track, and an open stream delivering after ownership changes. Fix agentOf with track precedence. Close with changed:true on ownership loss, before pieces and while idle. Clean timers/watchers and buffered output. Test relay and terminal chats. Follow #603 pattern.
- **Verify:** `node --test home/chat.test.js home/server.test.js`

## Task 2
**Preserve run identity and refuse branch-mismatched actions**
- **Exists because:** #725 delivers on another branch; #726 recovers damaged links as a second run.
- **Model:** opus
- **Files:** engine/muster/track.py and existing test_track*.py tests; existing status projection tests if needed.
- **Interfaces:** preserve branch-independent worktree_presence; share action guard and existing refusal reasons.
- **Steps, test first:** reproduce damaged link after branch switch and detached HEAD. Recover by repo/nonce before branch checks; restore link without rewriting the original run or reviving archived runs. Reproduce reply/approve/interrupt branch mismatch. Withhold all actions, including final delivery rechecks, with actual branch or detached HEAD explanation in status and refusals. Trace callers. Follow torn-link tests and existing reply guards.
- **Verify:** `bash scripts/test-engine.sh tests/test_track.py tests/test_track_reply.py tests/test_track_answer.py`

## Task 3
**Bind relay tracks explicitly and compare canonical stored folders**
- **Exists because:** #752 infers ownership from visits; #754 uses start folder; #613 repeatedly resolves old cwd and loses deleted subfolders.
- **Model:** opus
- **Files:** engine/muster/{relay,serve,cli,track,events}.py and corresponding tests, hooks/track.sh and its tests, multiplexers/{README,herdr-app,relay}.md, hooks/multiplexers.test.sh, home/{AGENTS.md,herdr-app.js} and adapter tests, AGENTS.md, docs/muster/setup.md.
- **Interfaces:** existing relay registry/RPC, muster track CLI, native label, folder locks; no new service/store.
- **Steps, test first:** prove reports from visits, children and reset ids cannot move ownership. Implement explicit bind/unbind using existing CLI/RPC with canonical target validation. Route hooks through binding, not visited cwd; child reports must not borrow parent's reply address. Preserve binding across resets/restarts. Store canonical start folder once; migrate legacy registry entries conservatively once. folder_busy and restart use binding without per-entry git; transfer shares destination exclusion locks. Native terminal labels bind to owning foreground process evidence (hc get foreground.pid, existing herdr_core process identity); both hooks and Home reject replacement-process stale labels. Explicit return removes binding; a shell visit alone does not. #669's same-session missed unbind case is superseded by approved explicit ownership and must be documented honestly. Follow relay validation/save/lock and hook tests. Verify flags against help; keep multiplexer commands out of skills.
- **Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py tests/test_track_sessions.py`

## Interface decisions from plan review

Task 1: identity is `(id, term)`; poll adapter look once per second without overlapping reads and check the latest core row before each output (including buffered flush). Loss sends `event: gone` with `data: {"changed":true}`, closes once and clears poll/flush timers and pending pieces. A changed terminal session or relay/terminal switch is a different chat.

Task 2: branch guard belongs beside worktree_presence, returns the current branch or detached-HEAD reason; `reply_to` and `approve_of` withhold targets, all delivery routines recheck immediately before sending/pressing, and `answer`/CLI refusal expose the reason. An unreadable HEAD refuses delivery. `make` recovers repo/nonce before the detached-HEAD early exit, writes only the link from the recovered record, and returns without patching its metadata. Only a non-retired existing record qualifies.

Task 3: use `muster relay track <id> --cwd PATH` for explicit ownership, including an explicit return to the main checkout. Registry `track` is the canonical Git top-level, initially computed once from cwd; `cwd` remains adapter launch metadata. A shell cwd never changes track. This command validates the destination exists and belongs to a Git checkout, takes the existing destination folder lock, checks folder_busy excluding self, and forwards a `track` RPC that updates the relay under its existing mutex, saves and emits a track-change event. No reverse lock order: folder lock precedes RPC mutex, and RPC handler itself acquires no folder lock. Nonblocking contention changes nothing. Restart launches the adapter in its original cwd and retains the explicit track: launch cwd is metadata, not another ownership claim. Pass retained track explicitly through relay run/launch; never temporarily publish the original cwd as ownership. A deleted original cwd still makes restart refuse clearly rather than silently start elsewhere. A move to main is still a canonical binding there, which frees the old linked worktree.

Legacy registry: canonicalize original cwd once and persist a versioned track value; never infer ownership from historical sessions. If cwd no longer exists, canonicalize the nearest existing parent and verify its Git top-level where possible. If identity cannot be recovered, refuse a new start while a live ambiguous legacy relay exists and explain that it must end/restart; do not guess or repeatedly run git. Migration writes must not clobber a concurrent new relay save (use registry read-only derived projection or existing registry locking as appropriate).

Relay hook identity: reports cannot mutate track. Capture owning hook pid/start proof only when initial report's session matches the relay's held session, then accept the same pid/start across reset ids. Ignore reports with child `agent_id` and reports whose pid differs from the established owner. Missing proof must not assign the inherited relay address. Resolve binding before run creation, so reports from arbitrary visited cwd never create or claim another run. Implement this check in the engine boundary (events hook) as well as routing shell calls; an inherited env alone proves no ownership. Tests include same-session child agent_id, distinct-session child arriving first during reset, and out-of-order reports.

Terminal binding: native label remains the authority until explicit clear. Add owner proof to the label operation using `hc get` foreground.pid and process start time (same ps lstart format as track.start_time). Store proof in `forge.track-owner`; both Home and hooks require it to match current native foreground process and start time. Missing/unreadable/legacy proof ignores the label instead of assigning a different session's track. Avoid requiring muster to set labels: forge-side still works without an engine. Verify native flags against hc help. Explicit clear removes path and proof. Tests cover original owner, replacement process and unreadable proof. Update setup/AGENTS and multiplexer instructions so all move callers set/clear both labels.

Additional Task 3 verification: `bash hooks/track.test.sh`, `bash hooks/multiplexers.test.sh`, `node --test home/herdr-app.test.js`, `bash hooks/standards.test.sh`, `bash hooks/glossary.test.sh`.

Task 3 final review clarifications: registry owner proof is captured by a route RPC from a hook carrying session_id/pid/start, only after matching the held session (use load id during restart; retry early startup report briefly if session/new has not completed). Child agent_id is rejected before proof capture; later reset reports require original pid/start. RPC uses existing local relay protocol and explicit CLI is authorized to move its named relay. Save failure restores prior in-memory binding and emits no ownership-change event. Native owner label JSON includes path as well as pid/start; consumers require exact proof.path == forge.track, so partial writes fail closed. Set both keys with one native hc label call; clear both the same way. An ambiguous legacy record without an existing verifiable Git ancestor blocks starts rather than guesses. Launch cwd never reserves an extra folder; only binding owns it.

Relay Track caller: add a no-window relay multiplexer instruction file using the existing headings, detected after the three terminal multiplexers via MUSTER_RELAY (relay launch strips terminal vars). Its Track step calls the explicit relay track operation on moves and explicit returns; its Open work uses in-session checkout and no dispatch. Keep existing terminal Detect order and extend the adapter heading test. This is necessary so existing skills actually invoke binding after a session moves. No relay commands in skill files.

Task 3 transport audit: Home relay Chat bypasses terminal reply/approve/interrupt commands. Reuse Task 2 branch_refusal at the relay's bound tracked-run boundary before send/answer/cancel, including queued-message release; a binding with no Full access run has no recorded branch to compare. Do not create a run as a side effect of checking a chat action. End remains available. Test wrong branch and detached HEAD, ensuring relay chat cannot bypass the same branch mismatch that disables row Reply.

Task 3 caller scope includes engine/muster/multiplexers/relay.py and its tests: pane/panes/agent must expose explicit binding rather than launch cwd. After a relay moves W to V, old W session records must no longer offer Reply/answer delivery through its still-live relay address. Filter stale ownership in reply/transport selection and recheck expected binding at delivery; preserve history. Audit track.delivery_sessions and existing bridge/sendback callers for that same stale address. This is the explicit-owner invariant, not a separate feature.

Task 3 final caller interface: relay send/answer/cancel accept optional expected track (`--track` on CLI, `track` in RPC). Home chat POSTs pass the server-resolved row path as this precondition, not form input; row replies and decision delivery pass their own recorded worktree through relay multiplexer methods. A queued relay message retains this expected binding and is refused if ownership changes before release. Scope includes home/server.js/tests and engine/muster/decisions.py/tests for these required callers. Preserve Task 1 stream refresh and cleanup behavior.

Task 3 caller completion includes skills/start/SKILL.md: its no-window in-session cd and failed-dispatch fallback must perform the selected multiplexer's optional Track step, as brainstorm/plan/debug already do. This adds only a command-free reference to the existing adapter heading; verify back-out and multiplexer tests. Without it a normal Start cannot transfer the explicit owner.

Task 3 ownership audit also reaches engine/muster/{chat,bridge,multiplexers/herdr_core}.py and corresponding tests: old native session records cannot retain Chat/Reply/Stop after explicit move; held requests from the old owner are invalidated cleanly. Check native chat ownership before reading new tail lines. Relay stream subscriptions carry expected track and distinguish historical replay from a new move event so old history cannot close the new owner's chat. Verify parent hook session proof separately from ACP id across reset for decision delivery. Explicit move callers running under inherited transport env must verify they belong to its owning agent rather than stamp parent proof onto a child session move; use native process evidence, no credentials or extra store.
