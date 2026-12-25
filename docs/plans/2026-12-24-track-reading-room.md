# Give tab content more room in Peek and Track
**Design:** `docs/decisions/2026-12-24-track-reading-room.md`
Branch feat/i-want-to-do-a-couple-of-things-to-leave
Verify with `node --test home/*.test.js && node home/layout-check.mjs --require`.

## Task 1
**Share the tab scroll between content and decisions and compact the header**
**Exists because:** Two scroll regions fight for input and the repeated question and branch crowd out the transcript.
**Model:** sonnet

Files under home/ below. Follow the shared Track of 2026-12-22-home-redesign, 2026-12-23-home-chat and 2026-12-24-chat-model, and Home lessons on long labels, Peek width and scrollend.

1. First extend layout-check.mjs (fake.js fixtures if needed) to reproduce #964. Replace obsolete short Chat folding assertions with an expanded long question. Exercise narrow Peek, full and phone keyboard. Check one visible question, wrapping, single scroll, reaching last choice, real answer submission, custom answer and radio retention across Chat → Plan → Chat and refresh, header collapse/restore, jump and folded documents, 44px phone targets and anchored composer. Exercise incoming questions at tail and upthread, replay and tab return. Update affected home tests.
2. In app/views.js reuse Card/Ask and details. Overview expanded, other documents folded, editor exception intact. Chat expanded at end. Keep one active form. In chat-page.js and app/chat.js render into a dedicated slot after live inside #log outside cached #chat via existing Preact render and clean up on hide/unmount. Preserve scroll using atEnd before insertion, reveal start of tall questions when following including replay, keep readers in history in place. Keep #latest reachable without obscuring choices. Exclude card forms from Chat handlers and include card forms in app/taps.js HOLDS and app/main.js busy detection. Ensure mounting before typed.draw and tap restoration. Retain lock, submitter and confirm behavior.
3. In app/views.js, app/main.js and page.js apply approved header and full-width choices, remove redundant generic text only, preserve actions, distinct status, errors and non-question cards. Use existing scroll listeners on current scroll owner only, compact at distance from reading edge without oscillating on resize or while typing. Preserve back/close, expand, tabs and accessible Needs you jump, open details and reveal question. Keep list unchanged. Update docs/track-page.md.
**Verify:** `node home/layout-check.mjs --require`
