# Correct Home activity, question choices and loop phase

**Design:** `docs/decisions/2026-12-17-home-small.md`
Branch: `fix/home-small`. Mode: yolo. #731 parked; leave open, no implementation or Closes line.
Whole verify: `node --test home/*.test.js`; `bash scripts/test-engine.sh`; `cd engine && uv run ruff check muster tests`; affected hook/pi tests, standards and glossary.
Prior art: terminal-chat and follow-up learnings, relay-chat-wrong-agent (#762), one-answer-who-must-act. Preserve native transports, session guards, server-owned rows and opt-in boundary.

## Task 1
**Correct Last change for tracks without a run (#670)**
- **Exists because:** sinceOf uses only commit/run times while a terminal works now.
- **Model:** sonnet
- **Files:** home/herdr-app.js, home/model.js and their tests; home/AGENTS.md if facts change.
- **Interfaces:** retain valid native status_ms (milliseconds) on normalized agents. Shared sinceOf uses valid activity seconds alongside run/commit timestamps. For a working no-run agent lacking a timestamp omit Last change instead of claiming the old commit reflects activity. Invalid values cannot poison Math.max. Preserve commit age with no working agent/activity.
- **Steps, test first:** reproduce old commit plus working agent through trackState and rowCard; test newer/older native status, absent/malformed timestamp, idle and run-backed behavior. Observe failure first. Follow herdrApp.look fixtures and shared sinceOf; audit lead/agentsOn/tracks so metadata reaches both surfaces.
**Verify:** `node --test home/model.test.js home/herdr-app.test.js`

## Task 2
**Show all nowait question choices and bind answers (#710)**
- **Exists because:** ask_of saves options but status.ours drops them; an unbound reply can answer a newer question.
- **Model:** sonnet
- **Files:** engine/muster/track.py, status.py, cli.py, tests/test_track_sessions.py, test_track_reply.py, test_status.py and status contract fixtures; home/model.js, actions.js, page.js, server.js, reply.test.js, model.test.js, contract.test.js and relevant action tests; docs/surfaces.md, docs/muster/reference.md and home/AGENTS.md.
- **Interfaces:** optional run ask with id and question content/options in status and normalized Home run, from reply_to-selected session's unheld nowait question only. Preserve every question in a multi-question dialog. Stable token includes exact session, ask occurrence revision and content/options. Add optional muster reply --expect-ask, separate from --session (which selects chat). Thread expectAsk through Home forms/core.reply/replyArgv. Fresh target check rejects changed question/session before typing, including after multiplexer lookup. Ordinary Reply and Chat Send retain behavior.
- **Steps, test first:** reproduce missing status options/buttons and stale reply typing. Save ask occurrence timestamp in existing session JSON when opened, not mutable session at. Use current hashing/redaction/escaping and reply path. Draw all escaped question blocks with choice buttons and contextual reply text for each question plus free text in Home and Track rail; no-script forms work. Bind typed replies too when a question is displayed. Audit every caller and fixture field list; old status without ask stays compatible. Cover identical replacement asks, changed session, stale token, held/non-question, multiple sessions where chat differs, markup and argv. Assert no partial multi-question dialog is presented as complete.
**Verify:** `node --test home/reply.test.js home/model.test.js home/contract.test.js && bash scripts/test-engine.sh tests/test_track_sessions.py tests/test_track_reply.py tests/test_status.py`

## Task 3
**Report and render explicit loop phase (#648)**
- **Exists because:** Home lacks loop phase and artifacts cannot prove the current skill.
- **Model:** sonnet
- **Files:** hooks/track.sh and tests; pi/extensions/track.ts and tests; engine/muster/track.py, status.py, tests/test_track_sessions.py, test_status.py; home/model.js, page.js and tests; root/home AGENTS.md, docs/surfaces.md as facts change.
- **Interfaces:** one phase vocabulary mapping in home/model.js feeds rowCard and trackState; render beside activity without changing lanes/actions. Sandboxed step/role: plan and plan-review Planning; coder/code fixes Building; review/branch review Reviewing; debugger Debugging. Full access stores validated skill on existing run session JSON, exposed by status for the owning session, not a newer child. No new store or routing-off observation.
- **Steps, test first:** regressions for sandbox mapping and each harness boundary; use existing track.hooked locking/lifecycle. Existing Claude/Codex UserPromptSubmit carries prompt and PostToolUse carries tool input. Successful Claude Skill invocation and anchored explicit forge command are entry evidence; ordinary mentions or shell reads are not. pi input precedes expansion; installed docs/source prove before_agent_start carries an expanded <skill name=... location=...> wrapper, so use that existing event and validate Forge resource identity. omp before_agent_start already forwards e.prompt; verify its own shape independently, unsupported stays unknown. Do not assume pi proof applies to omp. PostToolUseFailure never establishes entry. Normal activity/questions/Stop retain phase; session end, process replacement and entry to an unrelated skill clear stale phase. Entry must not answer an open ask. Test unsupported, malformed, mentions, child ownership and routing off. Explicit skill entry for all Claude/Codex/pi/omp must reuse existing reporting hooks; unavailable native paths stay unknown and documented, never guessed. Update facts and fixture keys as needed.
**Verify:** `node --test home/model.test.js home/track.test.js home/reply.test.js && bash hooks/track.test.sh && node --experimental-strip-types --no-warnings --test pi/extensions/track.test.mjs && bash scripts/test-engine.sh tests/test_track_sessions.py tests/test_status.py`
