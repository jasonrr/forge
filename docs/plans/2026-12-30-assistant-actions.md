# Manage issues and approve work from any Assistant chat with a shared composer

**Design:** `docs/decisions/2026-12-30-assistant-actions.md`
Branch feat/make-the-assistant-more-useful-it-can-t
Verify with node --test home/*.test.js, node home/layout-check.mjs --require and bash scripts/test-engine.sh.
Follow Home and relay lessons on late answers, size, reconnect and ambiguous effects, the 2026-12-25 Assistant and start decisions and 2026-12-28 worker messages. Each task may change corresponding tests, fixtures, docs and earlier decisions' supersession lines. Read applicable AGENTS.md first.

## Task 1
**Share the composer across chat and free replies and deliver attachments**
**Exists because:** ReplyText drops file and multiline interactions and a model cannot read a document path.
**Model:** sonnet
Files and interfaces: home/app (chat, views, logic, main, taps), chat-page.js, page.js, pictures.js, server.js, actions.js, model.js, layout-check.mjs and Home tests, docs, fixtures. engine/muster/relay.py, pictures.py, track.py, CLI and engine tests as needed. Follow chatTab, mountChat, pathsOf, core.reply and picture handling. Provide chat-scoped attachment names, kinds and opaque IDs for later start and issue cards, including earlier messages in the current conversation. Never take an agent-supplied path.
1. Test first for multiple composers, image-only and mixed file sends to /reply and /chat/send, stale questions, rejected files and unavailable image capability. Extract shared scoped composer behavior and styles, replacing ReplyText everywhere including #answer, peek, detail, row, preserving choices, session vs expectAsk checks, keyboard preference, growing textarea, drafts, upload progress, remove, failed send, paste/drop/picker, focus and supported controls. Keep structured fields. Check desktop, mobile, short viewport, no inner outline and no clipping in browser.
2. Accept bounded UTF-8 including code/logs and PDFs alongside pictures. Use installed pdftotext with bounded output, timeout and stdin or trusted upload only. Explain missing extractor, unreadable scans and oversized content. Deliver named delimited content to assistant/agents, preserve newlines, avoid raw bytes in events, validate Home upload IDs, keep image read restrictions, reject unsupported delivery explicitly. Reuse existing send text and image channels, cap combined bytes before command invocation. Test content reaches recipient and model, file-only replies, chat isolation, failed drafts, malformed IDs, binary inputs and limits. Document extractor and limitations.
**Verify:** `node --test home/chat.test.js home/chat-page.test.js home/app.test.js home/pictures.test.js home/server.test.js && bash scripts/test-engine.sh tests/test_relay.py`

## Task 2
**Require explicit approvals for starts, worker messages and review retries**
**Exists because:** Exact phrases bypass approvals and general chat cannot address workers naturally.
**Model:** sonnet
Files and interfaces: engine/muster assistant*.py, assistant.js, relay.py, cli.py, engine/tests, home/server.js, chat-page.js, app/chat.js, app/views.js, relay.js, load.js, model.js, Home tests, fixtures, layout-check and docs. Follow relay.op_offer, worker_message and startWork. Use the shared attachment references from chat and existing approval lifecycle.
1. Test old commands and ordinary requests in general and run chats before changes. Remove direct execution from START_IN_CHAT, directive forwarding and RETRY. Keep reads immediate and explicit Retry review button. Guide requests to proposals, ask to disambiguate. Validate connected repo, access, run target and current scope on proposal and approval, forbid automated review actions. Show exact repo, run, message, start type and brief. Keep one-use server-owned payload, reject altered/replaced, replayed, cancelled and cross-chat approvals and double taps. Preserve lost outcomes. Test CLI to relay and browser routes.
2. Offer separate opt-in file selection for starts including recent uploads. Show any excerpts in the preview and verify approved text matches delivered content. Pass selected images and named document content to the existing launch paths, show unsupported destinations before acting. Keep start defaults, issue/draft routing and work deduplication. Update prompts, empty state, docs and supersession lines. Test attachments don't leak or disappear and show refusal if gone.
**Verify:** `node --test home/assistant.test.js home/chat-page.test.js home/server.test.js && bash scripts/test-engine.sh tests/test_assistant.py tests/test_assistant_tools.py tests/test_relay.py`

## Task 3
**Find related work and approve selected GitHub issue changes**
**Exists because:** Recent issue reads cannot find older duplicates or manage issues.
**Model:** sonnet
Files and interfaces: engine/muster assistant*.py, assistant.js, relay.py, cli.py, engine/tests, home/server.js, relay.js, chat-page.js, app/chat.js, app/views.js, app/settings.js, page.js, Home tests, fixtures, layout-check and docs. Reuse forge_github, selected_repo, run_facts, existing settings, relay request/answer and one-use proposals, chat attachment IDs and start cards.
1. Test first then add scoped issue search, related PRs and active runs before create, show gaps and links with direct update/start proposals. Reject external repos and PRs as issue targets. Validate typed action data and call gh with argv and literal text. Support create, title/body edits, labels, assignees, comments, close including duplicates and reopen. Preview full changes, repo, number, separately selected GitHub images for create/edit/comment only and warn on configured approval label. No automatic review writes. Update permission copy.
2. Test selectable batches, single changes, cancellation, escaping and receipts. Only human approval of selected rows may execute stored actions. Recheck access, chat, repo, issue version, files and label before acting. Reject stale or repeated selections. Report linked per-item success, failure or uncertainty, partial uploads and changed targets with path to review again. Never retry writes automatically. Test with fake gh and browser including partial success, double taps, replay, disabled access and missing files. No live writes.
**Verify:** `node --test home/assistant.test.js home/chat-page.test.js home/server.test.js && bash scripts/test-engine.sh tests/test_assistant.py tests/test_assistant_tools.py tests/test_relay.py`
