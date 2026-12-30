# Assistant actions and one chat composer

## Problem

Assistant reads recent issues but cannot manage them. Typed commands can send or start work without a preview. Reply in peek and detail lacks Chat’s controls. Pictures can be refused at start and documents cannot be read.

## Chosen approach

Use the [Assistant](2026-12-25-forge-assistant.md), [start](2026-12-25-let-forge-assistant-start-runs.md) and [worker message](2026-12-28-track-stop-and-worker-messages.md) patterns. General and run chats interpret ordinary requests, including former commands. Reads are immediate. Show exact targets and changes before approval, including worker messages, starts and retrying reviews. Respect run scope and existing settings. Show what applying the configured approval label can start. Keep automated review and existing decision rules separate.

Search connected GitHub issues, PRs and active runs before filing, report gaps and offer direct update or start actions. Support create, edit, label, assign, comment, close and reopen. Allow one approval for selected changes across issues. Recheck targets and access, report outcomes individually with links, and never repeat uncertain writes. [GitHub CLI](https://cli.github.com/manual/gh_issue_create) documents partial success when image uploads fail. Installed help confirms image support on create, edit and comment.

Share Chat’s multiline composer, send preference, file picker, paste/drop, previews and removal across Assistant, agent chats, expanded rows, peek and detail including free answers. Retain question and session checks and show only available controls. Keep one focus indicator. Accept pictures, text including logs and code, and PDFs. Installed Pi-Bolt advertises image and embedded context in [ACP initialization](https://agentclientprotocol.com/protocol/v1/initialization). Verify readable content and explain unsupported input. Follow [picture handling](2026-12-23-start-work-pictures.md) and Home and relay lessons on size, replay and uncertain delivery. Share files separately by explicit selection on starts and supported GitHub image uploads. Show any excerpts in the proposed text.

Ship the controls and outcomes in [chat](2026-12-30-assistant-actions-mockup/chat.html), [batch and start](2026-12-30-assistant-actions-mockup/batch.html) and [reply](2026-12-30-assistant-actions-mockup/reply.html) in Home’s existing layouts and themes.

## Cut and why

No separate issue editor or transcript store. Chat already holds approvals and receipts. Preserve structured answer fields and permission forms because they bind specific choices.

## Open questions

None.

## Deviations

- T1 commit e534bbf3 — deviation: none — not fixed: none
- T2 commit 68328269 — deviation: also updated serve.py to enforce who can approve and bound Retry to the displayed failure — not fixed: none
- T3 commit e4f3af55 — deviation: none — not fixed: none
- review commit 1a35994a — deviation: refuse overlapping issue targets before approval and compare issue fields to detect edits within one second. GitHub cannot condition the write on the last read. — not fixed: none
