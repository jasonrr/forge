# Review long Codex approvals and collapse detail messages

**Design:** `docs/decisions/2026-12-28-long-approvals.md`

Branch `feat/in-this-run-the-question-is-already-answ`

Verify together with `bash scripts/test-engine.sh tests/test_track_approve.py && node --test home/app.test.js && node home/layout-check.mjs --require`.

## Task 1
**Give Home the complete display command and a terminal fallback**

**Exists because:** A 300-character status preview prevents answering long commands.

**Model:** sonnet

Files in engine/ are muster/track.py, muster/status.py and tests/test_track_approve.py. Update docs/muster/reference.md and the partial supersession in docs/decisions/2026-12-16-codex-approve-from-home.md. Follow core.display (runs learning on secret shapes), the harnesses lesson on shell wrappers and the 2026-12-20 agent inbox decision.

First replace the long refusal test with a multiline approval, secret and visible tail beyond 300, unchanged short preview, stale same-prefix refusal, exact delivery and clearing. Test missing server fallback. Keep the status approve object shape {text,id}. Use core.display on the complete tool and command for approval display, never publish raw command. Remove only the preview limit in approve_of. Keep the original hash, server match, ownership checks and answered stamp. For an active Codex approval with no eligible target prefix the status text with “Answer in terminal” while retaining the preview. Say “Answer in terminal” for definite refusal due to duplicate pending matches or no live inbox. Test that the ask stays open. Never retry uncertain delivery or redirect stale taps. Preserve other questions and unavailable states.

**Verify:** `bash scripts/test-engine.sh tests/test_track_approve.py`

## Task 2
**Show one line with a chevron in Peek and on the full page**

**Exists because:** Long text crowds out the work and a clipped approval hides what the person is answering.

**Model:** sonnet

Files in home/ are app/views.js, page.js, app.test.js, layout-check.mjs, app/main.js, app/logic.js, model.js, model.test.js and docs/track-page.md as needed. Follow the 2026-12-27 track headers, the home learning on chevrons, Track, Card, Ask and the existing data-question jump.

Test first in both frames. Keep the engine's approve.text and id, the terminal fallback and existing forms. Use native details/summary with the existing chevron for multiline or overflowing .tln status messages, keeping short text plain. Bound expanded height on small screens. Use the existing scrollable Card for long approvals and questions with a first-line summary and controls inside, initially folded, reset on changed request, keep same-request refresh and short question behavior. Override the hidden Overview and Chat summaries for these disclosures. Ensure the jump opens the active Chat #decision card or document card and verify by clicking Needs you, seeing the tail and buttons and collapsing it. Preserve the jump on Chat and documents, keyboard use, edit fallback and List forms. Test actual expand/collapse, wrapping, safe text, reaching Allow/Deny, a new request and narrow layout in layout-check. Adjust checks that assumed long questions start open.

**Verify:** `node --test home/app.test.js home/model.test.js && node home/layout-check.mjs --require`
