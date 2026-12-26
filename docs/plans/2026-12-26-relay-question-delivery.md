# Keep relay questions open until delivery and allow Force send beside them

**Design:** `docs/decisions/2026-12-26-relay-question-delivery.md`

Branch `feat/p2-a-message-closes-a-question-of-the-ag`

Verify with `bash scripts/test-engine.sh tests/test_relay.py && node --test home/chat.test.js`.

## Task 1
**Keep queued answers removable and forceable**

**Exists because:** accepting a queued message closes a usable card, and keeping the card disables Force send in both layers.
**Model:** sonnet

Files and interfaces. In engine/muster/relay.py follow refresh, late, next_queued and end_requests. In home/app/chat.js use the working status from home/chat-page.js. Update home/docs/track-page.md and add supersession lines under the titles of docs/decisions/2026-12-23-relay-codex-hooks.md and docs/decisions/2026-12-24-force-send.md.

Test first in engine/tests/test_relay.py using LATEWORK and events (relay learnings on fleeting states). Prove removing Red permits a card answer, forcing delivers and closes once, an older message cannot close a newer question, partial picks survive and blocking requests still refuse. In home/chat.test.js cover working with an open question and blocked status using replay (Home learnings). Then close eligible questions only after successful queued start, before sent. Use the existing message sequence to protect newer questions. Keep the locked force refusal for non-late requests. Drop the redundant answer form check in forceDisabled. Keep row behavior and all other guards.

**Verify:** `bash scripts/test-engine.sh tests/test_relay.py && node --test home/chat.test.js`
