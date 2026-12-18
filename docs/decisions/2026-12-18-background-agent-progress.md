# A background agent shows its steps in the Chat tab

Issue #152. Followed: `docs/decisions/2026-12-17-terminal-chat.md` (the agent's own session file is the chat; one reader for each file format; a live gate), `docs/decisions/2026-12-16-pi-subagent-status.md` (use the native child facts, keep no second list), `engine/AGENTS.md`.

## Problem

A skill (/forge:plan, /forge:build, /forge:review-branch) starts a child agent with the harness's own agent tool. The child works in the background. The person sees nothing until it ends. On 2026-11-30 a plan agent worked 22 minutes (281 tool calls) and was read as stuck, twice.

Web Home is the surface now. Its Chat tab (`muster chat watch`, `engine/muster/chat.py`) reads the agent's own session file. The Home row already stays Working while a child works (the hook reports a child's tool calls). But the Chat tab shows one tool call ("Agent Review task 4") that stays pending, and nothing below it: `chat.py` leaves child lines out on purpose, and the child's steps are in other files.

Where each agent keeps a child's steps (found on this machine, 2026-12-18):

- Claude 2.1.352: `~/.claude/projects/*/<session id>/subagents/agent-<id>.jsonl` (same row shape as the main file) and `agent-<id>.meta.json` (`description`, `finished`).
- Codex 0.178: the child has its own rollout file under `~/.codex/sessions/`; its first line (`session_meta`) has `parent_thread_id` equal to the parent's session id.
- pi 1.10 with pi-subagents 0.90 (proven live, 2026-12-18, with a child that worked 45 seconds): a folder beside the parent's file with the parent's file name less `.jsonl`; each child is `<run id>/run-<n>/session.jsonl` in it, in the row shape of pi's main file. It is there while the child works. `subagent-artifacts/<run id>_<agent>_meta.json` names the parent and the `agent`, but it is written only when the child ends, so it is used only for the name, when present.
- omp 19.7.1: a folder beside the parent's file with the parent's file name less `.jsonl`; each child is `<task name>.jsonl` in it, in the row shape of omp's main file (`message` rows, `toolCall` parts, `toolResult` rows).

## Chosen approach

All of it is in the engine reader. No skill changes, no hook changes, no new Home page.

1. **`muster chat watch` follows the children of the chat's session too.** One small finder for each file format gives the child files of a session id: Claude by the folder above; Codex by `parent_thread_id` (looks only at rollout files that are newer than the parent's start); pi and omp by the folder named as the parent's file (pi: `*/run-*/session.jsonl` in it; omp: `*.jsonl` in it). It looks for new children on each read (each second, as now).
2. **A child's steps are ordinary chat events.** Each child tool call is a `tool_call` event from the same per-format row function that reads the main file (`_claude`, `_codex`, `_pi`), with `isSidechain` allowed for a child file. pi's and omp's child files use `_pi` unchanged. Its title starts with the child's name: `Review task 4 › Bash scripts/test-engine.sh` (Claude: the `description`; Codex: the nickname or role; pi: the `agent` from `_meta.json`, else `child`; omp: the file name; else `child`). Its id is `<child id>:<call id>`, so ids never clash. Only tool calls and their results are sent. A child's text is not sent: it is long, and its report comes back in the parent's own lines.
3. **Home: one small change to the group's top line.** `home/chat-page.js` already puts tool calls that come one after another in one folded group, with a top line and a row for each call. The child's steps land in the group of the pending "Agent" call. Today the top line of a working group says only `Running <a call that is not done>`, so between two child steps it would say only `Running Agent Review task 4`. The change: when the newest call of a working group is done, the top line also says the count and the newest call: `Running Agent Review task 4 · 12 tool calls · Review task 4 › Read chat.py`. The count goes up with each step, so the person sees that work goes on. Rows show no time (Home draws none for any tool call). A mockup from sample events (made as `2026-12-17-terminal-chat-mockup/make.mjs` does) is part of the build, and the human signs it off before the merge.
4. **The start of the chat.** The first 200 events still come from the main file. A child counts as working when its file changed in the last 120 seconds: its last 20 steps are sent. An older child file sends nothing of its past, but new lines in it are sent if it grows later. A child file that appears while the chat is open is read from its start.
5. **Gate, as the plan's first task, live:** for Claude, Codex, pi and omp, start a child from a real session and record a sample of the child's file in `engine/tests/contract/chat/` with its proof in `gate.json`. All four kinds are in scope, and the build is not done until each has a sample and a proof. If a harness truly gives no readable record while a child works, that kind shows one `notice` event ("This agent's child agents work out of view.") and the human is told which kind and why before the pull request is marked ready.
6. **Tests.** Contract samples for each proven kind; `bash scripts/test-engine.sh tests/test_chat.py`; `node --test home/*.test.js` if the page changes.

Choices made without asking: steps go in the Chat tab, not on the Home row (the row already says Working, and a second place needs new UI); no child text; no pane in a multiplexer (the Herdr app's native Home is gone, and Home works from anywhere).

## Cut and why

- **"How long the last one of its kind took."** Each step now shows as it happens and the count goes up, so a wait is not silent. A guess of the total needs a rule for "kind" and a store or a scan of old sessions. Nothing breaks without it.
- **"Split a large brief into smaller ones."** This is a rule for skill text, not for this reader. It gets its own issue (below), so this change stays in one layer.
- **A forge show log pane and a `## Watch` heading.** They work only in the Herdr app with Claude. The engine reader works in web Home and for each agent.
- **A copy of child steps in the data dir.** The files are the record (cut kept from `2026-12-14-acp-relay.md`).

## Open questions

None. The gate proved all four kinds live on 2026-12-18 (`engine/tests/contract/chat/gate.json`, key `children`).

Deferred: the brief-size rule (issue #775).

## Deviations

- T1 commit 87246751 — deviation: none (all four kinds passed live; Codex child calls are `custom_tool_call` rows, which `_codex` already reads) — not fixed: none
- T2 commit 1552d32e, review fix dda1650a — deviation: `_json` also catches `RecursionError` (a first line of very deep JSON raised out of `children`; found in review) — not fixed: none
- T3 commit a8196d62 — deviation: none — not fixed: none
- T4 commit 02bccb0b — deviation: `make.mjs` loads the Home files with `await import(new URL(…))` (a static import takes no computed path) — not fixed: none
- T3 review fix d0a649a6 — deviation: a forked Codex child's file starts with a copy of its parent's lines (seen live), so a call the main file already showed is not sent again under the child's name, and every newly met child is cut to its last 20 calls; a deeply nested line in a session file is skipped (it raised `RecursionError` and stopped the watch) — not fixed: none
- review commit c448ce22 — deviation: a child file, its meta file or a folder on the way to it is read only when no symlink leads to it, also a link that stays inside the sessions folder (the plan checked only that the file resolved inside the folder); a child's id is redacted and cut to 80 characters — not fixed: none (issue #782 is fixed in the next line)
- review commit 9ef5f1e7 — deviation: the four small findings of issue #782 are fixed on this branch at the human's word: an omp child is a file whose first line is a `title` or `session` row (so `changes.jsonl` is not read); pi's artifacts folder is listed once in a round; a child id that holds `:` or is over 80 characters becomes a short hash, so `<child id>:<call id>` has one reading; the samples lost the fields no reader reads — not fixed: none
