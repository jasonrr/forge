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
- **Model:** sonnet
- **Files:** engine/muster/track.py and existing test_track*.py tests; existing status projection tests if needed.
- **Interfaces:** preserve branch-independent worktree_presence; share action guard and existing refusal reasons.
- **Steps, test first:** reproduce damaged link after branch switch and detached HEAD. Recover by repo/nonce before branch checks; restore link without rewriting the original run or reviving archived runs. Reproduce reply/approve/interrupt branch mismatch. Withhold all actions, including final delivery rechecks, with actual branch or detached HEAD explanation in status and refusals. Trace callers. Follow torn-link tests and existing reply guards.
- **Verify:** `bash scripts/test-engine.sh tests/test_track.py tests/test_track_reply.py tests/test_track_answer.py`

## Task 3
**Bind relay tracks explicitly and compare canonical stored folders**
- **Exists because:** #752 infers ownership from visits; #754 uses start folder; #613 repeatedly resolves old cwd and loses deleted subfolders.
- **Model:** sonnet
- **Files:** engine/muster/{relay,serve,cli,track,events}.py and corresponding tests, hooks/track.sh and its tests, multiplexers/{README,herdr-app}.md, home/{AGENTS.md,herdr-app.js} and adapter tests, AGENTS.md, docs/muster/setup.md.
- **Interfaces:** existing relay registry/RPC, muster track CLI, native label, folder locks; no new service/store.
- **Steps, test first:** prove reports from visits, children and reset ids cannot move ownership. Implement explicit bind/unbind using existing CLI/RPC with canonical target validation. Route hooks through binding, not visited cwd; child reports must not borrow parent's reply address. Preserve binding across resets/restarts. Store canonical start folder once; migrate legacy registry entries conservatively once. folder_busy and restart use binding without per-entry git; transfer shares destination exclusion locks. Native terminal labels bind to owning foreground process evidence (hc get foreground.pid, existing herdr_core process identity); both hooks and Home reject replacement-process stale labels. Explicit return removes binding; a shell visit alone does not. #669's same-session missed unbind case is superseded by approved explicit ownership and must be documented honestly. Follow relay validation/save/lock and hook tests. Verify flags against help; keep multiplexer commands out of skills.
- **Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py tests/test_track_sessions.py`
