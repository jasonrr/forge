# Show the session model in Chat
**Design:** `docs/decisions/2026-12-24-chat-model.md`
Branch `feat/show-model-info-in-chat-ui-e-g-claude-so`
Verify with `bash scripts/test-engine.sh tests/test_chat.py tests/test_chat_watch.py && node --test home/chat-page.test.js home/api.test.js && node home/layout-check.mjs`.

## Task 1
**Keep the latest parent model beside the agent in Chat**

**Exists because:** Terminal watch drops model information and a relay update can erase the agent label.
**Model:** sonnet

Follow Terminal chat (17 Dec), Web Home chat (23 Dec), cache-chat-on-the-client (24 Dec) and Home learnings on escaping every event value, replay and browser layout.

1. First add failing tests in engine/tests/test_chat_watch.py for _Tail.read and home/chat-page.test.js for initial and streamed meta. Cover switches, malformed and synthetic models, child exclusion, FIRST replay limit, each format, missing fields, HTML escaping and usage in either order. In home/api.test.js verify the real stream retains the label. Exercise the longer label in home/layout-check.mjs.
2. In engine/muster/chat.py use _Tail.read to collect the last valid model per parent batch, outside the FIRST event budget. Emit one existing kind update with update.sessionUpdate session_info_update and update.model on change. Preserve events(), guards, redaction, and child behavior. Use assistant message.model from Claude, pi and omp (engine/tests/contract/chat samples), skip Claude sidechain/meta/compact and <synthetic>, support pi/omp model_change.modelId and Codex turn_context.payload.model (verified local Codex session). Never infer from provider. Respect the existing 2 MiB initial read ceiling. Test that when it excludes the model, the label stays unknown until a new report arrives. Bound string inputs and handle malformed rows.
3. In home/chat-page.js share metaPiece between chatTab and updates. Seed chatState from the relay in home/server.js as well as initial rendering. Join agent, model, terminal when term, context when known with spaced middle dots and escape. Use relay.model when available until a session reports a model. Pretty-print Claude family-version IDs such as claude-sonnet-5-6 as Sonnet 5.6, preserve other names. Ignore empty updates. Remove data-usage and the redundant prefix in home/app/chat.js. Keep the existing single row, connection indicator and transcript behavior. Update home/docs/track-page.md for the displayed fields.

**Verify:** `bash scripts/test-engine.sh tests/test_chat.py tests/test_chat_watch.py && node --test home/chat-page.test.js home/api.test.js && node home/layout-check.mjs`
