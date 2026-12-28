# Move Track Stop and approve natural-language worker messages

**Design:** `docs/decisions/2026-12-28-track-stop-and-worker-messages.md`

Branch: `feat/two-issues-the-stop-agent-button-should`

Verify: `node --test home/app.test.js home/chat-page.test.js home/assistant.test.js && bash scripts/test-engine.sh tests/test_assistant_tools.py`

Follow the Forge Assistant and ACP relay decisions. Apply the Home learning on preserving the only visible action and the relay learning on preserving individual permission choices.

## Task 1
**Put Stop in the Track foot**

**Exists because:** Overview currently draws Stop in the working card apart from the other agent action.

**Model:** sonnet

Files: `home/app/logic.js`, `home/app/views.js`, `home/app.test.js`, `home/docs/track-page.md`. The existing action posts to `/stop`.

Test that a Stop or Retry stop action is drawn once in the foot on Overview and a document tab and preserves its form fields. Move the action by its post route through `footOf`. Keep the foot's existing editor and Chat visibility and filter Stop from the track card and tab steps. Preserve row actions.

**Verify:** `node --test home/app.test.js`

## Task 2
**Ask before sending a natural-language message to the worker**

**Exists because:** The host's directive parser rejects legitimate requests outside a prescribed phrase.

**Model:** sonnet

Files: `engine/muster/assistant.js`, `engine/muster/assistant.py`, `engine/muster/assistant_tools.py`, `engine/muster/relay.py`, `engine/muster/serve.py`, `engine/tests/test_assistant_tools.py`, `home/chat-page.js`, `home/server.js`, Home chat tests, `home/docs/track-page.md`, `docs/muster/reference.md`.

Use the assistant tool argument for the proposed message in run chat. Validate and normalize it before showing it. The recipient is the relay's trusted run scope. Follow the relay request and answer path with one human-only request token, using the existing chat permission card and Send/Cancel labels. The tool returns after creating the request so the person can answer after the turn. Close the request on cancel, a new human message, replacement, or relay exit. Compare both turn and human message counters when publishing to refuse a proposal that raced a replacement, including a queued Send. Consume it under the relay lock and deliver outside the lock. Show the existing delivery outcome in a chat notice, with no retry on uncertainty. Recheck tool access and connected repository before delivery. Keep autonomous reviews from proposing and keep general chat's existing explicit directive. Route the restricted Assistant answer through Home's existing chat and scope checks and the engine serve socket. The assistant subprocess can reach its relay, so verify serve's peer PID before accepting an answer on the relay socket, following the existing assistant review peer check.

Test that proposing sends nothing, the exact preview is sent once on the public answer path, cancellation and denial send nothing, and stale tokens, an untrusted direct socket answer, revoked access, and general-chat arguments cannot send. Test the rendered permission and the Home POST to the correct relay.

**Verify:** `node --test home/chat-page.test.js home/assistant.test.js && bash scripts/test-engine.sh tests/test_assistant_tools.py`
