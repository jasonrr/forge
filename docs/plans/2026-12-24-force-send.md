# Force send a queued message in Home
**Design:** `docs/decisions/2026-12-24-force-send.md`
Branch `feat/add-a-force-send-option-when-a-message-g`
Check `bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py && node --test home/*.test.js && node home/layout-check.mjs`

## Task 1
**Interrupt for a specific waiting message**
**Exists because:** Stop alone dispatches the oldest item and can dismiss a question.
**Model:** sonnet

Files in engine are muster/cli.py, muster/relay.py, muster/serve.py (track ownership checks), tests/test_relay.py and tests/test_serve.py. Update docs/muster/reference.md. Follow ACP relay (14 Dec), relay Codex hooks (23 Dec) and relay learnings on write saturation.

Test first with the existing fake adapter. Force the second of three queued items including a picture. Assert one cancellation, normal sent token, exactly one prefixed prompt with pictures and FIFO remainder. Test stale and missing tokens, changed track, caller restrictions, duplicate or competing taps before completion, blocked and late open requests even while working, and failed cancel enqueue with unchanged queue. Verify ordinary Stop and Remove still work.

Expose `muster relay force <id> --q <token> [--track <path>]` as its own op (old servers must never mistake it for plain cancel). Follow unqueue for token and CLI, cancel for person_only, track version, expected_track, gone and branch checks. Under the relay lock require working active turn, no open request, no pending cancellation (including ordinary Stop) and exact waiting token. Refuse without side effects otherwise. Reuse the session/cancel write and Codex unasked handling. Only after successful write promote that tuple and prepend “Address this first, then continue the interrupted work unless this message changes the plan.” with a blank line to the agent text only. Retain token and images. Mark accepted cancellations until close_turn. Test Stop then Force and Force then Stop before completion. Do not queue another cancellation for Force or close a Codex turn on the first explicit Stop after Force. Preserve recovery by two explicit Stops if Codex never reports completion. Test actual Codex status completion and this recovery. Keep normal next_queued, sent, removal and replay semantics. Never synthesize turn completion on Force.
**Verify:** `bash scripts/test-engine.sh tests/test_relay.py tests/test_serve.py`

## Task 2
**Offer Force send beside Remove in Home**
**Exists because:** People need to choose the urgent message without retyping it.
**Model:** sonnet

Files under home are chat-page.js, app/chat.js, server.js, chat-page.test.js, chat.test.js, server.test.js, layout-check.mjs, README.md and docs/track-page.md. Follow 23 Dec Home chat, 24 Dec cache chat, Home learnings on chat replay and harness lessons on interrupting dialogs.

Test first. Assert relay token only, correct escaped form, original sent bubble, command and track, invalid token and terminal refusals. Exercise live disabled state before ready, on disconnect, while blocked, while late answer forms exist without a state change, on resolution and during duplicate submissions. Check draft preservation. Check narrow rows with pictures and long text in layout-check.
Include force in the pre-send worktree check. Follow /chat/unqueue for POST /chat/force → muster relay force <id> --q <token> --track <path>. Use existing post and queueToken for a visible Force send button beside Remove in Track and peek. Keep it disabled until caught up and working. Follow setBtn and Stop guards, refreshing on queue, status and request/receipt changes. Check active chat answer forms even when working. Preserve Remove, ordinary Stop and pending draft behavior. Use normal toast on refusal, no retry. Update the two docs.
**Verify:** `node --test home/chat-page.test.js home/chat.test.js home/server.test.js && node home/layout-check.mjs`
